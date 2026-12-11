"""Blinded assessment and exact agreement for independently consented reviews."""

from datetime import datetime, timedelta
from hmac import compare_digest
from typing import Literal
from uuid import UUID

from pydantic import model_validator
from sqlalchemy import Select, and_, exists, func, insert, or_, select
from sqlalchemy.orm import InstrumentedAttribute, Session
from sqlalchemy.sql.elements import ColumnElement

from app.core.config import Settings
from app.core.permissions import UserRole
from app.db.models import AstrologerProfile, AstrologerStatus, ReviewDecision, ReviewItem, User
from app.db.models.review import ReviewDecisionType, ReviewEvidenceScope, ReviewReasonCode
from app.db.models.review_agreement import ReviewAgreement
from app.knowledge.provenance import Digest, Record
from app.knowledge.retrieval import active_display_approval_tuples
from app.services.account_locks import lock_administration, lock_knowledge_shared
from app.services.audit_service import log_review_action
from app.services.review_contracts import (
    ReviewAuthorizationError,
    ReviewEvidenceV1,
    ReviewInvalidEvidenceError,
    ReviewResourceNotFoundError,
    ReviewStateConflictError,
)
from app.services.review_service import (
    _legacy_placement_is_verifiable,
    _load_validated_evidence,
    _lock_active_user,
    _lock_approved_astrologer,
    _lock_owned_review_item,
    _lock_review_item,
    _require_queue_viewer,
    _require_utc,
    _snapshot_still_exists,
)

WINDOW = timedelta(days=30)
Resolution = Literal["first", "second", "inconclusive"]


class Assessment(Record):
    decision: ReviewDecisionType
    reason_code: ReviewReasonCode | None = None
    expected_evidence_sha256: Digest

    @model_validator(mode="after")
    def require_reason(self) -> "Assessment":
        if self.decision != ReviewDecisionType.VERIFIED and self.reason_code is None:
            raise ValueError("A reason is required for correction or rejection")
        return self


class BlindDetail(Record):
    evidence: ReviewEvidenceV1
    evidence_sha256: Digest


class QueueEntry(Record):
    id: UUID
    language: str
    assigned: bool


class Disagreement(Record):
    id: UUID
    review_id: UUID
    language: str
    first: str
    second: str
    first_reason: str | None
    second_reason: str | None


class Counts(Record):
    language: str
    reviewed: int
    paired: int
    agreements: int
    disagreements: int
    unresolved: int
    first: int
    second: int
    inconclusive: int
    agreement_rate: float | None


def _active(viewer: UUID | InstrumentedAttribute[UUID | None]) -> Select[datetime | None]:
    query = select(AstrologerProfile.approved_at).join(User, User.id == AstrologerProfile.user_id)
    return query.where(
        User.id == viewer,
        User.role == UserRole.ASTROLOGER,
        User.is_active.is_(True),
        User.deleted_at.is_(None),
        AstrologerProfile.status == AstrologerStatus.APPROVED,
    )


def _visible() -> ColumnElement[bool]:
    return and_(
        ReviewItem.submitter_id.is_not(None),
        ReviewItem.evidence_payload.is_not(None),
        ReviewItem.consent_withdrawn_at.is_(None),
        ReviewItem.evidence_purged_at.is_(None),
        or_(
            ReviewItem.evidence_scope == ReviewEvidenceScope.GENERAL,
            ReviewItem.snapshot_id.is_not(None),
        ),
        ReviewDecision.reviewer_id.is_not(None),
        ReviewDecision.notes_redacted_at.is_(None),
        ReviewDecision.evidence_sha256 == ReviewItem.evidence_sha256,
        ReviewDecision.evidence_schema_version == ReviewItem.evidence_schema_version,
    )


def _live(db: Session, item: ReviewItem, now: datetime) -> ReviewEvidenceV1:
    if (
        item.submitter_id is None
        or item.consent_withdrawn_at is not None
        or item.evidence_purged_at is not None
        or item.evidence_payload is None
        or _require_utc(item.created_at) + WINDOW <= now
        or (
            item.evidence_scope == ReviewEvidenceScope.CHART
            and not _snapshot_still_exists(db, item.snapshot_id)
        )
    ):
        raise ReviewResourceNotFoundError("Assessment unavailable")
    evidence = _load_validated_evidence(item)
    if (
        evidence.schema_version != item.evidence_schema_version
        or evidence.scope != item.evidence_scope
        or evidence.language != item.language
    ):
        raise ReviewInvalidEvidenceError("Stored review evidence metadata differs")
    approved = (
        set(
            active_display_approval_tuples(
                db, citation_ids=[s.citation_id for s in evidence.sources]
            )
        )
        if evidence.sources
        else set()
    )
    if any((s.citation_id, s.content_sha256, s.language) not in approved for s in evidence.sources):
        raise ReviewResourceNotFoundError("Assessment unavailable")
    return evidence


