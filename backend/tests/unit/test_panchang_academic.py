"""Qualified-source and provisional numerical checks for the local Panchang demo."""

from datetime import UTC, date, datetime, timedelta
from fractions import Fraction
from uuid import uuid4

import httpx
import pytest

from app.api.v1 import panchang as panchang_api
from app.calc import panchang_daily
from app.calc.civil_dates import civil_date_spans
from app.calc.panchang_daily import (
    PanchangInputError,
    PanchangSourceUnavailable,
    calculate_daily_panchang,
)
from app.calc.panchang_estimates import estimate_transitions
from app.calc.panchang_transitions import SolarLunarSample
from app.core.dependencies import get_current_user, get_db, get_rate_limiter, get_settings
from app.core.permissions import UserRole
from app.core.rate_limit import InMemoryRateLimiter
from app.db.models import User
from app.main import create_app

KATHMANDU = {"latitude": 27.7172, "longitude": 85.324, "timezone": "Asia/Kathmandu"}
_EPOCH = datetime(1970, 1, 1, tzinfo=UTC)
_BINS = {"karana": 60, "nakshatra": 27, "yoga": 27}


def _finer_reference(day):
    """Scan bins every five minutes, then bisect bin identity to 0.01 s independently."""
    samples = panchang_daily._SwissSamples()

    def bins(at):
        pair = samples(Fraction(at))
        sun, moon = float(pair.solar), float(pair.lunar)
        return {
            "karana": int((moon - sun) % 360 / 6),
            "nakshatra": int(moon * 27 / 360),
            "yoga": int((moon + sun) % 360 * 27 / 360),
        }

    results = []
    for start, end in civil_date_spans(day, KATHMANDU["timezone"]):
        left, previous = start, bins(start)
        for right in [*range(start + 300, end, 300), end]:
            following = bins(right)
            for limb, incoming in following.items():
                if incoming == previous[limb]:
                    continue
                assert incoming == (previous[limb] + 1) % _BINS[limb]
                low, high = float(left), float(right)
                while high - low > 0.01:
                    middle = (low + high) / 2
                    if bins(middle)[limb] == previous[limb]:
                        low = middle
                    else:
                        high = middle
                results.append(((limb, incoming), (low + high) / 2))
            left, previous = right, following
    return sorted(results, key=lambda result: result[1])


@pytest.mark.parametrize(
    "day", [date(2025, 9, 7), date(2025, 9, 22), date(2026, 8, 16), date(2026, 8, 18)]
)
def test_detected_events_match_independent_finer_scan(day):
    result = calculate_daily_panchang(day, **KATHMANDU)
    assert result.coverage == "uncertified"
    assert result.provenance.ephemeris_release == "DE441"
    assert result.provenance.sun == result.provenance.moon == "swieph"
    assert result.provenance.ayanamsha == "lahiri"
    assert result.transition_status == "sampled"
    actual = []
    for event in result.transitions:
        low, high = [(time.utc - _EPOCH).total_seconds() for time in event.bracket]
        assert event.status == "provisional"
        assert 0 < high - low <= 0.25
        assert all(
            change.limb != "tithi" or change.incoming.index * 2 == event.changes[-1].incoming.index
            for change in event.changes
        )
        for change in event.changes:
            if change.limb != "tithi":
                actual.append(((change.limb, change.incoming.index), (low + high) / 2))
    expected = _finer_reference(day)
    assert [event[0] for event in actual] == [event[0] for event in expected]
    max_delta = max(abs(q[1] - r[1]) for q, r in zip(actual, expected, strict=True))
    assert max_delta <= 0.14
    print(f"{day} {len(actual)} detected events, maximum reference difference {max_delta:.4f}s")
    if day == date(2026, 8, 18):
        assert result.at_sunrise is not None and result.at_sunrise.karana is None
        assert result.at_sunrise.tithi is not None
        assert result.sunrise.events[0].local.startswith("2026-08-18T05:35:37")
    if day == date(2025, 9, 22):
        wrapped = result.transitions[0]
        assert [(part.limb, part.incoming.index) for part in wrapped.changes] == [
            ("tithi", 0),
            ("karana", 0),
        ]
        assert wrapped.bracket[0].local.startswith("2025-09-22T01:39:07")
        assert result.day.bs == "2082-06-06"


