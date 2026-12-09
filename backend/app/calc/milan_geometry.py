"""Correlated Moon classifications for the selected Milan methodology."""

from bisect import bisect_right
from dataclasses import dataclass
from fractions import Fraction
from math import nextafter

_PADA_WIDTH = Fraction(10, 3)

# First incoming binary64 longitude at each pinned native Yoni transition.
# These are geometry thresholds only, derived from the native longitude computation.
_YONI_INCOMING = (
    13.33333333333,
    26.66666666666,
    39.99999999999,
    53.33333333332,
    66.66666666665,
    79.99999999998,
    93.33333333331,
    106.66666666664,
    119.99999999996999,
    133.3333333333,
    146.66666666663,
    159.99999999996,
    173.33333333329,
    186.66666666662,
    199.99999999995,
    213.33333333328,
    226.66666666660998,
    239.99999999993997,
    253.33333333327,
    266.6666666666,
    276.6666666667,
    280.8888888889,
    293.3333333383191,
    306.66666666659,
    319.99999999991996,
    333.33333333325,
    346.66666666658,
    359.99999999990996,  # Native index 28 would read beyond the Yoni table.
)
_YONI_EDGES = tuple(
    (Fraction(nextafter(edge, 0.0)) + Fraction(edge)) / 2 for edge in _YONI_INCOMING
)
_SPLITS = (*_YONI_EDGES, Fraction(255), Fraction(285))


@dataclass(frozen=True)
class MoonClass:
    sign: int
    nakshatra: int
    vashya: int
    yoni_star: int | None


def _classify_at(degrees: Fraction, pada: int) -> MoonClass:
    sign = pada // 9
    # Class identifiers follow the native Vashya order, starting at quadruped.
    vashya = (0, 0, 1, 2, 3, 1, 1, 4, 1, 0, 1, 2)[sign]
    if sign == 8 and degrees >= 255:
        vashya = 0
    if sign == 9 and degrees >= 285:
        vashya = 2
    star = bisect_right(_YONI_EDGES, degrees)
    if star and degrees == _YONI_EDGES[star - 1] and float(degrees) < _YONI_INCOMING[star - 1]:
        star -= 1  # Binary64 rounds the midpoint toward the even significand.
    return MoonClass(sign, pada // 4, vashya, star if star < 28 else None)


def classify_moon(
    possible_padas: tuple[int, ...],
    longitude_interval: tuple[Fraction, Fraction] | None,
) -> frozenset[MoonClass]:
    """Project the entire feasible region, preserving sign, star and subdivision correlation."""
    if not possible_padas or any(
        type(pada) is not int or not 0 <= pada < 108 for pada in possible_padas
    ):
        raise ValueError("Invalid lunar Pada evidence")
    if longitude_interval is None:
        arcs = tuple(
            (pada, pada * _PADA_WIDTH, (pada + 1) * _PADA_WIDTH, False) for pada in possible_padas
        )
    else:
        low, high = longitude_interval
        if (
            not isinstance(low, Fraction)
            or not isinstance(high, Fraction)
            or not 0 <= high - low < 360
        ):
            raise ValueError("Invalid lunar longitude interval")
        first, last = low // _PADA_WIDTH, high // _PADA_WIDTH
        if {pada % 108 for pada in range(first, last + 1)} != set(possible_padas):
            raise ValueError("Pada evidence disagrees with the longitude interval")
        arcs = tuple(
            (
                pada % 108,
                max(low, pada * _PADA_WIDTH) - (pada // 108) * 360,
                min(high, (pada + 1) * _PADA_WIDTH) - (pada // 108) * 360,
                pada == last,
            )
            for pada in range(first, last + 1)
        )
    classes: set[MoonClass] = set()
    for pada, start, end, closed_end in arcs:
        cuts = sorted({start, end, *(edge for edge in _SPLITS if start < edge < end)})
        # Labels are constant between cuts. Include the cuts themselves where feasible,
        # since exactly one Yoni class owns each binary tie and the saved high end is closed.
        for left, right in zip(cuts, cuts[1:], strict=False):
            classes.add(_classify_at(left, pada))
            classes.add(_classify_at((left + right) / 2, pada))
        if closed_end:
            classes.add(_classify_at(end, pada))
    return frozenset(classes)
