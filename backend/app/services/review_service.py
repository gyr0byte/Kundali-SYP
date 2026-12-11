"""Lifecycle, privacy, locking, and traceability services for astrologer reviews.

Review verification never mutates knowledge_sources, knowledge_chunks, embedding_builds,
or the production passage display-approval registry.
"""

from __future__ import annotations

import hmac
from collections.abc import Sequence
from datetime import UTC, datetime
from typing import Literal
from uuid import UUID

from pydantic import TypeAdapter, ValidationError
from sqlalchemy import ColumnElement, Select, and_, exists, func, select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session, selectinload

from app.ai.embeddings import EmbeddingQuery
from app.ai.intent import (
    AuthorizedEvidence,
    IntentResolution,
    canonical_keyword_text,
    intent_search,
    project_authorized_evidence,
    project_placement,
)
from app.ai.rendering import (
    PassageApproval,
    disclaimer_text,
    passage_approval,
    render_claim,
)
from app.ai.schemas import (
    ActiveDashaClaim,
    GeneralExplanation,
    Interpretation,
    Locale,
    PlacementClaim,
    Reading,
)
from app.ai.validator import GroundingEvidence, validate_reading
from app.api.schemas.chart import ChartSnapshotResponse
from app.calc.dasha import DashaInputError
from app.calc.facts import ChartFactPlacement, ChartFactSensitivity
from app.calc.stored_longitude import LEGACY_PADA_ENGINE_VERSION
from app.core.clock import Clock
from app.core.config import Settings
from app.core.permissions import Permission, UserRole, has_permission
from app.db.models import (
    AstrologerProfile,
    AstrologerStatus,
    BirthProfile,
    ChartSnapshot,
    KnowledgeChunk,
    KnowledgeSource,
    ReviewDecision,
    ReviewDecisionType,
    ReviewEvidenceScope,
    ReviewItem,
    ReviewStatus,
    User,
)
from app.knowledge.chunking import Planet, Sign
from app.knowledge.provenance import canonical_bytes, sha256
from app.knowledge.retrieval import (
    Evaluation,
    Match,
    active_display_approval_tuples,
    approved_current_matches,
    current_matches,
    tier1_review_evidence_current,
)
from app.services.account_locks import (
    AdministrativeAuthorizationError,
    lock_administration,
    lock_knowledge_shared,
    lock_user,
    require_active_admin,
)
from app.services.audit_service import log_review_action
from app.services.chart_service import get_chart_snapshot
from app.services.chat_service import _public_citation
from app.services.dasha_service import derive_snapshot_dasha
from app.services.review_cleanup import (
    purge_profile_review_evidence,
    purge_snapshot_review_evidence,
    release_active_reviews_for_user,
)
from app.services.review_contracts import (
    REVIEW_EVIDENCE_SCHEMA_VERSION,
    PractitionerStats,
    ReviewAuthorizationError,
    ReviewClaimEvidenceV1,
    ReviewConsentRequiredError,
    ReviewConventionsV1,
    ReviewDashaFactV1,
    ReviewDecisionInput,
    ReviewerDecisionView,
    ReviewerQueueItemView,
    ReviewerReviewDetailView,
    ReviewError,
    ReviewEvidenceV1,
    ReviewFactV1,
    ReviewInvalidEvidenceError,
    ReviewPlacementFactV1,
    ReviewResourceNotFoundError,
    ReviewSourceEvidenceV1,
    ReviewStateConflictError,
    ReviewSubmissionRequest,
    SubmitterDecisionSummary,
    SubmitterReviewView,
)

_MAX_PASSAGE_CHARS = 1200
_PLANET_ADAPTER = TypeAdapter(Planet)
_SIGN_ADAPTER = TypeAdapter(Sign)
_LOCALE_ADAPTER = TypeAdapter(Locale)
_DECIDED_STATUSES: frozenset[ReviewStatus] = frozenset(
    {
        ReviewStatus.VERIFIED,
        ReviewStatus.CORRECTION_REQUESTED,
        ReviewStatus.REJECTED,
    }
)
_OPEN_STATUSES: frozenset[ReviewStatus] = frozenset(
    {
        ReviewStatus.SUBMITTED,
        ReviewStatus.ASSIGNED,
    }
)


class ReviewOriginTextError(ReviewError):
    """A new contribution repeats protected text from its review context."""


def _as_utc(value: datetime | None) -> datetime | None:
    if value is None:
        return None
    return value if value.tzinfo is not None else value.replace(tzinfo=UTC)


def _require_utc(value: datetime) -> datetime:
    return value if value.tzinfo is not None else value.replace(tzinfo=UTC)


def _lock_active_user(db: Session, user_id: UUID) -> User:
    user = lock_user(db, user_id)
    if user is None or not user.is_active or user.deleted_at is not None:
        raise ReviewAuthorizationError("Active user account required")
    return user


def _lock_approved_astrologer(db: Session, astrologer_id: UUID) -> tuple[User, AstrologerProfile]:
    """Lock the user first, then re-read AstrologerProfile to block stale/suspended sessions."""
    user = _lock_active_user(db, astrologer_id)
    if user.role != UserRole.ASTROLOGER or not has_permission(user.role, Permission.REVIEW_DECIDE):
        raise ReviewAuthorizationError("Approved astrologer credentials required")

    profile = db.get(
        AstrologerProfile,
        astrologer_id,
        populate_existing=True,
        with_for_update={"key_share": True},
    )
    if profile is None or profile.status != AstrologerStatus.APPROVED:
        raise ReviewAuthorizationError("Current astrologer approval status is not active")
    return user, profile


def _require_queue_viewer(db: Session, viewer_id: UUID) -> User:
    """Verify live queue read eligibility for an active approved astrologer or active admin."""
    user = db.get(User, viewer_id, populate_existing=True)
    if (
        user is None
        or not user.is_active
        or user.deleted_at is not None
        or not has_permission(user.role, Permission.REVIEW_READ_QUEUE)
    ):
        raise ReviewAuthorizationError("Approved astrologer or administrator access required")
    if user.role == UserRole.ADMIN:
        return user
    if user.role == UserRole.ASTROLOGER:
        profile = db.get(AstrologerProfile, viewer_id, populate_existing=True)
        if profile is not None and profile.status == AstrologerStatus.APPROVED:
            return user
    raise ReviewAuthorizationError("Approved astrologer or administrator access required")


