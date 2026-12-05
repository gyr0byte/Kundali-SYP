"""Transit computation and ingress detection."""

from __future__ import annotations

from collections.abc import Callable, Iterator
from dataclasses import dataclass
from datetime import UTC, datetime, timedelta
from enum import StrEnum
from math import remainder
from typing import Final

from app.calc.ayanamsha import AyanamshaMode, CalculationError
from app.calc.ephemeris import (
    BodyEphemerisSource,
    CelestialBody,
    EphemerisDateRangeError,
    EphemerisSource,
    NodeType,
    PlanetPosition,
    calculate_body_position,
    calculate_positions,
)
from app.calc.houses import sign_of
from app.calc.timeconv import utc_to_julian_day

MAX_INGRESS_SPAN = timedelta(days=366)
INGRESS_METHOD: Final = "ingress-v1"
STATIONARY_SPEED = 1e-5  # degrees per day
_EPOCH = datetime(1970, 1, 1, tzinfo=UTC)
_TICK = timedelta(milliseconds=1)
_SCAN_STEP = timedelta(hours=3) // _TICK


class Motion(StrEnum):
    DIRECT = "direct"
    RETROGRADE = "retrograde"
    STATIONARY = "stationary"


class IngressDirection(StrEnum):
    DIRECT = "direct"
    RETROGRADE = "retrograde"


@dataclass(frozen=True)
class TransitPosition:
    body: CelestialBody
    longitude: float
    sign_index: int
    speed: float  # degrees per day
    motion: Motion
    ephemeris_source: BodyEphemerisSource


@dataclass(frozen=True)
class TransitPositions:
    at_utc: datetime
    julian_day: float
    ayanamsha: AyanamshaMode
    node_type: NodeType
    ephemeris_source: EphemerisSource
    positions: tuple[TransitPosition, ...]


@dataclass(frozen=True)
class IngressEvent:
    event_id: str
    body: CelestialBody
    at_utc: datetime
    boundary_longitude: int
    from_sign_index: int
    to_sign_index: int
    direction: IngressDirection
    ayanamsha: AyanamshaMode
    node_type: NodeType
    ephemeris_source: BodyEphemerisSource


@dataclass(frozen=True)
class IngressSearch:
    events: tuple[IngressEvent, ...]
    ephemeris_source: BodyEphemerisSource


def ingress_event_id(
    body: CelestialBody,
    ayanamsha: AyanamshaMode,
    node_type: NodeType,
    boundary: int,
    direction: IngressDirection,
    at: datetime,
) -> str:
    elapsed = _as_utc(at) - _EPOCH
    tick, sub_tick = divmod(elapsed, _TICK)
    if sub_tick:
        raise ValueError("Ingress time must fall on the calculation grid.")
    return f"{INGRESS_METHOD}:{body}:{ayanamsha}:{node_type}:{boundary}:{direction}:{tick}"


def _as_utc(at: datetime) -> datetime:
    if not isinstance(at, datetime) or at.utcoffset() is None:
        raise ValueError("Transit times must be timezone-aware datetimes.")
    try:
        return at.astimezone(UTC)
    except OverflowError as exc:
        raise ValueError("Transit time cannot be represented in UTC.") from exc


def _motion(speed: float) -> Motion:
    if abs(speed) <= STATIONARY_SPEED:
        return Motion.STATIONARY
    return Motion.DIRECT if speed > 0.0 else Motion.RETROGRADE


def calculate_transit_positions(
    at: datetime | None = None,
    *,
    ayanamsha: AyanamshaMode = AyanamshaMode.LAHIRI,
    node_type: NodeType = NodeType.MEAN,
) -> TransitPositions:
    """Return sidereal positions at an aware instant, defaulting to the current UTC time."""
    ayanamsha = AyanamshaMode(ayanamsha)
    node_type = NodeType(node_type)
    at_utc = datetime.now(UTC) if at is None else _as_utc(at)
    jd = utc_to_julian_day(at_utc)
    result = calculate_positions(jd, ayanamsha, node_type)
    return TransitPositions(
        at_utc=at_utc,
        julian_day=jd,
        ayanamsha=ayanamsha,
        node_type=node_type,
        ephemeris_source=result.ephemeris_source,
        positions=tuple(
            TransitPosition(
                body=CelestialBody(name),
                longitude=position.longitude,
                sign_index=sign_of(position.longitude),
                speed=position.speed,
                motion=_motion(position.speed),
                ephemeris_source=result.body_sources[name],
            )
            for name, position in result.positions.items()
        ),
    )


@dataclass(frozen=True)
class _Sample:
    tick: int
    longitude: float
    speed: float


