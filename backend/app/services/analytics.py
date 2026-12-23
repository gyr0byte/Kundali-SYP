"""Bounded reports from retained facts. No event ingestion or entitlement changes."""

from datetime import UTC, date, datetime, time, timedelta
from typing import Literal
from uuid import UUID
from zoneinfo import ZoneInfo

from fastapi import HTTPException
from pydantic import BaseModel
from sqlalchemy import text
from sqlalchemy.orm import Session

from app.services.marketplace import ELIGIBLE, require

ZONE = ZoneInfo("Asia/Kathmandu")


class Window(BaseModel):
    start: date
    end: date
    as_of: datetime
    timezone: Literal["Asia/Kathmandu"] = "Asia/Kathmandu"
    synthetic: Literal[True] = True
    partial: bool

    def bounds(self) -> tuple[datetime, datetime]:
        lower = datetime.combine(self.start, time.min, ZONE)
        upper = datetime.combine(self.end + timedelta(days=1), time.min, ZONE)
        return lower.astimezone(UTC), min(upper.astimezone(UTC), self.as_of)


def window(
    now: datetime, days: int | None = None, start: date | None = None, end: date | None = None
) -> Window:
    today = now.astimezone(ZONE).date()
    if start is None and end is None:
        require(days in (None, 7, 30, 90), 422)
        end = today
        start = end - timedelta(days=(days or 30) - 1)
    elif start is None or end is None or days is not None:
        raise HTTPException(422, "Invalid period")
    require(date(2000, 1, 1) <= start <= end <= today and (end - start).days < 90, 422)
    return Window(start=start, end=end, as_of=now, partial=end == today)


class Requests(BaseModel):
    total: int
    requested: int
    confirmed: int
    completed: int
    declined: int
    cancelled: int
    expired: int
    ever_confirmed: int
    due: int
    kundali: int
    milan: int
    career: int
    dasha: int


class Day(BaseModel):
    day: date
    requests: int


class Schedule(BaseModel):
    starts: datetime
    ends: datetime


class Insights(BaseModel):
    window: Window
    appointments: Requests
    missing_dates: int
    daily: list[Day]
    upcoming: list[Schedule]


class Summary(BaseModel):
    registered: int
    active: int
    deactivated: int
    free: int
    plus: int
    purchased: int
    granted: int
    expired_memberships: int
    practitioners: int
    published: int
    services: int
    available: int
    registrations: int
    activity: int
    snapshots: int
    turns: int
    notifications: int
    attempts: int
    converted: int
    verified: int
    gross_paisa: int
    delivered: int
    new_periods: int
    renewals: int
    endings: int
    extended: int
    open_reviews: int
    refund_flags: int
    refund_requests: int
    refund_reports: int


class Trend(Day):
    registrations: int
    attempts: int
    verified: int
    gross_paisa: int
    new_periods: int
    renewals: int


class Provider(BaseModel):
    provider: Literal["mock", "esewa", "khalti"]
    initiated: int
    pending: int
    failed: int
    cancelled: int
    expired: int
    delivered: int
    review: int
    refunded: int


class Business(BaseModel):
    window: Window
    appointments: Requests
    missing_dates: int
    daily: list[Trend]
    summary: Summary
    providers: list[Provider]


# One statement per report keeps every panel on the same PostgreSQL snapshot.
# Request notices fan out to two recipients. A cancellation can follow confirmation.
COMMON = """
WITH days AS (
 SELECT CAST(:start AS date)+i AS day FROM generate_series(0,
 CAST(:end AS date)-CAST(:start AS date)) i
), scoped AS (
 SELECT id,state,topic,starts,ends,expires FROM appointments
 WHERE CAST(:who AS uuid) IS NULL OR practitioner=:who
), history AS (
 SELECT appointment,min(created) FILTER (WHERE n.state='requested') AS booked,
 bool_or(n.state='confirmed') AS accepted FROM appointment_notices n
 JOIN scoped ON scoped.id=appointment
 WHERE n.state IN ('requested','confirmed')
 GROUP BY appointment
), cohort AS (
 SELECT booked,topic,ends,accepted OR state IN ('completed','confirmed') AS won,
 CASE WHEN state='requested' AND expires<=:now THEN 'expired' ELSE state END AS status
 FROM scoped JOIN history ON id=appointment WHERE booked>=:lo AND booked<:hi
), outcomes AS (
 SELECT count(*) AS total,
 count(*) FILTER (WHERE status='requested') AS requested,
 count(*) FILTER (WHERE status='confirmed') AS confirmed,
 count(*) FILTER (WHERE status='completed') AS completed,
 count(*) FILTER (WHERE status='declined') AS declined,
 count(*) FILTER (WHERE status='cancelled') AS cancelled,
 count(*) FILTER (WHERE status='expired') AS expired,
 count(*) FILTER (WHERE won) AS ever_confirmed,
 count(*) FILTER (WHERE won AND ends<=:now) AS due,
 count(*) FILTER (WHERE topic='kundali') AS kundali,
 count(*) FILTER (WHERE topic='milan') AS milan,
 count(*) FILTER (WHERE topic='career') AS career,
 count(*) FILTER (WHERE topic='dasha') AS dasha FROM cohort
), volume AS (
 SELECT date(booked AT TIME ZONE 'Asia/Kathmandu') AS day,count(*) AS requests
 FROM cohort GROUP BY 1
)
"""
BASE = """
 SELECT (SELECT row_to_json(outcomes) FROM outcomes) AS appointments,
 (SELECT count(*) FROM scoped LEFT JOIN history ON id=appointment
 WHERE booked IS NULL) AS missing_dates,
 """
