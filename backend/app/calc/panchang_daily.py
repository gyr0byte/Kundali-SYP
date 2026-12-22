"""Daily Panchang for the pinned, provisional local academic method."""

from ctypes import byref, c_double, c_int, create_string_buffer
from dataclasses import dataclass
from datetime import UTC, date, datetime, timedelta
from fractions import Fraction
from hashlib import file_digest
from importlib.metadata import version
from os import fsdecode, getenv
from pathlib import Path
from typing import Literal
from zoneinfo import ZoneInfo

from swisseph_ffi import (  # type: ignore[import-untyped]
    SE_MOON,
    SE_SIDM_LAHIRI,
    SE_SUN,
    SEFLG_SIDEREAL,
    SEFLG_SPEED,
    SEFLG_SWIEPH,
)

from app.calc import ayanamsha, panchang, panchang_estimates, panchang_horizon
from app.calc.bikram_sambat import CALENDAR_DATA_VERSION, CalendarDateError, ad_to_bs
from app.calc.civil_dates import civil_date_spans
from app.calc.ephemeris import _calc_single_body
from app.calc.panchang_transitions import SolarLunarSample
from app.calc.timeconv import utc_to_julian_day
from app.calc.timezones import load_timezone

METHOD = "panchang-lahiri-academic-v1"
MIN_DAY, MAX_DAY = date(1801, 1, 1), date(2198, 12, 31)
POINT_GUARD_SECONDS = 60
_HORIZON_EDGE_SECONDS = 1
_EPOCH = datetime(1970, 1, 1, tzinfo=UTC)
_UNIX_JD = 2440587.5
_FLAGS = SEFLG_SWIEPH | SEFLG_SIDEREAL | SEFLG_SPEED
_NATIVE = "2.10.03"
_BINDING = "1.0.0"
_FILES = (
    ("sepl_18.se1", "ca1393ceab3a44fbc895887cf789c68819ae6a1cbc9b22225872dbe4ccd99a66"),
    ("semo_18.se1", "1ca07bd67c24374d77226180c20a4f9996cba013697894810518e7eb582ca4f7"),
)


class PanchangSourceUnavailable(ayanamsha.CalculationError):
    """The pinned Swiss Sun/Moon model could not be verified."""


class PanchangInputError(ValueError):
    def __init__(self, code: Literal["civil_date_out_of_range", "evaluation_outside_date"]) -> None:
        self.code = code


@dataclass(frozen=True)
class Stamp:
    utc: datetime
    local: str
    utc_offset_seconds: int


@dataclass(frozen=True)
class CalendarDay:
    ad: date
    bs: str | None


@dataclass(frozen=True)
class SkyPoint:
    time: Stamp
    vara: int
    tithi: panchang.Tithi | None
    nakshatra: panchang.IndexedLimb | None
    yoga: panchang.IndexedLimb | None
    karana: panchang.IndexedLimb | None


@dataclass(frozen=True)
class HorizonReading:
    events: tuple[Stamp, ...]
    status: Literal["candidate", "unavailable"]
    reason: (
        Literal[
            "no_event_in_span",
            "native_no_crossing",
            "engine_error",
            "budget_exhausted",
            "civil_boundary_uncertain",
        ]
        | None
    ) = None


@dataclass(frozen=True)
class Change:
    limb: Literal["tithi", "nakshatra", "yoga", "karana"]
    incoming: panchang.Tithi | panchang.IndexedLimb


@dataclass(frozen=True)
class TransitionReading:
    bracket: tuple[Stamp, Stamp]
    changes: tuple[Change, ...]
    status: Literal["provisional"] = "provisional"


@dataclass(frozen=True)
class Provenance:
    ayanamsha: Literal["lahiri"] = "lahiri"
    sun: Literal["swieph"] = "swieph"
    moon: Literal["swieph"] = "swieph"
    native_version: str = _NATIVE
    binding_version: str = _BINDING
    tzdata_version: str = version("tzdata")
    ephemeris_release: Literal["DE441"] = "DE441"
    file_sha256: tuple[tuple[str, str], ...] = _FILES
    angular_flags: Literal["SWIEPH|SIDEREAL|SPEED"] = "SWIEPH|SIDEREAL|SPEED"
    time_basis: Literal["utc-as-ut"] = "utc-as-ut"
    bs_calendar: str = CALENDAR_DATA_VERSION
    horizon_method: str = panchang_horizon.METHOD
    horizon_source: Literal["swieph-requested-point-checks-only"] = (
        "swieph-requested-point-checks-only"
    )
    transition_method: str = panchang_estimates.METHOD
    grid_seconds: int = panchang_estimates.GRID_SECONDS
    root_bracket_seconds: float = float(panchang_estimates.ROOT_SECONDS)
    point_guard_seconds: int = POINT_GUARD_SECONDS


