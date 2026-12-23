"""Authenticated loopback demonstration. No provider, checkout or editorial operations."""

from base64 import b64encode
from datetime import UTC, timedelta
from pathlib import Path
from typing import Literal
from uuid import UUID, uuid4
from zoneinfo import ZoneInfo

from fastapi import APIRouter, Depends, HTTPException, Request
from pydantic import AwareDatetime, BaseModel, ConfigDict, Field
from sqlalchemy import text
from sqlalchemy.exc import IntegrityError

from app.api.v1.milan import _local_request
from app.api.v1.subscriptions import Config, Database, Owner, Time
from app.calc.bikram_sambat import CalendarDateError, ad_to_bs
from app.core.permissions import UserRole
from app.services import marketplace as m
from app.services.account_locks import lock_administration, lock_user
from app.services.marketplace import Row, audit, require, rows
from app.services.unified import unified


def guard(http: Request, user: Owner, db: Database, settings: Config, clock: Time) -> None:
    url = db.get_bind().engine.url
    require(
        settings.ENVIRONMENT == "test"
        and settings.MARKETPLACE_DEMO
        and _local_request(http)
        and url.host == "127.0.0.1"
        and m.installed(db)
        and (
            unified(db, settings)
            if settings.UNIFIED_V2_DEMO
            else db.scalar(
                text("""SELECT current_database()='kundali_test_v2h'
            AND inet_server_addr()=inet '127.0.0.1'""")
            )
        ),
        404,
    )
    lock_administration(db)
    role = user.role
    current = lock_user(db, user.id)
    require(
        current
        and current.role == role
        and current.is_active
        and not current.deleted_at
        and current.email.endswith("@example.com"),
        403,
    )
    if role == UserRole.ASTROLOGER:
        require(m.eligible(db, user.id), 403)
    m.expire(db, clock.now())


router = APIRouter(prefix="/marketplace", dependencies=[Depends(guard)])


class Input(BaseModel):
    model_config = ConfigDict(extra="forbid")


class Profile(Input):
    name: Literal["Tara", "Kiran", "Usha", "Ravi", "Asha", "Indu", "Arun", "Nisha"]
    bio: Literal["study", "dialogue", "intro"]
    languages: Literal["en", "ne", "both"]
    photo: bool = False
    revision: UUID | None


class Service(Input):
    id: UUID | None
    revision: UUID
    topic: Literal["kundali", "milan", "career", "dasha"]
    minutes: int = Field(strict=True, ge=10, le=180)
    paisa: int = Field(strict=True, ge=0, le=10000000)
    enabled: bool


class Decision(Input):
    practitioner: UUID
    revision: UUID
    action: Literal["pending", "approved", "rejected", "unpublished"]


class Slot(Input):
    service: UUID
    revision: UUID
    starts: AwareDatetime


class Booking(Input):
    slot: UUID
    revision: UUID
    request_id: UUID
    snapshot: UUID | None = None


class Action(Input):
    action: Literal["confirmed", "declined", "cancelled", "completed", "revoke"]


def finish(db: Database) -> Row:
    try:
        db.commit()
    except IntegrityError:
        db.rollback()
        raise HTTPException(409, "Unavailable") from None
    return {"ok": True}


def portrait(db: Database, who: UUID) -> str | None:
    if db.get_bind().engine.url.database == "kundali_test_v2k":
        return None
    # Operator-provisioned synthetic JPEG only. Never fetch a user-supplied URL.
    path = Path("D:/DevCache/Kundali/v2h/portraits") / f"{who}.jpg"
    if path.is_file() and path.stat().st_size <= 65536:
        return "data:image/jpeg;base64," + b64encode(path.read_bytes()).decode("ascii")
    return None


def listing(db: Database, who: UUID, revision: UUID | None) -> Row:
    found = rows(db, "SELECT * FROM market_listings WHERE practitioner=:who", who=who)
    require((found[0]["revision"] if found else None) == revision)
    return found[0] if found else {}


@router.post("/profile")
def profile(body: Profile, user: Owner, db: Database) -> Row:
    require(user.role == UserRole.ASTROLOGER, 403)
    old = listing(db, user.id, body.revision)
    require(not body.photo or portrait(db, user.id))
    try:
        db.execute(
            text("""INSERT INTO market_listings VALUES
            (:who,:name,:bio,:languages,:photo,:rev,'draft')
            ON CONFLICT(practitioner) DO UPDATE SET name=:name,bio=:bio,languages=:languages,
                photo=:photo,revision=:rev,state='draft'"""),
            dict(**body.model_dump(), who=user.id, rev=uuid4()),
        )
    except IntegrityError:
        raise HTTPException(409, "Name taken") from None
    audit(db, user.id, user.id, "profile", old.get("state", ""), "draft", "listing")
    return finish(db)


