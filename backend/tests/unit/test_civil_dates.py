"""Qualify shared civil-date spans against pinned rules and the legacy scan."""

from datetime import UTC, date, datetime, time, timedelta
from itertools import groupby

import pytest

from app.calc.civil_dates import CivilDateError, civil_date_spans
from app.calc.timezones import load_timezone

EPOCH = datetime(1970, 1, 1, tzinfo=UTC)


def _seconds(instant: datetime) -> int:
    delta = instant - EPOCH
    return delta.days * 86_400 + delta.seconds


def _reference_spans(day: date, timezone: str) -> tuple[tuple[int, int], ...]:
    """Group the legacy reference's exact-second membership independently."""
    zone = load_timezone(timezone)
    first = _seconds(datetime.combine(day - timedelta(days=1), time(), UTC))
    stop = _seconds(datetime.combine(day + timedelta(days=2), time(), UTC))
    runs = groupby(
        range(first, stop),
        key=lambda second: (EPOCH + timedelta(seconds=second)).astimezone(zone).date() == day,
    )
    spans = []
    for matches, seconds in runs:
        if matches:
            run = list(seconds)
            spans.append((run[0], run[-1] + 1))
    return tuple(spans)


@pytest.mark.parametrize(
    ("day_text", "timezone", "utc_bounds"),
    [
        ("2026-12-09", "Asia/Kathmandu", ("2026-12-08T18:15", "2026-12-09T18:15")),
        ("1919-12-31", "Asia/Kathmandu", ("1919-12-30T18:18:44", "1919-12-31T18:30")),
        ("1920-01-01", "Asia/Kathmandu", ("1919-12-31T18:30", "1920-01-01T18:30")),
        ("1986-01-01", "Asia/Kathmandu", ("1985-12-31T18:30", "1986-01-01T18:15")),
        ("2025-03-09", "America/New_York", ("2025-03-09T05:00", "2025-03-10T04:00")),
        ("2025-11-02", "America/New_York", ("2025-11-02T04:00", "2025-11-03T05:00")),
        ("2199-03-10", "America/New_York", ("2199-03-10T05:00", "2199-03-11T04:00")),
        ("2199-11-03", "America/New_York", ("2199-11-03T04:00", "2199-11-04T05:00")),
        ("2025-04-06", "Australia/Lord_Howe", ("2025-04-05T13:00", "2025-04-06T13:30")),
        ("2025-10-05", "Australia/Lord_Howe", ("2025-10-04T13:30", "2025-10-05T13:00")),
        ("2011-12-29", "Pacific/Apia", ("2011-12-29T10:00", "2011-12-30T10:00")),
        ("2011-12-31", "Pacific/Apia", ("2011-12-30T10:00", "2011-12-31T10:00")),
        (
            "1988-10-29",
            "America/St_Johns",
            ("1988-10-29T01:30", "1988-10-30T01:30", "1988-10-30T01:31", "1988-10-30T03:30"),
        ),
        ("1801-01-01", "UTC", ("1801-01-01T00:00", "1801-01-02T00:00")),
        ("2199-12-31", "UTC", ("2199-12-31T00:00", "2200-01-01T00:00")),
    ],
)
def test_civil_dates_match_pinned_fixtures_and_exact_second_reference(
    day_text, timezone, utc_bounds
):
    day = date.fromisoformat(day_text)
    bounds = [_seconds(datetime.fromisoformat(bound + "+00:00")) for bound in utc_bounds]
    expected = tuple(zip(bounds[::2], bounds[1::2], strict=True))
    spans = civil_date_spans(day, timezone)
    assert spans == expected == _reference_spans(day, timezone)
    zone = load_timezone(timezone)
    for start, end in spans:
        for excluded in (start - 1, end):
            assert (EPOCH + timedelta(seconds=excluded)).astimezone(zone).date() != day


def test_apia_skipped_date_has_no_utc_seconds():
    day = date(2011, 12, 30)
    assert _reference_spans(day, "Pacific/Apia") == ()
    with pytest.raises(CivilDateError) as exc:
        civil_date_spans(day, "Pacific/Apia")
    assert exc.value.code == "nonexistent_local_date"


@pytest.mark.parametrize("timezone", ["", "utc", "UTC ", "../UTC", "Eastern Standard Time", None])
def test_invalid_timezone_is_rejected(timezone):
    with pytest.raises(CivilDateError) as exc:
        civil_date_spans(date(2026, 12, 9), timezone)
    assert exc.value.code == "invalid_timezone"


@pytest.mark.parametrize("day", [date(1800, 12, 31), date(2200, 1, 1)])
def test_date_outside_the_supported_range_is_rejected(day):
    with pytest.raises(CivilDateError) as exc:
        civil_date_spans(day, "UTC")
    assert exc.value.code == "civil_date_out_of_range"


@pytest.mark.parametrize("value", [datetime(2026, 12, 9, tzinfo=UTC), "2026-12-09"])
def test_civil_span_requires_a_date(value):
    with pytest.raises(CivilDateError) as exc:
        civil_date_spans(value, "UTC")
    assert exc.value.code == "invalid_date"
