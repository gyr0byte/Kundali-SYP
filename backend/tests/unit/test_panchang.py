"""Exercise the mathematical boundary and identity contract without ephemerides."""

import subprocess
import sys
from collections import Counter
from datetime import date, datetime, timedelta
from fractions import Fraction
from math import inf, nan, nextafter
from pathlib import Path

import pytest

from app.calc.nakshatra_names import NAKSHATRA_NAMES
from app.calc.panchang import civil_vara, karana, nakshatra, nitya_yoga, tithi

STEP = Fraction(1, 10**12)


def test_kernel_runs_without_installed_packages():
    subprocess.run(
        [
            sys.executable,
            "-B",
            "-S",
            "-c",
            "from app.calc.panchang import tithi; assert tithi(0, 12).index == 1",
        ],
        cwd=Path(__file__).resolve().parents[2],
        check=True,
        capture_output=True,
        text=True,
    )


def test_all_tithi_boundaries_and_identities():
    names = (
        "pratipada dvitiya tritiya chaturthi panchami shashthi saptami ashtami navami "
        "dashami ekadashi dvadashi trayodashi chaturdashi"
    ).split()
    fortnights = [names + ["purnima"], names + ["amavasya"]]
    expected = [
        (paksha, ordinal, name)
        for paksha, sequence in zip(("shukla", "krishna"), fortnights, strict=True)
        for ordinal, name in enumerate(sequence, start=1)
    ]
    sun = Fraction(19, 7)
    for incoming in range(31):
        boundary = sun + incoming * 12
        for moon, index in (
            (boundary - STEP, (incoming - 1) % 30),
            (boundary, incoming % 30),
            (boundary + STEP, incoming % 30),
        ):
            result = tithi(sun, moon)
            assert result.index == index
            assert (result.paksha, result.ordinal, result.id) == expected[index]


def test_all_nakshatra_boundaries_and_identities():
    assert len(set(NAKSHATRA_NAMES)) == 27
    for incoming in range(28):
        boundary = Fraction(incoming * 360, 27)
        for moon, index in (
            (boundary - STEP, (incoming - 1) % 27),
            (boundary, incoming % 27),
            (boundary + STEP, incoming % 27),
        ):
            result = nakshatra(moon)
            assert result.index == index
            assert result.id == NAKSHATRA_NAMES[index].lower().replace(" ", "_")
    assert nakshatra(0).id == "ashwini"
    assert nakshatra(359).id == "revati"


def test_all_nitya_yoga_boundaries_and_identities():
    expected = (
        "vishkambha priti ayushman saubhagya shobhana atiganda sukarma dhriti shula "
        "ganda vriddhi dhruva vyaghata harshana vajra siddhi vyatipata variyan parigha "
        "shiva siddha sadhya shubha shukla brahma indra vaidhriti"
    ).split()
    sun = Fraction(17, 11)
    for incoming in range(28):
        boundary = Fraction(incoming * 360, 27) - sun
        for moon, index in (
            (boundary - STEP, (incoming - 1) % 27),
            (boundary, incoming % 27),
            (boundary + STEP, incoming % 27),
        ):
            result = nitya_yoga(sun, moon)
            assert result.index == index
            assert result.id == expected[index]


def test_all_karana_boundaries_identities_and_tithi_pairs():
    expected_slots = {
        "kimstughna": [0],
        "bava": range(1, 57, 7),
        "balava": range(2, 57, 7),
        "kaulava": range(3, 57, 7),
        "taitila": range(4, 57, 7),
        "gara": range(5, 57, 7),
        "vanija": range(6, 57, 7),
        "vishti": range(7, 57, 7),
        "shakuni": [57],
        "chatushpada": [58],
        "naga": [59],
    }
    expected = {index: name for name, slots in expected_slots.items() for index in slots}
    sun = Fraction(-25, 11)
    tithi_counts = Counter()
    for incoming in range(61):
        boundary = sun + incoming * 6
        for moon, index in (
            (boundary - STEP, (incoming - 1) % 60),
            (boundary, incoming % 60),
            (boundary + STEP, incoming % 60),
        ):
            result = karana(sun, moon)
            assert result.index == index
            assert result.id == expected[index]
            assert tithi(sun, moon).index == index // 2
        if incoming < 60:
            tithi_counts[tithi(sun, boundary).index] += 1
    assert tithi_counts == {index: 2 for index in range(30)}


def test_exact_revolutions_and_equal_angular_changes():
    turns = 360 * 10**20
    sun, moon = Fraction(-23, 4), Fraction(47, 3)
    assert nakshatra(moon - turns) == nakshatra(moon)
    for classify in (tithi, karana, nitya_yoga):
        assert classify(sun + turns, moon - 2 * turns) == classify(sun, moon)
        assert classify(15 + turns, 42 - turns) == classify(15, 42)

    assert tithi(sun + 20, moon + 20) == tithi(sun, moon)
    assert karana(sun + 20, moon + 20) == karana(sun, moon)
    assert nitya_yoga(sun, moon).index == 0
    assert nitya_yoga(sun + 20, moon + 20).index == 3


def test_floats_use_the_represented_values_without_snapping():
    rounded = 40 / 3
    below = nextafter(rounded, 0)
    assert Fraction(below) < Fraction(40, 3) < Fraction(rounded)
    assert nakshatra(below).index == nitya_yoga(0.0, below).index == 0
    assert nakshatra(rounded).index == nitya_yoga(0.0, rounded).index == 1
    assert tithi(0.0, nextafter(12.0, 0)).index == 0
    assert tithi(0.0, 12.0).index == 1
    assert karana(0.0, nextafter(6.0, 0)).index == 0
    assert karana(0.0, 6.0).index == 1
    # Rounding the subtraction or addition to binary64 first would cross a boundary.
    assert tithi(2**-60, 12.0).index == 0
    assert nitya_yoga(-(2**-60), 40.0).index == 2
    assert karana(0.0, -0.0).index == 0


@pytest.mark.parametrize("value", [True, False, nan, inf, -inf, "12", None, 12j, [12]])
def test_rejects_invalid_angles(value):
    with pytest.raises(ValueError):
        nakshatra(value)
    for classify in (tithi, nitya_yoga, karana):
        with pytest.raises(ValueError):
            classify(value, 0)
        with pytest.raises(ValueError):
            classify(0, value)


def test_civil_vara_all_iso_identities():
    monday = date(2026, 12, 7)
    assert [civil_vara(monday + timedelta(days=i)) for i in range(7)] == list(range(1, 8))
    with pytest.raises(ValueError, match="Gregorian date"):
        civil_vara(datetime(2026, 12, 7))
