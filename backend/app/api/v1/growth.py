"""Isolated synthetic customer and support operations."""

from typing import Annotated, Any, Literal
from uuid import UUID, uuid4

from fastapi import APIRouter, Depends, HTTPException, Request
from pydantic import AwareDatetime, BaseModel, ConfigDict, Field
from sqlalchemy import func, select, update
from sqlalchemy.exc import IntegrityError

from app.api.v1.milan import _local_request
from app.api.v1.subscriptions import Admin, Config, Database, Owner, Time
from app.core.dependencies import get_rate_limiter
from app.core.permissions import Permission, UserRole, has_permission, require_permission
from app.core.rate_limit import InMemoryRateLimiter
from app.db.models import User
from app.db.models.growth import Campaign, Entry, Ticket
from app.services import analytics, growth
from app.services.account_locks import lock_administration, lock_user
from app.services.audit_service import log_action
from app.services.entitlements import VERSION
from app.services.marketplace import require


def guard(
    http: Request,
    user: Owner,
    db: Database,
    settings: Config,
    limiter: Annotated[InMemoryRateLimiter, Depends(get_rate_limiter)],
) -> None:
    require(_local_request(http) and growth.enabled(db, settings), 404)
    require(
        limiter.check_rate_limit(
            f"growth:{http.method}:{user.id}", 30 if http.method == "POST" else 120, 60
        )[0],
        429,
    )
    lock_administration(db)
    current = lock_user(db, user.id)
    require(
        current
        and current.is_active
        and current.deleted_at is None
        and current.email.endswith("@example.com")
        and (
            current.role == UserRole.USER
            or (
                current.role == UserRole.ADMIN
                and has_permission(current.role, Permission.ADMIN_USERS_MANAGE)
            )
        ),
        403,
    )


router = APIRouter(prefix="/growth", dependencies=[Depends(guard)])


class Input(BaseModel):
    model_config = ConfigDict(extra="forbid", str_strip_whitespace=True)


class Policy(Input):
    name: str = Field(min_length=1, max_length=80)
    code: str = Field(pattern=growth.CODE)
    en: str = Field(min_length=1, max_length=320)
    ne: str = Field(min_length=1, max_length=320)
    starts: AwareDatetime
    ends: AwareDatetime
    product: Literal["plus"]
    version: Literal[1]
    kind: Literal["fixed", "percent"]
    value: int = Field(strict=True, gt=0, le=99999999)
    capacity: int = Field(strict=True, gt=0, le=100000)
    per_user: int = Field(strict=True, gt=0, le=100000)


class Publish(Input):
    revision: UUID
    state: Literal["active", "paused", "archived"]


@router.post("/campaigns")
def create(
    body: Policy, user: Admin, db: Database, settings: Config, clock: Time
) -> dict[str, UUID]:
    require(
        body.starts < body.ends
        and body.ends > clock.now()
        and body.per_user <= body.capacity
        and body.version == VERSION,
        422,
    )
    growth.savings(settings.PLUS_DEMO_NPR * 100, body.kind, body.value)
    item = Campaign(id=uuid4(), **body.model_dump())
    db.add(item)
    try:
        log_action(
            db, "growth:campaign", user.id, "campaign", str(item.id), metadata={"after": "draft"}
        )
        db.commit()
    except IntegrityError:
        db.rollback()
        raise HTTPException(409, "Unavailable") from None
    return {"id": item.id}


@router.post("/campaigns/{key}")
def publish(key: UUID, body: Publish, user: Admin, db: Database, clock: Time) -> None:
    c = db.get(Campaign, key, with_for_update=True)
    require(c, 404)
    assert c
    prior = growth.state(c, clock.now())
    require(
        c.revision == body.revision
        and prior != "archived"
        and (
            body.state == "archived"
            or body.state == "active"
            and prior in ("paused", "draft")
            or body.state == "paused"
            and prior == "active"
        )
    )
    c.state, c.revision = body.state, uuid4()
    log_action(
        db,
        "growth:campaign",
        user.id,
        "campaign",
        str(key),
        metadata={"before": prior, "after": c.state},
    )
    db.commit()


@router.get("")
def workspace(user: Owner, db: Database, settings: Config, clock: Time) -> dict[str, Any]:
    admin = user.role == UserRole.ADMIN
    now = clock.now()
    result: dict[str, Any] = {"campaigns": []}
    for c in db.scalars(select(Campaign).order_by(Campaign.ends.desc())):
        if not admin and not growth.available(db, c, user.id, now):
            continue
        try:
            discount = growth.savings(settings.PLUS_DEMO_NPR * 100, c.kind, c.value)
        except HTTPException:
            if not admin:
                continue
            discount = None
        result["campaigns"].append(
            dict(
                **Policy.model_validate(c, from_attributes=True).model_dump(),
                state=growth.state(c, now),
                id=c.id,
                revision=c.revision,
                discount=discount,
                **({"redeemed": c.redeemed} if admin else {}),
            )
        )
    if not admin:
        result.update(**growth.history(db, user.id), code=growth.invitation(db, user.id))
        result["notices"] = [
            dict(ticket=e.ticket, at=e.at, state=e.state, id=e.id)
            for e in db.scalars(
                select(Entry)
                .join(Ticket)
                .where(Ticket.owner == user.id, Entry.staff, ~Entry.seen)
                .order_by(Entry.at.desc())
            )
        ]
    db.commit()
    return result