@pytest.mark.parametrize(
    ("day", "offset", "suffix"),
    [
        (date(1919, 6, 1), 20476, "+05:41:16"),
        (date(1985, 6, 1), 19800, "+05:30"),
        (date(1986, 6, 1), 20700, "+05:45"),
    ],
)
def test_nepal_historical_and_modern_reference_instant(day, offset, suffix):
    result = calculate_daily_panchang(day, **KATHMANDU)
    assert result.reference.time.utc_offset_seconds == offset
    assert result.reference.time.local.endswith(suffix)
    assert result.reference.vara == day.isoweekday()
    assert result.previous is not None and result.previous.ad == day - timedelta(days=1)
    assert result.next is not None and result.next.ad == day + timedelta(days=1)


def test_unavailable_horizon_retains_civil_reference_and_explicit_utc():
    instant = datetime(2026, 6, 21, 12, tzinfo=UTC)
    result = calculate_daily_panchang(
        instant.date(),
        evaluation_utc=instant,
        timezone="Europe/Oslo",
        latitude=69.6492,
        longitude=18.9553,
    )
    assert result.reference.time.utc == instant
    assert result.reference.tithi is not None
    assert result.at_sunrise is None
    assert result.sunrise.reason == result.sunset.reason == "native_no_crossing"
    assert result.sunrise.events == result.sunset.events == ()
    with pytest.raises(PanchangInputError, match="evaluation_outside_date"):
        calculate_daily_panchang(
            instant.date() + timedelta(days=1), evaluation_utc=instant, **KATHMANDU
        )


@pytest.mark.parametrize("fallback", ["Sun", "Moon"])
def test_rejects_either_body_falling_back(fallback, monkeypatch):
    original = panchang_daily._calc_single_body

    def body(*args):
        longitude, speed, source = original(*args)
        return longitude, speed, "moshier" if args[4] == fallback else source

    monkeypatch.setattr(panchang_daily, "_calc_single_body", body)
    with pytest.raises(PanchangSourceUnavailable):
        calculate_daily_panchang(date(2026, 8, 18), **KATHMANDU)


def test_rejects_native_path_override(monkeypatch):
    monkeypatch.setenv("SE_EPHE_PATH", "unexpected-ephemeris-directory")
    with pytest.raises(PanchangSourceUnavailable):
        calculate_daily_panchang(date(2026, 8, 18), **KATHMANDU)


def test_sampled_wrap_day_edges_and_budget_fail_closed():
    def sample(second):
        sun = Fraction(second, 86_400)
        return SolarLunarSample(sun, (360 + sun + (second - 1200) / 7200) % 360, "swieph")

    found = estimate_transitions(((0, 2400),), sample)
    wrapped = next(event for event in found.events if event.track == "elongation")
    assert wrapped.utc_bracket[0] <= 1200 <= wrapped.utc_bracket[1]
    assert wrapped.incoming == wrapped.tithi_incoming == 0
    for spans in (((0, 1200),), ((1200, 2400),)):
        edge = estimate_transitions(spans, sample)
        assert edge.boundary_uncertain and not any(
            event.track == "elongation" for event in edge.events
        )
    limited = estimate_transitions(((0, 2400),), sample, evaluation_budget=4)
    assert limited.unavailable == "evaluation_budget" and limited.events == ()
    source_changed = estimate_transitions(
        ((0, 2400),),
        lambda second: sample(second) if second < 1200 else SolarLunarSample(1, 2, "moshier"),
    )
    assert (
        source_changed.unavailable == "sampled_motion_unavailable" and source_changed.events == ()
    )


@pytest.fixture
def anyio_backend():
    return "asyncio"


