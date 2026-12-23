"""One checkout attempt per quote. Provider I/O occurs outside transactions."""

from datetime import datetime, timedelta
from typing import Any
from uuid import UUID, uuid4

import httpx
from fastapi import HTTPException
from sqlalchemy import select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from app.core.clock import Clock
from app.core.config import Settings
from app.db.models import AuditLog, Order, PaymentEvent, Period, Subscription, User
from app.db.models.growth import Promotion
from app.services import growth
from app.services.entitlements import VERSION, purchased, status, utc
from app.services.payment_providers import Checkout, Esewa, Quote, Result, providers

OPEN = ("initiated", "pending")
ERRORS = (httpx.HTTPError, ValueError, KeyError, TypeError, RecursionError, ArithmeticError)


def event(db: Session, order: Order, actor: UUID, kind: str, now: datetime) -> None:
    db.add(PaymentEvent(order_id=order.id, kind=kind, at=now))
    db.add(
        AuditLog(
            actor_id=actor,
            target_type="payment_order",
            target_id=str(order.id),
            action="billing:" + kind,
            created_at=now,
            event_metadata={"provider": order.provider, "sandbox": True},
        )
    )


def lock(db: Session, account: UUID) -> User:
    user = db.get(User, account, with_for_update=True, populate_existing=True)
    if not user:
        raise HTTPException(404, "Unavailable")
    return user


def eligible(user: User) -> bool:
    return user.is_active and user.deleted_at is None and user.email.endswith("@example.com")


def get(db: Session, order_id: UUID, owner: UUID | None, *, locked: bool = False) -> Order:
    order = db.get(Order, order_id, with_for_update=locked, populate_existing=True)
    if order is None or (owner is not None and order.account_id != owner):
        raise HTTPException(404, "Unavailable")
    return order


def quote(order: Order) -> Quote:
    return Quote(order.id, order.amount, order.scenario)


def begin(
    db: Session,
    settings: Settings,
    clock: Clock,
    account: UUID,
    request_id: UUID,
    provider: str,
    scenario: str | None,
    promotion: growth.Applied | None = None,
) -> tuple[Order, Checkout | None]:
    adapter = providers(settings).get(provider)
    if not adapter or (scenario and provider != "mock") or settings.PLUS_DEMO_NPR <= 0:
        raise HTTPException(422, "Unavailable provider")
    user = lock(db, account)
    if not eligible(user):
        raise HTTPException(403, "Inactive")
    now = clock.now()
    prior = db.scalar(
        select(Order).where(Order.account_id == account, Order.request_id == request_id)
    )
    if promotion and (
        provider != "mock" or not growth.enabled(db, settings) or user.role != "user"
    ):
        raise HTTPException(403, "Unavailable")
    if prior:
        if settings.GROWTH_DEMO:
            old_quote = db.get(Promotion, prior.id)
            if (promotion.model_dump() if promotion else None) != (
                dict(
                    code=old_quote.code,
                    revision=old_quote.revision,
                    policy=old_quote.policy,
                    payable=old_quote.payable,
                )
                if old_quote
                else None
            ):
                raise HTTPException(409, "Quote changed")
        if prior.provider != provider or prior.scenario != scenario:
            raise HTTPException(409, "Conflicting request")
        return prior, None
    row = db.get(Subscription, account, populate_existing=True)
    if status(row, now) in ("active", "pending") and not purchased(db, row):
        raise HTTPException(409, "Grant overlap")
    for old in db.scalars(
        select(Order).where(Order.account_id == account, Order.state.in_(OPEN)).with_for_update()
    ):
        if utc(old.expires_at) > now:
            raise HTTPException(409, "Check existing order")
        old.state = "expired"
        event(db, old, account, "expired", now)
    order = Order(
        id=uuid4(),
        account_id=account,
        request_id=request_id,
        provider=provider,
        scenario=scenario,
        amount=settings.PLUS_DEMO_NPR * 100,
        version=VERSION,
        created_at=now,
        expires_at=now + timedelta(minutes=30),
    )
    if promotion:
        order.plan = "plus"
        growth.price(db, settings, account, clock, promotion, order)
    db.add(order)
    db.flush()
    event(db, order, account, "initiated", now)
    q = quote(order)
    db.commit()
    try:
        checkout = adapter.start(q)
    except ERRORS:
        checkout = None
    user = lock(db, account)
    order = get(db, q.order, account, locked=True)
    if order.state != "initiated":
        return order, None
    if checkout:
        order.reference = checkout.reference
    if checkout and eligible(user) and utc(order.expires_at) > clock.now():
        order.state = "pending"
    else:
        order.state = "review"
        order.review = "initiation"
        checkout = None
    event(db, order, account, order.state, clock.now())
    try:
        db.commit()
    except IntegrityError:
        db.rollback()
        raise HTTPException(409, "Checkout unavailable") from None
    return order, checkout


