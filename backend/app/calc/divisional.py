"""Sign-only Parashari divisions of immutable sidereal geometry."""

from dataclasses import dataclass
from enum import StrEnum
from fractions import Fraction
from math import isfinite
from typing import Final

from app.calc.stored_longitude import STORED_LONGITUDE_RADIUS, stored_longitude_degrees


class Division(StrEnum):
    D2 = "d2"
    D3 = "d3"
    D7 = "d7"
    D12 = "d12"
    D9 = "d9"
    D10 = "d10"


@dataclass(frozen=True)
class DivisionRule:
    method: str
    factor: int
    starts: tuple[int, ...]
    steps: tuple[int, ...] = (1,)


_RULES: Final = {
    # Odd one-based signs begin in Leo and move back to Cancer. Even signs reverse.
    Division.D2: DivisionRule("parashara-d2-v1", 2, (4, 3) * 6, (-1, 1)),
    Division.D3: DivisionRule("parashara-d3-v1", 3, tuple(range(12)), (4,)),
    Division.D7: DivisionRule(
        "parashara-d7-v1", 7, tuple((s + 6 * (s % 2)) % 12 for s in range(12))
    ),
    Division.D12: DivisionRule("parashara-d12-v1", 12, tuple(range(12))),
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


def division_rule(division: Division) -> DivisionRule:
    return _RULES[division]


def _sign_for_bin(rule: DivisionRule, index: int) -> int:
    sign, subdivision = divmod(index % (12 * rule.factor), rule.factor)
    return (rule.starts[sign] + subdivision * rule.steps[sign % len(rule.steps)]) % 12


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
    degrees = stored_longitude_degrees(longitude)
    rule = division_rule(division)
    width = Fraction(30, rule.factor)
    first = (degrees - STORED_LONGITUDE_RADIUS) // width
    last = (degrees + STORED_LONGITUDE_RADIUS) // width
    possible = tuple(sorted({_sign_for_bin(rule, index) for index in range(first, last + 1)}))
    remainder = degrees % width
    distance = min(remainder, width - remainder)
    lower = float(max(Fraction(0), distance - STORED_LONGITUDE_RADIUS))
    upper = float(min(width / 2, distance + STORED_LONGITUDE_RADIUS))
    return StoredDivision(possible, (lower, upper))


def saved_nodes_share_axis(rahu: float, ketu: float) -> bool:
    """Test compatibility of the two natal encoding intervals."""
    difference = (stored_longitude_degrees(ketu) - stored_longitude_degrees(rahu)) % 360
    return abs(difference - 180) <= 2 * STORED_LONGITUDE_RADIUS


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
