"""Bounded, owner-scoped portability snapshot."""

from collections.abc import Callable
from datetime import datetime
from uuid import UUID

from sqlalchemy import Select, Text, case, cast, func, select, text
from sqlalchemy.orm import Session, defer, undefer

from app.api.schemas.contributions import ContributionView
from app.api.schemas.privacy import (
    AccountExportV1,
    ExportAccount,
    ExportActivity,
    ExportAstrologerApplication,
    ExportAuthoredDecision,
    ExportBirthProfile,
    ExportContributionRevision,
    ExportReceivedDecision,
    ExportReview,
)
from app.core.clock import ensure_utc
from app.core.config import Settings
from app.core.permissions import Permission, UserRole, has_permission
from app.db.models import (
    AlertNotification,
    AlertSubscription,
    AstrologerProfile,
    AuditLog,
    BirthProfile,
    ChartSnapshot,
    Conversation,
    ConversationTurn,
    KnowledgeContribution,
    KnowledgeContributionRevision,
    ModerationEvidence,
    ModerationReport,
    ReviewDecision,
    ReviewItem,
    TransitEvent,
    User,
)
from app.knowledge.provenance import CONTRIBUTION_SOURCE_PREFIX
from app.knowledge.retrieval import tier1_review_evidence_current
from app.services.account_locks import lock_knowledge_shared
from app.services.alert_service import serialize_notification, serialize_subscription
from app.services.chart_service import serialize_chart_snapshot
from app.services.contribution_service import export_owned, export_revisions
from app.services.conversation_service import active_conversations, export_conversations
from app.services.marketplace import personal_export
from app.services.moderation_service import export_reports
from app.services.profile_service import serialize_profile

MAX_EXPORT_ROWS = 1000
MAX_EXPORT_INPUT_BYTES = 4 * 1024 * 1024
MAX_EXPORT_BYTES = 8 * 1024 * 1024
_PORTABLE_ACTIVITY = (
    "auth:register",
    "astrologer:apply",
    "profile:create",
    "profile:update",
    "profile:delete",
    "review:submit",
    "review:cancel",
    "review:withdraw_consent",
    "alert:subscribe",
    "alert:preferences",
    "alert:withdraw",
)


class ExportTooLarge(Exception):
    """The complete portable dataset exceeds a documented limit."""


class ExportAccountUnavailable(Exception):
    """The live account cannot receive an export."""


class ExportChanged(Exception):
    """Concurrent privacy-sensitive changes invalidate the prepared response."""


class _Budget:
    rows = MAX_EXPORT_ROWS
    size = MAX_EXPORT_INPUT_BYTES

    def check(self, db: Session, query: Select[int]) -> None:
        # Fetch at most one more length than the remaining budget, without payloads.
        lengths = list(db.scalars(query.limit(self.rows + 1)))
        self.rows -= len(lengths)
        self.size -= sum(lengths)
        if self.rows < 0 or self.size < 0:
            raise ExportTooLarge


def _begin_read(db: Session) -> None:
    if db.get_bind().dialect.name == "postgresql":
        db.execute(text("SET TRANSACTION ISOLATION LEVEL REPEATABLE READ, READ ONLY"))
        db.execute(text("SET LOCAL statement_timeout = '5s'"))
    else:
        # sqlite3's legacy transaction mode does not begin a transaction on SELECT.
        db.execute(text("BEGIN"))


def _read_account(db: Session, owner_id: UUID, authenticated_role: str) -> ExportAccount:
    row = (
        db.execute(
            select(
                User.id,
                User.email,
                User.role,
                User.language,
                User.is_active,
                User.created_at,
                User.updated_at,
            ).where(User.id == owner_id, User.is_active.is_(True), User.deleted_at.is_(None))
        )
        .mappings()
        .one_or_none()
    )
    if row is None or row["role"] != authenticated_role:
        raise ExportAccountUnavailable
    return ExportAccount.model_validate(row)