def _owned_snapshot_profile_lock_query(snapshot_id: UUID, owner_id: UUID) -> Select[UUID]:
    """Build the Level 4 BirthProfile lock query without locking append-only ChartSnapshot."""
    return (
        select(BirthProfile.id)
        .join(ChartSnapshot, ChartSnapshot.profile_id == BirthProfile.id)
        .where(ChartSnapshot.id == snapshot_id, BirthProfile.owner_id == owner_id)
        .with_for_update(key_share=True, of=BirthProfile)
    )


def _lock_owned_snapshot_row(db: Session, snapshot_id: UUID, owner_id: UUID) -> UUID | None:
    """Lock BirthProfile (Level 4) only, then verify ChartSnapshot with a plain SELECT."""
    profile_id = db.scalar(_owned_snapshot_profile_lock_query(snapshot_id, owner_id))
    if profile_id is None:
        return None
    return db.scalar(
        select(ChartSnapshot.id).where(
            ChartSnapshot.id == snapshot_id,
            ChartSnapshot.profile_id == profile_id,
        )
    )


def _snapshot_still_exists(db: Session, snapshot_id: UUID | None) -> bool:
    if snapshot_id is None:
        return False
    return db.scalar(select(ChartSnapshot.id).where(ChartSnapshot.id == snapshot_id)) is not None


def _is_snapshot_fk_violation(db: Session, exc: IntegrityError, snapshot_id: UUID | None) -> bool:
    """Return True only when IntegrityError is a snapshot_id FK loss after snapshot deletion."""
    if snapshot_id is None:
        return False
    orig = exc.orig
    sqlstate = getattr(orig, "sqlstate", None)
    if sqlstate is not None:
        if sqlstate != "23503":
            return False
        diag = getattr(orig, "diag", None)
        constraint = getattr(diag, "constraint_name", None)
        if constraint is not None and "snapshot" not in constraint.lower():
            return False
        return not _snapshot_still_exists(db, snapshot_id)
    if "foreign key constraint failed" not in str(orig).lower():
        return False
    return not _snapshot_still_exists(db, snapshot_id)


def _evidence_digest(evidence: ReviewEvidenceV1) -> str:
    return sha256(canonical_bytes(evidence.model_dump(mode="json")))


def _load_validated_evidence(item: ReviewItem) -> ReviewEvidenceV1:
    if item.evidence_payload is None:
        raise ReviewStateConflictError("Review evidence has been purged")
    try:
        evidence = ReviewEvidenceV1.model_validate(item.evidence_payload)
    except ValidationError as exc:
        raise ReviewInvalidEvidenceError("Stored review evidence failed schema validation") from exc
    if not hmac.compare_digest(_evidence_digest(evidence), item.evidence_sha256):
        raise ReviewInvalidEvidenceError("Stored review evidence failed digest verification")
    return evidence


def _evidence_has_withdrawn_source(db: Session, evidence: ReviewEvidenceV1) -> bool:
    """Return True if any copied citation belongs to a rights-withdrawn source."""
    if not tier1_review_evidence_current(db, evidence.model_dump(mode="json")):
        return True
    for source_evidence in evidence.sources:
        row = db.execute(
            select(KnowledgeChunk, KnowledgeSource)
            .join(
                KnowledgeSource,
                and_(
                    KnowledgeChunk.source_id == KnowledgeSource.source_id,
                    KnowledgeChunk.source_version == KnowledgeSource.version,
                ),
            )
            .where(KnowledgeChunk.citation_id == source_evidence.citation_id)
            .execution_options(populate_existing=True)
        ).one_or_none()
        if row is None:
            return True
        _, source = row
        if source.rights_status == "excluded" or source.rights_clearance_status == "withdrawn":
            return True
    return False


def _project_source_evidence(match: Match) -> ReviewSourceEvidenceV1:
    public = _public_citation(match)
    if public is None:
        raise ReviewInvalidEvidenceError("Cited source is missing required public provenance")
    return ReviewSourceEvidenceV1(
        citation_id=public.citation_id,
        source_version=public.source_version,
        language=public.language,
        tier=public.tier,
        title=public.title,
        author=public.author,
        edition=public.edition,
        chapter=public.chapter,
        page=public.page,
        verse=public.verse,
        attribution=public.attribution,
        passage_text=match.content,
        content_sha256=sha256(match.content.encode("utf-8")),
    )


