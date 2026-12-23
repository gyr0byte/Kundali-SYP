"""One attempt per immutable quote. Settlement and delivery are separate facts."""

from datetime import datetime
from uuid import UUID, uuid4

from sqlalchemy import CheckConstraint, DateTime, ForeignKey, String, UniqueConstraint
from sqlalchemy.orm import Mapped, mapped_column

from app.db.base import Base


class Order(Base):
    __tablename__ = "payment_orders"
    __table_args__ = (
        UniqueConstraint("account_id", "request_id"),
        UniqueConstraint("provider", "reference"),
        UniqueConstraint("provider", "transaction"),
        CheckConstraint("amount > 0 AND currency='NPR' AND plan='plus' AND version=1 AND days=30"),
        CheckConstraint("provider IN ('mock','esewa','khalti')"),
        CheckConstraint(
            "state IN ('initiated','pending','delivered','failed',"
            "'expired','cancelled','review','refunded')"
        ),
        CheckConstraint("expires_at > created_at"),
        CheckConstraint("state != 'delivered' OR verified_at IS NOT NULL"),
    )
    id: Mapped[UUID] = mapped_column(primary_key=True, default=uuid4)
    account_id: Mapped[UUID] = mapped_column(ForeignKey("users.id", ondelete="CASCADE"), index=True)
    request_id: Mapped[UUID]
    provider: Mapped[str] = mapped_column(String(10))
    scenario: Mapped[str | None] = mapped_column(String(16))
    reference: Mapped[str | None] = mapped_column(String(100))
    proof: Mapped[str | None] = mapped_column(String(100))
    transaction: Mapped[str | None] = mapped_column(String(100))
    amount: Mapped[int]
    currency: Mapped[str] = mapped_column(String(3), default="NPR")
    plan: Mapped[str] = mapped_column(String(16), default="plus")
    version: Mapped[int]
    days: Mapped[int] = mapped_column(default=30)
    state: Mapped[str] = mapped_column(String(16), default="initiated")
    review: Mapped[str | None] = mapped_column(String(32))
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True))
    expires_at: Mapped[datetime] = mapped_column(DateTime(timezone=True))
    verified_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))


class Period(Base):
    """One immutable non-fiscal receipt and purchased interval per delivered order."""

    __tablename__ = "payment_periods"
    __table_args__ = (CheckConstraint("ends_at > starts_at"),)
    order_id: Mapped[UUID] = mapped_column(
        ForeignKey("payment_orders.id", ondelete="CASCADE"), primary_key=True
    )
    receipt: Mapped[UUID] = mapped_column(default=uuid4, unique=True)
    starts_at: Mapped[datetime] = mapped_column(DateTime(timezone=True))
    ends_at: Mapped[datetime] = mapped_column(DateTime(timezone=True))


class PaymentEvent(Base):
    __tablename__ = "payment_events"
    id: Mapped[UUID] = mapped_column(primary_key=True, default=uuid4)
    order_id: Mapped[UUID] = mapped_column(
        ForeignKey("payment_orders.id", ondelete="CASCADE"), index=True
    )
    kind: Mapped[str] = mapped_column(String(32))
    at: Mapped[datetime] = mapped_column(DateTime(timezone=True))
