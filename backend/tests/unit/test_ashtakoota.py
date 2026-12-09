"""Mathematical and fictional-provider tests. No native scoring matrices are used."""

from fractions import Fraction
from math import nextafter

import pytest

from app.calc.ashtakoota import COMPONENTS, score_milan
from app.calc.milan_geometry import MoonClass, classify_moon
from app.calc.stored_longitude import STORED_LONGITUDE_RADIUS


def _point(value: Fraction | int | str):
    longitude = Fraction(value)
    return classify_moon((longitude * 3 // 10 % 108,), (longitude, longitude))


def _interval(low: Fraction, high: Fraction):
    padas = tuple(pada % 108 for pada in range(low * 3 // 10, high * 3 // 10 + 1))
    return classify_moon(padas, (low, high))


def _component(score, name):
    return next(part for part in score.components if part.id == name)


@pytest.mark.parametrize(("boundary", "first", "second"), [(255, 1, 0), (285, 0, 2)])
def test_vashya_half_open_cutoffs(boundary, first, second):
    assert next(iter(_point(str(boundary - 0.000001)))).vashya == first
    assert next(iter(_point(boundary))).vashya == second
    assert next(iter(_point(str(boundary + 0.000001)))).vashya == second
    longitude = Fraction(boundary)
    assert {
        moon.vashya
        for moon in _interval(
            longitude - STORED_LONGITUDE_RADIUS, longitude + STORED_LONGITUDE_RADIUS
        )
    } == {first, second}


@pytest.mark.parametrize(
    ("native_incoming", "outgoing", "incoming"),
    [
        (276.6666666667, 20, 21),
        (280.8888888889, 21, 22),
        (293.3333333383191, 22, 23),
        (319.99999999991996, 24, 25),
        (359.99999999990996, 27, None),
    ],
)
def test_binary64_yoni_seams(native_incoming, outgoing, incoming):
    previous = Fraction(nextafter(native_incoming, 0))
    following = Fraction(native_incoming)
    midpoint = (previous + following) / 2
    assert next(iter(_point(previous))).yoni_star == outgoing
    assert next(iter(_point(following))).yoni_star == incoming
    assert next(iter(_point(midpoint))).yoni_star == (
        incoming if float(midpoint) == native_incoming else outgoing
    )
    assert {moon.yoni_star for moon in _interval(previous, following)} == {outgoing, incoming}


def test_wrap_and_correlated_yoni_pada_enclosures():
    assert _point(360) == _point(0) == _point(-360)
    assert _interval(-STORED_LONGITUDE_RADIUS, STORED_LONGITUDE_RADIUS) == {
        MoonClass(11, 26, 2, 27),
        MoonClass(11, 26, 2, None),
        MoonClass(0, 0, 0, 0),
    }
    assert _interval(
        Fraction(120) - STORED_LONGITUDE_RADIUS, Fraction(120) + STORED_LONGITUDE_RADIUS
    ) == {
        MoonClass(3, 8, 2, 8),
        MoonClass(3, 8, 2, 9),  # Native Yoni rounds up just before the exact D1 boundary.
        MoonClass(4, 9, 3, 9),
    }
    assert classify_moon((84,), None) == {MoonClass(9, 21, 0, 21), MoonClass(9, 21, 0, 22)}
    assert next(iter(_point("280.5"))) == MoonClass(9, 21, 0, 21)
    assert next(iter(_point(281))) == MoonClass(9, 21, 0, 22)
    assert {
        moon.yoni_star
        for moon in _interval(
            Fraction("280.888889") - STORED_LONGITUDE_RADIUS,
            Fraction("280.888889") + STORED_LONGITUDE_RADIUS,
        )
    } == {21, 22}


def test_all_sign_and_star_pairs_follow_the_formula_contract():
    signs = [_point(sign * 30 + 1) for sign in range(12)]
    stars = [_point(Fraction(star * 40, 3) + 1) for star in range(27)]
    # Water, fire, earth and air are ranked in this order for Varna.
    ranked = ({3, 7, 11}, {0, 4, 8}, {1, 5, 9}, {2, 6, 10})
    for bride_index, bride in enumerate(signs):
        for groom_index, groom in enumerate(signs):
            result = score_milan(bride=bride, groom=groom, approximate=False)
            ranks = [
                next(i for i, group in enumerate(ranked) if sign in group)
                for sign in (bride_index, groom_index)
            ]
            assert _component(result, "varna").half_points == (2 if ranks[1] <= ranks[0] else 0)
            blocked = {1, 4, 5, 7, 8, 11}
            assert _component(result, "bhakoot").half_points == (
                0 if (bride_index - groom_index) % 12 in blocked else 14
            )
    groups = (
        {0, 5, 6, 11, 12, 17, 18, 23, 24},
        {1, 4, 7, 10, 13, 16, 19, 22, 25},
        {2, 3, 8, 9, 14, 15, 20, 21, 26},
    )
    for bride_index, bride in enumerate(stars):
        for groom_index, groom in enumerate(stars):
            result = score_milan(bride=bride, groom=groom, approximate=False)
            separation = abs(bride_index - groom_index)
            assert _component(result, "tara").half_points == (
                3 if separation % 9 in {2, 3, 4, 5, 6, 7} else 6
            )
            assert _component(result, "nadi").half_points == (
                0 if any({bride_index, groom_index} <= group for group in groups) else 16
            )


@pytest.mark.parametrize(
    ("bride", "groom", "points"),
    [
        (0, 7, 10),
        (0, 8, 10),
        (0, 1, 4),
        (0, 2, 2),
        (1, 2, 10),
        (1, 8, 2),
        (4, 6, 0),
        (2, 3, 4),
        (4, 2, 8),
    ],
)
def test_maitri_same_ruler_and_natural_relations(bride, groom, points):
    result = score_milan(
        bride=_point(bride * 30 + 1), groom=_point(groom * 30 + 1), approximate=False
    )
    assert _component(result, "graha_maitri").half_points == points


def test_fictional_directed_provider_maximum_zero_and_no_rajju():
    maxima = dict(COMPONENTS)
    bride, groom = _point(2), _point(15)
    calls = []

    def fictional(component, groom_index, bride_index):
        calls.append((component, groom_index, bride_index))
        return maxima[component]

    complete = score_milan(bride=bride, groom=groom, approximate=True, tables=fictional)
    assert complete.total_half_points == 72 and complete.certainty == "conditional"
    assert [(part.id, part.max_half_points) for part in complete.components] == list(COMPONENTS)
    assert calls == [("vashya", 0, 0), ("yoni", 1, 0), ("gana", 1, 0)]
    reversed_roles = score_milan(
        bride=groom,
        groom=bride,
        approximate=False,
        tables=lambda _component, first, second: 0 if first <= second else 2,
    )
    assert reversed_roles.certainty == "established"
    assert _component(reversed_roles, "yoni").half_points == 0
    assert _component(reversed_roles, "gana").half_points == 0


def test_unknown_time_requires_invariance_across_the_whole_pada():
    bride, groom = classify_moon((84,), None), _point(270)
    stable = score_milan(bride=bride, groom=groom, approximate=False, tables=lambda *_: 2)
    assert stable.certainty == "established"
    assert stable.total_half_points is not None
    varying = score_milan(
        bride=bride,
        groom=groom,
        approximate=False,
        tables=lambda component, _groom, bride: 2 * (bride % 2) if component == "yoni" else 2,
    )
    assert _component(varying, "varna").status == "established"
    assert _component(varying, "yoni").reason == "ambiguous"
    assert varying.total_half_points is None


@pytest.mark.parametrize("invalid_score", [True, -2, 14, 1, 2.0])
def test_invalid_table_scores_do_not_become_a_total(invalid_score):
    result = score_milan(
        bride=_point(5),
        groom=_point(15),
        approximate=False,
        tables=lambda component, *_: invalid_score if component == "gana" else 2,
    )
    assert _component(result, "gana").reason == "invalid_score"
    assert result.total_half_points is None


def test_missing_rules_and_invalid_evidence_fail_closed():
    result = score_milan(bride=_point(5), groom=_point(15), approximate=False)
    assert {part.id for part in result.components if part.reason == "ruleset_unavailable"} == {
        "vashya",
        "yoni",
        "gana",
    }
    assert result.total_half_points is None
    invalid = score_milan(
        bride=frozenset({MoonClass(-1, 0, 0, 0)}), groom=_point(5), approximate=False
    )
    assert all(part.reason == "invalid_classification" for part in invalid.components)
    with pytest.raises(ValueError, match="disagrees"):
        classify_moon((1,), (Fraction(1), Fraction(2)))


def test_native_yoni_wrap_defect_suppresses_only_yoni_and_total():
    result = score_milan(
        bride=_point(Fraction(nextafter(360, 0))),
        groom=_point(15),
        approximate=False,
        tables=lambda *_: 2,
    )
    assert _component(result, "yoni").reason == "invalid_classification"
    assert sum(part.status == "established" for part in result.components) == 7
    assert result.total_half_points is None


def test_pinned_yoni_wrap_lower_bound_includes_the_binary64_even_tie():
    # Above the Dhanishta branch join, upstream adds one native mansion width
    # before dividing and truncating. Its final index is out of table range.
    width = 13.33333333333
    first_invalid = float.fromhex("0x1.67ffffffff9d0p+8")
    last_valid = nextafter(first_invalid, 0)
    assert int((last_valid + width) / width) == 27
    assert int((first_invalid + width) / width) == 28
    tie = (Fraction(last_valid) + Fraction(first_invalid)) / 2
    assert tie == Fraction(12666373951976351, 35184372088832)
    assert next(iter(_point(tie - Fraction(1, 10**18)))).yoni_star == 27
    assert next(iter(_point(tie))).yoni_star is None
    assert next(iter(_point(360))).yoni_star == 0
    assert {moon.yoni_star for moon in classify_moon((107,), None)} == {27, None}
