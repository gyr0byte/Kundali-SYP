"""Optional, explicitly consented second assessment of a review item."""

from datetime import datetime
from uuid import UUID, uuid4

from sqlalchemy import CheckConstraint, DateTime, ForeignKey, String
from sqlalchemy.orm import Mapped, mapped_column

from app.db.base import Base


class ReviewAgreement(Base):
    __tablename__ = "review_agreements"
    __table_args__ = (
        CheckConstraint("length(evidence_sha256) = 64", name="ck_review_agreement_digest"),
        CheckConstraint(
            "decision IS NULL OR decision IN ('verified', 'correction_requested', 'rejected')",
            name="ck_review_agreement_decision",
        ),
        CheckConstraint(
            "(decision IS NULL AND outcome IS NULL AND decided_at IS NULL) OR "
            "(decision IS NOT NULL AND outcome IS NOT NULL "
            "AND outcome IN ('agreement', 'disagreement') AND decided_at IS NOT NULL)",
            name="ck_review_agreement_pair",
        ),
        CheckConstraint(
            "(resolution IS NULL AND resolved_at IS NULL) OR "
            "(outcome IS NOT NULL AND outcome = 'disagreement' AND resolution IS NOT NULL "
            "AND resolution IN ('first', 'second', 'inconclusive') "
            "AND resolved_at IS NOT NULL)",
            name="ck_review_agreement_resolution",
        ),
    )

    id: Mapped[UUID] = mapped_column(primary_key=True, default=uuid4)
    review_item_id: Mapped[UUID] = mapped_column(
        ForeignKey("review_items.id", ondelete="CASCADE"), unique=True
    )
    consent_at: Mapped[datetime] = mapped_column(DateTime(timezone=True))
    evidence_sha256: Mapped[str] = mapped_column(String(64))
    reviewer_id: Mapped[UUID | None] = mapped_column(
        ForeignKey("users.id", ondelete="SET NULL"), index=True
    )
    reviewer_epoch: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    decision: Mapped[str | None] = mapped_column(String(24))
    reason_code: Mapped[str | None] = mapped_column(String(32))
    decided_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    outcome: Mapped[str | None] = mapped_column(String(16))
    resolution: Mapped[str | None] = mapped_column(String(16))
    resolved_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
