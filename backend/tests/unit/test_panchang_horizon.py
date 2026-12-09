"""Inactive horizon adapter checks with public locations and mocked native statuses."""

from datetime import UTC, date, datetime
from math import nextafter

import pytest

from app.calc import panchang_horizon as horizon
from app.calc.civil_dates import civil_date_spans


@pytest.mark.parametrize(
    ("day", "observer", "zone", "local_minutes"),
    [
        (
            date(2025, 9, 22),
            horizon.HorizonObserver(85.324, 27.7172, 0),
            "Asia/Kathmandu",
            (352, 1080),
        ),
        (
            date(2025, 9, 7),
            horizon.HorizonObserver(87 + 16 / 60, 26 + 40 / 60, 0),
            "Asia/Kathmandu",
            (338, 1089),
        ),
    ],
)
def test_native_public_location_diagnostics(day, observer, zone, local_minutes):
    spans = civil_date_spans(day, zone)
    result = horizon.research_horizon(spans, observer)
    assert result.rise_status == result.set_status == "found"
    assert [event.kind for event in result.events] == ["rise", "set"]
    for event, minute in zip(result.events, local_minutes, strict=True):
        second = (event.julian_day_ut - 2440587.5) * 86_400
        assert abs((second - spans[0][0]) / 60 - minute) < 2


@pytest.mark.parametrize("day", [date(2026, 6, 21), date(2026, 12, 21)])
def test_tromso_missing_rise_and_set_has_no_polar_label(day):
    result = horizon.research_horizon(
        civil_date_spans(day, "Europe/Oslo"), horizon.HorizonObserver(18.96, 69.65, 0)
    )
    assert result.events == ()
    assert result.rise_status == result.set_status == "native_no_crossing"


def test_disjoint_spans_half_open_ownership(monkeypatch):
    monkeypatch.setattr(horizon, "utc_to_julian_day", lambda dt: dt.timestamp())
    events = {horizon.SE_CALC_RISE: (0.0, 100.0, 150.0, 200.0, 210.0, 300.0)}

    def evaluate(seed, _observer, flag):
        hit = next((t for t in events.get(flag, ()) if t >= seed), None)
        return (-2, 0) if hit is None else (0, hit)

    monkeypatch.setattr(horizon, "_native_event", evaluate)
    result = horizon.research_horizon(((0, 100), (200, 300)), horizon.HorizonObserver(0, 0, 0))
    assert [e.julian_day_ut for e in result.events] == [0, 200, 210]
    assert result.rise_status == "found" and result.set_status == "native_no_crossing"


@pytest.mark.parametrize("status,hit", [(-1, 0.0), (0, float("nan")), (2, 0.0)])
def test_native_error_discards_partial_data(monkeypatch, status, hit):
    monkeypatch.setattr(horizon, "_native_event", lambda *_: (status, hit))
    result = horizon.research_horizon(((0, 86_400),), horizon.HorizonObserver(0, 0, 0))
    assert result.events == () and result.rise_status == result.set_status == "engine_error"


def test_nonterminating_native_calls_stop_at_budget(monkeypatch):
    calls = []

    def evaluate(seed, _observer, _flag):
        calls.append(seed)
        return 0, nextafter(seed, float("inf"))

    monkeypatch.setattr(horizon, "_native_event", evaluate)
    result = horizon.research_horizon(((0, 86_400),), horizon.HorizonObserver(0, 0, 0))
    assert len(calls) == 12
    assert result.rise_status == result.set_status == "budget_exhausted"
    assert result.events == ()


@pytest.mark.parametrize(
    "observer",
    [
        horizon.HorizonObserver(0, 91, 0),
        horizon.HorizonObserver(float("inf"), 0, 0),
        horizon.HorizonObserver(0, 0, 1400),
    ],
)
def test_invalid_observer(observer):
    with pytest.raises(ValueError, match="observer"):
        horizon.research_horizon(((0, 86_400),), observer)


def test_invalid_spans():
    start = int(datetime(2025, 9, 7, tzinfo=UTC).timestamp())
    with pytest.raises(ValueError, match="civil spans"):
        horizon.research_horizon(((start, start),), horizon.HorizonObserver(0, 0, 0))