@router.post("/quote")
def quote(
    body: growth.QuoteRequest, user: Owner, db: Database, settings: Config, clock: Time
) -> dict[str, Any]:
    require(user.role == UserRole.USER, 403)
    return growth.price(db, settings, user.id, clock, body)


@router.get("/report")
def metrics(
    user: Annotated[User, Depends(require_permission(Permission.ADMIN_METRICS_READ))],
    db: Database,
    clock: Time,
    days: int = 30,
) -> dict[str, Any]:
    result = growth.report(db, analytics.window(clock.now(), days))
    log_action(db, "growth:report", user.id)
    db.commit()
    return result


Category = Literal["account", "billing", "marketplace", "technical", "feedback"]
State = Literal["open", "in_progress", "resolved", "closed"]


class New(Input):
    subject: str = Field(min_length=1, max_length=100)
    category: Category
    message: str = Field(min_length=1, max_length=2000)


class Reply(Input):
    sequence: int = Field(strict=True, ge=1)
    message: str = Field(default="", max_length=2000)
    state: State | None = None


def summary(t: Ticket) -> dict[str, Any]:
    return dict(
        id=t.id,
        subject=t.subject,
        category=t.category,
        created=t.created,
        updated=t.updated,
        state=t.state,
        sequence=t.sequence,
    )


@router.get("/tickets")
def queue(
    user: Owner,
    db: Database,
    state: State | None = None,
    category: Category | None = None,
    key: UUID | None = None,
    offset: int = 0,
) -> dict[str, Any]:
    stmt = select(Ticket)
    if user.role != UserRole.ADMIN:
        stmt = stmt.where(Ticket.owner == user.id)
    if state:
        stmt = stmt.where(Ticket.state == state)
    if category:
        stmt = stmt.where(Ticket.category == category)
    if key:
        stmt = stmt.where(Ticket.id == key)
    count = db.scalar(select(func.count()).select_from(stmt.subquery()))
    items = db.scalars(
        stmt.order_by(Ticket.updated.desc(), Ticket.id).offset(max(0, offset)).limit(25)
    )
    return dict(count=count, items=[summary(t) for t in items])


def lookup(db: Database, user: User, key: UUID) -> Ticket:
    stmt = select(Ticket).where(Ticket.id == key)
    if user.role != UserRole.ADMIN:
        stmt = stmt.where(Ticket.owner == user.id)
    item = db.scalar(stmt.with_for_update())
    require(item, 404)
    assert item
    return item


@router.get("/tickets/{key}")
def detail(key: UUID, user: Owner, db: Database) -> dict[str, Any]:
    t = lookup(db, user, key)
    entries = db.scalars(select(Entry).where(Entry.ticket == key).order_by(Entry.sequence))
    result = dict(
        **summary(t),
        entries=[dict(staff=e.staff, state=e.state, message=e.message, at=e.at) for e in entries],
    )
    if user.role == UserRole.ADMIN:
        log_action(db, "growth:read", user.id, "ticket", str(key))
        db.commit()
    return result


@router.post("/tickets/{key}/seen")
def acknowledge(key: UUID, user: Owner, db: Database, sequence: int) -> None:
    require(user.role == UserRole.USER, 403)
    lookup(db, user, key)
    db.execute(
        update(Entry)
        .where(Entry.ticket == key, Entry.staff, Entry.sequence <= sequence)
        .values(seen=True)
    )
    db.commit()


def record(db: Database, user: User, t: Ticket, message: str, before: str) -> dict[str, UUID]:
    t.sequence += 1
    db.flush()
    db.add(
        Entry(
            ticket=t.id,
            staff=user.role == UserRole.ADMIN,
            message=message,
            state=t.state,
            at=t.updated,
            sequence=t.sequence,
        )
    )
    log_action(
        db,
        "growth:ticket",
        user.id,
        "ticket",
        str(t.id),
        metadata={"before": before, "after": t.state},
    )
    db.commit()
    return {"id": t.id}


@router.post("/tickets")
def open_ticket(body: New, user: Owner, db: Database, clock: Time) -> dict[str, UUID]:
    require(user.role == UserRole.USER, 403)
    now = clock.now()
    t = Ticket(
        owner=user.id,
        subject=body.subject,
        category=body.category,
        created=now,
        updated=now,
        state="open",
        sequence=0,
    )
    db.add(t)
    return record(db, user, t, body.message, "")


@router.post("/tickets/{key}")
def reply(key: UUID, body: Reply, user: Owner, db: Database, clock: Time) -> dict[str, UUID]:
    t = lookup(db, user, key)
    before = t.state
    require(t.sequence == body.sequence and before != "closed")
    if user.role == UserRole.ADMIN:
        after = body.state or before
        require(body.message or after != before, 422)
        require(
            after == before
            or after
            in {
                "open": ["in_progress", "resolved"],
                "in_progress": ["resolved"],
                "resolved": ["closed"],
            }[before]
        )
    else:
        require(body.message and body.state is None, 422)
        after = "open" if before == "resolved" else before
    t.updated = clock.now()
    if after == "resolved" and t.resolved is None:
        t.resolved = t.updated
    t.state = after
    return record(db, user, t, body.message, before)