def _bisect(
    sample: Callable[[int], _Sample],
    left: _Sample,
    right: _Sample,
    reached: Callable[[_Sample], bool],
) -> _Sample:
    """Return the first tick on the reached side of a locally bracketed transition."""
    while right.tick - left.tick > 1:
        middle = sample((left.tick + right.tick) // 2)
        if reached(middle):
            right = middle
        else:
            left = middle
    return right


def _scan_samples(
    sample: Callable[[int], _Sample], first_tick: int, last_tick: int
) -> Iterator[_Sample]:
    left = sample(first_tick)
    yield left
    for tick in range(first_tick + _SCAN_STEP, last_tick + 1, _SCAN_STEP):
        right = sample(tick)
        if (left.speed < 0 < right.speed) or (right.speed < 0 < left.speed):
            increasing_speed = right.speed > 0
            turn = _bisect(
                sample, left, right, lambda x: x.speed >= 0 if increasing_speed else x.speed <= 0
            )
            if turn.tick - 1 > left.tick:
                yield sample(turn.tick - 1)
            if turn.tick < right.tick:
                yield turn
        yield right
        left = right


def _crossing(left: _Sample, right: _Sample) -> tuple[int, int] | None:
    change = remainder(right.longitude - left.longitude, 360.0)
    if abs(change) >= 30.0:
        raise CalculationError("Transit longitude moved too far between search samples.")
    if change == 0:
        return None

    sign = sign_of(left.longitude)
    direction = 1 if change > 0 else -1
    if direction > 0:
        sign += 1
    elif left.longitude == sign * 30:
        sign -= 1
    boundary = (sign % 12) * 30
    if direction * remainder(right.longitude - boundary, 360.0) >= 0:
        return boundary, direction
    return None


def _find_crossings(
    sample: Callable[[int], _Sample], first_tick: int, last_tick: int
) -> Iterator[tuple[_Sample, int, int]]:
    samples = _scan_samples(sample, first_tick, last_tick)
    left = next(samples)
    exact_contact: tuple[_Sample, int, int] | None = None
    for right in samples:
        if exact_contact is not None:
            contact, boundary, direction = exact_contact
            if right.longitude != boundary:
                if direction * remainder(right.longitude - boundary, 360.0) > 0:
                    yield contact, boundary, direction
                exact_contact = None

        crossing = _crossing(left, right)
        if crossing is not None:
            boundary, direction = crossing
            root = _bisect(
                sample,
                left,
                right,
                lambda x: direction * remainder(x.longitude - boundary, 360.0) >= 0,
            )
            if right.longitude == boundary:
                # Check the exit side of an exact contact before deciding if it was a crossing.
                exact_contact = (root, boundary, direction)
            else:
                yield root, boundary, direction
        left = right


def find_ingresses(
    body: CelestialBody,
    start: datetime,
    end: datetime,
    *,
    ayanamsha: AyanamshaMode = AyanamshaMode.LAHIRI,
    node_type: NodeType = NodeType.MEAN,
) -> tuple[IngressEvent, ...]:
    """Find one body's sign crossings with canonical UTC times in [start, end)."""
    return search_ingresses(body, start, end, ayanamsha=ayanamsha, node_type=node_type).events


def search_ingresses(
    body: CelestialBody,
    start: datetime,
    end: datetime,
    *,
    ayanamsha: AyanamshaMode = AyanamshaMode.LAHIRI,
    node_type: NodeType = NodeType.MEAN,
) -> IngressSearch:
    """Find crossings and report the sampled track's source even when it has no events."""
    body = CelestialBody(body)
    ayanamsha = AyanamshaMode(ayanamsha)
    node_type = NodeType(node_type)
    start, end = _as_utc(start), _as_utc(end)
    if not timedelta(0) < end - start <= MAX_INGRESS_SPAN:
        raise ValueError("Ingress search must span more than zero and at most 366 days.")

    # Use the same UTC scan cells even when a caller subdivides the search.
    start_offset, end_offset = start - _EPOCH, end - _EPOCH
    step = _SCAN_STEP * _TICK
    first = ((start_offset - datetime.resolution) // step) * _SCAN_STEP
    last = (end_offset // step + 2) * _SCAN_STEP

    # Search the same native longitude for opposite node events. Adding 180°
    # before refinement can round Ketu onto a boundary one sample early.
    sampled_body = CelestialBody.RAHU if body == CelestialBody.KETU else body
    source: BodyEphemerisSource | None = None

    def sample(tick: int) -> _Sample:
        nonlocal source
        try:
            instant = _EPOCH + tick * _TICK
        except OverflowError as exc:
            raise EphemerisDateRangeError(
                "Ingress search extends beyond representable UTC."
            ) from exc
        position: PlanetPosition
        position, reported_source = calculate_body_position(
            utc_to_julian_day(instant), sampled_body, ayanamsha, node_type
        )
        if source is not None and source != reported_source:
            raise CalculationError("Ephemeris source changed within the ingress search.")
        source = reported_source
        return _Sample(tick, position.longitude, position.speed)

    events: list[IngressEvent] = []
    for root, boundary, sense in _find_crossings(sample, first, last):
        at_utc = _EPOCH + root.tick * _TICK
        if start <= at_utc < end:
            if body == CelestialBody.KETU:
                boundary = (boundary + 180) % 360
            upper_sign = boundary // 30
            lower_sign = (upper_sign - 1) % 12
            direction = IngressDirection.DIRECT if sense > 0 else IngressDirection.RETROGRADE
            assert source is not None  # Every crossing comes from sampled positions.
            events.append(
                IngressEvent(
                    event_id=ingress_event_id(
                        body, ayanamsha, node_type, boundary, direction, at_utc
                    ),
                    body=body,
                    at_utc=at_utc,
                    boundary_longitude=boundary,
                    from_sign_index=lower_sign if sense > 0 else upper_sign,
                    to_sign_index=upper_sign if sense > 0 else lower_sign,
                    direction=direction,
                    ayanamsha=ayanamsha,
                    node_type=node_type,
                    ephemeris_source=source,
                )
            )
    assert source is not None  # Every successful search samples the padded grid.
    return IngressSearch(events=tuple(events), ephemeris_source=source)
