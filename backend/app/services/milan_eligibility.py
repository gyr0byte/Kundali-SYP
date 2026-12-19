"""Prepare scoring-independent Moon evidence from verified chart snapshots."""

from dataclasses import dataclass
from fractions import Fraction
from typing import Literal

from app.api.schemas.chart import ChartSnapshotResponse, MoonSnapshotResponse, SnapshotResponse
from app.calc.ayanamsha import AyanamshaMode
from app.calc.facts import ChartFactPlacement
from app.calc.nakshatra import NAKSHATRA_NAMES
from app.calc.stored_longitude import (
    SIX_DECIMAL_ENGINE_VERSIONS,
    STORED_LONGITUDE_RADIUS,
    stored_longitude_degrees,
)
from app.db.models.profile import TimeCertainty

MilanInputIssue = Literal[
    "same_profile",
    "stale_snapshot",
    "incompatible_moon_methods",
    "ayanamsha_mismatch",
    "unverified_moon_source",
    "unsupported_snapshot",
    "invalid_moon_evidence",
]


class MilanInputUnavailable(ValueError):
    """A pair cannot supply the required Moon evidence."""

    def __init__(self, code: MilanInputIssue) -> None:
        self.code = code
        super().__init__(code)


@dataclass(frozen=True)
class MilanMoonEvidence:
    time_certainty: TimeCertainty
    # Every zero-based Pada is wholly inside one sign and one 27-star mansion.
    possible_padas: tuple[int, ...]
    # Timed evidence is a closed, unwrapped interval. Window evidence covers
    # the full half-open arcs of possible_padas and has no representative time.
    longitude_interval: tuple[Fraction, Fraction] | None = None

    @property
    def sign_nakshatra_pairs(self) -> tuple[tuple[int, int], ...]:
        return tuple(sorted({(pada // 9, pada // 4) for pada in self.possible_padas}))


@dataclass(frozen=True)
class MilanInputs:
    ayanamsha: AyanamshaMode
    bride: MilanMoonEvidence
    groom: MilanMoonEvidence


def _timed_evidence(snapshot: ChartSnapshotResponse) -> MilanMoonEvidence:
    chart = snapshot.chart
    if snapshot.schema_version != 1 or chart.engine_version not in SIX_DECIMAL_ENGINE_VERSIONS:
        raise MilanInputUnavailable("unsupported_snapshot")
    # A mixed v1 snapshot does not identify the Moon's individual source.
    if chart.metadata.ephemeris_source != "swieph":
        raise MilanInputUnavailable("unverified_moon_source")
    moons = [
        fact
        for fact in chart.facts
        if isinstance(fact, ChartFactPlacement) and fact.planet == "Moon"
    ]
    if len(moons) != 1:
        raise MilanInputUnavailable("invalid_moon_evidence")
    try:
        center = stored_longitude_degrees(moons[0].longitude)
    except ValueError:
        raise MilanInputUnavailable("invalid_moon_evidence") from None
    low, high = center - STORED_LONGITUDE_RADIUS, center + STORED_LONGITUDE_RADIUS
    first, last = low * 3 // 10, high * 3 // 10
    padas = tuple(sorted(pada % 108 for pada in range(first, last + 1)))
    return MilanMoonEvidence(snapshot.time_certainty, padas, (low, high))


def _window_evidence(snapshot: MoonSnapshotResponse) -> MilanMoonEvidence:
    window = snapshot.moon
    if window.ephemeris_source != "swieph":
        raise MilanInputUnavailable("unverified_moon_source")
    for group in (window.signs, window.nakshatras, window.padas):
        count = len(group.possible)
        expected = "unavailable" if count == 0 else "stable" if count == 1 else "uncertain"
        if group.status != expected or len(set(group.possible)) != count:
            raise MilanInputUnavailable("invalid_moon_evidence")
    try:
        joint = {
            (NAKSHATRA_NAMES.index(entry.nakshatra), entry.pada) for entry in window.padas.possible
        }
    except ValueError:
        raise MilanInputUnavailable("invalid_moon_evidence") from None
    if not joint or any(not 1 <= pada <= 4 for _, pada in joint):
        raise MilanInputUnavailable("invalid_moon_evidence")
    padas = tuple(sorted(4 * star + pada - 1 for star, pada in joint))
    # The saved marginals summarize the same enclosure as the joint Padas.
    # A disagreement cannot justify omitting any possible arc.
    signs = {pada // 9 for pada in padas}
    nakshatras = {NAKSHATRA_NAMES[pada // 4] for pada in padas}
    if set(window.signs.possible) != signs or set(window.nakshatras.possible) != nakshatras:
        raise MilanInputUnavailable("invalid_moon_evidence")
    return MilanMoonEvidence(snapshot.time_certainty, padas)


def prepare_milan_inputs(*, bride: SnapshotResponse, groom: SnapshotResponse) -> MilanInputs:
    """Qualify already authorized and integrity-verified snapshots in explicit role order.

    Ownership and active account checks belong to the caller. Current revision
    flags reflect the read. A serving caller must recheck both sides before release.
    """
    if bride.profile_id == groom.profile_id:
        raise MilanInputUnavailable("same_profile")
    if not bride.is_current_profile_revision or not groom.is_current_profile_revision:
        raise MilanInputUnavailable("stale_snapshot")

    def qualify(snapshot: SnapshotResponse) -> tuple[AyanamshaMode, MilanMoonEvidence]:
        if isinstance(snapshot, ChartSnapshotResponse):
            return snapshot.chart.settings.ayanamsha, _timed_evidence(snapshot)
        if snapshot.schema_version != 2 or snapshot.moon.method != "moon-civil-window-v1":
            raise MilanInputUnavailable("incompatible_moon_methods")
        return snapshot.moon.ayanamsha, _window_evidence(snapshot)

    # Both producers use the same geocentric Swiss sidereal Moon. The legacy
    # timed Pada label is ignored. Reconstruct from the stored longitude.
    mode, left = qualify(bride)
    other_mode, right = qualify(groom)
    if mode != other_mode:
        raise MilanInputUnavailable("ayanamsha_mismatch")
    return MilanInputs(mode, left, right)
