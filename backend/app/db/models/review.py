"""Astrologer review items, privacy-minimised evidence retention, and decision history."""

import uuid
from datetime import UTC, datetime
from enum import StrEnum
from typing import TYPE_CHECKING

import sqlalchemy as sa
from sqlalchemy import (
    CheckConstraint,
    DateTime,
    ForeignKey,
    Index,
    Integer,
    String,
    Text,
    UniqueConstraint,
    Uuid,
    text,
)
from sqlalchemy.dialects.postgresql import JSONB
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.db.base import Base

if TYPE_CHECKING:
    from app.db.models.chart import ChartSnapshot
    from app.db.models.user import User


class ReviewSubmissionReason(StrEnum):
    """Explicit user-consented pathways for submitting a reading to review."""

    USER_FLAGGED = "user_flagged"
    USER_REQUESTED = "user_requested"


class ReviewEvidenceScope(StrEnum):
    """Scope of the reviewed interpretation."""

    GENERAL = "general"
    CHART = "chart"


class ReviewStatus(StrEnum):
    """Minimal lifecycle states for an astrologer review item."""

    SUBMITTED = "submitted"
    ASSIGNED = "assigned"
    VERIFIED = "verified"
    CORRECTION_REQUESTED = "correction_requested"
    REJECTED = "rejected"
    CANCELLED = "cancelled"


class ReviewDecisionType(StrEnum):
    """Outcome recorded by an approved astrologer for an individual review item."""

    VERIFIED = "verified"
    CORRECTION_REQUESTED = "correction_requested"
    REJECTED = "rejected"


class ReviewReasonCode(StrEnum):
    """Categorised rationale codes for review verification, correction, or rejection."""

    ACCURATE_TRADITIONAL = "accurate_traditional"
    CONDITIONAL_FRAMING_NEEDED = "conditional_framing_needed"
    WRONG_RULE = "wrong_rule"
    MISAPPLIED_FACT = "misapplied_fact"
    TONE_OR_SAFETY = "tone_or_safety"
    UNSUPPORTED_CLAIM = "unsupported_claim"
    CITATION_MISMATCH = "citation_mismatch"


_NullablePortableJSON = sa.JSON(none_as_null=True).with_variant(
    JSONB(none_as_null=True),
    "postgresql",
)


def _enum_column(enum_cls: type[StrEnum], name: str) -> sa.Enum:
    return sa.Enum(
        enum_cls,
        name=name,
        native_enum=False,
        create_constraint=False,
        values_callable=lambda items: [member.value for member in items],
    )


