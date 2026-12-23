"""Account-scoped inventory and isolated, synthetic-only membership changes."""

from typing import Annotated, Literal
from uuid import UUID

from fastapi import APIRouter, Depends, HTTPException, Request
from pydantic import BaseModel, ConfigDict, Field
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.api.v1.milan import _local_request
from app.core.clock import Clock
from app.core.config import Settings
from app.core.dependencies import get_clock, get_db, get_settings
from app.core.permissions import Permission, require_permission
from app.db.models import AuditLog, Subscription, User
from app.services.entitlements import (
    VERSION,
    catalogue,
    change,
    mode,
    purchased,
    require_feature,
    status,
    utc,
)

router = APIRouter()
Owner = Annotated[User, Depends(require_permission(Permission.ACCOUNT_SELF))]
Admin = Annotated[User, Depends(require_permission(Permission.ADMIN_USERS_MANAGE))]
Database = Annotated[Session, Depends(get_db)]
Config = Annotated[Settings, Depends(get_settings)]
Time = Annotated[Clock, Depends(get_clock)]


class Choice(BaseModel):
    model_config = ConfigDict(extra="forbid")
    plan: Literal["free", "plus"]
    revision: UUID | None


class Grant(BaseModel):
    model_config = ConfigDict(extra="forbid")
    days: int | None = Field(strict=True, ge=1, le=30)
    revision: UUID | None


def synthetic(http: Request, db: Session, settings: Settings, user: User) -> bool:
    return (
        _local_request(http)
        and mode(db, settings) == "synthetic"
        and user.email.endswith("@example.com")
    )


def summary(
    user: User, http: Request, db: Session, settings: Settings, clock: Clock
) -> dict[str, object]:
    access = mode(db, settings)
    row = db.get(Subscription, user.id) if access == "synthetic" else None
    state = status(row, clock.now())
    billing = settings.BILLING_SANDBOX and access == "synthetic"
    paid = billing and purchased(db, row)
    return dict(
        billing=billing and synthetic(http, db, settings, user),
        purchased=paid,
        account=user.id,
        mode=access,
        mutable=synthetic(http, db, settings, user) and not billing,
        plan="plus" if state == "active" else "free",
        status=state,
        version=VERSION,
        revision=row.revision if row else None,
        start=utc(row.activated_at) if row else None,
        end=utc(row.ended_at or row.valid_until) if row else None,
        plans=catalogue(settings),
    )


@router.get("/subscription")
def membership(
    user: Owner, http: Request, db: Database, settings: Config, clock: Time
) -> dict[str, object]:
    return summary(user, http, db, settings, clock)


@router.get("/subscription/reports")
def report_access(
    user: Annotated[User, Depends(require_permission(Permission.CHART_READ_OWN))],
    db: Database,
    settings: Config,
    clock: Time,
) -> dict[str, bool]:
    require_feature(db, settings, user.id, "reports", clock.now())
    return {"allowed": True}


@router.post("/subscription")
def choose(
    choice: Choice, user: Owner, http: Request, db: Database, settings: Config, clock: Time
) -> dict[str, object]:
    if settings.BILLING_SANDBOX or not synthetic(http, db, settings, user):
        raise HTTPException(403, "Demonstration unavailable")
    change(
        db,
        user,
        user.id,
        choice.revision,
        30 if choice.plan == "plus" else None,
        clock.now(),
        administrative=False,
    )
    return summary(user, http, db, settings, clock)


@router.get("/admin/subscriptions/{account}")
def lookup(
    account: UUID, admin: Admin, http: Request, db: Database, settings: Config, clock: Time
) -> dict[str, object]:
    target = db.get(User, account)
    if not target or not target.is_active or target.deleted_at:
        raise HTTPException(404, "Account unavailable")
    result = summary(target, http, db, settings, clock)
    result["mutable"] = (
        synthetic(http, db, settings, target)
        and synthetic(http, db, settings, admin)
        and not (result["purchased"] and result["status"] == "active")
    )
    events = db.scalars(
        select(AuditLog)
        .where(
            AuditLog.target_type == "user",
            AuditLog.target_id == str(account),
            AuditLog.action.like("subscription:%"),
        )
        .order_by(AuditLog.created_at.desc())
        .limit(10)
    )
    result["events"] = [
        dict(
            action=e.action.split(":")[-1],
            actor=e.actor_id,
            at=utc(e.created_at),
            days=e.event_metadata.get("days"),
        )
        for e in events
    ]
    return result


@router.post("/admin/subscriptions/{account}")
def assign(
    account: UUID,
    grant: Grant,
    admin: Admin,
    http: Request,
    db: Database,
    settings: Config,
    clock: Time,
) -> dict[str, object]:
    if not synthetic(http, db, settings, admin):
        raise HTTPException(403, "Demonstration unavailable")
    change(
        db,
        admin,
        account,
        grant.revision,
        grant.days,
        clock.now(),
        administrative=True,
        billing=settings.BILLING_SANDBOX,
    )
    return lookup(account, admin, http, db, settings, clock)
