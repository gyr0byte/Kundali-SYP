"""Registration attribution, capacity reservations and evidence-backed reporting."""

import secrets
from datetime import datetime
from typing import Any, Literal
from uuid import UUID

from pydantic import BaseModel, ConfigDict, Field
from sqlalchemy import and_, func, or_, select
from sqlalchemy.orm import Session

from app.core.clock import Clock
from app.core.config import Settings
from app.core.permissions import UserRole
from app.db.models import Order, Period, User
from app.db.models.growth import Campaign, Invite, Promotion, Referral
from app.services.analytics import Window
from app.services.entitlements import VERSION, mode, utc
from app.services.marketplace import require, rows

POLICY = 1
CODE = r"^[A-Z0-9-]{4,24}$"


def enabled(db: Session, s: Settings) -> bool:
    return (
        s.GROWTH_DEMO
        and s.ENVIRONMENT == "test"
        and s.SUBSCRIPTION_DEMO
        and s.BILLING_SANDBOX
        and db.get_bind().dialect.name == "postgresql"
        and mode(db, s) == "synthetic"
    )


def attribute(db: Session, user: User, code: str, now: datetime) -> None:
    # Only called before committing a newly inserted user. Unknown codes are silent.
    sender = db.scalar(
        select(User.id)
        .join(Invite, Invite.owner == User.id)
        .where(
            Invite.code == code,
            User.id != user.id,
            User.role == UserRole.USER,
            User.email.endswith("@example.com"),
            User.is_active,
            User.deleted_at.is_(None),
        )
    )
    if sender:
        db.add(Referral(recipient=user.id, sender=sender, registered=now))


def invitation(db: Session, owner: UUID) -> str:
    # Caller holds the account lock.
    row = db.get(Invite, owner)
    if not row:
        row = Invite(owner=owner, code=secrets.token_urlsafe(24))
        db.add(row)
        db.flush()
    return row.code


# A period is inserted atomically with delivery. Renewals never add qualifications.
QUALIFIED = """SELECT r.sender,r.recipient,r.registered,min(o.verified_at) AS qualified
FROM referrals r LEFT JOIN (payment_orders o JOIN payment_periods p ON p.order_id=o.id)
ON o.account_id=r.recipient AND o.provider='mock' AND o.verified_at>=r.registered
GROUP BY r.recipient,r.sender,r.registered"""


def history(db: Session, owner: UUID) -> dict[str, Any]:
    records = rows(
        db,
        "WITH evidence AS ("
        + QUALIFIED
        + """)
 SELECT (registered AT TIME ZONE 'Asia/Kathmandu')::date AS day,
 qualified IS NOT NULL AS paid FROM evidence WHERE sender=:owner ORDER BY registered DESC""",
        owner=owner,
    )
    return dict(
        attributed=db.get(Referral, owner) is not None,
        registered=len(records),
        qualified=sum(r["paid"] for r in records),
        history=records,
    )


class QuoteRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")
    code: str = Field(pattern=CODE)


class Applied(QuoteRequest):
    revision: UUID
    policy: Literal[1]
    payable: int = Field(strict=True, gt=0)


def savings(original: int, kind: str, value: int) -> int:
    require(value > 0 and (kind == "fixed" or (kind == "percent" and value < 100)), 422)
    amount = value if kind == "fixed" else (original * value + 50) // 100
    require(0 < amount < original, 422)
    return amount


def state(c: Campaign, now: datetime) -> str:
    return "expired" if c.state != "archived" and now >= utc(c.ends) else c.state


def available(db: Session, c: Campaign, owner: UUID, now: datetime) -> bool:
    if (
        state(c, now) != "active"
        or now < utc(c.starts)
        or c.version != VERSION
        or c.product != "plus"
    ):
        return False
    reserved, personal = db.execute(
        select(
            func.count().filter(Period.order_id.is_(None)),
            func.count().filter(Order.account_id == owner),
        )
        .select_from(Promotion)
        .join(Order, Order.id == Promotion.order_id)
        .outerjoin(Period, Period.order_id == Order.id)
        .where(
            Promotion.campaign == c.id,
            or_(
                Period.order_id.is_not(None),
                and_(Order.state.in_(("initiated", "pending")), Order.expires_at > now),
            ),
        )
    ).one()
    return reserved + c.redeemed < c.capacity and personal < c.per_user