@pytest.mark.anyio
async def test_local_http_works_and_validates_without_exposing_inputs(test_settings):
    settings = test_settings.model_copy(update={"PANCHANG_ACADEMIC_DEMO_ENABLED": True})
    app = create_app(settings=settings)
    owner = User(id=uuid4(), role=UserRole.USER, is_active=True)
    limiter = InMemoryRateLimiter()
    app.dependency_overrides[get_db] = lambda: None
    app.dependency_overrides[get_settings] = lambda: settings
    app.dependency_overrides[get_rate_limiter] = lambda: limiter
    path = "/api/v1/panchang"
    payload = {"calendar": "BS", "date": "२०८२-०६-०६", **KATHMANDU}
    async with httpx.AsyncClient(
        transport=httpx.ASGITransport(app=app), base_url="http://localhost"
    ) as client:
        assert (await client.get(path)).status_code == 401
        app.dependency_overrides[get_current_user] = lambda: owner
        assert (await client.get(path)).status_code == 204
        for headers in (
            {"Origin": "https://example.test"},
            {"Host": "example.test"},
            {"Forwarded": "for=127.0.0.1"},
        ):
            result = await client.post(path, headers=headers, json=payload)
            assert result.status_code == 404 and result.headers["cache-control"] == "no-store"
        result = await client.post(path, json=payload)
        assert result.status_code == 200 and result.headers["cache-control"] == "no-store", (
            result.text
        )
        assert result.json()["day"] == {"ad": "2025-09-22", "bs": "2082-06-06"}
        month = {"calendar": "BS", "date": payload["date"], "timezone": "Asia/Kathmandu"}
        grid = await client.post(path + "/month", json=month)
        assert grid.status_code == 200 and grid.headers["cache-control"] == "no-store"
        assert grid.json()["days"][5] == result.json()["day"]
        assert grid.json()["events"]
        invalid = await client.post(path + "/month", json={**month, "timezone": "invalid"})
        assert invalid.status_code == 422 and invalid.json()["detail"]["code"] == "invalid_timezone"
        assert result.json()["sunrise"]["events"][0]["utc"].endswith("Z")
        assert "latitude" not in result.json() and "longitude" not in result.json()
        for extra, code in [
            ({"date": "2082-02-99"}, "invalid_bs_date"),
            ({"date": "1989-07-01"}, "bs_date_unconfirmed"),
            ({"calendar": "AD", "date": "2199-01-01"}, "civil_date_out_of_range"),
            ({"latitude": 91}, "invalid_request"),
            ({"longitude": True}, "invalid_request"),
            ({"birth_data": "private-fixture"}, "invalid_request"),
            ({"timezone": "private-fixture"}, "invalid_timezone"),
            ({"evaluation_utc": "2025-09-22T12:00:00+05:45"}, "evaluation_outside_date"),
            (
                {"calendar": "AD", "date": "2011-12-30", "timezone": "Pacific/Apia"},
                "nonexistent_local_date",
            ),
        ]:
            result = await client.post(path, json={**payload, **extra})
            assert result.status_code == 422 and result.json()["detail"]["code"] == code
            assert (
                result.headers["cache-control"] == "no-store"
                and "private-fixture" not in result.text
            )
        assert (await client.post(path, content=b"x" * 1025)).status_code == 413
        assert panchang_api._WORK_SLOT.acquire(blocking=False)
        try:
            busy = await client.post(path, json=payload)
            assert busy.status_code == 503 and busy.headers["retry-after"] == "1"
        finally:
            panchang_api._WORK_SLOT.release()
        for _ in range(4):
            assert (
                await client.post(path, json={**payload, "date": "2082-02-99"})
            ).status_code == 422
        limited = await client.post(path, json=payload)
        assert limited.status_code == 429 and int(limited.headers["retry-after"]) > 0


@pytest.mark.anyio
async def test_default_production_and_nonlocal_activation_denied(test_settings):
    demo = test_settings.model_copy(update={"PANCHANG_ACADEMIC_DEMO_ENABLED": True})
    production = demo.model_copy(update={"ENVIRONMENT": "prod"})
    for transport in (
        httpx.ASGITransport(app=create_app(settings=test_settings)),
        httpx.ASGITransport(app=create_app(settings=production)),
        httpx.ASGITransport(app=create_app(settings=demo), client=("192.0.2.1", 8080)),
    ):
        async with httpx.AsyncClient(transport=transport, base_url="http://127.0.0.1") as client:
            for method in ("GET", "POST"):
                response = await client.request(method, "/api/v1/panchang")
                assert (
                    response.status_code == 404 and response.headers["cache-control"] == "no-store"
                )