@dataclass(frozen=True)
class DailyPanchang:
    day: CalendarDay
    previous: CalendarDay | None
    next: CalendarDay | None
    timezone: str
    vara: int
    civil_spans: tuple[tuple[Stamp, Stamp], ...]
    reference: SkyPoint
    sunrise: HorizonReading
    sunset: HorizonReading
    at_sunrise: SkyPoint | None
    transitions: tuple[TransitionReading, ...]
    transition_status: Literal["sampled", "unavailable"]
    transition_unavailable: panchang_estimates.EstimateFailure | None
    boundary_uncertain: bool
    ordering_uncertain: bool
    methodology: str = METHOD
    provenance: Provenance = Provenance()
    coverage: Literal["uncertified"] = "uncertified"


class _SwissSamples:
    def __init__(self) -> None:
        self.files = tuple((ayanamsha.EPHE_DIR / name).resolve() for name, _ in _FILES)
        try:
            # Native SE_EPHE_PATH takes precedence over the application's configured files.
            if getenv("SE_EPHE_PATH") or version("swisseph-ffi") != _BINDING:
                raise PanchangSourceUnavailable
            for path, (_, expected) in zip(self.files, _FILES, strict=True):
                with path.open("rb") as data:
                    if file_digest(data, "sha256").hexdigest() != expected:
                        raise PanchangSourceUnavailable
        except OSError:
            raise PanchangSourceUnavailable from None
        self.samples: dict[Fraction, SolarLunarSample] = {}

    def __call__(self, second: Fraction) -> SolarLunarSample:
        if second not in self.samples:
            result = (c_double * 6)()
            error = create_string_buffer(256)
            jd = utc_to_julian_day(_utc(second))
            with ayanamsha.SWE_LOCK:
                engine = ayanamsha.get_swe_engine()
                if not self.samples and engine.swe_version(error) != _NATIVE.encode("ascii"):
                    raise PanchangSourceUnavailable
                engine.swe_set_sid_mode(SE_SIDM_LAHIRI, 0, 0)
                sun, _, sun_source = _calc_single_body(
                    engine, jd, SE_SUN, _FLAGS, "Sun", result, error
                )
                moon, _, moon_source = _calc_single_body(
                    engine, jd, SE_MOON, _FLAGS, "Moon", result, error
                )
                if (sun_source, moon_source) != ("swieph", "swieph"):
                    raise PanchangSourceUnavailable
                for slot, expected in enumerate(self.files):
                    start, end, release = c_double(), c_double(), c_int()
                    opened = engine.swe_get_current_file_data(
                        slot, byref(start), byref(end), byref(release)
                    )
                    if not opened or Path(fsdecode(opened)) != expected or release.value != 441:
                        raise PanchangSourceUnavailable
            self.samples[second] = SolarLunarSample(sun, moon, "swieph")
        return self.samples[second]


def _utc(second: int | Fraction) -> datetime:
    return _EPOCH + timedelta(seconds=float(second))


def _stamp(utc: datetime, zone: ZoneInfo) -> Stamp:
    local = utc.astimezone(zone)
    return Stamp(
        utc,
        local.isoformat(timespec="milliseconds"),
        int((local.utcoffset() or timedelta()).total_seconds()),
    )


def calendar_day(day: date) -> CalendarDay:
    try:
        bs = ad_to_bs(day).isoformat()
    except CalendarDateError:
        bs = None
    return CalendarDay(day, bs)


def _point(second: Fraction, zone: ZoneInfo, day: date, samples: _SwissSamples) -> SkyPoint:
    # Sample stability around the anchor. This guard is not an astronomical error bound.
    values = [samples(second + offset) for offset in (-POINT_GUARD_SECONDS, 0, POINT_GUARD_SECONDS)]
    tithis = [panchang.tithi(s.solar, s.lunar) for s in values]
    stars = [panchang.nakshatra(s.lunar) for s in values]
    yogas = [panchang.nitya_yoga(s.solar, s.lunar) for s in values]
    karanas = [panchang.karana(s.solar, s.lunar) for s in values]
    return SkyPoint(
        _stamp(_utc(second), zone),
        panchang.civil_vara(day),
        tithis[1] if len(set(tithis)) == 1 else None,
        stars[1] if len(set(stars)) == 1 else None,
        yogas[1] if len(set(yogas)) == 1 else None,
        karanas[1] if len(set(karanas)) == 1 else None,
    )


