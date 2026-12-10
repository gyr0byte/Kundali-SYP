"""Owner consent, limited evidence access and revision-checked moderation."""

import hmac
from datetime import datetime, timedelta
from uuid import UUID, uuid4

from fastapi import HTTPException
from sqlalchemy import Select, delete, func, select, update
from sqlalchemy.orm import Session

from app.api.schemas.moderation import (
    DecisionInput,
    PreviewInput,
    PreviewView,
    Reason,
    ReportInput,
    ReportPage,
    ReportSummary,
    ReportView,
    Status,
)
from app.calc.facts import ENGINE_VERSION
from app.core.clock import Clock, ensure_utc
from app.core.config import Settings
from app.core.security import encrypt_text
from app.db.models import ModerationEvidence, ModerationReport, User
from app.db.models.moderation import EVIDENCE_BYTES, REPORT_LIMIT
from app.knowledge.provenance import canonical_bytes
from app.services.account_locks import (
    AdministrativeAuthorizationError,
    lock_administration,
    lock_knowledge_shared,
    lock_user,
    require_active_admin,
)
from app.services.audit_service import log_action
from app.services.moderation_evidence import (
    Candidate,
    EvidenceEnvelope,
    build_candidate,
    read_evidence,
)

_TABLE = ModerationReport


def _key(settings: Settings, domain: str, data: object) -> str:
    return hmac.digest(
        settings.ENCRYPTION_KEY.encode("ascii"),
        domain.encode("ascii") + b"\0" + canonical_bytes(data),
        "sha256",
    ).hex()


def _live(now: datetime) -> Select[ModerationReport]:
    return select(_TABLE).where(_TABLE.expires_at > now)


def _owner_lock(db: Session, owner_id: UUID) -> None:
    owner = lock_user(db, owner_id)
    if owner is None or not owner.is_active or owner.deleted_at is not None:
        raise HTTPException(404, "Item not found")


def _admin_lock(db: Session, actor_id: UUID) -> None:
    lock_administration(db)
    try:
        require_active_admin(db, actor_id)
    except AdministrativeAuthorizationError:
        raise HTTPException(403, "Moderation access required") from None


def _summary(row: ModerationReport) -> ReportSummary:
    return ReportSummary.model_validate(
        dict(
            report_id=row.id,
            scope=row.scope,
            reason=row.reason,
            status=row.status,
            revision=row.revision,
            created_at=ensure_utc(row.created_at),
            expires_at=ensure_utc(row.expires_at),
            withdrawn_at=ensure_utc(row.withdrawn_at),
            confirmed_at=ensure_utc(row.confirmed_at),
            decided_at=ensure_utc(row.decided_at),
            decision_reason=row.decision_reason,
        )
    )


def _view(db: Session, row: ModerationReport, settings: Settings, now: datetime) -> ReportView:
    packet = read_evidence(db, row, settings, now)
    return ReportView(
        **_summary(row).model_dump(),
        evidence_state=(
            "reconstructed"
            if packet
            else "withdrawn"
            if row.withdrawn_at
            else "unavailable"
            if row.had_evidence
            else "reason_only"
        ),
        evidence_id=packet.evidence_id if packet else None,
        evidence=packet.evidence if packet else None,
    )


def _preview(
    db: Session, request: PreviewInput, owner: UUID, settings: Settings, now: datetime
) -> tuple[PreviewView, Candidate | None]:
    candidate = build_candidate(db, request, owner, settings, now)
    evidence = candidate.evidence if candidate else None
    binding = _key(
        settings,
        "moderation-preview-v1",
        [
            str(owner),
            request.model_dump(mode="json", include=set(PreviewInput.model_fields)),
            evidence.model_dump(mode="json") if evidence else None,
            str(candidate.approval_id) if candidate and candidate.approval_id else None,
            settings.MODERATION_RETENTION_DAYS,
        ],
    )
    return PreviewView(
        scope=request.scope,
        reason=request.reason,
        evidence=evidence,
        binding=binding,
        retention_days=settings.MODERATION_RETENTION_DAYS,
        evidence_state="reconstructed"
        if evidence
        else "unavailable"
        if request.include_evidence
        else "reason_only",
    ), candidate