def _review_view(
    item: ReviewItem, decision: ReviewDecision | None, *, tier1_visible: bool = True
) -> ExportReview:
    summary = None
    if decision is not None:
        visible = (
            item.consent_withdrawn_at is None
            and item.evidence_purged_at is None
            and item.cancelled_at is None
            and decision.notes_redacted_at is None
            and tier1_visible
        )
        summary = ExportReceivedDecision(
            decision=decision.decision,
            reason_code=decision.reason_code,
            decided_at=decision.decided_at,
            notes_redacted_at=decision.notes_redacted_at,
            reviewer_note=decision.reviewer_note if visible else None,
            proposed_text=decision.proposed_text if visible else None,
        )
    return ExportReview(
        review_id=item.id,
        submission_reason=item.submission_reason,
        status=item.status,
        language=item.language,
        evidence_scope=item.evidence_scope,
        snapshot_id=item.snapshot_id,
        evidence_schema_version=item.evidence_schema_version,
        consent_granted_at=item.consent_granted_at,
        consent_withdrawn_at=item.consent_withdrawn_at,
        evidence_purged_at=item.evidence_purged_at,
        created_at=item.created_at,
        completed_at=item.completed_at,
        cancelled_at=item.cancelled_at,
        decision=summary,
    )


def _contribution_export(
    db: Session, owner_id: UUID, budget: _Budget
) -> tuple[list[ContributionView], list[ExportContributionRevision]]:
    entry = KnowledgeContribution
    revision = KnowledgeContributionRevision
    budget.check(
        db,
        select(func.coalesce(func.length(cast(entry.draft, Text)), 1)).where(
            entry.owner_id == owner_id
        ),
    )
    budget.check(
        db,
        select(
            func.length(cast(revision.content, Text))
            + func.length(cast(revision.rights, Text))
            + func.coalesce(func.length(revision.reason), 0)
        )
        .join(entry)
        .where(entry.owner_id == owner_id),
    )
    return export_owned(db, owner_id), [
        ExportContributionRevision(contribution_id=entry_id, **row.model_dump())
        for entry_id, row in export_revisions(db, owner_id)
    ]


