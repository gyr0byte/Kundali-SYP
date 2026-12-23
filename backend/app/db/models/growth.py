"""Synthetic campaign policies, immutable quotes and owner-scoped correspondence."""

from datetime import datetime
from uuid import UUID, uuid4

from sqlalchemy import CheckConstraint, DateTime, ForeignKey, UniqueConstraint
from sqlalchemy.orm import Mapped, mapped_column

from app.db.base import Base


def account() -> ForeignKey:
    return ForeignKey("users.id", ondelete="CASCADE")


class Invite(Base):
    __tablename__ = "invite_codes"
    owner: Mapped[UUID] = mapped_column(account(), primary_key=True)
    code: Mapped[str] = mapped_column(unique=True)


class Referral(Base):
    __tablename__ = "referrals"
    __table_args__ = (CheckConstraint("sender <> recipient"),)
    recipient: Mapped[UUID] = mapped_column(account(), primary_key=True)
    sender: Mapped[UUID] = mapped_column(account(), index=True)
    registered: Mapped[datetime] = mapped_column(DateTime(timezone=True))


class Campaign(Base):
    __tablename__ = "campaigns"
    __table_args__ = (
        CheckConstraint(
            "ends > starts AND product='plus' AND version=1 AND per_user BETWEEN 1 AND capacity"
        ),
        CheckConstraint("redeemed BETWEEN 0 AND capacity"),
        CheckConstraint("value>0 AND (kind='fixed' OR (kind='percent' AND value<100))"),
        CheckConstraint("state IN ('draft','active','paused','archived')"),
    )
    id: Mapped[UUID] = mapped_column(primary_key=True, default=uuid4)
    name: Mapped[str]
    en: Mapped[str]
    ne: Mapped[str]
    code: Mapped[str] = mapped_column(unique=True)
    state: Mapped[str] = mapped_column(default="draft")
    starts: Mapped[datetime] = mapped_column(DateTime(timezone=True))
    ends: Mapped[datetime] = mapped_column(DateTime(timezone=True))
    kind: Mapped[str]
    value: Mapped[int]
    redeemed: Mapped[int] = mapped_column(default=0)
    capacity: Mapped[int]
    per_user: Mapped[int]
    product: Mapped[str]
    version: Mapped[int]
    revision: Mapped[UUID] = mapped_column(default=uuid4)


class Promotion(Base):
    __tablename__ = "promotion_quotes"
    __table_args__ = (
        CheckConstraint("original > discount AND discount>0 AND payable=original-discount"),
    )
    order_id: Mapped[UUID] = mapped_column(
        ForeignKey("payment_orders.id", ondelete="CASCADE"), primary_key=True
    )
    campaign: Mapped[UUID] = mapped_column(ForeignKey("campaigns.id"), index=True)
    code: Mapped[str]
    revision: Mapped[UUID]
    policy: Mapped[int]
    original: Mapped[int]
    discount: Mapped[int]
    payable: Mapped[int]


class Ticket(Base):
    __tablename__ = "support_tickets"
    __table_args__ = (CheckConstraint("state in ('open','in_progress','resolved','closed')"),)
    id: Mapped[UUID] = mapped_column(primary_key=True, default=uuid4)
    owner: Mapped[UUID] = mapped_column(account(), index=True)
    subject: Mapped[str]
    category: Mapped[str]
    state: Mapped[str] = mapped_column(default="open")
    created: Mapped[datetime] = mapped_column(DateTime(timezone=True))
    updated: Mapped[datetime] = mapped_column(DateTime(timezone=True))
    resolved: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    sequence: Mapped[int]


class Entry(Base):
    """One history row also represents one recipient notice for a staff update."""

    __tablename__ = "support_entries"
    __table_args__ = (UniqueConstraint("ticket", "sequence"),)
    id: Mapped[UUID] = mapped_column(primary_key=True, default=uuid4)
    ticket: Mapped[UUID] = mapped_column(
        ForeignKey("support_tickets.id", ondelete="CASCADE"), index=True
    )
    sequence: Mapped[int]
    staff: Mapped[bool]
    message: Mapped[str]
    state: Mapped[str]
    at: Mapped[datetime] = mapped_column(DateTime(timezone=True))
    seen: Mapped[bool] = mapped_column(default=False)