def apply_result(
    db: Session,
    actor: UUID,
    q: Quote,
    account: UUID,
    result: Result,
    clock: Clock,
    *,
    promoted: bool = False,
) -> Order:
    user = lock(db, account)
    order = get(db, q.order, account, locked=True)
    campaign = growth.settlement_lock(db, order) if promoted else None
    if q.amount != order.amount:
        raise HTTPException(409, "Quote changed")
    now = clock.now()
    if order.state == "refunded" or (order.verified_at and result.state != "refunded"):
        return order
    if result.state == "refunded":
        order.state = "refunded"
        order.review = "refund"
    elif result.state == "completed" and result.transaction:
        try:
            order.transaction = result.transaction
            order.verified_at = now
            db.flush()
        except IntegrityError:
            db.rollback()
            lock(db, account)
            order = get(db, q.order, account, locked=True)
            if order.verified_at or order.state == "refunded":
                return order
            if not db.scalar(
                select(Order.id).where(
                    Order.provider == order.provider, Order.transaction == result.transaction
                )
            ):
                raise
            order.state = "review"
            order.review = "duplicate"
        else:
            event(db, order, actor, "verified", now)
            row = db.get(Subscription, account, populate_existing=True)
            active = status(row, now) == "active"
            if not eligible(user):
                order.review = "inactive"
            elif order.state != "pending" or now >= utc(order.expires_at):
                order.review = "late"
            elif status(row, now) == "pending" or (active and not purchased(db, row)):
                order.review = "grant"
            if order.review:
                order.state = "review"
            else:
                start = utc(row.valid_until) if row and active else now
                end = start + timedelta(days=order.days)
                receipt = uuid4()
                db.add(Period(order_id=order.id, receipt=receipt, starts_at=start, ends_at=end))
                row = row or Subscription(account_id=account)
                if not active:
                    row.activated_at = now
                row.valid_until, row.ended_at = end, None
                row.revision, row.version, row.plan = receipt, order.version, order.plan
                db.add(row)
                order.state = "delivered"
                if campaign:
                    # Keep only an anonymous capacity count after account erasure.
                    campaign.redeemed += 1
    elif order.state in OPEN:
        if result.state in ("cancelled", "failed", "expired"):
            order.state = result.state
        elif now >= utc(order.expires_at):
            order.state = "expired"
        else:
            event(db, order, actor, "unconfirmed" if result.state == "unknown" else "pending", now)
            db.commit()
            return order
    else:
        return order
    event(db, order, actor, order.state, now)
    db.commit()
    return order


def verify(
    db: Session,
    settings: Settings,
    clock: Clock,
    actor: UUID,
    order_id: UUID,
    *,
    admin: bool = False,
    data: str | None = None,
    pidx: str | None = None,
) -> Order:
    owner = None if admin else actor
    order = get(db, order_id, owner)
    adapter = providers(settings).get(order.provider)
    q = quote(order)
    ref = order.reference
    account = order.account_id
    if not adapter:
        raise HTTPException(409, "Provider unavailable")
    if pidx is not None and (order.provider != "khalti" or pidx != ref):
        raise HTTPException(422, "Reference mismatch")
    if data is not None:
        if not isinstance(adapter, Esewa):
            raise HTTPException(422, "Wrong provider")
        try:
            signed = adapter.proof(q, data)
        except ERRORS:
            raise HTTPException(422, "Invalid proof") from None
        order = get(db, order_id, owner, locked=True)
        if order.proof and order.proof != signed:
            raise HTTPException(422, "Reference mismatch")
        order.proof = signed
    if not ref:
        if order.state == "initiated" and utc(order.expires_at) <= clock.now():
            order = get(db, order_id, owner, locked=True)
            if order.state == "initiated":
                order.state, order.review = "review", "initiation"
                event(db, order, actor, "review", clock.now())
                db.commit()
        return order
    proof = order.proof
    if order.verified_at and not admin:
        return order
    db.commit()
    try:
        result = adapter.lookup(q, ref, proof)
    except ERRORS:
        result = Result("unknown")
    return apply_result(db, actor, q, account, result, clock, promoted=settings.GROWTH_DEMO)


def describe(
    db: Session, order: Order, *, admin: bool = False, growth_demo: bool = False
) -> dict[str, Any]:
    period = db.get(Period, order.id)
    item: dict[str, Any] = dict(
        id=order.id,
        plan=order.plan,
        version=order.version,
        provider=order.provider,
        state=order.state,
        amount=order.amount,
        currency=order.currency,
        days=order.days,
        created=utc(order.created_at),
        expires=utc(order.expires_at),
        verified=utc(order.verified_at) if order.verified_at else None,
        review=order.review,
        receipt=period.receipt if period else None,
        start=utc(period.starts_at) if period else None,
        end=utc(period.ends_at) if period else None,
    )
    if growth_demo and (offer := db.get(Promotion, order.id)):
        item.update(
            original=offer.original, discount=offer.discount, code=offer.code, policy=offer.policy
        )
    if admin:
        item.update(
            account=order.account_id, reference=order.reference, transaction=order.transaction
        )
    return item
