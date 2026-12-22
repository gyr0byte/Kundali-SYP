from datetime import UTC, date, datetime

import pytest

from app.calc.ayanamsha import CalculationError
from app.calc.bikram_sambat import CalendarDateError
from app.calc.ephemeris import CelestialBody
from app.calc.timezones import load_timezone
from app.calc.transits import TransitEventType, find_stations
from app.services import calendar_month as calendar


def test_boundaries():
    assert len(calendar.month_days("AD", "2024-02-29")) == 29
    assert len(calendar.month_days("AD", "2100-02-01")) == 28
    assert calendar.month_days("AD", "1801-01-01")[0].bs is None
    assert calendar.month_days("AD", "2198-12-31")[-1].ad == date(2198, 12, 31)
    assert calendar.month_days("BS", "1975-01-01")[0].bs == "1975-01-01"
    assert calendar.month_days("BS", "2083-12-01")[-1].bs.startswith("2083-12-")
    for mode, value in [
        ("BS", "2084-01-01"),
        ("BS", "1989-07-01"),
        ("AD", "2199-01-01"),
        ("AD", "2023-02-29"),
    ]:
        with pytest.raises(CalendarDateError):
            calendar.month_days(mode, value)


def test_local_events():
    days = calendar.month_days("AD", "2026-12-01")
    zone = load_timezone("America/New_York")
    events = calendar.calendar_month(days, zone).events
    assert events and all(e.local.startswith("2026-12-") for e in events)
    assert all(datetime.fromisoformat(e.local) == e.at_utc for e in events)
    saturn = next(
        e
        for e in events
        if e.body == CelestialBody.SATURN and e.event_type == TransitEventType.STATION_DIRECT
    )
    assert (
        saturn.at_utc
        == find_stations(
            CelestialBody.SATURN,
            datetime(2026, 12, 10, tzinfo=UTC),
            datetime(2026, 12, 12, tzinfo=UTC),
        )[0].at_utc
    )
    assert saturn.local.startswith("2026-12-10") and saturn.at_utc.date() == date(2026, 12, 11)
    assert any(e.event_type == TransitEventType.STATION_RETRO for e in events)


def test_unavailable_is_distinct_from_empty(monkeypatch):
    def unavailable(*args):
        raise CalculationError("unavailable")

    monkeypatch.setattr(calendar, "find_ingresses", unavailable)
    result = calendar.calendar_month(calendar.month_days("AD", "2024-02-29"), load_timezone("UTC"))
    assert result.events is None and len(result.days) == 29
