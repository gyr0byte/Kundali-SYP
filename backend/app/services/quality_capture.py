"""Measure released Assistant responses and reserve explicit review invitations."""

import logging
from datetime import UTC, date, datetime, timedelta
from hmac import compare_digest, digest
from secrets import randbelow
from typing import Any
from uuid import UUID

from fastapi import HTTPException
from sqlalchemy import delete, func, select, text
from sqlalchemy.dialects.postgresql import insert as pg_insert
from sqlalchemy.dialects.sqlite import insert as sqlite_insert
from sqlalchemy.orm import Session

from app.ai.schemas import ReviewableClaim
from app.api.schemas.chat import ChatResponse, MultipartChatResponse, SupportedChatPart
from app.core.config import Settings
from app.core.quality_observation import Observation
from app.db.models.quality import LATENCY_BOUNDS, QualityDaily, QualityReplayKey
from app.db.models.review import ReviewItem, ReviewStatus
from app.knowledge.provenance import canonical_bytes, sha256
from app.services.account_locks import lock_administration

INVITATION_HEADER = "X-Kundali-Review-Invitation"
SQLITE = "sqlite"
RETENTION_DAYS = 60
SAMPLED_QUEUE_LIMIT = 50
logger = logging.getLogger(__name__)


def _insert(db: Session, model: Any) -> Any:
    dialect = db.get_bind().dialect.name
    return sqlite_insert(model) if dialect == SQLITE else pg_insert(model)


def increment(db: Session, day: date, language: str, counts: dict[str, int]) -> None:
    rows = [
        dict(day=day, language=language, metric=key, value=value)
        for key, value in sorted(counts.items())
        if value > 0
    ]
    if rows:
        statement = _insert(db, QualityDaily).values(rows)
        db.execute(
            statement.on_conflict_do_update(
                index_elements=[QualityDaily.day, QualityDaily.language, QualityDaily.metric],
                set_={"value": QualityDaily.value + statement.excluded.value},
            )
        )


def _reserve(db: Session, day: date, key: str) -> bool:
    statement = _insert(db, QualityReplayKey).values(day=day, key=key)
    return db.scalar(statement.on_conflict_do_nothing().returning(QualityReplayKey.key)) is not None


def _key(settings: Settings, domain: str, data: object) -> str:
    return digest(settings.JWT_SECRET.encode(), canonical_bytes([domain, data]), "sha256").hex()


def _binding(
    settings: Settings,
    day: date,
    owner: UUID,
    language: str,
    snapshot: UUID | None,
    claim: ReviewableClaim,
) -> str:
    return _key(
        settings,
        "review-invitation-v1",
        [
            day.isoformat(),
            str(owner),
            language,
            str(snapshot) if snapshot else None,
            claim.model_dump(mode="json"),
        ],
    )


def prepare_sampled_submission(
    db: Session,
    settings: Settings,
    now: datetime,
    owner: UUID,
    language: str,
    snapshot: UUID | None,
    claim: ReviewableClaim,
    ticket: str,
) -> None:
    """Consume today's invitation in the same transaction as a consented review."""
    day = now.astimezone(UTC).date()
    if not settings.QUALITY_TELEMETRY_ENABLED or not compare_digest(
        ticket,
        _binding(settings, day, owner, language, snapshot, claim),
    ):
        raise HTTPException(409, "review_invitation_unavailable")
    lock_administration(db)
    pending = (
        db.scalar(
            select(func.count())
            .select_from(ReviewItem)
            .where(
                ReviewItem.status.in_((ReviewStatus.SUBMITTED, ReviewStatus.ASSIGNED)),
            )
        )
        or 0
    )
    if pending >= SAMPLED_QUEUE_LIMIT or not _reserve(
        db,
        day,
        _key(settings, "review-submitted", [day.isoformat(), str(owner)]),
    ):
        raise HTTPException(409, "review_invitation_unavailable")


def counts_for(
    response: ChatResponse | MultipartChatResponse, observation: Observation, elapsed_ms: int
) -> dict[str, int]:
    latency = max(1, min(elapsed_ms, LATENCY_BOUNDS[-1]))
    bound = next(bound for bound in LATENCY_BOUNDS if latency <= bound)
    counts = {
        "requests": 1,
        "latency_ms": latency,
        f"latency_le_{bound}": 1,
        "validator_checks": observation.checks,
        "validator_rejections": observation.rejections,
        "safety": int(observation.safety),
        "validator_signal": int(observation.rejections > 0),
    }
    counts[{"answered": "supported", "partial": "partial"}.get(response.outcome, "unavailable")] = 1
    if isinstance(response, MultipartChatResponse):
        supported = [part for part in response.parts if isinstance(part, SupportedChatPart)]
        checked = [part for part in supported if part.citation is not None]
        counts["citations_checked"] = len(checked)
        counts["citations_valid"] = sum(
            part.citation is not None
            and part.claim.citation_id == part.citation.citation_id
            and part.approved_passage is not None
            and sha256(part.approved_passage.encode()) == part.citation.content_sha256
            for part in checked
        )
        counts["sampling_eligible"] = int(bool(supported))
    else:
        counts["citations_checked"] = len(response.citations)
        counts["citations_valid"] = sum(
            len(response.claims) == 1
            and response.claims[0].citation_id == item.citation_id
            and response.approved_passage is not None
            for item in response.citations
        )
    return counts


def capture(
    db: Session,
    settings: Settings,
    now: datetime,
    owner: UUID,
    response: ChatResponse | MultipartChatResponse,
    observation: Observation,
    elapsed_ms: int,
    *,
    saved_key: tuple[UUID, UUID] | None = None,
) -> str | None:
    """Run after releasing serving locks. A failed observation never fails a response."""
    if not settings.QUALITY_TELEMETRY_ENABLED or observation.replayed:
        return None
    day = now.astimezone(UTC).date()
    try:
        db.rollback()
        if db.get_bind().dialect.name == "postgresql":
            db.execute(text("SET LOCAL lock_timeout = '150ms'"))
            db.execute(text("SET LOCAL statement_timeout = '400ms'"))
        if saved_key and not _reserve(
            db,
            day,
            _key(
                settings,
                "saved-operation",
                [
                    day.isoformat(),
                    *(str(value) for value in saved_key),
                ],
            ),
        ):
            db.rollback()
            return None
        counts = counts_for(response, observation, elapsed_ms)
        invitation = None
        if isinstance(response, MultipartChatResponse) and counts["sampling_eligible"]:
            part = next(part for part in response.parts if isinstance(part, SupportedChatPart))
            if randbelow(10) == 0 and _reserve(
                db,
                day,
                _key(
                    settings,
                    "review-invited",
                    [
                        day.isoformat(),
                        str(owner),
                    ],
                ),
            ):
                binding = _binding(
                    settings,
                    day,
                    owner,
                    response.language,
                    part.snapshot.snapshot_id if part.snapshot else None,
                    part.reviewable_claim,
                )
                invitation = f"{part.id}.{binding}"
                counts["sampling_invited"] = 1
        increment(db, day, response.language, counts)
        db.commit()
        return invitation
    except Exception:
        db.rollback()
        logger.warning("Assistant quality observation could not be stored")
        return None


def purge_quality(db: Session, now: datetime) -> None:
    day = now.astimezone(UTC).date()
    db.execute(delete(QualityReplayKey).where(QualityReplayKey.day < day - timedelta(days=1)))
    db.execute(
        delete(QualityDaily).where(QualityDaily.day < day - timedelta(days=RETENTION_DAYS - 1))
    )