def _first(db: Session, item: ReviewItem) -> ReviewDecision:
    first = item.decision
    if (
        first is None
        or first.reviewer_id is None
        or first.reviewer_id == item.submitter_id
        or first.notes_redacted_at is not None
        or first.evidence_schema_version != item.evidence_schema_version
        or not compare_digest(first.evidence_sha256, item.evidence_sha256)
    ):
        raise ReviewResourceNotFoundError("Assessment unavailable")
    epoch = db.scalar(_active(first.reviewer_id))
    if epoch is None or _require_utc(epoch) > _require_utc(first.decided_at):
        raise ReviewResourceNotFoundError("Assessment unavailable")
    return first


def consent(db: Session, *, owner: UUID, review_id: UUID, now: datetime) -> None:
    lock_knowledge_shared(db)
    _lock_active_user(db, owner)
    item = _lock_owned_review_item(db, review_id, owner)
    _live(db, item, now)
    if (
        db.scalar(select(ReviewAgreement.id).where(ReviewAgreement.review_item_id == item.id))
        is None
    ):
        db.execute(
            insert(ReviewAgreement).values(
                review_item_id=item.id,
                consent_at=now,
                evidence_sha256=item.evidence_sha256,
            )
        )
        log_review_action(
            db,
            action="review:independent_consent",
            actor_id=owner,
            review_id=item.id,
            ip=None,
            metadata={},
        )
    db.commit()


def queue(db: Session, *, viewer: UUID, now: datetime, offset: int) -> list[QueueEntry]:
    lock_knowledge_shared(db)
    _lock_approved_astrologer(db, viewer)
    first_profile = (
        _active(ReviewDecision.reviewer_id)
        .where(
            AstrologerProfile.approved_at <= ReviewDecision.decided_at,
        )
        .correlate(ReviewDecision)
    )
    assignment = (
        _active(ReviewAgreement.reviewer_id)
        .where(
            AstrologerProfile.approved_at == ReviewAgreement.reviewer_epoch,
        )
        .correlate(ReviewAgreement)
    )
    rows = db.execute(
        select(ReviewAgreement.id, ReviewItem.language, ReviewAgreement.reviewer_id)
        .join(ReviewItem, ReviewItem.id == ReviewAgreement.review_item_id)
        .join(ReviewDecision, ReviewDecision.review_item_id == ReviewItem.id)
        .where(
            _visible(),
            ReviewItem.created_at > now - WINDOW,
            ReviewItem.submitter_id != viewer,
            ReviewDecision.reviewer_id != viewer,
            ReviewAgreement.decision.is_(None),
            exists(first_profile),
            or_(ReviewAgreement.reviewer_id == viewer, ~exists(assignment)),
        )
        .order_by(ReviewAgreement.consent_at, ReviewAgreement.id)
        .offset(offset)
        .limit(20)
    )
    return [
        QueueEntry(id=row.id, language=row.language, assigned=row.reviewer_id == viewer)
        for row in rows
    ]


def _lock_pair(db: Session, pair_id: UUID) -> tuple[ReviewItem, ReviewAgreement]:
    parent_id = db.scalar(
        select(ReviewAgreement.review_item_id).where(ReviewAgreement.id == pair_id)
    )
    if parent_id is None:
        raise ReviewResourceNotFoundError("Assessment unavailable")
    item = _lock_review_item(db, parent_id)
    pair = db.get(ReviewAgreement, pair_id, with_for_update=True, populate_existing=True)
    if pair is None or not compare_digest(pair.evidence_sha256, item.evidence_sha256):
        raise ReviewResourceNotFoundError("Assessment unavailable")
    return item, pair


def assess(
    db: Session,
    *,
    viewer: UUID,
    pair_id: UUID,
    now: datetime,
    settings: Settings,
    rating: Assessment | None = None,
) -> BlindDetail | None:
    lock_knowledge_shared(db)
    _, profile = _lock_approved_astrologer(db, viewer)
    item, pair = _lock_pair(db, pair_id)
    if viewer == item.submitter_id or (item.decision and viewer == item.decision.reviewer_id):
        raise ReviewResourceNotFoundError("Assessment unavailable")
    if pair.decision is not None:
        if pair.reviewer_id == viewer:
            raise ReviewStateConflictError("Assessment already recorded")
        raise ReviewResourceNotFoundError("Assessment unavailable")
    first = _first(db, item)
    epoch = profile.approved_at
    if epoch is None:
        raise ReviewAuthorizationError("Current astrologer approval required")
    owner_epoch = db.scalar(_active(pair.reviewer_id)) if pair.reviewer_id is not None else None
    if (
        owner_epoch is not None
        and owner_epoch == pair.reviewer_epoch
        and pair.reviewer_id != viewer
    ):
        raise ReviewResourceNotFoundError("Assessment unavailable")
    evidence = _live(db, item, now)
    if rating is None:
        if pair.reviewer_id != viewer or pair.reviewer_epoch != epoch:
            log_review_action(
                db,
                action="review:independent_claim",
                actor_id=viewer,
                review_id=item.id,
                ip=None,
                metadata={},
            )
        pair.reviewer_id = viewer
        pair.reviewer_epoch = epoch
        result = BlindDetail(evidence=evidence, evidence_sha256=item.evidence_sha256)
        db.commit()
        return result
    if pair.reviewer_id != viewer or pair.reviewer_epoch != epoch:
        raise ReviewResourceNotFoundError("Assessment unavailable")
    if not compare_digest(rating.expected_evidence_sha256, item.evidence_sha256):
        raise ReviewInvalidEvidenceError("Assessment evidence digest differs")
    if rating.decision == ReviewDecisionType.VERIFIED and not _legacy_placement_is_verifiable(
        db, item, evidence, settings
    ):
        raise ReviewStateConflictError("Historical placement evidence cannot be newly verified")
    pair.decision = rating.decision
    pair.reason_code = rating.reason_code
    pair.decided_at = now
    pair.outcome = "agreement" if rating.decision == first.decision else "disagreement"
    log_review_action(
        db,
        action="review:independent_decision",
        actor_id=viewer,
        review_id=item.id,
        ip=None,
        metadata={},
    )
    db.commit()
    return None


