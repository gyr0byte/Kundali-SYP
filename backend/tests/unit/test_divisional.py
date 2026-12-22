"""Exact boundaries and published sign examples for Parashari vargas."""

from fractions import Fraction

import pytest

from app.calc.divisional import (
    Division,
    divide_stored_longitude,
    divisional_sign,
    saved_nodes_share_axis,
    signs_for_lunar_padas,
)

D9_STARTS = (0, 9, 6, 3, 0, 9, 6, 3, 0, 9, 6, 3)
D10_STARTS = (0, 9, 2, 11, 4, 1, 6, 3, 8, 5, 10, 7)


@pytest.mark.parametrize("natal_sign,start", tuple(enumerate(D9_STARTS)))
def test_d9_every_sign_and_subdivision_edge(natal_sign, start):
    for part in range(9):
        edge = 30 * natal_sign + Fraction(10 * part, 3)
        offset = Fraction(1, 36_000)
        expected = (start + part) % 12
        previous = (start + part - 1) % 12 if part else (D9_STARTS[(natal_sign - 1) % 12] + 8) % 12
        assert divisional_sign(Division.D9, edge - offset) == previous
        assert divisional_sign(Division.D9, edge) == expected
        assert divisional_sign(Division.D9, edge + offset) == expected


def test_d9_published_and_constructed_examples():
    # Rao, Vedic Astrology: An Integrated Approach, section 6.2.9, example 16.
    assert divisional_sign(Division.D9, 71) == 9
    assert divisional_sign(Division.D9, 229) == 8
    assert divisional_sign(Division.D9, 94) == 4
    assert divisional_sign(Division.D9, 79) == 11
    assert [divisional_sign(Division.D9, x) for x in (39.5, 219.5)] == [11, 5]
    assert [divisional_sign(Division.D9, x) for x in (0, 360, -360, -1)] == [0, 0, 0, 11]
    assert saved_nodes_share_axis(0.0, 179.999999)
    assert not saved_nodes_share_axis(39.5, 219.500002)


@pytest.mark.parametrize("value", [None, "30", True, float("nan"), float("inf")])
def test_invalid_exact_longitude(value):
    with pytest.raises(ValueError):
        divisional_sign(Division.D9, value)


def test_d9_stored_precision_and_lunar_padas():
    edge = divide_stored_longitude(Division.D9, 3.333333)
    assert edge.possible_signs == (0, 1)
    assert edge.boundary_distance_degrees[0] == 0
    assert divide_stored_longitude(Division.D9, 3.333334).possible_signs == (1,)
    assert divide_stored_longitude(Division.D9, 0).possible_signs == (0, 11)
    for value in (-0.001, 360, 3.3333333):
        with pytest.raises(ValueError):
            divide_stored_longitude(Division.D9, value)
    for pada in range(108):
        assert signs_for_lunar_padas(Division.D9, (pada,)) == (pada % 12,)
    assert signs_for_lunar_padas(Division.D9, (0, 12)) == (0,)
    assert signs_for_lunar_padas(Division.D9, (107, 0)) == (0, 11)


@pytest.mark.parametrize("natal_sign,start", tuple(enumerate(D10_STARTS)))
def test_d10_every_sign_and_subdivision_edge(natal_sign, start):
    offset = Fraction(1, 36_000)
    for part in range(10):
        edge = 30 * natal_sign + 3 * part
        expected = (start + part) % 12
        previous = (start + part - 1) % 12 if part else (D10_STARTS[(natal_sign - 1) % 12] + 9) % 12
        assert divisional_sign(Division.D10, edge - offset) == previous
        assert divisional_sign(Division.D10, edge) == expected
        assert divisional_sign(Division.D10, edge + offset) == expected


def test_d10_published_and_constructed_examples():
    # Rao, Vedic Astrology: An Integrated Approach, section 6.2.10, example 17.
    assert divisional_sign(Division.D10, 70) == 5
    assert divisional_sign(Division.D10, 229) == 9
    assert divisional_sign(Division.D10, 94) == 0
    assert divisional_sign(Division.D10, 79) == 8
    # Independently sourced natal inputs use the same placement rule for each body.
    assert divisional_sign(Division.D10, 39.5) == 0
    assert divisional_sign(Division.D10, 219.5) == 6
    assert divisional_sign(Division.D10, 360) == 0
    assert divisional_sign(Division.D10, -1) == 4


def test_d10_stored_precision_and_full_lunar_pada_bounds():
    assert divide_stored_longitude(Division.D10, 3).possible_signs == (0, 1)
    assert divide_stored_longitude(Division.D10, 2.999999).possible_signs == (0,)
    assert divide_stored_longitude(Division.D10, 3.000001).possible_signs == (1,)
    assert divide_stored_longitude(Division.D10, 0).possible_signs == (0, 4)
    for pada in range(108):
        lower = Fraction(10 * pada, 3)
        upper = Fraction(10 * (pada + 1), 3)
        boundaries = [edge for edge in range(0, 360, 3) if lower < edge < upper]
        expected = {divisional_sign(Division.D10, point) for point in [lower, *boundaries]}
        assert len(expected) >= 2
        assert set(signs_for_lunar_padas(Division.D10, (pada,))) == expected


# Aries through Pisces encoded as hexadecimal digits 0 through b.
NEW_ROWS = {
    Division.D2: "43 34 43 34 43 34 43 34 43 34 43 34",
    Division.D3: "048 159 26a 37b 480 591 6a2 7b3 804 915 a26 b37",
    Division.D7: "0123456 789ab01 2345678 9ab0123 456789a b012345 "
    "6789ab0 1234567 89ab012 3456789 ab01234 56789ab",
    Division.D12: "0123456789ab 123456789ab0 23456789ab01 3456789ab012 456789ab0123 56789ab01234 "
    "6789ab012345 789ab0123456 89ab01234567 9ab012345678 ab0123456789 b0123456789a",
}


@pytest.mark.parametrize("division", NEW_ROWS)
def test_all_bins_and_lunar_intersections(division: Division) -> None:
    rows = NEW_ROWS[division].split()
    signs = [int(c, 16) for row in rows for c in row]
    width = Fraction(30, len(rows[0]))
    epsilon = Fraction(1, 10**9)
    for i, current in enumerate(signs):
        edge = i * width
        assert divisional_sign(division, edge - epsilon) == signs[i - 1]
        assert divisional_sign(division, edge) == current
        assert divisional_sign(division, edge + epsilon) == current
        stored = divide_stored_longitude(division, round(float(edge), 6))
        assert set(stored.possible_signs) == {signs[i - 1], current}
    assert divisional_sign(division, 360) == signs[0]
    for pada in range(108):
        lo = Fraction(10 * pada, 3)
        hi = lo + Fraction(10, 3)
        expected = {s for i, s in enumerate(signs) if i * width < hi and (i + 1) * width > lo}
        assert set(signs_for_lunar_padas(division, (pada,))) == expected