@router.post("/service")
def service(body: Service, user: Owner, db: Database, clock: Time) -> Row:
    require(user.role == UserRole.ASTROLOGER, 403)
    old = listing(db, user.id, body.revision)
    params = body.model_dump()
    params.update(who=user.id, rev=uuid4(), id=body.id or uuid4())
    if body.id:
        prior = rows(
            db, "SELECT * FROM market_services WHERE id=:id AND practitioner=:who", **params
        )
        require(prior, 404)
        if prior[0]["minutes"] != body.minutes or not body.enabled:
            # Reserved appointments retain their quote and time. Retire obsolete open slots.
            db.execute(
                text("""UPDATE market_slots SET withdrawn=true WHERE service=:id
                AND starts>:now AND NOT EXISTS (SELECT FROM appointments a
                    WHERE a.slot=market_slots.id AND a.state IN ('requested','confirmed'))"""),
                dict(**params, now=clock.now()),
            )
    db.execute(
        text("""INSERT INTO market_services VALUES (:id,:who,:topic,:minutes,:paisa,:enabled)
        ON CONFLICT(id) DO UPDATE SET topic=:topic,minutes=:minutes,
            paisa=:paisa,enabled=:enabled"""),
        params,
    )
    db.execute(
        text("""UPDATE market_listings SET revision=:rev,state='draft'
        WHERE practitioner=:who"""),
        params,
    )
    audit(db, user.id, params["id"], "service", old["state"], "draft", "service")
    return finish(db)


@router.post("/review")
def review(body: Decision, user: Owner, db: Database) -> Row:
    who = body.practitioner
    if body.action == "pending":
        require(user.role == UserRole.ASTROLOGER and user.id == who, 403)
    else:
        require(user.role == UserRole.ADMIN, 403)
    old = listing(db, who, body.revision)
    allowed = {
        "pending": ("draft", "rejected", "unpublished"),
        "approved": ("pending",),
        "rejected": ("pending",),
        "unpublished": ("approved",),
    }
    require(old["state"] in allowed[body.action])
    if body.action in ("pending", "approved"):
        require(
            m.eligible(db, who)
            and db.scalar(
                text("""SELECT 1 FROM market_services
            WHERE practitioner=:who AND enabled LIMIT 1"""),
                {"who": who},
            )
        )
    db.execute(
        text("""UPDATE market_listings SET state=:action, revision=:rev
        WHERE practitioner=:practitioner"""),
        dict(**body.model_dump(), rev=uuid4()),
    )
    audit(db, user.id, who, body.action, old["state"], body.action, "listing")
    return finish(db)


@router.post("/slots")
def create_slot(body: Slot, user: Owner, db: Database, clock: Time) -> Row:
    require(user.role == UserRole.ASTROLOGER, 403)
    require(listing(db, user.id, body.revision)["state"] == "approved")
    now = clock.now()
    starts = body.starts.astimezone(UTC)
    require(now < starts <= now + timedelta(days=90))
    minutes = db.scalar(
        text("""SELECT minutes FROM market_services
        WHERE id=:id AND practitioner=:who AND enabled"""),
        dict(id=body.service, who=user.id),
    )
    require(minutes, 404)
    key = uuid4()
    try:
        db.execute(
            text("""INSERT INTO market_slots(id,practitioner,service,starts,ends)
            VALUES (:key,:who,:service,:starts,:ends)"""),
            dict(
                key=key,
                who=user.id,
                service=body.service,
                starts=starts,
                ends=starts + timedelta(minutes=minutes),
            ),
        )
    except IntegrityError:
        raise HTTPException(409, "Overlap") from None
    audit(db, user.id, key, "open", "", "available", "slot")
    return finish(db)


@router.post("/slots/{key}/withdraw")
def withdraw(key: UUID, user: Owner, db: Database, clock: Time) -> Row:
    require(user.role == UserRole.ASTROLOGER, 403)
    require(
        db.scalar(
            text("""UPDATE market_slots SET withdrawn=true WHERE id=:key
        AND practitioner=:who AND starts>:now AND NOT withdrawn AND NOT EXISTS
        (SELECT FROM appointments WHERE slot=:key AND state IN ('requested','confirmed'))
        RETURNING id"""),
            dict(key=key, who=user.id, now=clock.now()),
        )
    )
    audit(db, user.id, key, "withdraw", "available", "withdrawn", "slot")
    return finish(db)


@router.post("/appointments")
def book(body: Booking, user: Owner, db: Database, clock: Time, settings: Config) -> Row:
    require(user.role == UserRole.USER, 403)
    key = m.reserve(
        db, user.id, body.slot, body.revision, body.request_id, body.snapshot, settings, clock.now()
    )
    finish(db)
    return {"id": key}