def _horizon_reading(
    search: panchang_horizon.HorizonSearch,
    kind: panchang_horizon.EventKind,
    spans: tuple[tuple[int, int], ...],
    zone: ZoneInfo,
    samples: _SwissSamples,
) -> HorizonReading:
    status = search.rise_status if kind == "rise" else search.set_status
    if status != "found":
        return HorizonReading((), "unavailable", status)
    events = []
    for event in search.events:
        if event.kind != kind:
            continue
        second = Fraction((event.julian_day_ut - _UNIX_JD) * 86_400)
        if not any(
            start + _HORIZON_EDGE_SECONDS < second < end - _HORIZON_EDGE_SECONDS
            for start, end in spans
        ):
            return HorizonReading((), "unavailable", "civil_boundary_uncertain")
        samples(second)
        events.append(_stamp(_utc(second), zone))
    return HorizonReading(tuple(events), "candidate")


def _transition(event: panchang_estimates.EstimatedTransition, zone: ZoneInfo) -> TransitionReading:
    changes: tuple[Change, ...]
    if event.track == "elongation":
        angle = 6 * event.incoming
        changes = (Change("karana", panchang.karana(0, angle)),)
        if event.tithi_incoming is not None:
            changes = (Change("tithi", panchang.tithi(0, angle)), *changes)
    elif event.track == "moon":
        changes = (Change("nakshatra", panchang.nakshatra(Fraction(40 * event.incoming, 3))),)
    else:
        changes = (Change("yoga", panchang.nitya_yoga(0, Fraction(40 * event.incoming, 3))),)
    start, end = event.utc_bracket
    return TransitionReading((_stamp(_utc(start), zone), _stamp(_utc(end), zone)), changes)


def calculate_daily_panchang(
    day: date,
    *,
    timezone: str,
    latitude: float,
    longitude: float,
    evaluation_utc: datetime | None = None,
) -> DailyPanchang:
    if not MIN_DAY <= day <= MAX_DAY:
        raise PanchangInputError("civil_date_out_of_range")
    spans = civil_date_spans(day, timezone)
    zone = load_timezone(timezone)
    if evaluation_utc is None:
        start, end = max(spans, key=lambda span: span[1] - span[0])
        reference = Fraction(start + end, 2)
    else:
        if evaluation_utc.utcoffset() != timedelta(0):
            raise PanchangInputError("evaluation_outside_date")
        reference = (evaluation_utc - _EPOCH) // timedelta(microseconds=1) / Fraction(1_000_000)
        if not any(start <= reference < end for start, end in spans):
            raise PanchangInputError("evaluation_outside_date")

    samples = _SwissSamples()
    point = _point(reference, zone, day, samples)
    # Native rise/set has no effective-source return flag. Check the civil span edges and
    # any returned candidates against the pinned files before exposing model-relative times.
    for start, end in spans:
        samples(Fraction(start))
        samples(Fraction(end))
    observer = panchang_horizon.HorizonObserver(
        longitude=longitude, latitude=latitude, altitude_m=0
    )
    horizon = panchang_horizon.research_horizon(spans, observer)
    sunrise = _horizon_reading(horizon, "rise", spans, zone, samples)
    sunset = _horizon_reading(horizon, "set", spans, zone, samples)
    rise = next((event for event in horizon.events if event.kind == "rise"), None)
    at_sunrise = None
    if rise is not None and sunrise.status == "candidate":
        at_sunrise = _point(Fraction((rise.julian_day_ut - _UNIX_JD) * 86_400), zone, day, samples)
    estimates = panchang_estimates.estimate_transitions(spans, samples)
    return DailyPanchang(
        day=calendar_day(day),
        previous=calendar_day(day - timedelta(days=1)) if day > MIN_DAY else None,
        next=calendar_day(day + timedelta(days=1)) if day < MAX_DAY else None,
        timezone=timezone,
        vara=panchang.civil_vara(day),
        civil_spans=tuple(
            (_stamp(_utc(start), zone), _stamp(_utc(end), zone)) for start, end in spans
        ),
        reference=point,
        sunrise=sunrise,
        sunset=sunset,
        at_sunrise=at_sunrise,
        transitions=tuple(_transition(event, zone) for event in estimates.events),
        transition_status="unavailable" if estimates.unavailable else "sampled",
        transition_unavailable=estimates.unavailable,
        boundary_uncertain=estimates.boundary_uncertain,
        ordering_uncertain=estimates.ordering_uncertain,
    )
