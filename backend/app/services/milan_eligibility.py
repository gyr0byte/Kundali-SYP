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
        if group.status != expected:
            raise MilanInputUnavailable("invalid_moon_evidence")
    signs = set(window.signs.possible)
    try:
        stars = {NAKSHATRA_NAMES.index(name) for name in window.nakshatras.possible}
        joint = {
            (NAKSHATRA_NAMES.index(entry.nakshatra), entry.pada) for entry in window.padas.possible
        }
    except ValueError:
        raise MilanInputUnavailable("invalid_moon_evidence") from None
    if any(not 0 <= sign < 12 for sign in signs) or any(not 1 <= pada <= 4 for _, pada in joint):
        raise MilanInputUnavailable("invalid_moon_evidence")
    if not joint and len(signs) == len(stars) == 1:
        # Stable labels can support whole-sign rules. Preserve the full arcs
        # so any future rule needing finer resolution can detect ambiguity.
        joint = {(star, pada) for star in stars for pada in range(1, 5)}
    indices = (4 * star + pada - 1 for star, pada in joint if star in stars)
    padas = tuple(sorted(index for index in indices if index // 9 in signs))
    if not padas:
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
    if isinstance(bride, ChartSnapshotResponse) and isinstance(groom, ChartSnapshotResponse):
        ayanamsha = bride.chart.settings.ayanamsha
        if ayanamsha != groom.chart.settings.ayanamsha:
            raise MilanInputUnavailable("ayanamsha_mismatch")
        return MilanInputs(ayanamsha, _timed_evidence(bride), _timed_evidence(groom))
    if isinstance(bride, MoonSnapshotResponse) and isinstance(groom, MoonSnapshotResponse):
        ayanamsha = bride.moon.ayanamsha
        if ayanamsha != groom.moon.ayanamsha:
            raise MilanInputUnavailable("ayanamsha_mismatch")
        return MilanInputs(ayanamsha, _window_evidence(bride), _window_evidence(groom))
    raise MilanInputUnavailable("incompatible_moon_methods")