def _build_submission_evidence(
    db: Session,
    *,
    submitter_id: UUID,
    request: ReviewSubmissionRequest,
    settings: Settings,
    approvals: frozenset[PassageApproval] | None,
    require_explanation: bool = False,
) -> ReviewEvidenceV1:
    claim = request.claim
    basis = claim.basis if isinstance(claim, Interpretation) else claim
    target = basis.target
    is_general = isinstance(claim, GeneralExplanation)
    scope = ReviewEvidenceScope.GENERAL if is_general else ReviewEvidenceScope.CHART

    if is_general and request.snapshot_id is not None:
        raise ReviewInvalidEvidenceError("General explanation reviews must not include snapshot_id")
    if not is_general and request.snapshot_id is None:
        raise ReviewInvalidEvidenceError("Chart-scoped reviews require snapshot_id")

    snapshot: ChartSnapshotResponse | None = None
    dasha = None
    evaluation = None
    authorized = AuthorizedEvidence()

    if request.snapshot_id is not None:
        if _lock_owned_snapshot_row(db, request.snapshot_id, submitter_id) is None:
            raise ReviewResourceNotFoundError("Chart snapshot not found")
        loaded = get_chart_snapshot(
            db,
            request.snapshot_id,
            owner_id=submitter_id,
            app_settings=settings,
        )
        if loaded is None:
            raise ReviewResourceNotFoundError("Chart snapshot not found")
        if not isinstance(loaded, ChartSnapshotResponse):
            raise ReviewInvalidEvidenceError(
                "Unknown-time Moon-only snapshots do not support natal claim verification"
            )
        snapshot = loaded

        if isinstance(basis, ActiveDashaClaim):
            try:
                dasha = derive_snapshot_dasha(snapshot, basis.evaluated_at)
            except DashaInputError as exc:
                raise ReviewInvalidEvidenceError("Unable to derive snapshot Dasha") from exc
            if dasha.lookup.status != "active":
                raise ReviewInvalidEvidenceError("Selected snapshot has no active Dasha period")
            evaluation = Evaluation(snapshot_id=snapshot.snapshot_id, instant=basis.evaluated_at)

        authorized = project_authorized_evidence(
            snapshot,
            dasha,
            current_at=basis.evaluated_at if isinstance(basis, ActiveDashaClaim) else None,
        )

    intent = IntentResolution(
        status="resolved",
        scope="general" if is_general else "chart",
        intent=EmbeddingQuery(targets=(target,)),
    )

    matches: tuple[Match, ...] = ()
    sources: tuple[ReviewSourceEvidenceV1, ...] = ()
    render_approvals: frozenset[PassageApproval] = frozenset()
    if isinstance(claim, (GeneralExplanation, Interpretation)):
        assert intent.intent is not None
        search = intent_search(
            intent.intent,
            authorized,
            query=canonical_keyword_text(intent.intent),
            limit=1,
        )
        if approvals is None:
            match = next(
                approved_current_matches(
                    db,
                    search,
                    citation_ids=(claim.citation_id,),
                    max_content_chars=_MAX_PASSAGE_CHARS,
                    require_explanation=require_explanation,
                ),
                None,
            )
            if match is None:
                raise ReviewInvalidEvidenceError(
                    "Cited passage is unavailable or not approved for display"
                )
            render_approvals = frozenset({passage_approval(match)})
        else:
            if not approvals:
                raise ReviewInvalidEvidenceError(
                    "Cited passage is not approved in the display-approval registry"
                )
            match = next(
                current_matches(
                    db,
                    search,
                    citation_ids=(claim.citation_id,),
                    max_content_chars=_MAX_PASSAGE_CHARS,
                ),
                None,
            )
            if match is None or passage_approval(match) not in approvals:
                raise ReviewInvalidEvidenceError(
                    "Cited passage is unavailable or not approved for display"
                )
            render_approvals = approvals
        sources = (_project_source_evidence(match),)
        matches = (match,)

    reading = Reading(
        schema_version=1,
        language=request.language,
        snapshot_id=request.snapshot_id,
        claims=(claim,),
    )
    validation = validate_reading(
        canonical_bytes(reading.model_dump(mode="json")),
        GroundingEvidence(
            intent=intent,
            language=request.language,
            snapshot=snapshot,
            dasha=dasha,
            evaluation=evaluation,
            matches=matches,
        ),
    )
    if validation.reading is None:
        raise ReviewInvalidEvidenceError(
            f"Submitted claim failed grounding validation ({validation.code})"
        )

    rendered = render_claim(
        claim,
        request.language,
        {m.citation_id: m for m in matches},
        render_approvals,
    )
    if rendered is None:
        raise ReviewInvalidEvidenceError(
            "Submitted claim failed rendering or passage safety checks"
        )

    conventions: ReviewConventionsV1 | None = None
    facts: tuple[ReviewFactV1, ...] = ()
    if snapshot is not None:
        certainty: Literal["exact", "approximate"] = (
            "approximate" if snapshot.time_certainty.value == "approximate" else "exact"
        )
        conventions = ReviewConventionsV1(
            engine_version=snapshot.chart.engine_version,
            ayanamsha=snapshot.chart.settings.ayanamsha,
            house_system=snapshot.chart.settings.house_system,
            node_type=snapshot.chart.settings.node_type,
            year_days=snapshot.chart.settings.year_days,
            ephemeris_source=snapshot.chart.metadata.ephemeris_source,
            time_certainty=certainty,
            lagna_boundary_sensitive=any(
                isinstance(f, ChartFactSensitivity) for f in snapshot.chart.facts
            ),
        )
        if isinstance(basis, PlacementClaim):
            placement = next(
                (
                    f
                    for f in snapshot.chart.facts
                    if isinstance(f, ChartFactPlacement) and f.id == basis.fact_id
                ),
                None,
            )
            if placement is None:
                raise ReviewInvalidEvidenceError("Referenced placement fact was not found")
            verified = project_placement(placement, certainty, snapshot.chart.engine_version)
            if verified.nakshatra is None or verified.pada is None:
                raise ReviewInvalidEvidenceError(
                    "A recalculated snapshot is required to review this historical placement"
                )
            facts = (
                ReviewPlacementFactV1(
                    fact_id=basis.fact_id,
                    planet=_PLANET_ADAPTER.validate_python(placement.planet),
                    sign=_SIGN_ADAPTER.validate_python(placement.sign),
                    house=placement.house,
                    nakshatra=placement.nakshatra,
                    pada=placement.pada,
                    retrograde=placement.retrograde,
                    certainty=certainty,
                ),
            )
        elif isinstance(basis, ActiveDashaClaim):
            facts = (
                ReviewDashaFactV1(
                    fact_id=basis.fact_id,
                    method=basis.target.method,
                    level=basis.target.level,
                    lord=basis.target.lord,
                    parent_lord=basis.target.parent_lord,
                    certainty=certainty,
                ),
            )

    rendered_answer = (
        f"{rendered.text}\n\n{rendered.passage}" if rendered.passage is not None else rendered.text
    )
    return ReviewEvidenceV1(
        schema_version=REVIEW_EVIDENCE_SCHEMA_VERSION,
        scope=scope,
        language=request.language,
        conventions=conventions,
        facts=facts,
        sources=sources,
        claim=ReviewClaimEvidenceV1(
            kind=rendered.kind,
            target=rendered.target,
            claim_text=rendered.text,
            rendered_answer=rendered_answer,
            disclaimer=disclaimer_text(request.language),
            conditional=rendered.conditional,
            citation_id=rendered.citation_id,
        ),
    )


def _to_queue_view(item: ReviewItem, *, viewer_id: UUID) -> ReviewerQueueItemView:
    return ReviewerQueueItemView(
        review_id=item.id,
        submission_reason=item.submission_reason,
        status=item.status,
        language=_LOCALE_ADAPTER.validate_python(item.language),
        evidence_scope=item.evidence_scope,
        evidence_schema_version=item.evidence_schema_version,
        evidence_sha256=item.evidence_sha256,
        is_assigned_to_viewer=(
            item.assigned_astrologer_id is not None and item.assigned_astrologer_id == viewer_id
        ),
        assigned_at=_as_utc(item.assigned_at),
        completed_at=_as_utc(item.completed_at),
        created_at=_require_utc(item.created_at),
    )