class ReviewItem(Base):
    """One user-authorised review submission and its erasable derived evidence."""

    __tablename__ = "review_items"
    __table_args__ = (
        CheckConstraint(
            "submission_reason IN ('user_flagged', 'user_requested')",
            name="ck_review_items_reason",
        ),
        CheckConstraint(
            "status IN ('submitted', 'assigned', 'verified', "
            "'correction_requested', 'rejected', 'cancelled')",
            name="ck_review_items_status",
        ),
        CheckConstraint(
            "language IN ('en', 'ne')",
            name="ck_review_items_language",
        ),
        CheckConstraint(
            "evidence_scope IN ('general', 'chart') "
            "AND (evidence_scope = 'chart' OR snapshot_id IS NULL)",
            name="ck_review_items_evidence_scope",
        ),
        CheckConstraint(
            "evidence_schema_version = 1 AND length(evidence_sha256) = 64",
            name="ck_review_items_evidence_version",
        ),
        CheckConstraint(
            "submitter_id IS NULL OR assigned_astrologer_id IS NULL "
            "OR submitter_id <> assigned_astrologer_id",
            name="ck_review_items_no_self_assignment",
        ),
        CheckConstraint(
            "(evidence_payload IS NULL AND evidence_purged_at IS NOT NULL) "
            "OR (evidence_payload IS NOT NULL AND evidence_purged_at IS NULL)",
            name="ck_review_items_evidence_purge_pair",
        ),
        CheckConstraint(
            "consent_withdrawn_at IS NULL "
            "OR (evidence_payload IS NULL AND evidence_purged_at IS NOT NULL "
            "AND snapshot_id IS NULL)",
            name="ck_review_items_consent_withdrawal",
        ),
        CheckConstraint(
            "(status = 'submitted' "
            "AND assigned_astrologer_id IS NULL AND assigned_at IS NULL "
            "AND completed_at IS NULL AND cancelled_at IS NULL "
            "AND consent_withdrawn_at IS NULL "
            "AND evidence_payload IS NOT NULL AND evidence_purged_at IS NULL) "
            "OR (status = 'assigned' "
            "AND assigned_astrologer_id IS NOT NULL AND assigned_at IS NOT NULL "
            "AND completed_at IS NULL AND cancelled_at IS NULL "
            "AND consent_withdrawn_at IS NULL "
            "AND evidence_payload IS NOT NULL AND evidence_purged_at IS NULL) "
            "OR (status IN ('verified', 'correction_requested', 'rejected') "
            "AND assigned_at IS NOT NULL AND completed_at IS NOT NULL "
            "AND cancelled_at IS NULL) "
            "OR (status = 'cancelled' "
            "AND assigned_astrologer_id IS NULL AND assigned_at IS NULL "
            "AND completed_at IS NULL AND cancelled_at IS NOT NULL "
            "AND snapshot_id IS NULL "
            "AND evidence_payload IS NULL AND evidence_purged_at IS NOT NULL)",
            name="ck_review_items_state_invariants",
        ),
        Index("ix_review_items_queue_status_created", "status", "created_at"),
        Index(
            "ix_review_items_active_assignee",
            "assigned_astrologer_id",
            "created_at",
            postgresql_where=text("status = 'assigned'"),
            sqlite_where=text("status = 'assigned'"),
        ),
        Index("ix_review_items_submitter_created", "submitter_id", "created_at"),
        Index("ix_review_items_snapshot_id", "snapshot_id"),
    )

    id: Mapped[uuid.UUID] = mapped_column(Uuid, primary_key=True, default=uuid.uuid4)
    submitter_id: Mapped[uuid.UUID | None] = mapped_column(
        Uuid,
        ForeignKey("users.id", ondelete="SET NULL"),
        nullable=True,
    )
    snapshot_id: Mapped[uuid.UUID | None] = mapped_column(
        Uuid,
        ForeignKey("chart_snapshots.id", ondelete="SET NULL"),
        nullable=True,
    )
    submission_reason: Mapped[ReviewSubmissionReason] = mapped_column(
        _enum_column(ReviewSubmissionReason, "review_submission_reason"),
        nullable=False,
    )
    status: Mapped[ReviewStatus] = mapped_column(
        _enum_column(ReviewStatus, "review_status"),
        default=ReviewStatus.SUBMITTED,
        server_default=text("'submitted'"),
        nullable=False,
    )
    language: Mapped[str] = mapped_column(String(10), nullable=False)
    evidence_scope: Mapped[ReviewEvidenceScope] = mapped_column(
        _enum_column(ReviewEvidenceScope, "review_evidence_scope"),
        nullable=False,
    )
    evidence_schema_version: Mapped[int] = mapped_column(Integer, nullable=False)
    evidence_sha256: Mapped[str] = mapped_column(String(64), nullable=False)
    evidence_payload: Mapped[dict[str, object] | None] = mapped_column(
        _NullablePortableJSON,
        nullable=True,
    )
    consent_granted_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False)
    consent_withdrawn_at: Mapped[datetime | None] = mapped_column(
        DateTime(timezone=True),
        nullable=True,
    )
    evidence_purged_at: Mapped[datetime | None] = mapped_column(
        DateTime(timezone=True),
        nullable=True,
    )
    assigned_astrologer_id: Mapped[uuid.UUID | None] = mapped_column(
        Uuid,
        ForeignKey("users.id", ondelete="SET NULL"),
        nullable=True,
    )
    assigned_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    completed_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    cancelled_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True),
        default=lambda: datetime.now(UTC),
        nullable=False,
    )
    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True),
        default=lambda: datetime.now(UTC),
        onupdate=lambda: datetime.now(UTC),
        nullable=False,
    )

    submitter: Mapped["User | None"] = relationship("User", foreign_keys=[submitter_id])
    assigned_astrologer: Mapped["User | None"] = relationship(
        "User",
        foreign_keys=[assigned_astrologer_id],
    )
    snapshot: Mapped["ChartSnapshot | None"] = relationship(
        "ChartSnapshot",
        foreign_keys=[snapshot_id],
    )
    decision: Mapped["ReviewDecision | None"] = relationship(
        "ReviewDecision",
        back_populates="review_item",
        uselist=False,
        cascade="all, delete-orphan",
        passive_deletes=True,
    )


