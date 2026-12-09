"""Inactive research adapter for the visible upper-limb flat-horizon candidate."""

from ctypes import c_double, create_string_buffer
from dataclasses import dataclass
from datetime import UTC, datetime, timedelta
from math import isfinite, nextafter
from typing import Final, Literal

from swisseph_ffi import (  # type: ignore[import-untyped]
    SE_CALC_RISE,
    SE_CALC_SET,
    SE_SUN,
    SEFLG_SWIEPH,
)

from app.calc.ayanamsha import SWE_LOCK, get_swe_engine
from app.calc.civil_dates import MAX_DATE, MIN_DATE
from app.calc.timeconv import utc_to_julian_day

METHOD: Final = "visible-upper-limb-flat-v1"
_EPOCH = datetime(1970, 1, 1, tzinfo=UTC)
_MIN_SECOND = (MIN_DATE - _EPOCH.date()).days * 86_400 - 86_400
_MAX_SECOND = (MAX_DATE - _EPOCH.date()).days * 86_400 + 2 * 86_400
# A native root can be returned again with a slightly different last bit.
# Allow one native final bracket (2 hours / 2**20) plus floating-point headroom.
_REPLAY_TOLERANCE_DAYS = 0.02 / 86_400
EventKind = Literal["rise", "set"]
Status = Literal[
    "found", "no_event_in_span", "native_no_crossing", "engine_error", "budget_exhausted"
]


@dataclass(frozen=True)
class HorizonObserver:
    longitude: float
    latitude: float
    altitude_m: float


@dataclass(frozen=True)
class HorizonEvent:
    kind: EventKind
    julian_day_ut: float


@dataclass(frozen=True)
class HorizonSearch:
    observer: HorizonObserver
    events: tuple[HorizonEvent, ...]
    rise_status: Status
    set_status: Status
    method: Literal["visible-upper-limb-flat-v1"] = METHOD
    requested_backend: Literal["swieph"] = "swieph"


def _native_event(seed: float, observer: HorizonObserver, flag: int) -> tuple[int, float]:
    # The default rise mode denotes topocentric visible upper limb with
    # refraction at a flat 0° horizon. Pressure 0 requests the native estimate.
    geopos = (c_double * 3)(observer.longitude, observer.latitude, observer.altitude_m)
    result, error = (c_double * 10)(), create_string_buffer(256)
    with SWE_LOCK:
        status = get_swe_engine().swe_rise_trans(
            seed, SE_SUN, None, SEFLG_SWIEPH, flag, geopos, 0.0, 15.0, result, error
        )
    return status, result[0]


def research_horizon(
    spans: tuple[tuple[int, int], ...], observer: HorizonObserver
) -> HorizonSearch:
    """Return native candidates in supplied half-open spans with a shared call cap.

    Native return status describes the event search rather than ephemeris
    source. The result carries no source, completeness or boundary certificate.
    """
    coordinates = (observer.longitude, observer.latitude, observer.altitude_m)
    if (
        any(
            isinstance(n, bool) or not isinstance(n, (float, int)) or not isfinite(n)
            for n in coordinates
        )
        or not -180 <= observer.longitude <= 180
        or not -90 <= observer.latitude <= 90
        or observer.altitude_m != 0
    ):
        raise ValueError("Invalid observer for the sea-level horizon candidate")
    if (
        not spans
        or len(spans) > 6
        or any(type(t) is not int for span in spans for t in span)
        or any(not _MIN_SECOND <= start < end <= _MAX_SECOND for start, end in spans)
        or any(a[1] > b[0] for a, b in zip(spans, spans[1:], strict=False))
        or spans[-1][1] - spans[0][0] > 52 * 3600
    ):
        raise ValueError("Invalid civil spans for the horizon candidate")

    calls_left = 12
    events: set[HorizonEvent] = set()
    statuses: dict[EventKind, Status] = {}
    try:
        # Adjacent spans can be searched together, keeping the same UTC preimage.
        merged: list[tuple[int, int]] = []
        for start, end in spans:
            if merged and merged[-1][1] == start:
                merged[-1] = (merged[-1][0], end)
            else:
                merged.append((start, end))
        limits = [
            (
                utc_to_julian_day(_EPOCH + timedelta(seconds=start)),
                utc_to_julian_day(_EPOCH + timedelta(seconds=end)),
            )
            for start, end in merged
        ]
        kinds: tuple[tuple[EventKind, int], ...] = (("rise", SE_CALC_RISE), ("set", SE_CALC_SET))
        for kind, flag in kinds:
            no_crossing = True
            for start_jd, end_jd in limits:
                seed = nextafter(start_jd, float("-inf"))
                previous: float | None = None
                while True:
                    if not calls_left:
                        return HorizonSearch(observer, (), "budget_exhausted", "budget_exhausted")
                    calls_left -= 1
                    status, hit = _native_event(seed, observer, flag)
                    if status == -2:
                        break
                    no_crossing = False
                    if status != 0 or not isfinite(hit):
                        return HorizonSearch(observer, (), "engine_error", "engine_error")
                    if previous is not None and abs(hit - previous) <= _REPLAY_TOLERANCE_DAYS:
                        seed = nextafter(
                            max(seed, hit, previous) + _REPLAY_TOLERANCE_DAYS, float("inf")
                        )
                        continue
                    if hit < seed:
                        return HorizonSearch(observer, (), "engine_error", "engine_error")
                    if hit >= end_jd:
                        break
                    if hit >= start_jd:
                        events.add(HorizonEvent(kind, hit))
                    previous = hit
                    seed = nextafter(hit, float("inf"))
            statuses[kind] = (
                "found"
                if any(event.kind == kind for event in events)
                else "native_no_crossing"
                if no_crossing
                else "no_event_in_span"
            )
    except Exception:
        return HorizonSearch(observer, (), "engine_error", "engine_error")
    return HorizonSearch(
        observer,
        tuple(sorted(events, key=lambda e: (e.julian_day_ut, e.kind))),
        statuses["rise"],
        statuses["set"],
    )