def _admin(db: Session, admin: UUID) -> None:
    if _require_queue_viewer(db, admin).role != UserRole.ADMIN:
        raise ReviewAuthorizationError("Administrator required")


def resolve(
    db: Session, *, admin: UUID, pair_id: UUID, resolution: Resolution, now: datetime
) -> None:
    lock_administration(db)
    lock_knowledge_shared(db)
    _admin(db, admin)
    item, pair = _lock_pair(db, pair_id)
    if admin in (
        item.submitter_id,
        pair.reviewer_id,
        item.decision.reviewer_id if item.decision else None,
    ):
        raise ReviewResourceNotFoundError("Assessment unavailable")
    _live(db, item, now)
    if (
        pair.outcome != "disagreement"
        or pair.resolution is not None
        or pair.reviewer_id is None
        or item.decision is None
        or item.decision.reviewer_id is None
    ):
        raise ReviewStateConflictError("No eligible unresolved disagreement")
    pair.resolution = resolution
    pair.resolved_at = now
    log_review_action(
        db,
        action="review:resolve_disagreement",
        actor_id=admin,
        review_id=item.id,
        ip=None,
        metadata={},
    )
    db.commit()


def disagreements(db: Session, *, admin: UUID, now: datetime, offset: int) -> list[Disagreement]:
    lock_knowledge_shared(db)
    _admin(db, admin)
    rows = db.execute(
        select(
            ReviewAgreement,
            ReviewItem.language,
            ReviewDecision.decision,
            ReviewDecision.reason_code,
        )
        .join(ReviewItem, ReviewItem.id == ReviewAgreement.review_item_id)
        .join(ReviewDecision, ReviewDecision.review_item_id == ReviewItem.id)
        .where(
            _visible(),
            ReviewItem.created_at > now - WINDOW,
            ReviewAgreement.reviewer_id.is_not(None),
            ReviewAgreement.outcome == "disagreement",
            ReviewAgreement.resolution.is_(None),
        )
        .order_by(ReviewAgreement.decided_at, ReviewAgreement.id)
        .offset(offset)
        .limit(20)
    )
    return [
        Disagreement(
            id=pair.id,
            review_id=pair.review_item_id,
            language=lang,
            first=first,
            second=pair.decision,
            first_reason=reason,
            second_reason=pair.reason_code,
        )
        for pair, lang, first, reason in rows
        if pair.decision is not None
    ]


def metrics(db: Session, *, admin: UUID) -> list[Counts]:
    lock_knowledge_shared(db)
    _admin(db, admin)
    active_pair = and_(
        ReviewAgreement.reviewer_id.is_not(None), ReviewAgreement.decision.is_not(None)
    )
    rows = db.execute(
        select(
            ReviewItem.language,
            func.count(),
            func.count().filter(active_pair),
            func.count().filter(active_pair, ReviewAgreement.outcome == "agreement"),
            func.count().filter(active_pair, ReviewAgreement.resolution == "first"),
            func.count().filter(active_pair, ReviewAgreement.resolution == "second"),
            func.count().filter(active_pair, ReviewAgreement.resolution == "inconclusive"),
        )
        .join(ReviewDecision, ReviewDecision.review_item_id == ReviewItem.id)
        .outerjoin(ReviewAgreement, ReviewAgreement.review_item_id == ReviewItem.id)
        .where(_visible())
        .group_by(ReviewItem.language)
    )
    populations = {
        lang: (reviewed, paired, agreements, first, second, inconclusive)
        for lang, reviewed, paired, agreements, first, second, inconclusive in rows
    }
    result = []
    for lang in ("en", "ne"):
        reviewed, paired, agreed, first, second, inconclusive = populations.get(
            lang, (0, 0, 0, 0, 0, 0)
        )
        result.append(
            Counts(
                language=lang,
                reviewed=reviewed,
                paired=paired,
                agreements=agreed,
                disagreements=paired - agreed,
                unresolved=paired - agreed - first - second - inconclusive,
                first=first,
                second=second,
                inconclusive=inconclusive,
                agreement_rate=agreed / paired if paired else None,
            )
        )
    return result
