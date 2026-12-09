"""Sign-only Parashari divisions of immutable sidereal geometry."""

from dataclasses import dataclass
from enum import StrEnum
from fractions import Fraction
from math import isfinite
from typing import Final


class Division(StrEnum):
    D9 = "d9"
    D10 = "d10"


@dataclass(frozen=True)
class DivisionRule:
    method: str
    factor: int
    starts: tuple[int, ...]


_RULES: Final = {
    Division.D9: DivisionRule(
        "parashara-d9-v1",
        9,
        tuple((sign + (0, 8, 4)[sign % 3]) % 12 for sign in range(12)),
    ),
    Division.D10: DivisionRule(
        "parashara-d10-v1",
        10,
        # Aries is sign index zero, so an odd natal sign has an even index.
        tuple((sign + 8 * (sign % 2)) % 12 for sign in range(12)),
    ),
}
_MICRODEGREES: Final = 1_000_000
# Half a unit in the snapshot's final place, plus the approved binary64 allowance.
_STORED_RADIUS: Final = Fraction(500_001, 10**12)


def division_rule(division: Division) -> DivisionRule:
    return _RULES[division]


def _sign_for_bin(rule: DivisionRule, index: int) -> int:
    sign, subdivision = divmod(index % (12 * rule.factor), rule.factor)
    return (rule.starts[sign] + subdivision) % 12


def divisional_sign(division: Division, longitude: Fraction | float | int) -> int:
    """Map an exact input to a sign, using rational edges and zodiacal wrap."""
    if isinstance(longitude, bool) or not isinstance(longitude, (int, float, Fraction)):
        raise ValueError("Longitude must be a finite number")
    if isinstance(longitude, float) and not isfinite(longitude):
        raise ValueError("Longitude must be a finite number")
    degrees = Fraction(str(longitude)) if isinstance(longitude, float) else Fraction(longitude)
    rule = division_rule(division)
    return _sign_for_bin(rule, (degrees % 360) * rule.factor // 30)


@dataclass(frozen=True)
class StoredDivision:
    possible_signs: tuple[int, ...]
    boundary_distance_degrees: tuple[float, float]


def divide_stored_longitude(division: Division, longitude: float) -> StoredDivision:
    """Enclose both sides of a saved six-decimal longitude."""
    degrees = _stored_degrees(longitude)
    rule = division_rule(division)
    width = Fraction(30, rule.factor)
    first = (degrees - _STORED_RADIUS) // width
    last = (degrees + _STORED_RADIUS) // width
    possible = tuple(sorted({_sign_for_bin(rule, index) for index in range(first, last + 1)}))
    remainder = degrees % width
    distance = min(remainder, width - remainder)
    lower = float(max(Fraction(0), distance - _STORED_RADIUS))
    upper = float(min(width / 2, distance + _STORED_RADIUS))
    return StoredDivision(possible, (lower, upper))


def _stored_degrees(longitude: float) -> Fraction:
    if isinstance(longitude, bool) or not isfinite(longitude) or not 0 <= longitude < 360:
        raise ValueError("Stored longitude is outside its canonical range")
    degrees = Fraction(str(longitude))
    if (degrees * _MICRODEGREES).denominator != 1:
        raise ValueError("Stored longitude does not have the declared precision")
    return degrees


def saved_nodes_share_axis(rahu: float, ketu: float) -> bool:
    """Test compatibility of the two natal encoding intervals."""
    difference = (_stored_degrees(ketu) - _stored_degrees(rahu)) % 360
    return abs(difference - 180) <= 2 * _STORED_RADIUS


def signs_for_lunar_padas(division: Division, padas: tuple[int, ...]) -> tuple[int, ...]:
    """Project the full half-open intervals of possible zero-based global padas."""
    rule = division_rule(division)
    covered: set[int] = set()
    for pada in padas:
        if not 0 <= pada < 108:
            raise ValueError("Global pada must be between 0 and 107")
        # Global division bins covered by [pada*10/3, (pada+1)*10/3).
        first = pada * rule.factor // 9
        end = ((pada + 1) * rule.factor + 8) // 9
        covered.update(_sign_for_bin(rule, index) for index in range(first, end))
    return tuple(sorted(covered))
