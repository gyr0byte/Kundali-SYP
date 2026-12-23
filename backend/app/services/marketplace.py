"""Transaction-scoped synthetic appointment policy and restricted read models."""

from datetime import datetime, timedelta
from typing import Any
from uuid import UUID, uuid4

from fastapi import HTTPException
from sqlalchemy import text
from sqlalchemy.orm import Session

from app.api.schemas.chart import ChartSnapshotResponse
from app.calc.facts import ChartFactPlacement
from app.core.config import Settings
from app.services.account_locks import lock_user
from app.services.audit_service import log_action
from app.services.chart_service import get_chart_snapshot

Row = dict[str, Any]
ACTIVE = ("requested", "confirmed")
ELIGIBLE = """u.role='astrologer' AND u.is_active AND u.deleted_at IS NULL
    AND u.email LIKE '%@example.com' AND p.status='approved'"""


def rows(db: Session, sql: str, **params: Any) -> list[Row]:
    return [dict(r) for r in db.execute(text(sql), params).mappings()]


def require(valid: object, status: int = 409) -> None:
    if not valid:
        raise HTTPException(status, "Unavailable")


def audit(
    db: Session,
    actor: UUID | None,
    target: UUID,
    reason: str,
    before: str = "",
    after: str = "",
    kind: str = "appointment",
) -> None:
    log_action(
        db,
        "market:" + reason,
        actor_id=actor,
        target_type=kind,
        target_id=str(target),
        metadata={"before": before, "after": after, "reason": reason},
    )


def eligible(db: Session, who: UUID) -> bool:
    return bool(
        db.scalar(
            text(f"""SELECT {ELIGIBLE} FROM users u
        JOIN astrologer_profiles p ON p.user_id=u.id WHERE u.id=:who"""),
            {"who": who},
        )
    )


def notices(db: Session, item: Row, state: str, now: datetime) -> None:
    for recipient in (item["client"], item["practitioner"]):
        if recipient:
            db.execute(
                text("""INSERT INTO appointment_notices VALUES (:who,:id,:state,:now)
                ON CONFLICT DO NOTHING"""),
                dict(who=recipient, id=item["id"], state=state, now=now),
            )


def change(
    db: Session, item: Row, actor: UUID | None, state: str, reason: str, now: datetime
) -> None:
    db.execute(
        text("""UPDATE appointments SET state=:state,
        snapshot=CASE WHEN :state='confirmed' THEN snapshot END WHERE id=:id"""),
        dict(state=state, id=item["id"]),
    )
    audit(db, actor, item["id"], reason, item["state"], state)
    notices(db, item, state, now)


def expire(db: Session, now: datetime) -> None:
    for item in rows(
        db,
        """SELECT * FROM appointments WHERE state='requested'
        AND expires<=:now FOR UPDATE""",
        now=now,
    ):
        change(db, item, None, "expired", "timeout", now)


def installed(db: Session) -> bool:
    return (
        db.get_bind().dialect.name == "postgresql"
        and db.get_bind().engine.url.database in {"kundali_test_v2h", "kundali_test_v2k"}
        and bool(db.scalar(text("SELECT to_regclass('public.appointments') IS NOT NULL")))
    )


def remove_access(db: Session, who: UUID, actor: UUID, now: datetime, reason: str) -> None:
    """Called under L1 in the same transaction as suspension, deactivation or erasure."""
    if not installed(db):
        return
    expire(db, now)
    for item in rows(
        db,
        """SELECT * FROM appointments WHERE :who IN (client,practitioner)
            AND state IN ('requested','confirmed') FOR UPDATE""",
        who=who,
    ):
        change(db, item, actor, "cancelled", reason, now)
    db.execute(
        text("""UPDATE market_listings SET state='unpublished', revision=:rev
            WHERE practitioner=:who"""),
        dict(who=who, rev=uuid4()),
    )
    db.execute(
        text("UPDATE market_slots SET withdrawn=true WHERE practitioner=:who"), dict(who=who)
    )
    if reason == "erasure":
        db.execute(text("UPDATE appointments SET name='' WHERE practitioner=:who"), dict(who=who))


