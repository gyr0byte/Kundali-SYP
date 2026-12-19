"""Independent expected groups for Raman #1 and Rao §11.2.4."""

from itertools import product

import pytest

from app.calc.facts import ChartFactPlacement
from app.calc.houses import SIGN_NAMES
from app.calc.yogas import detect_yogas


def placement(planet: str, longitude: float) -> ChartFactPlacement:
    index = int(longitude // 30)
    return ChartFactPlacement(
        id=f"f_{planet.lower()}",
        planet=planet,
        sign=SIGN_NAMES[index],
        sign_index=index,
        degree=longitude % 30,
        longitude=longitude,
        house=1,
        nakshatra="unused",
        pada=1,
        retrograde=False,
        speed=0,
    )


def test_all_sign_pairs() -> None:
    # A whole quadrant preserves the sign's modality. No offset arithmetic in this oracle.
    groups = [
        {"Aries", "Cancer", "Libra", "Capricorn"},
        {"Taurus", "Leo", "Scorpio", "Aquarius"},
        {"Gemini", "Virgo", "Sagittarius", "Pisces"},
    ]
    for a, b in product(range(12), repeat=2):
        facts = [
            placement("Moon", a * 30 + 1),
            placement("Jupiter", b * 30 + 3),
            placement("Sun", a * 30 + 2),
            placement("Mercury", b * 30 + 2),
        ]
        g, bud = detect_yogas(facts, approximate=False)
        same_group = any({facts[0].sign, facts[1].sign} <= group for group in groups)
        assert g.status == ("detected" if same_group else "not_detected")
        assert bud.status == ("detected" if a == b else "not_detected")
        assert g.reason is bud.reason is None


@pytest.mark.parametrize(
    ("angle", "status"),
    [
        (29.999999, "detected"),
        (30, "ambiguous"),
        (30.000001, "not_detected"),
        (0, "ambiguous"),
        (60, "not_detected"),
        (359.999999, "not_detected"),
    ],
)
def test_rounding(angle: float, status: str) -> None:
    facts = [placement("Sun", 1), placement("Mercury", angle)]
    g, b = detect_yogas(facts, approximate=True)
    assert g.status == "unavailable" and g.reason == "missing_placement"
    assert b.status == status
    assert b.reason == ("sign_boundary" if status == "ambiguous" else "approximate_time")


def test_wrap_and_bad_evidence() -> None:
    moon, jupiter = placement("Moon", 350), placement("Jupiter", 60)
    g, _ = detect_yogas([moon, jupiter], approximate=False)
    assert g.positions == (3, 4) and g.status == "ambiguous"
    for invalid in (
        [moon, moon, jupiter],
        [moon, jupiter.model_copy(update={"sign_index": 0})],
        [moon, jupiter.model_copy(update={"longitude": float("nan")})],
    ):
        g, _ = detect_yogas(invalid, approximate=False)
        assert g.reason == "invalid_placement" and not g.evidence
    assert all(r.status == "unavailable" for r in detect_yogas(None, approximate=False))
