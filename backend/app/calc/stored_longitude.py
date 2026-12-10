"""Precision of the canonical six-decimal longitude stored in chart facts."""

from fractions import Fraction
from typing import Final

# Half a unit in the saved last place plus the binary64 allowance.
STORED_LONGITUDE_RADIUS: Final = Fraction(500_001, 10**12)
LEGACY_PADA_ENGINE_VERSION: Final = "0.2.0"
SIX_DECIMAL_ENGINE_VERSIONS: Final = frozenset({LEGACY_PADA_ENGINE_VERSION, "0.2.1"})


def stored_longitude_degrees(longitude: float) -> Fraction:
    if (
        isinstance(longitude, bool)
        or not isinstance(longitude, (int, float))
        or not 0 <= longitude < 360
    ):
        raise ValueError("Stored longitude is outside its canonical range")
    degrees = Fraction(str(longitude))
    if (degrees * 1_000_000).denominator != 1:
        raise ValueError("Stored longitude does not have the declared precision")
    return degrees
