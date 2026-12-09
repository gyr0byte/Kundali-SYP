"""Short-lived encrypted pending transactional email."""

from datetime import datetime
from enum import IntEnum
from uuid import UUID

from sqlalchemy import CheckConstraint, DateTime, ForeignKey, Index, LargeBinary, SmallInteger
from sqlalchemy.orm import Mapped, mapped_column

from app.db.base import Base


class EmailPriority(IntEnum):
    RECOVERY = 0
    PASSWORD_CHANGED = 1


class EmailOutbox(Base):
    __tablename__ = "email_outbox"
    __table_args__ = (
        CheckConstraint(
            "(priority = 0 AND reset_token_id IS NOT NULL) OR "
            "(priority = 1 AND reset_token_id IS NULL)",
            name="ck_email_outbox_purpose",
        ),
        CheckConstraint("attempts BETWEEN 0 AND 5", name="ck_email_outbox_attempts"),
        Index("ix_email_outbox_due", "available_at", "priority"),
        Index("ix_email_outbox_expiry", "expires_at"),
    )

    id: Mapped[UUID] = mapped_column(primary_key=True)
    user_id: Mapped[UUID] = mapped_column(ForeignKey("users.id", ondelete="CASCADE"), index=True)
    reset_token_id: Mapped[UUID | None] = mapped_column(
        ForeignKey("password_reset_tokens.id", ondelete="CASCADE"),
        unique=True,
    )
    payload_enc: Mapped[bytes] = mapped_column(LargeBinary)
    priority: Mapped[int] = mapped_column(SmallInteger)
    attempts: Mapped[int] = mapped_column(SmallInteger)
    available_at: Mapped[datetime] = mapped_column(DateTime(timezone=True))
    expires_at: Mapped[datetime] = mapped_column(DateTime(timezone=True))
    claim_id: Mapped[UUID | None]