def preview(
    db: Session, request: PreviewInput, owner: UUID, settings: Settings, clock: Clock
) -> PreviewView:
    lock_knowledge_shared(db)
    _owner_lock(db, owner)
    return _preview(db, request, owner, settings, clock.now())[0]


def submit(
    db: Session, request: ReportInput, owner: UUID, settings: Settings, clock: Clock
) -> ReportSummary:
    lock_knowledge_shared(db)
    _owner_lock(db, owner)
    now = clock.now()
    db.execute(delete(_TABLE).where(_TABLE.owner_id == owner, _TABLE.expires_at <= now))
    submission_key = _key(settings, "moderation-submit-v1", request.model_dump(mode="json"))
    prior = db.scalar(
        _live(now).where(_TABLE.owner_id == owner, _TABLE.request_id == request.request_id)
    )
    if prior is not None:
        if not hmac.compare_digest(prior.submission_key, submission_key):
            raise HTTPException(409, "report_request_conflict")
        return _summary(prior)
    selection_key = (
        _key(
            settings,
            "moderation-selection-v1",
            [
                str(owner),
                request.scope,
                request.selection.model_dump(mode="json"),
            ],
        )
        if request.selection is not None
        else None
    )
    if (
        selection_key is not None
        and db.scalar(
            _live(now).where(_TABLE.owner_id == owner, _TABLE.selection_key == selection_key)
        )
        is not None
    ):
        raise HTTPException(409, "report_duplicate")
    if (
        db.scalar(select(func.count()).select_from(_TABLE).where(_TABLE.owner_id == owner)) or 0
    ) >= REPORT_LIMIT:
        raise HTTPException(409, "report_limit")
    current, candidate = _preview(db, request, owner, settings, now)
    if not hmac.compare_digest(current.binding, request.preview_binding) or (
        request.include_evidence and candidate is None
    ):
        raise HTTPException(409, "report_preview_changed")
    row = ModerationReport(
        id=uuid4(),
        owner_id=owner,
        request_id=request.request_id,
        selection_key=selection_key,
        submission_key=submission_key,
        scope=request.scope,
        reason=request.reason,
        status="submitted",
        had_evidence=candidate is not None,
        revision=1,
        created_at=now,
        expires_at=now + timedelta(days=settings.MODERATION_RETENTION_DAYS),
    )
    db.add(row)
    db.flush()
    if candidate:
        envelope = EvidenceEnvelope(
            report_id=row.id,
            owner_id=owner,
            evidence_id=uuid4(),
            validated_engine=ENGINE_VERSION,
            snapshot_id=candidate.snapshot_id,
            turn_id=candidate.turn_id,
            approval_id=candidate.approval_id,
            evidence=candidate.evidence,
        )
        ciphertext = encrypt_text(envelope.model_dump_json(), settings.ENCRYPTION_KEY)
        if len(ciphertext) > EVIDENCE_BYTES:
            raise HTTPException(409, "report_preview_changed")
        db.add(
            ModerationEvidence(
                report_id=row.id,
                snapshot_id=candidate.snapshot_id,
                turn_id=candidate.turn_id,
                approval_id=candidate.approval_id,
                payload_enc=ciphertext,
            )
        )
    result = _summary(row)
    db.commit()
    return result


def _page(db: Session, query: Select[ModerationReport], offset: int, limit: int) -> ReportPage:
    rows = db.scalars(
        query.order_by(_TABLE.created_at.desc(), _TABLE.id.desc()).offset(offset).limit(limit + 1)
    ).all()
    return ReportPage(
        items=tuple(_summary(row) for row in rows[:limit]),
        next_offset=offset + limit if len(rows) > limit and offset + limit <= 1000 else None,
    )


def owner_reports(db: Session, owner: UUID, clock: Clock, offset: int, limit: int) -> ReportPage:
    _owner_lock(db, owner)
    return _page(db, _live(clock.now()).where(_TABLE.owner_id == owner), offset, limit)


