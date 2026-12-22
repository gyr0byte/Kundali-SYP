"""One civil month of dates and local transit events, without daily sky scans."""

from dataclasses import dataclass
from datetime import UTC, date, datetime, time, timedelta
from zoneinfo import ZoneInfo

from app.calc.ayanamsha import CalculationError
from app.calc.bikram_sambat import BikramSambatDate, CalendarDateError, bs_to_ad, parse_ad_date
from app.calc.ephemeris import BodyEphemerisSource, CelestialBody
from app.calc.panchang_daily import MAX_DAY, MIN_DAY, CalendarDay, calendar_day
from app.calc.transits import (
    IngressDirection,
    IngressEvent,
    StationEvent,
    TransitEventType,
    find_ingresses,
    find_stations,
)


@dataclass(frozen=True)
class LocalEvent:
    body: CelestialBody
    event_type: TransitEventType
    direction: IngressDirection
    at_utc: datetime
    local: str
    from_sign: int
    to_sign: int
    source: BodyEphemerisSource


@dataclass(frozen=True)
class CalendarMonth:
    days: list[CalendarDay]
    events: list[LocalEvent] | None
    timezone: str


def month_days(calendar: str, value: str) -> list[CalendarDay]:
    if calendar == "BS":
        anchor = BikramSambatDate.parse(value)
        first = bs_to_ad(BikramSambatDate(anchor.year, anchor.month, 1))
    else:
        first = parse_ad_date(value).replace(day=1)
        if not MIN_DAY <= first <= MAX_DAY:
            raise CalendarDateError("invalid_ad_date", "Outside daily coverage")
    days = []
    for offset in range(32):
        day = calendar_day(first + timedelta(days=offset))
        if calendar == "BS":
            if not day.bs or day.bs[:7] != anchor.isoformat()[:7]:
                break
        elif day.ad.month != first.month:
            break
        days.append(day)
    return days


def month_events(first: date, last: date, zone: ZoneInfo) -> list[LocalEvent]:
    # Absolute UTC offsets are below 24 hours. Filter after conversion to include
    # repeated dates and exclude skipped dates without guessing local midnight.
    start = datetime.combine(first, time.min, UTC) - timedelta(days=1)
    end = datetime.combine(last, time.min, UTC) + timedelta(days=2)
    events = []
    for body in CelestialBody:
        candidates: tuple[IngressEvent | StationEvent, ...] = (
            *find_ingresses(body, start, end),
            *find_stations(body, start, end),
        )
        for event in candidates:
            local = event.at_utc.astimezone(zone)
            if first <= local.date() <= last:
                if isinstance(event, IngressEvent):
                    before, after = event.from_sign_index, event.to_sign_index
                else:
                    before = after = event.sign_index
                events.append(
                    LocalEvent(
                        body,
                        event.event_type,
                        event.direction,
                        event.at_utc,
                        local.isoformat(),
                        before,
                        after,
                        event.ephemeris_source,
                    )
                )
    return sorted(events, key=lambda e: e.at_utc)


def calendar_month(days: list[CalendarDay], zone: ZoneInfo) -> CalendarMonth:
    try:
        events = month_events(days[0].ad, days[-1].ad, zone)
    except CalculationError:
        events = None
    return CalendarMonth(days, events, str(zone))