PERSONAL = (
    COMMON
    + BASE
    + """
 (SELECT json_agg(d ORDER BY day) FROM (
 SELECT day,coalesce(requests,0) AS requests FROM days LEFT JOIN volume USING(day)
 ) d) AS daily,
 (SELECT coalesce(json_agg(s ORDER BY starts),'[]') FROM (
 SELECT starts,ends FROM scoped WHERE state='confirmed' AND starts>:now
 ORDER BY starts LIMIT 10) s) AS upcoming
"""
)

PLATFORM = (
    COMMON
    + f"""
, accounts AS (
 SELECT u.id,u.created_at,u.is_active,
 coalesce(s.ended_at IS NULL AND s.activated_at<=:now AND s.valid_until>:now,false) AS plus,
 s.ended_at IS NULL AND s.valid_until<=:now AS expired,p.receipt IS NOT NULL AS paid
 FROM users u LEFT JOIN subscriptions s ON s.account_id=u.id
 LEFT JOIN payment_periods p ON p.receipt=s.revision
 WHERE u.deleted_at IS NULL
), pros AS (
 SELECT u.id FROM users u JOIN astrologer_profiles p ON p.user_id=u.id WHERE {ELIGIBLE}
), listings AS (
 SELECT practitioner FROM market_listings JOIN pros ON id=practitioner WHERE state='approved'
), enabled AS (
 SELECT id,minutes FROM market_services JOIN listings USING(practitioner) WHERE enabled
), usage AS (
 SELECT p.owner_id,'chart' AS kind FROM chart_snapshots s JOIN birth_profiles p ON p.id=s.profile_id
 WHERE s.created_at>=:lo AND s.created_at<:hi
 UNION ALL
 SELECT c.owner_id,'turn' FROM assistant_conversation_turns t
 JOIN assistant_conversations c ON c.id=t.conversation_id
 WHERE t.created_at>=:lo AND t.created_at<:hi AND c.expires_at>:now
), attempts AS (
 SELECT provider,state,created_at,verified_at FROM payment_orders
 WHERE created_at>=:lo AND created_at<:hi
), payments AS (
 SELECT o.verified_at,o.amount,p.starts_at FROM payment_orders o
 LEFT JOIN payment_periods p ON p.order_id=o.id
 WHERE o.verified_at>=:lo AND o.verified_at<:hi
), endings AS (
 SELECT p.ends_at,o.account_id FROM payment_periods p JOIN payment_orders o ON o.id=p.order_id
 WHERE p.ends_at>=:lo AND p.ends_at<:hi
), totals AS (
 SELECT count(*) AS registered,count(*) FILTER(WHERE is_active) AS active,
 count(*) FILTER(WHERE NOT is_active) AS deactivated,
 count(*) FILTER(WHERE is_active AND NOT plus) AS free,
 count(*) FILTER(WHERE is_active AND plus) AS plus,
 count(*) FILTER(WHERE is_active AND plus AND paid) AS purchased,
 count(*) FILTER(WHERE is_active AND plus AND NOT paid) AS granted,
 count(*) FILTER(WHERE is_active AND expired) AS expired_memberships,
 count(*) FILTER(WHERE created_at>=:lo AND created_at<:hi) AS registrations,
 (SELECT count(*) FROM pros) AS practitioners,
 (SELECT count(*) FROM listings) AS published,
 (SELECT count(*) FROM enabled) AS services,
 (SELECT count(*) FROM market_slots s JOIN enabled v ON v.id=s.service
 WHERE NOT withdrawn AND starts>:now AND starts<:now + interval '91 days'
 AND ends=starts+minutes*interval '1 minute' AND NOT EXISTS
 (SELECT FROM appointments a WHERE a.slot=s.id AND
 (a.state IN ('confirmed','completed') OR a.state='requested' AND a.expires>:now))) AS available,
 (SELECT count(DISTINCT owner_id) FROM usage JOIN accounts ON id=owner_id) AS activity,
 (SELECT count(*) FROM usage WHERE kind='chart') AS snapshots,
 (SELECT count(*) FROM usage WHERE kind='turn') AS turns,
 (SELECT count(*) FROM alert_notifications
 WHERE created_at>=:lo AND created_at<:hi) AS notifications,
 (SELECT count(*) FROM attempts) AS attempts,
 (SELECT count(*) FROM attempts WHERE verified_at<=:now) AS converted,
 (SELECT count(*) FROM payments) AS verified,
 (SELECT coalesce(sum(amount),0) FROM payments) AS gross_paisa,
 (SELECT count(starts_at) FROM payments) AS delivered,
 (SELECT count(*) FROM payments WHERE starts_at=verified_at) AS new_periods,
 (SELECT count(*) FROM payments WHERE starts_at>verified_at) AS renewals,
 (SELECT count(*) FROM endings) AS endings,
 (SELECT count(*) FROM endings e WHERE EXISTS (
 SELECT FROM payment_periods p JOIN payment_orders o ON o.id=p.order_id
 WHERE o.account_id=e.account_id AND p.starts_at=e.ends_at AND o.verified_at<p.starts_at
 )) AS extended,
 (SELECT count(*) FROM payment_orders WHERE state='review') AS open_reviews,
 (SELECT count(*) FROM payment_orders WHERE review='refund_requested') AS refund_flags,
 (SELECT count(DISTINCT order_id) FROM payment_events
 WHERE kind='refund_requested' AND at>=:lo AND at<:hi) AS refund_requests,
 (SELECT count(DISTINCT order_id) FROM payment_events
 WHERE kind='refunded' AND at>=:lo AND at<:hi) AS refund_reports
 FROM accounts
), providers AS (
 SELECT provider,count(*) FILTER(WHERE state='initiated') AS initiated,
 count(*) FILTER(WHERE state='pending') AS pending,count(*) FILTER(WHERE state='failed') AS failed,
 count(*) FILTER(WHERE state='cancelled') AS cancelled,
 count(*) FILTER(WHERE state='expired') AS expired,
 count(*) FILTER(WHERE state='delivered') AS delivered,
 count(*) FILTER(WHERE state='review') AS review,
 count(*) FILTER(WHERE state='refunded') AS refunded FROM attempts GROUP BY provider
), trends AS (
 SELECT day,coalesce(requests,0) AS requests,coalesce(registrations,0) AS registrations,
 coalesce(attempts,0) AS attempts,coalesce(verified,0) AS verified,
 coalesce(gross_paisa,0) AS gross_paisa,coalesce(new_periods,0) AS new_periods,
 coalesce(renewals,0) AS renewals FROM days LEFT JOIN volume USING(day)
 LEFT JOIN (SELECT date(created_at AT TIME ZONE 'Asia/Kathmandu') AS day,count(*) AS registrations
 FROM accounts WHERE created_at>=:lo AND created_at<:hi GROUP BY 1) r USING(day)
 LEFT JOIN (SELECT date(created_at AT TIME ZONE 'Asia/Kathmandu') AS day,count(*) AS attempts
 FROM attempts GROUP BY 1) a USING(day)
 LEFT JOIN (SELECT date(verified_at AT TIME ZONE 'Asia/Kathmandu') AS day,count(*) AS verified,
 sum(amount) AS gross_paisa,count(*) FILTER(WHERE starts_at=verified_at) AS new_periods,
 count(*) FILTER(WHERE starts_at>verified_at) AS renewals FROM payments GROUP BY 1) p USING(day)
)
"""
    + BASE
    + """
 (SELECT row_to_json(totals) FROM totals) AS summary,
 (SELECT coalesce(json_agg(providers ORDER BY provider),'[]') FROM providers) AS providers,
 (SELECT json_agg(trends ORDER BY day) FROM trends) AS daily
"""
)


def report(db: Session, period: Window, practitioner: UUID | None) -> Business | Insights:
    lo, hi = period.bounds()
    params = dict(
        start=period.start, end=period.end, lo=lo, hi=hi, now=period.as_of, who=practitioner
    )
    data = db.execute(text(PERSONAL if practitioner else PLATFORM), params).mappings().one()
    schema = Insights if practitioner else Business
    return schema.model_validate(dict(data, window=period))
