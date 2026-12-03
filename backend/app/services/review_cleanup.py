"""Low-level in-transaction review cleanup helpers for suspension and profile/snapshot deletion.

Separated from ``review_service`` so account and profile services can invoke review
assignment release and evidence erasure without circular imports.
"""

from __future__ import annotations

from collections.abc import Sequence
from datetime import UTC, datetime
from uuid import UUID

from sqlalchemy import select
from sqlalchemy.orm import Session, selectinload

from app.db.models import ChartSnapshot, KnowledgeChunk, ReviewItem, ReviewStatus
from app.services.audit_service import log_review_action

_OPEN_STATUSES: frozenset[ReviewStatus] = frozenset(
    {
        ReviewStatus.SUBMITTED,
        ReviewStatus.ASSIGNED,
    }
)


def release_active_reviews_for_user(
    db: Session,
    *,
    astrologer_id: UUID,
    actor_id: UUID,
    now: datetime,
    release_reason: str,
    ip: str | None = None,
) -> int:
    """Release all open assignments held by a suspended or deactivated account in-transaction."""
    effective_now = now.astimezone(UTC) if now.tzinfo is not None else now.replace(tzinfo=UTC)
    assigned_items = db.scalars(
        select(ReviewItem)
        .where(
            ReviewItem.status == ReviewStatus.ASSIGNED,
            ReviewItem.assigned_astrologer_id == astrologer_id,
        )
        .order_by(ReviewItem.id.asc())
        .with_for_update()
        .execution_options(populate_existing=True)
    ).all()
    for item in assigned_items:
        item.status = ReviewStatus.SUBMITTED
        item.assigned_astrologer_id = None
        item.assigned_at = None
        item.updated_at = effective_now
        log_review_action(
            db,
            action="review:release",
            actor_id=actor_id,
            review_id=item.id,
            ip=ip,
            metadata={
                "evidence_scope": item.evidence_scope.value,
                "previous_status": ReviewStatus.ASSIGNED.value,
                "new_status": ReviewStatus.SUBMITTED.value,
                "release_reason": release_reason,
            },
        )
    return len(assigned_items)


def _purge_locked_review_items(
    db: Session,
    items: Sequence[ReviewItem],
    *,
    actor_id: UUID | None,
    now: datetime,
    trigger: str,
    ip: str | None = None,
) -> int:
    effective_now = now.astimezone(UTC) if now.tzinfo is not None else now.replace(tzinfo=UTC)
    for item in items:
        previous_status = item.status
        if item.status in _OPEN_STATUSES:
            item.status = ReviewStatus.CANCELLED
            item.assigned_astrologer_id = None
            item.assigned_at = None
            item.cancelled_at = effective_now
        if item.consent_withdrawn_at is None:
            item.consent_withdrawn_at = effective_now
        item.snapshot_id = None
        item.evidence_payload = None
        if item.evidence_purged_at is None:
            item.evidence_purged_at = effective_now
        item.updated_at = effective_now

        if item.decision is not None and item.decision.notes_redacted_at is None:
            item.decision.reviewer_note = None
            item.decision.proposed_text = None
            item.decision.notes_redacted_at = effective_now

        log_review_action(
            db,
            action="review:purge_evidence",
            actor_id=actor_id,
            review_id=item.id,
            ip=ip,
            metadata={
                "evidence_scope": item.evidence_scope.value,
                "previous_status": previous_status.value,
                "new_status": item.status.value,
                "purge_trigger": trigger,
            },
        )
    return len(items)


def purge_snapshot_review_evidence(
    db: Session,
    *,
    snapshot_id: UUID,
    actor_id: UUID | None,
    now: datetime,
    ip: str | None = None,
) -> int:
    """Cancel open reviews and purge derived evidence for a single deleted chart snapshot."""
    items = db.scalars(
        select(ReviewItem)
        .options(selectinload(ReviewItem.decision))
        .where(ReviewItem.snapshot_id == snapshot_id)
        .order_by(ReviewItem.id.asc())
        .with_for_update()
        .execution_options(populate_existing=True)
    ).all()
    return _purge_locked_review_items(
        db,
        items,
        actor_id=actor_id,
        now=now,
        trigger="snapshot_deleted",
        ip=ip,
    )


def purge_profile_review_evidence(
    db: Session,
    *,
    profile_id: UUID,
    actor_id: UUID | None,
    now: datetime,
    ip: str | None = None,
) -> int:
    """Cancel open reviews and purge derived evidence for all snapshots of a deleted profile."""
    snapshot_ids = select(ChartSnapshot.id).where(ChartSnapshot.profile_id == profile_id)
    items = db.scalars(
        select(ReviewItem)
        .options(selectinload(ReviewItem.decision))
        .where(ReviewItem.snapshot_id.in_(snapshot_ids))
        .order_by(ReviewItem.id.asc())
        .with_for_update()
        .execution_options(populate_existing=True)
    ).all()
    return _purge_locked_review_items(
        db,
        items,
        actor_id=actor_id,
        now=now,
        trigger="profile_deleted",
        ip=ip,
    )


def _evidence_references_any_citation(
    evidence_payload: object, citation_ids: set[str]
) -> bool:
    if not isinstance(evidence_payload, dict) or not citation_ids:
        return False
    sources = evidence_payload.get("sources")
    if isinstance(sources, list):
        for source in sources:
            if isinstance(source, dict) and source.get("citation_id") in citation_ids:
                return True
    claim = evidence_payload.get("claim")
    if isinstance(claim, dict) and claim.get("citation_id") in citation_ids:
        return True
    return False


def purge_withdrawn_source_review_evidence(
    db: Session,
    *,
    source_id: str,
    source_version: int,
    actor_id: UUID | None,
    now: datetime,
    ip: str | None = None,
) -> int:
    """Cancel open reviews and purge copied passage evidence when source rights are withdrawn."""
    citation_ids = set(
        db.scalars(
            select(KnowledgeChunk.citation_id).where(
                KnowledgeChunk.source_id == source_id,
                KnowledgeChunk.source_version == source_version,
            )
        ).all()
    )
    if not citation_ids:
        return 0

    effective_now = now.astimezone(UTC) if now.tzinfo is not None else now.replace(tzinfo=UTC)
    candidate_items = db.scalars(
        select(ReviewItem)
        .options(selectinload(ReviewItem.decision))
        .where(ReviewItem.evidence_payload.is_not(None))
        .order_by(ReviewItem.id.asc())
        .with_for_update()
        .execution_options(populate_existing=True)
    ).all()

    affected = [
        item
        for item in candidate_items
        if _evidence_references_any_citation(item.evidence_payload, citation_ids)
    ]
    for item in affected:
        previous_status = item.status
        if item.status in _OPEN_STATUSES:
            item.status = ReviewStatus.CANCELLED
            item.assigned_astrologer_id = None
            item.assigned_at = None
            item.cancelled_at = effective_now
        item.snapshot_id = None
        item.evidence_payload = None
        if item.evidence_purged_at is None:
            item.evidence_purged_at = effective_now
        item.updated_at = effective_now

        if item.decision is not None and item.decision.notes_redacted_at is None:
            item.decision.reviewer_note = None
            item.decision.proposed_text = None
            item.decision.notes_redacted_at = effective_now

        log_review_action(
            db,
            action="review:purge_evidence",
            actor_id=actor_id,
            review_id=item.id,
            ip=ip,
            metadata={
                "evidence_scope": item.evidence_scope.value,
                "previous_status": previous_status.value,
                "new_status": item.status.value,
                "purge_trigger": "source_rights_withdrawn",
            },
        )
    return len(affected)
