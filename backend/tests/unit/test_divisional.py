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