def _read_export(
    db: Session, account: ExportAccount, settings: Settings, now: datetime
) -> AccountExportV1:
    owner_id = account.id
    profiles = select(BirthProfile).where(BirthProfile.owner_id == owner_id)
    snapshots = (
        select(ChartSnapshot, BirthProfile.revision)
        .join(BirthProfile)
        .where(BirthProfile.owner_id == owner_id)
    )
    application = select(AstrologerProfile).where(AstrologerProfile.user_id == owner_id)
    reviews = (
        select(ReviewItem, ReviewDecision)
        .outerjoin(ReviewDecision)
        .where(ReviewItem.submitter_id == owner_id)
    )
    authored = select(
        ReviewDecision.decision,
        ReviewDecision.reason_code,
        ReviewDecision.decided_at,
        ReviewDecision.notes_redacted_at,
    ).where(ReviewDecision.reviewer_id == owner_id)
    subscriptions = select(AlertSubscription).where(AlertSubscription.owner_id == owner_id)
    notifications = (
        select(AlertNotification, TransitEvent)
        .select_from(AlertNotification)
        .join(AlertSubscription, AlertNotification.subscription_id == AlertSubscription.id)
        .join(TransitEvent, AlertNotification.event_id == TransitEvent.id)
        .where(
            AlertSubscription.owner_id == owner_id,
            AlertSubscription.enabled.is_(True),
            AlertNotification.in_app.is_(True),
        )
    )
    activity = select(AuditLog.action, AuditLog.created_at).where(
        AuditLog.actor_id == owner_id, AuditLog.action.in_(_PORTABLE_ACTIVITY)
    )

    budget = _Budget()
    profile_lengths = (
        func.length(BirthProfile.label_enc)
        + func.length(BirthProfile.entered_date_enc)
        + func.coalesce(func.length(BirthProfile.date_ad_enc), 0)
        + func.coalesce(func.length(BirthProfile.time_local_enc), 0)
        + func.length(BirthProfile.place_name_enc)
        + func.length(BirthProfile.latitude_enc)
        + func.length(BirthProfile.longitude_enc)
        + func.length(BirthProfile.timezone_enc)
    )
    # Four UTF-8 bytes per text character is a conservative input-size ceiling.
    tier1_payload = case(
        (
            cast(ReviewItem.evidence_payload, Text).contains(CONTRIBUTION_SOURCE_PREFIX),
            ReviewItem.evidence_payload,
        ),
        else_=None,
    )
    review_lengths = 4 * (
        func.coalesce(func.length(ReviewDecision.reviewer_note), 0)
        + func.coalesce(func.length(ReviewDecision.proposed_text), 0)
        + func.coalesce(func.length(cast(tier1_payload, Text)), 0)
    )
    budget.check(db, profiles.with_only_columns(profile_lengths))
    budget.check(db, snapshots.with_only_columns(func.length(ChartSnapshot.payload_enc)))
    application_lengths = 4 * (
        func.length(AstrologerProfile.credentials)
        + func.length(AstrologerProfile.tradition)
        + func.length(AstrologerProfile.display_name)
    )
    budget.check(db, application.with_only_columns(application_lengths))
    budget.check(db, reviews.with_only_columns(review_lengths, maintain_column_froms=True))
    for query in (authored, subscriptions, notifications, activity):
        budget.check(db, query.with_only_columns(text("1"), maintain_column_froms=True))
    include_conversations = has_permission(UserRole(account.role), Permission.CHAT_USE)
    if include_conversations:
        active = active_conversations(owner_id, now)
        budget.check(db, select(func.length(Conversation.title_enc)).where(*active))
        budget.check(
            db, select(func.length(ConversationTurn.payload_enc)).join(Conversation).where(*active)
        )
    budget.check(
        db,
        select(func.coalesce(func.length(ModerationEvidence.payload_enc), 1))
        .select_from(ModerationReport)
        .outerjoin(ModerationEvidence)
        .where(ModerationReport.owner_id == owner_id, ModerationReport.expires_at > now),
    )
    contributions, contribution_revisions = _contribution_export(db, owner_id, budget)

    astrologer = db.scalar(application)
    from app.services.growth import personal

    export = AccountExportV1(
        growth=personal(db, owner_id, settings),
        marketplace=personal_export(db, owner_id),
        generated_at=now,
        account=account,
        astrologer_application=ExportAstrologerApplication.model_validate(astrologer)
        if astrologer
        else None,
        birth_profiles=[
            ExportBirthProfile(
                revision=p.revision,
                **serialize_profile(p, owner_id=owner_id, settings=settings).model_dump(),
            )
            for p in db.scalars(profiles.order_by(BirthProfile.id))
        ],
        chart_snapshots=[
            serialize_chart_snapshot(snapshot, revision, app_settings=settings)
            for snapshot, revision in db.execute(
                snapshots.options(undefer(ChartSnapshot.payload_enc)).order_by(ChartSnapshot.id)
            )
        ],
        submitted_reviews=[
            _review_view(item, decision, tier1_visible=tier1_review_evidence_current(db, payload))
            for item, decision, payload in db.execute(
                reviews.add_columns(tier1_payload)
                .options(defer(ReviewItem.evidence_payload, raiseload=True))
                .order_by(ReviewItem.id)
            )
        ],
        authored_review_decisions=[
            ExportAuthoredDecision.model_validate(row)
            for row in db.execute(authored.order_by(ReviewDecision.id)).mappings()
        ],
        transit_subscriptions=[
            serialize_subscription(row)
            for row in db.scalars(subscriptions.order_by(AlertSubscription.id))
        ],
        transit_notifications=[
            serialize_notification(row, event)
            for row, event in db.execute(notifications.order_by(AlertNotification.id))
        ],
        conversations=export_conversations(db, owner_id, settings, now)
        if include_conversations
        else [],
        moderation_reports=export_reports(db, owner_id, settings, now),
        knowledge_contributions=contributions,
        knowledge_contribution_revisions=contribution_revisions,
        activity=[
            ExportActivity.model_validate(row)
            for row in db.execute(activity.order_by(AuditLog.created_at, AuditLog.id)).mappings()
        ],
    )
    owned_snapshots = {row.snapshot_id for row in export.chart_snapshots}
    linked_snapshots = {review.snapshot_id for review in export.submitted_reviews} | {
        subscription.snapshot_id for subscription in export.transit_subscriptions
    }
    if linked_snapshots - (owned_snapshots | {None}):
        raise ValueError("Invalid snapshot ownership in account export")
    return export


