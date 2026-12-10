"""Nakshatra and Pada divisions.

Divides the 360° zodiac into 27 lunar mansions (13° 20' each)
and 108 padas (quarters, 3° 20' each).
"""

from __future__ import annotations

from app.calc.houses import normalize_longitude
from app.calc.nakshatra_names import NAKSHATRA_NAMES as NAKSHATRA_NAMES
from app.calc.stored_longitude import stored_longitude_degrees


def _classify(numerator: int, denominator: int) -> tuple[int, str, int]:
    index, quarter = divmod(3 * numerator // (10 * denominator), 4)
    return index, NAKSHATRA_NAMES[index], quarter + 1


def nakshatra_of(longitude: float) -> tuple[int, str, int]:
    """Classify the exact binary64 value produced by longitude normalization."""
    return _classify(*normalize_longitude(longitude).as_integer_ratio())


def nakshatra_of_stored(longitude: float) -> tuple[int, str, int]:
    """Classify a canonical six-decimal longitude as an exact decimal."""
    degrees = stored_longitude_degrees(longitude)
    return _classify(degrees.numerator, degrees.denominator)


def legacy_nakshatra_of_stored(longitude: float) -> tuple[int, str, int]:
    """Reproduce 0.2.0 labels for validation of already persisted canonical facts."""
    span = 360.0 / 27.0
    index = int(longitude / span)
    remainder = longitude - index * span
    pada = min(int(remainder / (span / 4.0)) + 1, 4)
    return index, NAKSHATRA_NAMES[index], pada