def _to_reviewer_detail_view(
    db: Session,
    item: ReviewItem,
    *,
    viewer_id: UUID,
) -> ReviewerReviewDetailView:
    can_expose_evidence = (
        item.evidence_payload is not None
        and item.evidence_purged_at is None
        and item.consent_withdrawn_at is None
        and (
            item.evidence_scope == ReviewEvidenceScope.GENERAL
            or _snapshot_still_exists(db, item.snapshot_id)
        )
    )
    evidence = _load_validated_evidence(item) if can_expose_evidence else None
    tier1_visible = tier1_review_evidence_current(db, item.evidence_payload)
    if evidence is not None and (not tier1_visible or _evidence_has_withdrawn_source(db, evidence)):
        evidence = None

    decision_view: ReviewerDecisionView | None = None
    if item.decision is not None:
        dec = item.decision
        decision_view = ReviewerDecisionView(
            decision_id=dec.id,
            decision=dec.decision,
            reason_code=dec.reason_code,
            reviewer_note=dec.reviewer_note if tier1_visible else None,
            proposed_text=dec.proposed_text if tier1_visible else None,
            evidence_schema_version=dec.evidence_schema_version,
            evidence_sha256=dec.evidence_sha256,
            decided_at=_require_utc(dec.decided_at),
            notes_redacted_at=_as_utc(dec.notes_redacted_at),
            decided_by_viewer=dec.reviewer_id is not None and dec.reviewer_id == viewer_id,
        )

    return ReviewerReviewDetailView(
        review_id=item.id,
        submission_reason=item.submission_reason,
        status=item.status,
        language=_LOCALE_ADAPTER.validate_python(item.language),
        evidence_scope=item.evidence_scope,
        evidence_schema_version=item.evidence_schema_version,
        evidence_sha256=item.evidence_sha256,
        evidence_available=evidence is not None,
        evidence=evidence,
        is_assigned_to_viewer=(
            item.assigned_astrologer_id is not None and item.assigned_astrologer_id == viewer_id
        ),
        assigned_at=_as_utc(item.assigned_at),
        completed_at=_as_utc(item.completed_at),
        consent_withdrawn_at=_as_utc(item.consent_withdrawn_at),
        evidence_purged_at=_as_utc(item.evidence_purged_at),
        created_at=_require_utc(item.created_at),
        decision=decision_view,
    )


def _to_submitter_view(db: Session, item: ReviewItem) -> SubmitterReviewView:
    decision_summary: SubmitterDecisionSummary | None = None
    if item.decision is not None:
        dec = item.decision
        tier1_visible = tier1_review_evidence_current(db, item.evidence_payload)
        display_name: str | None = None
        if dec.reviewer_id is not None:
            profile = db.get(AstrologerProfile, dec.reviewer_id)
            if profile is not None:
                display_name = profile.display_name
        decision_summary = SubmitterDecisionSummary(
            decision=dec.decision,
            reason_code=dec.reason_code,
            reviewer_display_name=display_name,
            reviewer_note=dec.reviewer_note if tier1_visible else None,
            proposed_text=dec.proposed_text if tier1_visible else None,
            decided_at=_require_utc(dec.decided_at),
            notes_redacted_at=_as_utc(dec.notes_redacted_at),
        )

    return SubmitterReviewView(
        review_id=item.id,
        submission_reason=item.submission_reason,
        status=item.status,
        language=_LOCALE_ADAPTER.validate_python(item.language),
        evidence_scope=item.evidence_scope,
        snapshot_id=item.snapshot_id,
        evidence_schema_version=item.evidence_schema_version,
        evidence_sha256=item.evidence_sha256,
        consent_granted_at=_require_utc(item.consent_granted_at),
        consent_withdrawn_at=_as_utc(item.consent_withdrawn_at),
        evidence_purged_at=_as_utc(item.evidence_purged_at),
        created_at=_require_utc(item.created_at),
        completed_at=_as_utc(item.completed_at),
        cancelled_at=_as_utc(item.cancelled_at),
        decision=decision_summary,
    )


def submit_review(
    db: Session,
    *,
    submitter_id: UUID,
    request: ReviewSubmissionRequest,
    settings: Settings,
    clock: Clock,
    approvals: frozenset[PassageApproval] | None = None,
    ip: str | None = None,
) -> SubmitterReviewView:
    """Create a user-authorised review item with a privacy-minimised evidence packet."""
    if request.consent_granted is not True:
        raise ReviewConsentRequiredError("Explicit user consent is required to submit a review")
    if request.sample_invitation is not None:
        from app.services.quality_capture import prepare_sampled_submission

        prepare_sampled_submission(
            db,
            settings,
            clock.now(),
            submitter_id,
            request.language,
            request.snapshot_id,
            request.claim,
            request.sample_invitation,
        )

    if isinstance(request.claim, (GeneralExplanation, Interpretation)):
        lock_knowledge_shared(db)

    user = _lock_active_user(db, submitter_id)
    if not has_permission(user.role, Permission.CHAT_USE):
        raise ReviewAuthorizationError("Insufficient permissions to submit a review")

    evidence = _build_submission_evidence(
        db,
        submitter_id=submitter_id,
        request=request,
        settings=settings,
        approvals=approvals,
    )
    digest = _evidence_digest(evidence)
    now = clock.now().astimezone(UTC)

    item = ReviewItem(
        submitter_id=submitter_id,
        snapshot_id=request.snapshot_id,
        submission_reason=request.submission_reason,
        status=ReviewStatus.SUBMITTED,
        language=request.language,
        evidence_scope=evidence.scope,
        evidence_schema_version=REVIEW_EVIDENCE_SCHEMA_VERSION,
        evidence_sha256=digest,
        evidence_payload=evidence.model_dump(mode="json"),
        consent_granted_at=now,
        created_at=now,
        updated_at=now,
    )
    db.add(item)
    try:
        db.flush()
    except IntegrityError as exc:
        db.rollback()
        if _is_snapshot_fk_violation(db, exc, request.snapshot_id):
            raise ReviewResourceNotFoundError("Chart snapshot not found") from None
        raise

    log_review_action(
        db,
        action="review:submit",
        actor_id=submitter_id,
        review_id=item.id,
        ip=ip,
        metadata={
            "submission_reason": request.submission_reason.value,
            "evidence_scope": evidence.scope.value,
            "language": request.language,
            "new_status": ReviewStatus.SUBMITTED.value,
        },
    )
    if request.sample_invitation is not None:
        from app.services.quality_capture import increment

        increment(db, now.date(), request.language, {"sampling_submitted": 1})
    db.commit()
    db.refresh(item)
    return _to_submitter_view(db, item)