def evidence(db: Session, client: UUID, snapshot: UUID, settings: Settings) -> Row:
    owner = lock_user(db, client)
    require(owner and owner.is_active and not owner.deleted_at, 404)
    result = get_chart_snapshot(db, snapshot, owner_id=client, app_settings=settings)
    if not isinstance(result, ChartSnapshotResponse) or not result.is_current_profile_revision:
        raise HTTPException(404, "Unavailable")
    return dict(
        certainty=result.time_certainty,
        placements=[
            dict(planet=f.planet, sign=f.sign, house=f.house)
            for f in result.chart.facts
            if isinstance(f, ChartFactPlacement)
        ],
    )


def reserve(
    db: Session,
    client: UUID,
    slot: UUID,
    revision: UUID,
    request_id: UUID,
    snapshot: UUID | None,
    settings: Settings,
    now: datetime,
) -> UUID:
    prior = rows(
        db,
        """SELECT id,slot FROM appointments WHERE client=:who AND request_id=:key""",
        who=client,
        key=request_id,
    )
    if prior:
        require(prior[0]["slot"] == slot)
        return UUID(str(prior[0]["id"]))
    available = rows(
        db,
        """SELECT s.*,v.topic,v.minutes,v.paisa,l.name FROM market_slots s
        JOIN market_services v ON v.id=s.service
        JOIN market_listings l ON l.practitioner=s.practitioner
        WHERE s.id=:slot AND NOT s.withdrawn AND s.starts>:now AND v.enabled
        AND l.state='approved' AND l.revision=:rev AND s.ends=s.starts+v.minutes*interval '1 minute'
        AND NOT EXISTS(SELECT FROM appointments WHERE slot=s.id
            AND state IN ('requested','confirmed','completed')) FOR UPDATE OF s""",
        slot=slot,
        now=now,
        rev=revision,
    )
    require(available)
    item = available[0]
    require(eligible(db, item["practitioner"]) and item["practitioner"] != client)
    if snapshot:
        evidence(db, client, snapshot, settings)
    item.update(
        id=uuid4(),
        slot=slot,
        client=client,
        key=request_id,
        snapshot=snapshot,
        expires=min(now + timedelta(hours=24), item["starts"]),
    )
    db.execute(
        text("""INSERT INTO appointments
        (id,client,practitioner,slot,request_id,name,topic,minutes,paisa,starts,ends,expires,snapshot,state)
        VALUES (:id,:client,:practitioner,:slot,:key,:name,:topic,:minutes,:paisa,:starts,:ends,
        :expires,:snapshot,'requested')"""),
        item,
    )
    audit(db, client, item["id"], "request", "", "requested")
    if snapshot:
        audit(db, client, item["id"], "consent")
    notices(db, item, "requested", now)
    return UUID(str(item["id"]))


def transition(db: Session, item: Row, who: UUID, admin: bool, action: str, now: datetime) -> None:
    client = item["client"] == who
    assigned = item["practitioner"] == who
    state = item["state"]
    if action == "revoke":
        require(client, 404)
        if item["snapshot"]:
            db.execute(text("UPDATE appointments SET snapshot=NULL WHERE id=:id"), item)
            audit(db, who, item["id"], "revoke", state, state)
        return
    if action == "cancelled":
        require(client or assigned or admin, 404)
        if state == action:
            return
        require(state in ACTIVE and (admin or now < item["starts"]))
    else:
        require(assigned and not admin, 404)
        if state == action:
            return
        if action == "completed":
            require(state == "confirmed" and now >= item["ends"])
        else:
            require(
                action in ("confirmed", "declined")
                and state == "requested"
                and now < item["expires"]
            )
    change(db, item, who, action, "moderation" if admin else action, now)


def personal_export(db: Session, who: UUID) -> Row | None:
    if not installed(db):
        return None
    return dict(
        listings=rows(db, "SELECT * FROM market_listings WHERE practitioner=:who", who=who),
        services=rows(
            db, "SELECT * FROM market_services WHERE practitioner=:who ORDER BY id", who=who
        ),
        slots=rows(db, "SELECT * FROM market_slots WHERE practitioner=:who ORDER BY id", who=who),
        bookings=rows(
            db,
            """SELECT id,name,topic,minutes,paisa,starts,ends,state,expires,
            CASE WHEN client=:who THEN snapshot END AS own_snapshot
            FROM appointments WHERE :who IN (client,practitioner) ORDER BY id""",
            who=who,
        ),
        notices=rows(
            db,
            """SELECT appointment,state,created FROM appointment_notices
            WHERE recipient=:who ORDER BY created,appointment,state""",
            who=who,
        ),
    )
