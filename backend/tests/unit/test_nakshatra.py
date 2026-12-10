"""Unit tests for nakshatra and pada boundaries."""

from __future__ import annotations

from fractions import Fraction
from math import ceil, floor, inf, nan, nextafter

import pytest

from app.calc.ayanamsha import CalculationError
from app.calc.nakshatra import NAKSHATRA_NAMES, nakshatra_of, nakshatra_of_stored


def test_nakshatra_list_length_and_order() -> None:
    """Exactly 27 nakshatras in order from Ashwini to Revati."""
    assert len(NAKSHATRA_NAMES) == 27
    assert NAKSHATRA_NAMES[0] == "Ashwini"
    assert NAKSHATRA_NAMES[1] == "Bharani"
    assert NAKSHATRA_NAMES[14] == "Swati"
    assert NAKSHATRA_NAMES[26] == "Revati"


def test_boundary_0_degrees() -> None:
    """0.0 degrees is Ashwini pada 1."""
    idx, name, pada = nakshatra_of(0.0)
    assert idx == 0
    assert name == "Ashwini"
    assert pada == 1


def _expected(pada_bin: int) -> tuple[int, str, int]:
    index, offset = divmod(pada_bin % 108, 4)
    return index, NAKSHATRA_NAMES[index], offset + 1


@pytest.mark.parametrize("pada_bin", range(1, 109))
def test_binary64_neighbors_of_every_boundary(pada_bin: int) -> None:
    boundary = Fraction(10 * pada_bin, 3)
    candidate = float(boundary)
    exact_candidate = Fraction.from_float(candidate)
    below = nextafter(candidate, -inf) if exact_candidate >= boundary else candidate
    above = nextafter(candidate, inf) if exact_candidate <= boundary else candidate
    assert Fraction.from_float(below) < boundary < Fraction.from_float(above)
    assert nakshatra_of(below) == _expected(pada_bin - 1)
    assert nakshatra_of(above) == _expected(pada_bin)
    if exact_candidate == boundary:
        assert nakshatra_of(candidate) == _expected(pada_bin)


@pytest.mark.parametrize("pada_bin", range(1, 109))
def test_six_decimal_neighbors_of_every_boundary(pada_bin: int) -> None:
    boundary_units = Fraction(10_000_000 * pada_bin, 3)
    below = ceil(boundary_units) - 1
    above = floor(boundary_units) + 1
    for units, expected in ((below, pada_bin - 1), (above, pada_bin)):
        assert nakshatra_of_stored((units % 360_000_000) / 1_000_000) == _expected(expected)
    if boundary_units.denominator == 1:
        longitude = float(boundary_units / 1_000_000) % 360
        assert nakshatra_of_stored(longitude) == _expected(pada_bin)


@pytest.mark.parametrize(
    ("longitude", "expected"),
    [(-340.0, 6), (380.0, 6), (-360.0, 0), (-10.0, 105), (720.0, 0), (-0.0, 0)],
)
def test_binary64_normalization(longitude: float, expected: int) -> None:
    assert nakshatra_of(longitude) == _expected(expected)


@pytest.mark.parametrize("longitude", [nan, inf, -inf, True, "20", None])
def test_invalid_binary64_longitudes(longitude: float) -> None:
    with pytest.raises(CalculationError, match="finite"):
        nakshatra_of(longitude)


@pytest.mark.parametrize("longitude", [nan, inf, True, -1.0, 360.0, 20.0000001])
def test_stored_classifier_requires_canonical_input(longitude: float) -> None:
    with pytest.raises(ValueError, match="Stored longitude"):
        nakshatra_of_stored(longitude)


def test_boundary_359_999_degrees() -> None:
    """359.999 degrees is Revati pada 4."""
    idx, name, pada = nakshatra_of(359.999)
    assert idx == 26
    assert name == "Revati"
    assert pada == 4


def test_all_27_nakshatras_reachable() -> None:
    """Every nakshatra index 0..26 is reachable across the zodiac."""
    seen_indices = set()
    span = 360.0 / 27.0
    for i in range(27):
        test_lon = i * span + 1.0
        idx, name, pada = nakshatra_of(test_lon)
        assert idx == i
        assert name == NAKSHATRA_NAMES[i]
        assert 1 <= pada <= 4
        seen_indices.add(idx)

    assert len(seen_indices) == 27


def test_pada_width_3_deg_20_min() -> None:
    """Pada width is 3° 20' (10/3 degrees). All 4 padas are distinct."""
    pada_width = 10.0 / 3.0
    for pada_num in range(1, 5):
        lon = (pada_num - 1) * pada_width + 0.1
        idx, name, pada = nakshatra_of(lon)
        assert idx == 0
        assert name == "Ashwini"
        assert pada == pada_num
