"""Synthetic search cases and separate checks with the installed Swiss Ephemeris."""

from __future__ import annotations

from collections.abc import Callable
from concurrent.futures import ThreadPoolExecutor
from datetime import UTC, datetime, timedelta, timezone
from pathlib import Path

import pytest

import app.calc.ayanamsha as ayanamsha_module
import app.calc.transits as transits
from app.calc.ayanamsha import AyanamshaMode, CalculationError
from app.calc.ephemeris import (
    BodyEphemerisSource,
    CelestialBody,
    EphemerisDateRangeError,
    EphemerisResult,
    NodeType,
    PlanetPosition,
    calculate_positions,
)
from app.calc.houses import normalize_longitude, sign_of
from app.calc.timeconv import utc_to_julian_day
from app.calc.transits import (
    MAX_INGRESS_SPAN,
    STATIONARY_SPEED,
    IngressDirection,
    Motion,
    calculate_transit_positions,
    find_ingresses,
    find_stations,
)

ORIGIN = datetime(2026, 1, 1, tzinfo=UTC)
MERCURY = CelestialBody.MERCURY


def _synthetic_track(
    monkeypatch: pytest.MonkeyPatch,
    track: Callable[[float], tuple[float, float]],
    source_at: Callable[[float], BodyEphemerisSource] = lambda _: "swieph",
) -> list[float]:
    """Use analytic longitude and daily speed. The synthetic time coordinate is in hours."""
    queries: list[float] = []

    def position_at(
        hour: float, body: CelestialBody, _ayanamsha: AyanamshaMode, _node_type: NodeType
    ) -> tuple[PlanetPosition, BodyEphemerisSource]:
        queries.append(hour)
        longitude, speed = track(hour)
        if body == CelestialBody.KETU:
            longitude += 180
        return PlanetPosition(
            name=body.value,
            longitude=normalize_longitude(longitude),
            speed=speed,
            retrograde=speed < 0,
        ), source_at(hour)

    monkeypatch.setattr(
        transits, "utc_to_julian_day", lambda at: (at - ORIGIN).total_seconds() / 3600
    )
    monkeypatch.setattr(transits, "calculate_body_position", position_at)
    return queries


@pytest.mark.parametrize("sense", [-1, 1])
def test_station_identity_uses_fixed_grid_and_confirmed_new_sign(monkeypatch, sense):
    _synthetic_track(monkeypatch, lambda t: (45.0, sense * (t - 3)))
    (event,) = find_stations(MERCURY, ORIGIN, ORIGIN + timedelta(hours=8))
    assert event.at_utc == ORIGIN + timedelta(hours=3, milliseconds=1)
    assert event.sign_index == 1 and event.ephemeris_source == "swieph"
    assert event.direction == ("direct" if sense == 1 else "retrograde")
    assert find_stations(MERCURY, event.at_utc, event.at_utc + timedelta(milliseconds=1)) == (
        event,
    )
    assert find_stations(MERCURY, ORIGIN, event.at_utc) == ()


def test_stations_ignore_tangent_and_near_stationary_motion(monkeypatch):
    for speed in (lambda t: (t - 3) ** 2, lambda t: 1e-8, lambda t: 0.0):
        _synthetic_track(monkeypatch, lambda t: (45.0, speed(t)))
        assert find_stations(MERCURY, ORIGIN, ORIGIN + timedelta(hours=6)) == ()


def test_station_node_symmetry_and_source_conflict(monkeypatch):
    _synthetic_track(monkeypatch, lambda t: (45.0, t - 1))
    end = ORIGIN + timedelta(hours=3)
    assert find_stations(CelestialBody.RAHU, ORIGIN, end) == ()
    (rahu,) = find_stations(CelestialBody.RAHU, ORIGIN, end, node_type=NodeType.TRUE)
    (ketu,) = find_stations(CelestialBody.KETU, ORIGIN, end, node_type=NodeType.TRUE)
    assert rahu.at_utc == ketu.at_utc and rahu.direction == ketu.direction
    assert ketu.sign_index == (rahu.sign_index + 6) % 12 and ketu.event_id != rahu.event_id
    _synthetic_track(
        monkeypatch, lambda t: (45.0, t - 1), lambda t: "swieph" if t < 0 else "moshier"
    )
    with pytest.raises(CalculationError, match="source changed"):
        find_stations(MERCURY, ORIGIN, end)


def test_native_mercury_stations_reverse_measured_speed():
    events = find_stations(MERCURY, ORIGIN, ORIGIN + timedelta(days=100))
    assert {event.direction for event in events} == set(IngressDirection)
    for event in events:
        speeds = [
            next(
                p.speed
                for p in calculate_transit_positions(event.at_utc + offset).positions
                if p.body == MERCURY
            )
            for offset in (-timedelta(minutes=5), timedelta(minutes=5))
        ]
        assert speeds[0] * speeds[1] < 0
        assert (speeds[1] > 0) == (event.direction == IngressDirection.DIRECT)


