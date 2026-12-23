"""Authenticated, loopback-only sandbox operations and administrative reconciliation."""

from typing import Annotated, Any, Literal
from uuid import UUID

from fastapi import APIRouter, Depends, HTTPException, Request
from pydantic import BaseModel, ConfigDict, Field
from sqlalchemy import func, select

from app.api.v1.subscriptions import Admin, Config, Database, Owner, Time, synthetic
from app.core.dependencies import get_rate_limiter
from app.core.rate_limit import InMemoryRateLimiter
from app.db.models import Order, PaymentEvent
from app.services import billing, growth
from app.services.payment_providers import providers

Provider = Literal["esewa", "khalti", "mock"]
State = Literal[
    "initiated", "pending", "delivered", "failed", "cancelled", "expired", "review", "refunded"
]


def guard(
    http: Request,
    user: Owner,
    db: Database,
    settings: Config,
    limiter: Annotated[InMemoryRateLimiter, Depends(get_rate_limiter)],
) -> None:
    if not providers(settings) or not synthetic(http, db, settings, user):
        raise HTTPException(404, "Unavailable")
    if http.method == "POST" and not limiter.check_rate_limit(f"billing:{user.id}", 30, 60)[0]:
        raise HTTPException(429, "Try later")


router = APIRouter(dependencies=[Depends(guard)])


class Start(BaseModel):
    model_config = ConfigDict(extra="forbid")
    promotion: growth.Applied | None = None
    request_id: UUID
    expected_npr: int | None = Field(default=None, strict=True, ge=1)
    provider: Provider
    scenario: (
        Literal["completed", "pending", "failed", "cancelled", "expired", "refunded"] | None
    ) = None


class Return(BaseModel):
    model_config = ConfigDict(extra="forbid")
    data: str | None = Field(None, max_length=4096)
    pidx: str | None = Field(None, max_length=100)


@router.post("/billing")
def start(body: Start, user: Owner, db: Database, settings: Config, clock: Time) -> dict[str, Any]:
    if body.expected_npr is not None and body.expected_npr != settings.PLUS_DEMO_NPR:
        raise HTTPException(409, "Quote changed")
    order, checkout = billing.begin(
        db, settings, clock, user.id, body.request_id, body.provider, body.scenario, body.promotion
    )
    return {
        "order": billing.describe(db, order, growth_demo=settings.GROWTH_DEMO),
        "checkout": checkout,
    }


@router.post("/billing/{order_id}/verify")
def verify(
    order_id: UUID, body: Return, user: Owner, db: Database, settings: Config, clock: Time
) -> dict[str, Any]:
    order = billing.verify(db, settings, clock, user.id, order_id, data=body.data, pidx=body.pidx)
    return billing.describe(db, order, growth_demo=settings.GROWTH_DEMO)


@router.get("/billing")
def history(user: Owner, db: Database, settings: Config, offset: int = 0) -> dict[str, Any]:
    rows = db.scalars(
        select(Order)
        .where(Order.account_id == user.id)
        .order_by(Order.created_at.desc(), Order.id)
        .limit(21)
        .offset(max(offset, 0))
    ).all()
    return {
        "orders": [billing.describe(db, o, growth_demo=settings.GROWTH_DEMO) for o in rows[:20]],
        "more": len(rows) > 20,
        "providers": list(providers(settings)),
    }


@router.get("/admin/billing")
def transactions(
    admin: Admin,
    db: Database,
    settings: Config,
    provider: Provider | None = None,
    state: State | None = None,
    offset: int = 0,
) -> dict[str, Any]:
    filters = []
    if provider:
        filters.append(Order.provider == provider)
    if state:
        filters.append(Order.state == state)
    rows = db.scalars(
        select(Order)
        .where(*filters)
        .order_by(Order.created_at.desc(), Order.id)
        .limit(21)
        .offset(max(offset, 0))
    ).all()
    total = db.scalar(
        select(func.sum(Order.amount)).where(*filters, Order.verified_at.is_not(None))
    )
    return {
        "orders": [
            billing.describe(db, o, admin=True, growth_demo=settings.GROWTH_DEMO) for o in rows[:20]
        ],
        "more": len(rows) > 20,
        "total": total or 0,
    }


@router.post("/admin/billing/{order_id}/{action}")
def reconcile(
    order_id: UUID,
    action: Literal["check", "refund-review"],
    admin: Admin,
    db: Database,
    settings: Config,
    clock: Time,
) -> dict[str, Any]:
    if action == "check":
        order = billing.verify(db, settings, clock, admin.id, order_id, admin=True)
    else:
        order = billing.get(db, order_id, None, locked=True)
        if not order.verified_at:
            raise HTTPException(409, "No verified payment")
        if not order.review:
            order.review = "refund_requested"
            billing.event(db, order, admin.id, "refund_requested", clock.now())
            db.commit()
    return billing.describe(db, order, admin=True, growth_demo=settings.GROWTH_DEMO)


@router.get("/admin/billing/{order_id}")
def detail(order_id: UUID, admin: Admin, db: Database, settings: Config) -> dict[str, Any]:
    order = billing.get(db, order_id, None)
    events = db.scalars(
        select(PaymentEvent)
        .where(PaymentEvent.order_id == order_id)
        .order_by(PaymentEvent.at.desc())
        .limit(30)
    )
    return {
        **billing.describe(db, order, admin=True, growth_demo=settings.GROWTH_DEMO),
        "events": [{"kind": e.kind, "at": e.at} for e in events],
    }