def price(
    db: Session,
    settings: Settings,
    owner: UUID,
    clock: Clock,
    request: QuoteRequest,
    order: Order | None = None,
) -> dict[str, Any]:
    require(enabled(db, settings), 404)
    c = db.scalar(
        select(Campaign)
        .where(Campaign.code == request.code)
        .with_for_update()
        .execution_options(populate_existing=True)
    )
    now = clock.now()
    require(c and available(db, c, owner, now))
    assert c
    original = settings.PLUS_DEMO_NPR * 100
    discount = savings(original, c.kind, c.value)
    result = dict(
        code=c.code,
        revision=c.revision,
        policy=POLICY,
        original=original,
        discount=discount,
        payable=original - discount,
    )
    if order:
        require(
            isinstance(request, Applied)
            and request.revision == c.revision
            and request.policy == POLICY
            and request.payable == result["payable"]
            and order.provider == "mock"
            and order.plan == "plus"
            and order.version == c.version
        )
        order.amount = original - discount
        order.expires_at = min(order.expires_at, utc(c.ends))
        require(order.expires_at > now)
        db.add(Promotion(order_id=order.id, campaign=c.id, **result))
    return result


def settlement_lock(db: Session, order: Order) -> Campaign | None:
    # Serialize verification across the expiry boundary with new reservations.
    promo = db.get(Promotion, order.id)
    if promo:
        campaign = db.get(Campaign, promo.campaign, with_for_update=True, populate_existing=True)
        require(campaign and order.provider == "mock" and order.amount == promo.payable)
        return campaign
    return None


def personal(db: Session, owner: UUID, settings: Settings) -> dict[str, Any] | None:
    if not enabled(db, settings):
        return None
    return dict(
        **history(db, owner),
        code=db.scalar(select(Invite.code).where(Invite.owner == owner)),
        promotions=rows(
            db,
            """SELECT q.* FROM promotion_quotes q JOIN payment_orders o ON o.id=q.order_id
 WHERE o.account_id=:owner ORDER BY q.order_id""",
            owner=owner,
        ),
        support=rows(
            db,
            """SELECT t.id,t.subject,t.category,t.created,t.updated,
 e.sequence,e.staff,e.state,e.at,e.message,e.seen
 FROM support_tickets t JOIN support_entries e ON t.id=e.ticket
 WHERE t.owner=:owner ORDER BY t.id,e.sequence""",
            owner=owner,
        ),
    )


def report(db: Session, span: Window) -> dict[str, Any]:
    lo, hi = span.bounds()
    metrics = rows(
        db,
        "WITH evidence AS ("
        + QUALIFIED
        + """), offers AS (
 SELECT o.created_at,o.verified_at,o.review,o.state,q.discount,p.receipt
 FROM promotion_quotes q JOIN payment_orders o ON o.id=q.order_id
 LEFT JOIN payment_periods p ON p.order_id=o.id),
 successful AS (SELECT * FROM offers WHERE receipt IS NOT NULL
 AND verified_at>=:lo AND verified_at<:hi),
 solved AS (SELECT * FROM support_tickets WHERE resolved>=:lo AND resolved<:hi)
 SELECT
 (SELECT count(*) FROM evidence WHERE registered>=:lo AND registered<:hi) registrations,
 (SELECT count(*) FROM evidence WHERE qualified>=:lo AND qualified<:hi) qualified,
 (SELECT count(*) FROM offers WHERE created_at>=:lo AND created_at<:hi) attempts,
 (SELECT count(*) FROM successful) redemptions,
 (SELECT coalesce(sum(discount),0) FROM successful) savings,
 (SELECT count(*) FROM offers WHERE review='refund_requested') refund_review,
 (SELECT count(*) FROM offers WHERE state='refunded') refunded,
 (SELECT count(*) FROM support_tickets WHERE created>=:lo AND created<:hi) tickets,
 (SELECT count(*) FROM solved) resolved,
 (SELECT round(avg(extract(epoch FROM resolved-created)),1) FROM solved) seconds,
 (SELECT count(*) FROM support_tickets WHERE state IN ('open','in_progress')) outstanding""",
        lo=lo,
        hi=hi,
    )[0]
    return dict(span=span, metrics=metrics)