def queue(
    db: Session,
    actor: UUID,
    clock: Clock,
    offset: int,
    limit: int,
    status: Status | None,
    reason: Reason | None,
) -> ReportPage:
    _admin_lock(db, actor)
    query = (
        _live(clock.now())
        .join(User, User.id == _TABLE.owner_id)
        .where(
            User.is_active.is_(True),
            User.deleted_at.is_(None),
        )
    )
    if status is not None:
        query = query.where(_TABLE.status == status)
    if reason is not None:
        query = query.where(_TABLE.reason == reason)
    return _page(db, query, offset, limit)


def _item(
    db: Session, report_id: UUID, actor: UUID, clock: Clock, *, admin: bool
) -> tuple[ModerationReport, datetime]:
    if admin:
        _admin_lock(db, actor)
    lock_knowledge_shared(db)
    owner = (
        db.scalar(
            select(_TABLE.owner_id).where(
                _TABLE.id == report_id,
                _TABLE.expires_at > clock.now(),
            )
        )
        if admin
        else actor
    )
    if owner is None:
        raise HTTPException(404, "Item not found")
    _owner_lock(db, owner)
    now = clock.now()
    query = _live(now).where(_TABLE.id == report_id)
    row = db.scalar(query.where(_TABLE.owner_id == owner).execution_options(populate_existing=True))
    if row is None:
        raise HTTPException(404, "Item not found")
    return row, now


def inspect(
    db: Session, report_id: UUID, actor: UUID, settings: Settings, clock: Clock, *, admin: bool
) -> ReportView:
    row, now = _item(db, report_id, actor, clock, admin=admin)
    return _view(db, row, settings, now)


def _advance(db: Session, row: ModerationReport, revision: int, **values: object) -> None:
    changed = db.scalar(
        update(_TABLE)
        .where(_TABLE.id == row.id, _TABLE.revision == revision)
        .values(**values, revision=revision + 1)
        .returning(_TABLE.id)
    )
    if changed is None:
        raise HTTPException(409, "report_stale")


def withdraw(
    db: Session, report_id: UUID, owner: UUID, revision: int, clock: Clock
) -> ReportSummary:
    row, now = _item(db, report_id, owner, clock, admin=False)
    if row.status == "withdrawn":
        return _summary(row)
    _advance(db, row, revision, status="withdrawn", withdrawn_at=now)
    db.execute(delete(ModerationEvidence).where(ModerationEvidence.report_id == row.id))
    db.refresh(row)
    result = _summary(row)
    db.commit()
    return result


def decide(
    db: Session,
    report_id: UUID,
    actor: UUID,
    request: DecisionInput,
    settings: Settings,
    clock: Clock,
) -> ReportSummary:
    row, now = _item(db, report_id, actor, clock, admin=True)
    if row.revision != request.expected_revision:
        raise HTTPException(409, "report_stale")
    if not (
        row.status == "submitted"
        and request.decision in ("confirmed", "dismissed")
        or row.status == "confirmed"
        and request.decision == "resolved"
    ):
        raise HTTPException(409, "report_transition_invalid")
    current = _view(db, row, settings, now)
    if current.evidence_id != request.expected_evidence_id:
        raise HTTPException(409, "report_stale")
    _advance(
        db,
        row,
        request.expected_revision,
        status=request.decision,
        decision_reason=request.reason,
        decided_at=now,
        decided_by=actor,
        confirmed_at=now if request.decision == "confirmed" else row.confirmed_at,
    )
    log_action(
        db,
        "moderation:decision",
        target_type="moderation",
        metadata={"status": request.decision},
    )
    db.refresh(row)
    result = _summary(row)
    db.commit()
    return result


def export_reports(db: Session, owner: UUID, settings: Settings, now: datetime) -> list[ReportView]:
    return [
        _view(db, row, settings, now)
        for row in db.scalars(
            _live(now).where(_TABLE.owner_id == owner).order_by(_TABLE.id).limit(REPORT_LIMIT)
        )
    ]


def purge_expired_reports(db: Session, now: datetime) -> None:
    batch = (
        select(_TABLE.id)
        .where(_TABLE.expires_at <= now)
        .order_by(_TABLE.expires_at, _TABLE.id)
        .limit(64)
    )
    db.execute(delete(_TABLE).where(_TABLE.id.in_(batch), _TABLE.expires_at <= now))