def _recheck_export(db: Session, export: AccountExportV1, role: str) -> None:
    owner_id = export.account.id
    if _read_account(db, owner_id, role) != export.account:
        raise ExportChanged
    revisions = {
        row.id: row.revision
        for row in db.execute(
            select(BirthProfile.id, BirthProfile.revision)
            .where(BirthProfile.owner_id == owner_id)
            .limit(MAX_EXPORT_ROWS + 1)
        )
    }
    if revisions != {p.id: p.revision for p in export.birth_profiles}:
        raise ExportChanged
    reviews = {
        row.id: (
            row.snapshot_id,
            ensure_utc(row.consent_withdrawn_at),
            ensure_utc(row.evidence_purged_at),
            ensure_utc(row.cancelled_at),
            ensure_utc(row.notes_redacted_at),
        )
        for row in db.execute(
            select(
                ReviewItem.id,
                ReviewItem.snapshot_id,
                ReviewItem.consent_withdrawn_at,
                ReviewItem.evidence_purged_at,
                ReviewItem.cancelled_at,
                ReviewDecision.notes_redacted_at,
            )
            .outerjoin(ReviewDecision)
            .where(ReviewItem.submitter_id == owner_id)
            .limit(MAX_EXPORT_ROWS + 1)
        )
    }
    if reviews != {
        row.review_id: (
            row.snapshot_id,
            ensure_utc(row.consent_withdrawn_at),
            ensure_utc(row.evidence_purged_at),
            ensure_utc(row.cancelled_at),
            ensure_utc(row.decision.notes_redacted_at) if row.decision else None,
        )
        for row in export.submitted_reviews
    }:
        raise ExportChanged


def export_account(
    db: Session,
    owner_id: UUID,
    role: str,
    settings: Settings,
    now: datetime,
    *,
    current_time: Callable[[], datetime] | None = None,
) -> bytes:
    # Establish a new snapshot after authentication's read transaction.
    db.rollback()
    with db.begin():
        _begin_read(db)
        export = _read_export(db, _read_account(db, owner_id, role), settings, now)
    payload = export.model_dump_json().encode("utf-8")
    if len(payload) > MAX_EXPORT_BYTES:
        raise ExportTooLarge
    include_conversations = has_permission(UserRole(role), Permission.CHAT_USE)
    with db.begin():
        if include_conversations and db.get_bind().dialect.name == "postgresql":
            # Establish the statement snapshots after acquiring L2 so a waiting
            # read sees the publication change that released the writer's lock.
            db.execute(text("SET TRANSACTION ISOLATION LEVEL READ COMMITTED, READ ONLY"))
            db.execute(text("SET LOCAL statement_timeout = '5s'"))
            lock_knowledge_shared(db)
        else:
            _begin_read(db)
        _recheck_export(db, export, role)
        cutoff = current_time() if current_time else now
        if (
            include_conversations
            and export_conversations(db, owner_id, settings, cutoff) != export.conversations
        ):
            raise ExportChanged
        if export_reports(db, owner_id, settings, cutoff) != export.moderation_reports:
            raise ExportChanged
        if _contribution_export(db, owner_id, _Budget()) != (
            export.knowledge_contributions,
            export.knowledge_contribution_revisions,
        ):
            raise ExportChanged
        from app.services.growth import personal

        if personal(db, owner_id, settings) != export.growth:
            raise ExportChanged
        if personal_export(db, owner_id) != export.marketplace:
            raise ExportChanged
        if _read_account(db, owner_id, role) != export.account:
            raise ExportChanged
    return payload