@pytest.mark.parametrize(
    ("boundary", "rate", "from_sign", "to_sign", "direction"),
    [
        (30, 0.1, 0, 1, IngressDirection.DIRECT),
        (30, -0.1, 1, 0, IngressDirection.RETROGRADE),
        (0, 0.1, 11, 0, IngressDirection.DIRECT),
        (0, -0.1, 0, 11, IngressDirection.RETROGRADE),
    ],
)
def test_synthetic_ingress_directions_and_wrap(
    monkeypatch: pytest.MonkeyPatch,
    boundary: int,
    rate: float,
    from_sign: int,
    to_sign: int,
    direction: IngressDirection,
) -> None:
    _synthetic_track(monkeypatch, lambda t: (boundary + rate * (t - 1), rate * 24))
    (event,) = find_ingresses(MERCURY, ORIGIN, ORIGIN + timedelta(hours=2))
    assert event.at_utc == ORIGIN + timedelta(hours=1)
    assert (event.boundary_longitude, event.from_sign_index, event.to_sign_index) == (
        boundary,
        from_sign,
        to_sign,
    )
    assert event.direction == direction


@pytest.mark.parametrize("at", [timedelta(hours=1, microseconds=500), timedelta(hours=3)])
@pytest.mark.parametrize("rate", [0.1, -0.1])
def test_synthetic_adjacent_intervals_and_timezone_share_canonical_identity(
    monkeypatch: pytest.MonkeyPatch, at: timedelta, rate: float
) -> None:
    root_hours = at.total_seconds() / 3600
    _synthetic_track(monkeypatch, lambda t: (60 + rate * (t - root_hours), 24 * rate))
    start = ORIGIN
    end = ORIGIN + timedelta(hours=4)
    (event,) = find_ingresses(MERCURY, start, end)
    expected = ORIGIN + (
        timedelta(hours=3) if at == timedelta(hours=3) else timedelta(hours=1, milliseconds=1)
    )
    assert event.at_utc == expected
    assert find_ingresses(MERCURY, start, expected) == ()
    assert find_ingresses(MERCURY, expected, end) == (event,)
    offset = timezone(timedelta(hours=5, minutes=45))
    assert find_ingresses(MERCURY, start.astimezone(offset), end.astimezone(offset)) == (event,)
    assert find_ingresses(MERCURY, start, end) == (event,)
    (raman,) = find_ingresses(MERCURY, start, end, ayanamsha=AyanamshaMode.RAMAN)
    assert raman.event_id != event.event_id