def list_submitter_reviews(
    db: Session,
    *,
    submitter_id: UUID,
    limit: int = 20,
    offset: int = 0,
) -> tuple[list[SubmitterReviewView], int]:
    """List review submissions belonging strictly to the authenticated submitter."""
    lock_knowledge_shared(db)
    user = db.get(User, submitter_id, populate_existing=True)
    if user is None or not user.is_active or user.deleted_at is not None:
        raise ReviewAuthorizationError("Active user account required")

    total = (
        db.scalar(select(func.count(ReviewItem.id)).where(ReviewItem.submitter_id == submitter_id))
        or 0
    )
    rows = db.scalars(
        select(ReviewItem)
        .options(selectinload(ReviewItem.decision))
        .where(ReviewItem.submitter_id == submitter_id)
        .order_by(ReviewItem.created_at.desc(), ReviewItem.id.desc())
        .limit(limit)
        .offset(offset)
    ).all()
    return [_to_submitter_view(db, row) for row in rows], total


def get_submitter_review(
    db: Session,
    *,
    review_id: UUID,
    submitter_id: UUID,
) -> SubmitterReviewView:
    """Return a single owned review item, hiding existence of foreign review IDs."""
    lock_knowledge_shared(db)
    user = db.get(User, submitter_id, populate_existing=True)
    if user is None or not user.is_active or user.deleted_at is not None:
        raise ReviewAuthorizationError("Active user account required")

    item = db.scalar(
        select(ReviewItem)
        .options(selectinload(ReviewItem.decision))
        .where(ReviewItem.id == review_id, ReviewItem.submitter_id == submitter_id)
    )
    if item is None:
        raise ReviewResourceNotFoundError("Review item not found")
    return _to_submitter_view(db, item)


def _lock_owned_review_item(db: Session, review_id: UUID, submitter_id: UUID) -> ReviewItem:
    item = db.scalar(
        select(ReviewItem)
        .options(selectinload(ReviewItem.decision))
        .where(ReviewItem.id == review_id, ReviewItem.submitter_id == submitter_id)
        .with_for_update()
        .execution_options(populate_existing=True)
    )
    if item is None:
        raise ReviewResourceNotFoundError("Review item not found")
    return item


def cancel_review(
    db: Session,
    *,
    review_id: UUID,
    submitter_id: UUID,
    clock: Clock,
    ip: str | None = None,
) -> SubmitterReviewView:
    """Cancel an open review submission and purge its stored derived evidence."""
    _lock_active_user(db, submitter_id)
    item = _lock_owned_review_item(db, review_id, submitter_id)
    if item.status not in _OPEN_STATUSES:
        raise ReviewStateConflictError(f"Cannot cancel review in status '{item.status.value}'")

    previous_status = item.status
    now = clock.now().astimezone(UTC)
    item.status = ReviewStatus.CANCELLED
    item.assigned_astrologer_id = None
    item.assigned_at = None
    item.cancelled_at = now
    item.snapshot_id = None
    item.evidence_payload = None
    item.evidence_purged_at = now
    item.updated_at = now

    log_review_action(
        db,
        action="review:cancel",
        actor_id=submitter_id,
        review_id=item.id,
        ip=ip,
        metadata={
            "evidence_scope": item.evidence_scope.value,
            "previous_status": previous_status.value,
            "new_status": ReviewStatus.CANCELLED.value,
            "purge_trigger": "user_cancelled",
        },
    )
    db.commit()
    db.refresh(item)
    return _to_submitter_view(db, item)


def withdraw_review_consent(
    db: Session,
    *,
    review_id: UUID,
    submitter_id: UUID,
    clock: Clock,
    ip: str | None = None,
) -> SubmitterReviewView:
    """Withdraw consent and purge derived evidence while preserving non-personal decision trace."""
    _lock_active_user(db, submitter_id)
    item = _lock_owned_review_item(db, review_id, submitter_id)
    if item.consent_withdrawn_at is not None:
        raise ReviewStateConflictError("Consent has already been withdrawn for this review")

    previous_status = item.status
    now = clock.now().astimezone(UTC)
    if item.status in _OPEN_STATUSES:
        item.status = ReviewStatus.CANCELLED
        item.assigned_astrologer_id = None
        item.assigned_at = None
        item.cancelled_at = now

    item.consent_withdrawn_at = now
    item.snapshot_id = None
    item.evidence_payload = None
    if item.evidence_purged_at is None:
        item.evidence_purged_at = now
    item.updated_at = now

    if item.decision is not None and item.decision.notes_redacted_at is None:
        item.decision.reviewer_note = None
        item.decision.proposed_text = None
        item.decision.notes_redacted_at = now

    log_review_action(
        db,
        action="review:withdraw_consent",
        actor_id=submitter_id,
        review_id=item.id,
        ip=ip,
        metadata={
            "evidence_scope": item.evidence_scope.value,
            "previous_status": previous_status.value,
            "new_status": item.status.value,
            "purge_trigger": "consent_withdrawn",
        },
    )
    db.commit()
    db.refresh(item)
    return _to_submitter_view(db, item)


