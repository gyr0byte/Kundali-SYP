"""Consented Assistant reports with independently erasable evidence."""

from datetime import datetime
from uuid import UUID

from sqlalchemy import (
    Boolean,
    CheckConstraint,
    DateTime,
    ForeignKey,
    Index,
    Integer,
    LargeBinary,
    String,
    UniqueConstraint,
    Uuid,
)
from sqlalchemy.orm import Mapped, mapped_column

from app.db.base import Base

REPORT_LIMIT = 50
EVIDENCE_BYTES = 12288


class ModerationReport(Base):
    __tablename__ = "moderation_reports"
    __table_args__ = (
        UniqueConstraint("owner_id", "request_id", name="uq_moderation_request"),
        UniqueConstraint("owner_id", "selection_key", name="uq_moderation_selection"),
        CheckConstraint(
            "status IN ('submitted','confirmed','dismissed','resolved','withdrawn')",
            name="ck_moderation_status",
        ),
        CheckConstraint("scope IN ('answer','citation')", name="ck_moderation_scope"),
        CheckConstraint(
            "reason IN ('incorrect_calculation','incorrect_interpretation','irrelevant_citation',"
            "'unsupported_claim','unsafe_content','privacy_concern','other')",
            name="ck_moderation_reason",
        ),
        CheckConstraint("revision >= 1 AND expires_at > created_at", name="ck_moderation_lifetime"),
        CheckConstraint(
            "(status = 'withdrawn') = (withdrawn_at IS NOT NULL)"
            " AND (decision_reason IS NULL) = (decided_at IS NULL)"
            " AND (status NOT IN ('confirmed','resolved') OR confirmed_at IS NOT NULL)"
            " AND (status NOT IN ('confirmed','resolved','dismissed') OR decided_at IS NOT NULL)",
            name="ck_moderation_decision",
        ),
        Index("ix_moderation_owner", "owner_id", "created_at", "id"),
        Index("ix_moderation_queue", "status", "created_at", "id"),
        Index("ix_moderation_expiry", "expires_at", "id"),
        Index("ix_moderation_deciding_admin", "decided_by"),
    )

    id: Mapped[UUID] = mapped_column(Uuid, primary_key=True)
    owner_id: Mapped[UUID] = mapped_column(ForeignKey("users.id", ondelete="CASCADE"))
    request_id: Mapped[UUID] = mapped_column(Uuid)
    selection_key: Mapped[str | None] = mapped_column(String(64))
    submission_key: Mapped[str] = mapped_column(String(64))
    scope: Mapped[str] = mapped_column(String(8))
    reason: Mapped[str] = mapped_column(String(32))
    status: Mapped[str] = mapped_column(String(12))
    had_evidence: Mapped[bool] = mapped_column(Boolean)
    revision: Mapped[int] = mapped_column(Integer)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True))
    expires_at: Mapped[datetime] = mapped_column(DateTime(timezone=True))
    withdrawn_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    confirmed_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    decided_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    decision_reason: Mapped[str | None] = mapped_column(String(24))
    decided_by: Mapped[UUID | None] = mapped_column(ForeignKey("users.id", ondelete="SET NULL"))


class ModerationEvidence(Base):
    __tablename__ = "moderation_report_evidence"
    __table_args__ = (
        CheckConstraint(
            f"length(payload_enc) BETWEEN 1 AND {EVIDENCE_BYTES}",
            name="ck_moderation_evidence_size",
        ),
        Index("ix_moderation_evidence_snapshot", "snapshot_id"),
        Index("ix_moderation_evidence_turn", "turn_id"),
        Index("ix_moderation_evidence_approval", "approval_id"),
    )

    report_id: Mapped[UUID] = mapped_column(
        ForeignKey("moderation_reports.id", ondelete="CASCADE"), primary_key=True
    )
    snapshot_id: Mapped[UUID | None] = mapped_column(
        ForeignKey("chart_snapshots.id", ondelete="CASCADE")
    )
    turn_id: Mapped[UUID | None] = mapped_column(
        ForeignKey("assistant_conversation_turns.id", ondelete="CASCADE")
    )
    approval_id: Mapped[UUID | None] = mapped_column(
        ForeignKey("knowledge_display_approvals.id", ondelete="CASCADE")
    )
    payload_enc: Mapped[bytes] = mapped_column(LargeBinary)