class ReviewDecision(Base):
    """Immutable practitioner decision record bound to a specific review evidence digest."""

    __tablename__ = "review_decisions"
    __table_args__ = (
        UniqueConstraint("review_item_id", name="uq_review_decisions_item"),
        CheckConstraint(
            "decision IN ('verified', 'correction_requested', 'rejected')",
            name="ck_review_decisions_outcome",
        ),
        CheckConstraint(
            "reason_code IS NULL OR reason_code IN ("
            "'accurate_traditional', 'conditional_framing_needed', 'wrong_rule', "
            "'misapplied_fact', 'tone_or_safety', 'unsupported_claim', 'citation_mismatch')",
            name="ck_review_decisions_reason_code",
        ),
        CheckConstraint(
            "evidence_schema_version = 1 AND length(evidence_sha256) = 64",
            name="ck_review_decisions_evidence_digest",
        ),
        CheckConstraint(
            "(notes_redacted_at IS NULL "
            "AND (decision = 'verified' "
            "OR (reason_code IS NOT NULL AND reviewer_note IS NOT NULL)) "
            "AND (decision = 'correction_requested' OR proposed_text IS NULL)) "
            "OR (notes_redacted_at IS NOT NULL "
            "AND reviewer_note IS NULL AND proposed_text IS NULL)",
            name="ck_review_decisions_rationale_and_redaction",
        ),
        Index("ix_review_decisions_reviewer_decided", "reviewer_id", "decided_at"),
    )

    id: Mapped[uuid.UUID] = mapped_column(Uuid, primary_key=True, default=uuid.uuid4)
    review_item_id: Mapped[uuid.UUID] = mapped_column(
        Uuid,
        ForeignKey("review_items.id", ondelete="CASCADE"),
        nullable=False,
    )
    reviewer_id: Mapped[uuid.UUID | None] = mapped_column(
        Uuid,
        ForeignKey("users.id", ondelete="SET NULL"),
        nullable=True,
    )
    decision: Mapped[ReviewDecisionType] = mapped_column(
        _enum_column(ReviewDecisionType, "review_decision_type"),
        nullable=False,
    )
    reason_code: Mapped[ReviewReasonCode | None] = mapped_column(
        _enum_column(ReviewReasonCode, "review_reason_code"),
        nullable=True,
    )
    reviewer_note: Mapped[str | None] = mapped_column(Text, nullable=True)
    proposed_text: Mapped[str | None] = mapped_column(Text, nullable=True)
    evidence_schema_version: Mapped[int] = mapped_column(Integer, nullable=False)
    evidence_sha256: Mapped[str] = mapped_column(String(64), nullable=False)
    decided_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False)
    notes_redacted_at: Mapped[datetime | None] = mapped_column(
        DateTime(timezone=True),
        nullable=True,
    )

    review_item: Mapped["ReviewItem"] = relationship(
        "ReviewItem",
        back_populates="decision",
        foreign_keys=[review_item_id],
    )
    reviewer: Mapped["User | None"] = relationship("User", foreign_keys=[reviewer_id])
