import math

import pytest

from app.calc.dignity import classify_dignity

KEY = {
    "X": "exalted",
    "D": "debilitated",
    "O": "own_sign",
    "M": "moolatrikona",
    "F": "friend",
    "N": "neutral",
    "E": "enemy",
}


@pytest.mark.parametrize(
    ("planet", "expected"),
    [
        ("Sun", "XENFONDFFEEF"),
        ("Moon", "NMFOFFNDNNNN"),
        ("Mars", "ONEDFENOFXNF"),
        ("Mercury", "NFOEFOFNNNND"),
        ("Jupiter", "FEEXFEEFODNO"),
        ("Venus", "NOFEEDONNFFX"),
        ("Saturn", "DFFEEFXENOON"),
    ],
)
def test_seven_planets_in_all_signs(planet, expected):
    assert len(expected) == 12
    placements = [classify_dignity(planet, sign, 25) for sign in range(12)]
    assert placements == [KEY[item] for item in expected]


@pytest.mark.parametrize(
    ("planet", "sign", "bound"),
    [
        ("Sun", 4, 20),
        ("Mars", 0, 12),
        ("Jupiter", 8, 10),
        ("Venus", 6, 15),
        ("Saturn", 10, 20),
    ],
)
def test_moolatrikona_upper_edge_belongs_to_own_sign(planet, sign, bound):
    assert classify_dignity(planet, sign, math.nextafter(bound, 0.0)) == "moolatrikona"
    assert classify_dignity(planet, sign, bound) == "own_sign"


@pytest.mark.parametrize(("planet", "sign", "peak"), [("Moon", 1, 3), ("Mercury", 5, 15)])
def test_split_exaltation_intervals_include_peak(planet, sign, peak):
    assert classify_dignity(planet, sign, 0) == "exalted"
    assert classify_dignity(planet, sign, peak) == "exalted"
    assert classify_dignity(planet, sign, math.nextafter(peak, 30.0)) == "moolatrikona"
    assert classify_dignity(planet, (sign + 6) % 12, peak) == "debilitated"


def test_mercury_own_sign_cutoff_and_unsupported_inputs():
    assert classify_dignity("Mercury", 5, math.nextafter(20, 0.0)) == "moolatrikona"
    assert classify_dignity("Mercury", 5, 20) == "own_sign"
    assert classify_dignity("Rahu", 1, 12) is None
    assert classify_dignity("Ketu", 7, 12) is None
    assert classify_dignity("Sun", 12, 2) is None
    assert classify_dignity("Sun", 0, 30) is None
    assert classify_dignity("Moon", 1, float("nan")) is None
