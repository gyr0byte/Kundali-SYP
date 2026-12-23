"""Versioned catalogue and server decisions, independent of account permissions."""

from datetime import UTC, datetime, timedelta
from typing import Literal
from uuid import UUID, uuid4

from fastapi import HTTPException
from sqlalchemy import select, text
from sqlalchemy.orm import Session

from app.core.config import Settings
from app.db.models import AuditLog, Period, Subscription, User
from app.knowledge import tier1_scope
from app.services.unified import unified

VERSION = 1
CORE = ("natal", "dasha", "d9_d10", "exports", "milan", "daily", "assistant", "alerts")
EXTRA = ("reports", "calendar", "divisions", "formations", "context")
Feature = Literal["reports", "calendar", "divisions", "formations", "context"]
Mode = Literal["academic", "synthetic", "standard"]


def catalogue(settings: Settings) -> list[dict[str, object]]:
    return [
        dict(plan="free", npr=0, features=CORE, planned=False),
        dict(plan="plus", npr=settings.PLUS_DEMO_NPR, features=CORE + EXTRA, planned=False),
        dict(plan="professional", npr=settings.PROFESSIONAL_DEMO_NPR, features=(), planned=True),
    ]


def mode(db: Session, settings: Settings) -> Mode:
    if settings.UNIFIED_V2_DEMO:
        return "synthetic" if unified(db, settings) else "standard"
    if settings.ENVIRONMENT not in ("dev", "test"):
        return "standard"
    if settings.GROWTH_DEMO and (
        settings.ENVIRONMENT != "test" or db.get_bind().dialect.name != "postgresql"
    ):
        return "standard"
    if settings.ENVIRONMENT == "test" and settings.DATABASE_URL == "sqlite:///:memory:":
        return "synthetic" if settings.SUBSCRIPTION_DEMO else "academic"
    if settings.SUBSCRIPTION_DEMO:
        name = "kundali_test_v2g" if settings.BILLING_SANDBOX else "kundali_test_v2f"
        if settings.GROWTH_DEMO:
            if not settings.BILLING_SANDBOX or settings.ANALYTICS_DEMO or settings.MARKETPLACE_DEMO:
                return "standard"
            if (
                db.get_bind().engine.url.host != "127.0.0.1"
                or db.get_bind().engine.url.database != "kundali_test_v2j"
            ):
                return "standard"
            if db.scalar(text("select current_user='kundali_dev_app'")) is not True:
                return "standard"
            name = "kundali_test_v2j"
        url = db.get_bind().engine.url
        if (
            settings.ENVIRONMENT == "test"
            and url.host == "127.0.0.1"
            and url.database == name
            and db.scalar(
                text("SELECT current_database()=:name AND inet_server_addr()=inet '127.0.0.1'"),
                {"name": name},
            )
            is True
        ):
            return "synthetic"
        return "standard"
    scope = tier1_scope.demo_database.get()
    if scope and scope.name == "kundali_tier1_unified" and tier1_scope.enabled(db):
        return "academic"
    return "standard"


def utc(value: datetime) -> datetime:
    # SQLite unit fixtures return naive UTC.
    return value.astimezone(UTC) if value.tzinfo else value.replace(tzinfo=UTC)


def status(row: Subscription | None, now: datetime) -> str:
    if row is None:
        return "free"
    if row.ended_at is not None:
        return "cancelled"
    if now >= utc(row.valid_until):
        return "expired"
    return "active" if now >= utc(row.activated_at) else "pending"


def require_feature(
    db: Session, settings: Settings, account: UUID, feature: Feature, now: datetime
) -> None:
    access = mode(db, settings)
    if access == "academic":
        return
    if access == "synthetic":
        row = db.get(Subscription, account)
        if (
            row
            and row.plan == "plus"
            and row.version == VERSION
            and status(row, now) == "active"
            and feature in EXTRA
        ):
            return
    raise HTTPException(
        403, {"code": "plus_required", "feature": feature}, headers={"Cache-Control": "no-store"}
    )


def purchased(db: Session, row: Subscription | None) -> bool:
    return (
        row is not None
        and db.scalar(select(Period.order_id).where(Period.receipt == row.revision)) is not None
    )


def change(
    db: Session,
    actor: User,
    target: UUID,
    expected: UUID | None,
    days: int | None,
    now: datetime,
    *,
    administrative: bool,
    billing: bool = False,
) -> None:
    # Serialize even the first grant, when there is no subscription to lock.
    user = db.scalar(
        select(User)
        .where(User.id == target, User.is_active.is_(True), User.deleted_at.is_(None))
        .with_for_update()
        .execution_options(populate_existing=True)
    )
    if not user or not user.email.endswith("@example.com"):
        raise HTTPException(404, "Synthetic account unavailable")
    row = db.get(Subscription, target, populate_existing=True)
    before = status(row, now)
    if billing and before == "active" and purchased(db, row):
        raise HTTPException(409, "Purchased period protected")
    if (
        (row.revision if row else None) != expected
        or before == "pending"
        or (before == "active") == (days is not None)
    ):
        raise HTTPException(409, "Refresh membership")
    revision = uuid4()
    if days is not None:
        if not 1 <= days <= 30:
            raise HTTPException(422, "Invalid duration")
        row = row or Subscription(account_id=target)
        row.plan, row.version = "plus", VERSION
        row.activated_at, row.valid_until, row.ended_at = now, now + timedelta(days=days), None
        db.add(row)
        action = "grant" if administrative else "upgrade"
    else:
        assert row is not None
        row.ended_at = now
        action = "revoke" if administrative else "cancel"
    row.revision = revision
    db.add(
        AuditLog(
            actor_id=actor.id,
            target_type="user",
            target_id=str(target),
            action="subscription:" + action,
            created_at=now,
            event_metadata={
                "previous": before,
                "revision": str(revision),
                "plan": "plus",
                "version": VERSION,
                "days": days,
                "valid_until": utc(row.valid_until).isoformat(),
            },
        )
    )
    db.commit()