def list_review_queue(
    db: Session,
    *,
    viewer_id: UUID,
    statuses: Sequence[ReviewStatus] | None = None,
    limit: int = 20,
    offset: int = 0,
) -> tuple[list[ReviewerQueueItemView], int]:
    """List privacy-minimised queue summaries for an active approved astrologer or admin."""
    viewer = _require_queue_viewer(db, viewer_id)
    target_statuses = (
        tuple(statuses)
        if statuses is not None
        else (
            ReviewStatus.SUBMITTED,
            ReviewStatus.ASSIGNED,
        )
    )
    if not target_statuses:
        return [], 0

    conditions: list[ColumnElement[bool]] = [ReviewItem.status.in_(target_statuses)]
    if viewer.role == UserRole.ASTROLOGER:
        conditions.append(
            (ReviewItem.submitter_id.is_(None)) | (ReviewItem.submitter_id != viewer_id)
        )
        own_decision = exists(
            select(1).where(
                ReviewDecision.review_item_id == ReviewItem.id,
                ReviewDecision.reviewer_id == viewer_id,
            )
        )
        conditions.append(
            (ReviewItem.status == ReviewStatus.SUBMITTED)
            | (
                (ReviewItem.status == ReviewStatus.ASSIGNED)
                & (ReviewItem.assigned_astrologer_id == viewer_id)
            )
            | (ReviewItem.status.in_(_DECIDED_STATUSES) & own_decision)
        )

    total = db.scalar(select(func.count(ReviewItem.id)).where(*conditions)) or 0
    rows = db.scalars(
        select(ReviewItem)
        .where(*conditions)
        .order_by(ReviewItem.created_at.asc(), ReviewItem.id.asc())
        .limit(limit)
        .offset(offset)
    ).all()
    return [_to_queue_view(row, viewer_id=viewer_id) for row in rows], total