def test_synthetic_turn_finds_two_crossings_inside_one_scan_cell(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    _synthetic_track(
        monkeypatch, lambda t: (30 + 0.01 * (0.01 - (t - 1.4) ** 2), -0.48 * (t - 1.4))
    )
    direct, retrograde = find_ingresses(MERCURY, ORIGIN, ORIGIN + timedelta(hours=3))
    assert direct.at_utc == ORIGIN + timedelta(hours=1.3)
    assert retrograde.at_utc == ORIGIN + timedelta(hours=1.5)
    assert (direct.from_sign_index, direct.to_sign_index) == (0, 1)
    assert (retrograde.from_sign_index, retrograde.to_sign_index) == (1, 0)
    assert direct.event_id != retrograde.event_id


@pytest.mark.parametrize("rate", [1e-5 / 24, -1e-5 / 24])
def test_synthetic_opposite_node_ingresses_share_one_timestamp(
    monkeypatch: pytest.MonkeyPatch, rate: float
) -> None:
    # Rahu is still on the old side at 01:00:00.000, while adding 180° rounds
    # Ketu onto its boundary at that tick.
    root = timedelta(hours=1, microseconds=50).total_seconds() / 3600
    _synthetic_track(monkeypatch, lambda t: (30 + rate * (t - root), 24 * rate))
    end = ORIGIN + timedelta(hours=2)
    (rahu,) = find_ingresses(CelestialBody.RAHU, ORIGIN, end, node_type=NodeType.TRUE)
    (ketu,) = find_ingresses(CelestialBody.KETU, ORIGIN, end, node_type=NodeType.TRUE)
    expected = ORIGIN + timedelta(hours=1, milliseconds=1)
    assert ketu.at_utc == rahu.at_utc == expected
    assert (rahu.boundary_longitude, ketu.boundary_longitude) == (30, 210)
    assert ketu.direction == rahu.direction
    assert ketu.from_sign_index == (rahu.from_sign_index + 6) % 12
    assert ketu.to_sign_index == (rahu.to_sign_index + 6) % 12
    assert ketu.event_id != rahu.event_id

    offset = timezone(timedelta(hours=5, minutes=45))
    assert find_ingresses(CelestialBody.KETU, ORIGIN, expected, node_type=NodeType.TRUE) == ()
    assert find_ingresses(
        CelestialBody.KETU,
        expected.astimezone(offset),
        (end + timedelta(hours=2)).astimezone(offset),
        node_type=NodeType.TRUE,
    ) == (ketu,)


@pytest.mark.parametrize("turn_hour", [1.5, 3.0])
def test_synthetic_station_touches_boundary_without_ingress(
    monkeypatch: pytest.MonkeyPatch, turn_hour: float
) -> None:
    _synthetic_track(
        monkeypatch, lambda t: (30 - 0.01 * (t - turn_hour) ** 2, -0.48 * (t - turn_hour))
    )
    assert find_ingresses(MERCURY, ORIGIN, ORIGIN + timedelta(hours=6)) == ()


def test_synthetic_near_stationary_motion_still_crosses(monkeypatch: pytest.MonkeyPatch) -> None:
    speed = STATIONARY_SPEED / 2
    _synthetic_track(monkeypatch, lambda t: (30 - (t - 1) * speed / 24, -speed))
    (event,) = find_ingresses(MERCURY, ORIGIN, ORIGIN + timedelta(hours=2))
    assert event.at_utc == ORIGIN + timedelta(hours=1)
    assert event.direction == IngressDirection.RETROGRADE

    snapshot = EphemerisResult(
        positions={
            "mercury": PlanetPosition(name="mercury", longitude=30, speed=-speed, retrograde=True)
        },
        body_sources={"mercury": "swieph"},
        ephemeris_source="swieph",
    )
    monkeypatch.setattr(transits, "calculate_positions", lambda *_: snapshot)
    (position,) = calculate_transit_positions(ORIGIN).positions
    assert position.sign_index == 1
    assert position.motion == Motion.STATIONARY
    _synthetic_track(monkeypatch, lambda _: (30, 0))
    assert find_ingresses(MERCURY, ORIGIN, ORIGIN + timedelta(hours=6)) == ()


def test_synthetic_multiple_signs_and_bounded_work(monkeypatch: pytest.MonkeyPatch) -> None:
    queries = _synthetic_track(monkeypatch, lambda t: (29 + t / 2, 12))
    events = find_ingresses(MERCURY, ORIGIN, ORIGIN + timedelta(days=10))
    assert [e.boundary_longitude for e in events] == [30, 60, 90, 120]
    assert len(queries) <= 210

    queries = _synthetic_track(monkeypatch, lambda _: (45, 0))
    assert find_ingresses(MERCURY, ORIGIN, ORIGIN + MAX_INGRESS_SPAN) == ()
    assert len(queries) <= 2932


def test_invalid_inputs_rejected_before_ephemeris(monkeypatch: pytest.MonkeyPatch) -> None:
    queries = _synthetic_track(monkeypatch, lambda _: (45, 0))
    end = ORIGIN + timedelta(days=1)
    with pytest.raises(ValueError, match="timezone-aware"):
        calculate_transit_positions(ORIGIN.replace(tzinfo=None))
    with pytest.raises(ValueError, match="timezone-aware"):
        find_ingresses(MERCURY, ORIGIN, end.replace(tzinfo=None))
    for bound in (
        ORIGIN,
        ORIGIN - timedelta(days=1),
        ORIGIN + MAX_INGRESS_SPAN + timedelta(seconds=1),
    ):
        with pytest.raises(ValueError, match="at most 366 days"):
            find_ingresses(MERCURY, ORIGIN, bound)
    with pytest.raises(ValueError, match="CelestialBody"):
        find_ingresses("uranus", ORIGIN, end)  # type: ignore[arg-type]
    with pytest.raises(ValueError, match="AyanamshaMode"):
        find_ingresses(MERCURY, ORIGIN, end, ayanamsha="unsupported")  # type: ignore[arg-type]
    with pytest.raises(ValueError, match="NodeType"):
        calculate_transit_positions(ORIGIN, node_type="unsupported")  # type: ignore[arg-type]
    assert queries == []


def test_synthetic_source_change_and_native_failure_abort_search(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    _synthetic_track(monkeypatch, lambda _: (12, 0), lambda t: "swieph" if t < 3 else "moshier")
    end = ORIGIN + timedelta(hours=6)
    with pytest.raises(CalculationError, match="source changed"):
        find_ingresses(MERCURY, ORIGIN, end)

    def fail(hour: float) -> tuple[float, float]:
        if hour > 3:
            raise CalculationError("Invalid ephemeris result.")
        return 30 + hour - 1, 24

    _synthetic_track(monkeypatch, fail)
    with pytest.raises(CalculationError, match="Invalid ephemeris result"):
        find_ingresses(MERCURY, ORIGIN, end)


def test_real_snapshot_matches_natal_and_uses_measured_true_node_motion() -> None:
    at = datetime(2026, 1, 8, tzinfo=UTC)
    result = calculate_transit_positions(at, node_type=NodeType.TRUE)
    natal = calculate_positions(utc_to_julian_day(at), node_type=NodeType.TRUE)
    assert result.at_utc == at
    assert set(p.body for p in result.positions) == set(CelestialBody)
    assert result.ephemeris_source == natal.ephemeris_source == "swieph"
    for p in result.positions:
        assert (p.longitude, p.speed, p.ephemeris_source) == (
            natal.positions[p.body].longitude,
            natal.positions[p.body].speed,
            natal.body_sources[p.body],
        )
        assert p.sign_index == sign_of(p.longitude)
    rahu, ketu = result.positions[-2:]
    assert ketu.longitude == normalize_longitude(rahu.longitude + 180)
    assert ketu.motion == rahu.motion == Motion.DIRECT
    assert ketu.speed == rahu.speed > 0
    assert natal.positions["rahu"].retrograde
    assert natal.positions["ketu"].retrograde
    assert calculate_transit_positions(at).positions[-2].motion == Motion.RETROGRADE


def test_real_positions_default_to_current_utc() -> None:
    before = datetime.now(UTC)
    result = calculate_transit_positions()
    assert before <= result.at_utc <= datetime.now(UTC)
    assert result.at_utc.tzinfo is UTC


@pytest.mark.parametrize(
    ("body", "day", "from_sign", "to_sign"),
    [
        (CelestialBody.SUN, datetime(2026, 4, 14, tzinfo=UTC), 11, 0),
        (MERCURY, datetime(2026, 7, 7, tzinfo=UTC), 3, 2),
        (CelestialBody.JUPITER, datetime(2026, 6, 1, tzinfo=UTC), 2, 3),
        (CelestialBody.RAHU, datetime(2026, 12, 5, tzinfo=UTC), 10, 9),
        (CelestialBody.KETU, datetime(2026, 12, 5, tzinfo=UTC), 4, 3),
    ],
)
def test_real_ingresses_match_minute_scan_of_natal_ephemeris(
    body: CelestialBody, day: datetime, from_sign: int, to_sign: int
) -> None:
    (event,) = find_ingresses(body, day, day + timedelta(days=1))
    assert event.ephemeris_source == "swieph"
    assert (event.from_sign_index, event.to_sign_index) == (from_sign, to_sign)

    def natal_sign(at: datetime) -> int:
        return sign_of(calculate_positions(utc_to_julian_day(at)).positions[body].longitude)

    assert natal_sign(day) == from_sign
    minute = timedelta(minutes=1)
    minute_samples = (day + i * minute for i in range(1, 1441))
    first_entered = next(tick for tick in minute_samples if natal_sign(tick) == to_sign)
    assert first_entered - minute <= event.at_utc <= first_entered
    assert natal_sign(event.at_utc - timedelta(seconds=1)) == from_sign
    assert natal_sign(event.at_utc + timedelta(seconds=1)) == to_sign


def test_real_fallback_and_out_of_coverage(monkeypatch: pytest.MonkeyPatch, tmp_path: Path) -> None:
    monkeypatch.setattr(ayanamsha_module, "EPHE_DIR", tmp_path)
    assert calculate_transit_positions(ORIGIN).ephemeris_source == "mixed"
    day = datetime(2026, 4, 14, tzinfo=UTC)
    (event,) = find_ingresses(CelestialBody.SUN, day, day + timedelta(days=1))
    assert event.ephemeris_source == "moshier"

    outside = datetime(4900, 1, 1, tzinfo=UTC)
    with pytest.raises(EphemerisDateRangeError):
        calculate_transit_positions(outside)
    with pytest.raises(EphemerisDateRangeError):
        find_ingresses(CelestialBody.SUN, outside, outside + timedelta(days=1))


def test_real_ingress_search_isolates_concurrent_sidereal_modes() -> None:
    day = datetime(2026, 4, 9, tzinfo=UTC)

    def search(mode: AyanamshaMode) -> datetime:
        (event,) = find_ingresses(CelestialBody.SUN, day, day + timedelta(days=10), ayanamsha=mode)
        assert event.ayanamsha == mode
        return event.at_utc

    modes = [AyanamshaMode.LAHIRI, AyanamshaMode.RAMAN]
    expected = {mode: search(mode) for mode in modes}
    assert len(set(expected.values())) == 2
    with ThreadPoolExecutor(max_workers=4) as pool:
        assert list(pool.map(search, modes * 8)) == [expected[mode] for mode in modes * 8]
