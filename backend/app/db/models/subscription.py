"""One current grant per account. AuditLog retains transitions."""

from datetime import datetime
from uuid import UUID

from sqlalchemy import CheckConstraint, DateTime, ForeignKey, String
from sqlalchemy.orm import Mapped, mapped_column

from app.db.base import Base


class Subscription(Base):
    __tablename__ = "subscriptions"
    __table_args__ = (
        CheckConstraint("plan = 'plus' AND version = 1", name="subscription_plan"),
        CheckConstraint("valid_until > activated_at", name="subscription_period"),
        CheckConstraint(
            "ended_at IS NULL OR (ended_at >= activated_at AND ended_at < valid_until)",
            name="subscription_end",
        ),
    )
    account_id: Mapped[UUID] = mapped_column(
        ForeignKey("users.id", ondelete="CASCADE"), primary_key=True
    )
    revision: Mapped[UUID] = mapped_column(unique=True)
    plan: Mapped[str] = mapped_column(String(16))
    version: Mapped[int]
    activated_at: Mapped[datetime] = mapped_column(DateTime(timezone=True))
    valid_until: Mapped[datetime] = mapped_column(DateTime(timezone=True))
    ended_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