@router.post("/appointments/{key}")
def act(key: UUID, body: Action, user: Owner, db: Database, clock: Time) -> Row:
    found = rows(db, "SELECT * FROM appointments WHERE id=:key FOR UPDATE", key=key)
    require(found, 404)
    m.transition(db, found[0], user.id, user.role == UserRole.ADMIN, body.action, clock.now())
    return finish(db)


@router.get("/appointments/{key}/evidence")
def read(key: UUID, user: Owner, db: Database, clock: Time, settings: Config) -> Row:
    require(user.role == UserRole.ASTROLOGER, 404)
    found = rows(
        db,
        """SELECT client,snapshot FROM appointments WHERE id=:key
        AND practitioner=:who AND state IN ('requested','confirmed') AND ends>:now
        AND snapshot IS NOT NULL""",
        key=key,
        who=user.id,
        now=clock.now(),
    )
    require(found, 404)
    result = m.evidence(db, found[0]["client"], found[0]["snapshot"], settings)
    audit(db, user.id, key, "view")
    finish(db)
    return result


@router.get("")
def workspace(user: Owner, db: Database, clock: Time) -> Row:
    now = clock.now()
    admin = user.role == UserRole.ADMIN
    practitioner = user.role == UserRole.ASTROLOGER
    params = dict(who=user.id, admin=admin, pro=practitioner, now=now, end=now + timedelta(days=91))
    listings = rows(
        db,
        f"""SELECT l.*,({m.ELIGIBLE}) AS eligible FROM market_listings l
        JOIN users u ON u.id=l.practitioner JOIN astrologer_profiles p ON p.user_id=u.id
        WHERE :admin OR (:pro AND l.practitioner=:who)
        OR (NOT :pro AND l.state='approved' AND {m.ELIGIBLE}) ORDER BY l.name LIMIT 50""",
        **params,
    )
    for item in listings:
        pid = item["practitioner"]
        item["image"] = portrait(db, pid) if item["photo"] else None
        item["services"] = rows(
            db,
            """SELECT id,topic,minutes,paisa,enabled FROM market_services
            WHERE practitioner=:pid AND (:admin OR :pro OR enabled) ORDER BY topic,id""",
            pid=pid,
            **params,
        )
        item["slots"] = rows(
            db,
            """SELECT s.id,s.service,s.starts,s.ends FROM market_slots s
            JOIN market_services v ON s.service=v.id WHERE s.practitioner=:pid
            AND NOT withdrawn AND s.starts>:now AND s.starts<:end AND
            (:pro OR (v.enabled AND s.ends=s.starts+v.minutes*interval '1 minute'))
            AND NOT EXISTS(SELECT FROM appointments WHERE slot=s.id
                AND state IN ('requested','confirmed','completed')) ORDER BY starts LIMIT 200""",
            pid=pid,
            **params,
        )
    bookings = rows(
        db,
        """SELECT a.id,a.name,a.topic,a.minutes,a.paisa,a.starts,a.ends,a.expires,
        a.state,a.practitioner,(:who=a.client) AS mine,
        (NOT :admin AND a.ends>:now AND EXISTS(SELECT FROM chart_snapshots c JOIN birth_profiles b
        ON c.profile_id=b.id WHERE c.id=a.snapshot AND b.owner_id=a.client
        AND c.profile_revision=b.revision)) AS shared FROM appointments a
        WHERE :admin OR :who IN (a.client,a.practitioner) ORDER BY a.starts DESC""",
        **params,
    )
    for row in bookings + [s for item in listings for s in item["slots"]]:
        try:
            day = row["starts"].astimezone(ZoneInfo("Asia/Kathmandu")).date()
            row["bs"] = ad_to_bs(day).isoformat()
        except CalendarDateError:
            row["bs"] = None
    charts = (
        []
        if practitioner or admin
        else rows(
            db,
            """SELECT c.id,c.created_at FROM chart_snapshots c
        JOIN birth_profiles b ON b.id=c.profile_id WHERE b.owner_id=:who AND c.schema_version=1
        AND c.profile_revision=b.revision ORDER BY c.created_at DESC LIMIT 50""",
            **params,
        )
    )
    events = (
        rows(
            db,
            """SELECT action,created_at,target_id,actor_id,metadata FROM audit_logs
        WHERE action LIKE 'market:%' ORDER BY created_at DESC LIMIT 100""",
        )
        if admin
        else []
    )
    notices = rows(
        db,
        """SELECT appointment,state,created FROM appointment_notices
        WHERE recipient=:who ORDER BY created DESC, state='requested' LIMIT 30""",
        **params,
    )
    finish(db)
    return dict(
        listings=listings, bookings=bookings, charts=charts, events=events, notices=notices, now=now
    )