def get_practitioner_stats(db: Session, *, viewer_id: UUID) -> PractitionerStats:
    """Aggregate authorized personal decisions using the same statement as the live role gate."""
    row = db.execute(
        select(
            func.count(ReviewItem.id).filter(
                ReviewDecision.decision == ReviewDecisionType.VERIFIED
            ),
            func.count(ReviewItem.id).filter(
                ReviewDecision.decision == ReviewDecisionType.CORRECTION_REQUESTED
            ),
            func.count(ReviewItem.id).filter(
                ReviewDecision.decision == ReviewDecisionType.REJECTED
            ),
        )
        .select_from(User)
        .join(AstrologerProfile, AstrologerProfile.user_id == User.id)
        .outerjoin(
            ReviewDecision,
            and_(ReviewDecision.reviewer_id == User.id, ReviewDecision.notes_redacted_at.is_(None)),
        )
        .outerjoin(
            ReviewItem,
            and_(
                ReviewItem.id == ReviewDecision.review_item_id,
                ReviewItem.status.in_(_DECIDED_STATUSES),
                ReviewItem.consent_withdrawn_at.is_(None),
                ReviewItem.evidence_purged_at.is_(None),
            ),
        )
        .where(
            User.id == viewer_id,
            User.role == UserRole.ASTROLOGER,
            User.is_active.is_(True),
            User.deleted_at.is_(None),
            AstrologerProfile.status == AstrologerStatus.APPROVED,
        )
        .group_by(User.id)
        .execution_options(autoflush=False)
    ).one_or_none()
    if row is None:
        raise ReviewAuthorizationError("Approved astrologer credentials required")
    verified, corrections, rejected = row
    reviewed = verified + corrections + rejected
    rate = (verified * 10_000 + reviewed // 2) // reviewed if reviewed else None
    return PractitionerStats(
        reviewed=reviewed,
        verified=verified,
        corrections=corrections,
        rejected=rejected,
        approval_rate_basis_points=rate,
    )


def get_review_for_reviewer(
    db: Session,
    *,
    review_id: UUID,
    viewer_id: UUID,
) -> ReviewerReviewDetailView:
    """Inspect review evidence only for the assigned/historical approved astrologer or an admin."""
    lock_knowledge_shared(db)
    viewer = _require_queue_viewer(db, viewer_id)
    item = db.scalar(
        select(ReviewItem)
        .options(selectinload(ReviewItem.decision))
        .where(ReviewItem.id == review_id)
    )
    if item is None:
        raise ReviewResourceNotFoundError("Review item not found")

    if viewer.role != UserRole.ADMIN:
        owns_active = (
            item.status == ReviewStatus.ASSIGNED and item.assigned_astrologer_id == viewer_id
        )
        owns_decision = item.decision is not None and item.decision.reviewer_id == viewer_id
        if (item.submitter_id is not None and item.submitter_id == viewer_id) or not (
            owns_active or owns_decision
        ):
            raise ReviewResourceNotFoundError("Review item not found")

    return _to_reviewer_detail_view(db, item, viewer_id=viewer_id)


def _lock_review_item(db: Session, review_id: UUID) -> ReviewItem:
    item = db.scalar(
        select(ReviewItem)
        .options(selectinload(ReviewItem.decision))
        .where(ReviewItem.id == review_id)
        .with_for_update()
        .execution_options(populate_existing=True)
    )
    if item is None:
        raise ReviewResourceNotFoundError("Review item not found")
    return item


def require_standalone_review_origin(
    db: Session,
    review_id: UUID,
    practitioner_id: UUID,
    credential_approved_at: datetime,
    draft_fields: Sequence[str],
) -> None:
    """Validate the review under L7 after the caller holds the L2 and L3 locks."""
    item = _lock_review_item(db, review_id)
    decision = item.decision
    if (
        decision is None
        or decision.reviewer_id != practitioner_id
        or item.submitter_id == practitioner_id
    ):
        raise ReviewResourceNotFoundError("Review item not found")
    accepted_status = {
        ReviewDecisionType.VERIFIED: ReviewStatus.VERIFIED,
        ReviewDecisionType.CORRECTION_REQUESTED: ReviewStatus.CORRECTION_REQUESTED,
    }.get(decision.decision)
    if (
        accepted_status is None
        or item.status != accepted_status
        or item.completed_at is None
        or item.submitter_id is None
        or item.consent_granted_at is None
        or item.consent_withdrawn_at is not None
        or item.evidence_purged_at is not None
        or decision.notes_redacted_at is not None
        or decision.evidence_schema_version != item.evidence_schema_version
        or not hmac.compare_digest(decision.evidence_sha256, item.evidence_sha256)
        or _require_utc(decision.decided_at) < _require_utc(credential_approved_at)
        or _require_utc(decision.decided_at) < _require_utc(item.consent_granted_at)
        or (
            item.evidence_scope == ReviewEvidenceScope.CHART
            and not _snapshot_still_exists(db, item.snapshot_id)
        )
    ):
        raise ReviewStateConflictError("Review is unavailable for standalone authoring")
    evidence = _load_validated_evidence(item)
    if (
        evidence.scope != item.evidence_scope
        or evidence.schema_version != item.evidence_schema_version
    ):
        raise ReviewInvalidEvidenceError("Stored review evidence metadata differs")
    if evidence.sources:
        approved = set(
            active_display_approval_tuples(
                db,
                citation_ids=[source.citation_id for source in evidence.sources],
            )
        )
        if any(
            (source.citation_id, source.content_sha256, source.language) not in approved
            for source in evidence.sources
        ):
            raise ReviewStateConflictError("Review is unavailable for standalone authoring")
    private_text = (
        evidence.claim.claim_text,
        evidence.claim.rendered_answer,
        decision.reviewer_note,
        decision.proposed_text,
        *(source.passage_text for source in evidence.sources),
    )
    draft_text = {" ".join(field.casefold().split()) for field in draft_fields}
    for field in private_text:
        if not field:
            continue
        phrase = " ".join(field.casefold().split())
        if any(
            phrase == text
            or (min(len(phrase), len(text)) >= 24 and (phrase in text or text in phrase))
            for text in draft_text
        ):
            raise ReviewOriginTextError("Contribution repeats review text")


def claim_review(
    db: Session,
    *,
    review_id: UUID,
    astrologer_id: UUID,
    clock: Clock,
    ip: str | None = None,
) -> ReviewerReviewDetailView:
    """Assign an open review item to one active, currently approved astrologer."""
    lock_knowledge_shared(db)
    _lock_approved_astrologer(db, astrologer_id)
    item = _lock_review_item(db, review_id)

    if item.submitter_id is not None and item.submitter_id == astrologer_id:
        raise ReviewResourceNotFoundError("Review item not found")
    if item.status == ReviewStatus.CANCELLED:
        raise ReviewResourceNotFoundError("Review item not found")
    if item.status in _DECIDED_STATUSES and (
        item.decision is None or item.decision.reviewer_id != astrologer_id
    ):
        raise ReviewResourceNotFoundError("Review item not found")
    if item.status != ReviewStatus.SUBMITTED:
        raise ReviewStateConflictError(
            f"Review item cannot be claimed from status '{item.status.value}'"
        )
    if item.consent_withdrawn_at is not None or item.evidence_payload is None:
        raise ReviewStateConflictError("Review evidence is no longer available")
    if item.evidence_scope == ReviewEvidenceScope.CHART and not _snapshot_still_exists(
        db, item.snapshot_id
    ):
        raise ReviewStateConflictError("Underlying chart snapshot was deleted")

    evidence = _load_validated_evidence(item)
    if _evidence_has_withdrawn_source(db, evidence):
        raise ReviewStateConflictError("Cited source rights have been withdrawn")
    now = clock.now().astimezone(UTC)
    item.status = ReviewStatus.ASSIGNED
    item.assigned_astrologer_id = astrologer_id
    item.assigned_at = now
    item.updated_at = now

    log_review_action(
        db,
        action="review:claim",
        actor_id=astrologer_id,
        review_id=item.id,
        ip=ip,
        metadata={
            "evidence_scope": item.evidence_scope.value,
            "previous_status": ReviewStatus.SUBMITTED.value,
            "new_status": ReviewStatus.ASSIGNED.value,
        },
    )
    db.commit()
    db.refresh(item)
    return _to_reviewer_detail_view(db, item, viewer_id=astrologer_id)


def unclaim_review(
    db: Session,
    *,
    review_id: UUID,
    astrologer_id: UUID,
    clock: Clock,
    ip: str | None = None,
) -> ReviewerQueueItemView:
    """Release an active review assignment held by the calling approved astrologer."""
    _lock_approved_astrologer(db, astrologer_id)
    item = _lock_review_item(db, review_id)

    if item.submitter_id is not None and item.submitter_id == astrologer_id:
        raise ReviewResourceNotFoundError("Review item not found")
    if item.status == ReviewStatus.CANCELLED:
        raise ReviewResourceNotFoundError("Review item not found")
    if item.status == ReviewStatus.ASSIGNED and item.assigned_astrologer_id != astrologer_id:
        raise ReviewResourceNotFoundError("Review item not found")
    if item.status in _DECIDED_STATUSES and (
        item.decision is None or item.decision.reviewer_id != astrologer_id
    ):
        raise ReviewResourceNotFoundError("Review item not found")
    if item.status != ReviewStatus.ASSIGNED:
        raise ReviewStateConflictError(
            f"Review item cannot be released from status '{item.status.value}'"
        )

    now = clock.now().astimezone(UTC)
    item.status = ReviewStatus.SUBMITTED
    item.assigned_astrologer_id = None
    item.assigned_at = None
    item.updated_at = now

    log_review_action(
        db,
        action="review:release",
        actor_id=astrologer_id,
        review_id=item.id,
        ip=ip,
        metadata={
            "evidence_scope": item.evidence_scope.value,
            "previous_status": ReviewStatus.ASSIGNED.value,
            "new_status": ReviewStatus.SUBMITTED.value,
            "release_reason": "astrologer_unclaimed",
        },
    )
    db.commit()
    db.refresh(item)
    return _to_queue_view(item, viewer_id=astrologer_id)


def admin_release_review(
    db: Session,
    *,
    review_id: UUID,
    admin_id: UUID,
    clock: Clock,
    ip: str | None = None,
) -> ReviewerQueueItemView:
    """Administratively release an active review assignment back to submitted."""
    lock_administration(db)
    try:
        require_active_admin(db, admin_id)
    except AdministrativeAuthorizationError as exc:
        raise ReviewAuthorizationError("Active administrator required") from exc

    item = _lock_review_item(db, review_id)
    if item.status != ReviewStatus.ASSIGNED:
        raise ReviewStateConflictError(
            f"Review item cannot be released from status '{item.status.value}'"
        )

    now = clock.now().astimezone(UTC)
    item.status = ReviewStatus.SUBMITTED
    item.assigned_astrologer_id = None
    item.assigned_at = None
    item.updated_at = now

    log_review_action(
        db,
        action="review:release",
        actor_id=admin_id,
        review_id=item.id,
        ip=ip,
        metadata={
            "evidence_scope": item.evidence_scope.value,
            "previous_status": ReviewStatus.ASSIGNED.value,
            "new_status": ReviewStatus.SUBMITTED.value,
            "release_reason": "admin_released",
        },
    )
    db.commit()
    db.refresh(item)
    return _to_queue_view(item, viewer_id=admin_id)


def _legacy_placement_is_verifiable(
    db: Session, item: ReviewItem, evidence: ReviewEvidenceV1, settings: Settings | None
) -> bool:
    if evidence.conventions is None or (
        evidence.conventions.engine_version != LEGACY_PADA_ENGINE_VERSION
    ):
        return True
    fact = evidence.facts[0]
    if not isinstance(fact, ReviewPlacementFactV1):
        return True
    if settings is None or item.snapshot_id is None or item.submitter_id is None:
        return False
    try:
        snapshot = get_chart_snapshot(
            db, item.snapshot_id, owner_id=item.submitter_id, app_settings=settings
        )
    except ValueError:
        return False
    if (
        not isinstance(snapshot, ChartSnapshotResponse)
        or snapshot.chart.engine_version != LEGACY_PADA_ENGINE_VERSION
    ):
        return False
    for placement in snapshot.chart.facts:
        if isinstance(placement, ChartFactPlacement) and placement.id == fact.fact_id:
            projected = project_placement(placement, fact.certainty, snapshot.chart.engine_version)
            return (projected.nakshatra, projected.pada) == (fact.nakshatra, fact.pada)
    return False


def record_review_decision(
    db: Session,
    *,
    review_id: UUID,
    astrologer_id: UUID,
    decision_input: ReviewDecisionInput,
    clock: Clock,
    settings: Settings | None = None,
    ip: str | None = None,
) -> ReviewerReviewDetailView:
    """Record a single practitioner decision on an assigned review without publishing knowledge."""
    lock_knowledge_shared(db)
    _lock_approved_astrologer(db, astrologer_id)
    item = _lock_review_item(db, review_id)

    if item.submitter_id is not None and item.submitter_id == astrologer_id:
        raise ReviewResourceNotFoundError("Review item not found")
    if item.status == ReviewStatus.CANCELLED:
        raise ReviewResourceNotFoundError("Review item not found")
    if item.status == ReviewStatus.ASSIGNED and item.assigned_astrologer_id != astrologer_id:
        raise ReviewResourceNotFoundError("Review item not found")
    if (item.status in _DECIDED_STATUSES or item.decision is not None) and (
        item.decision is None or item.decision.reviewer_id != astrologer_id
    ):
        raise ReviewResourceNotFoundError("Review item not found")
    if item.status in _DECIDED_STATUSES or item.decision is not None:
        raise ReviewStateConflictError("Review item already has a recorded decision")
    if item.status != ReviewStatus.ASSIGNED:
        raise ReviewStateConflictError(
            f"Cannot record a decision for review in status '{item.status.value}'"
        )
    if item.consent_withdrawn_at is not None or item.evidence_payload is None:
        raise ReviewStateConflictError("Review consent was withdrawn or evidence was purged")
    if item.evidence_scope == ReviewEvidenceScope.CHART and not _snapshot_still_exists(
        db, item.snapshot_id
    ):
        raise ReviewStateConflictError("Underlying chart snapshot was deleted during review")

    evidence = _load_validated_evidence(item)
    if _evidence_has_withdrawn_source(db, evidence):
        raise ReviewStateConflictError("Cited source rights have been withdrawn")
    if not hmac.compare_digest(decision_input.expected_evidence_sha256, item.evidence_sha256):
        raise ReviewInvalidEvidenceError(
            "expected_evidence_sha256 does not match the review item's evidence digest"
        )
    if decision_input.decision == ReviewDecisionType.VERIFIED and not (
        _legacy_placement_is_verifiable(db, item, evidence, settings)
    ):
        raise ReviewStateConflictError("Historical placement evidence cannot be newly verified")

    status_by_decision: dict[ReviewDecisionType, ReviewStatus] = {
        ReviewDecisionType.VERIFIED: ReviewStatus.VERIFIED,
        ReviewDecisionType.CORRECTION_REQUESTED: ReviewStatus.CORRECTION_REQUESTED,
        ReviewDecisionType.REJECTED: ReviewStatus.REJECTED,
    }
    next_status = status_by_decision[decision_input.decision]
    now = clock.now().astimezone(UTC)

    decision_row = ReviewDecision(
        review_item_id=item.id,
        reviewer_id=astrologer_id,
        decision=decision_input.decision,
        reason_code=decision_input.reason_code,
        reviewer_note=decision_input.reviewer_note,
        proposed_text=decision_input.proposed_text,
        evidence_schema_version=item.evidence_schema_version,
        evidence_sha256=item.evidence_sha256,
        decided_at=now,
    )
    item.status = next_status
    item.completed_at = now
    item.updated_at = now
    db.add(decision_row)

    try:
        db.flush()
    except IntegrityError as exc:
        db.rollback()
        raise ReviewStateConflictError("Conflicting review decision detected") from exc

    log_review_action(
        db,
        action="review:decide",
        actor_id=astrologer_id,
        review_id=item.id,
        ip=ip,
        metadata={
            "evidence_scope": item.evidence_scope.value,
            "previous_status": ReviewStatus.ASSIGNED.value,
            "new_status": next_status.value,
            "decision": decision_input.decision.value,
            "reason_code": (
                decision_input.reason_code.value if decision_input.reason_code is not None else None
            ),
            "has_proposed_text": decision_input.proposed_text is not None,
        },
    )
    db.commit()
    db.refresh(item)
    return _to_reviewer_detail_view(db, item, viewer_id=astrologer_id)


__all__ = [
    "ReviewAuthorizationError",
    "ReviewConsentRequiredError",
    "ReviewDecisionInput",
    "ReviewError",
    "ReviewEvidenceV1",
    "ReviewInvalidEvidenceError",
    "ReviewResourceNotFoundError",
    "ReviewStateConflictError",
    "ReviewSubmissionRequest",
    "ReviewerDecisionView",
    "ReviewerQueueItemView",
    "ReviewerReviewDetailView",
    "SubmitterDecisionSummary",
    "SubmitterReviewView",
    "admin_release_review",
    "cancel_review",
    "claim_review",
    "get_review_for_reviewer",
    "get_submitter_review",
    "list_review_queue",
    "list_submitter_reviews",
    "purge_profile_review_evidence",
    "purge_snapshot_review_evidence",
    "record_review_decision",
    "release_active_reviews_for_user",
    "submit_review",
    "unclaim_review",
    "withdraw_review_consent",
]
