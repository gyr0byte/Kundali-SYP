"""Sign-only D1 formation tests. See docs/architecture/natal-yoga.md."""

from collections.abc import Sequence
from itertools import product
from typing import Literal

from pydantic import BaseModel

from app.calc.facts import ChartFactLagna, ChartFactPlacement
from app.calc.houses import sign_name, sign_of


class YogaRule(BaseModel, frozen=True):
    id: str
    allowed_signs: tuple[int, ...] = ()
    name: str
    planets: tuple[str, str]
    allowed_positions: tuple[int, ...]
    source: str
    methodology: Literal["natal-d1-v1", "natal-d1-v2", "manglik-lagna-v1"] = "natal-d1-v1"


Fact = ChartFactLagna | ChartFactPlacement
RAO = "P. V. R. Narasimha Rao, Vedic Astrology: An Integrated Approach, §"


def _angular(name: str, body: str, signs: tuple[int, ...], section: int) -> YogaRule:
    return YogaRule(
        id=name.lower(),
        name=name + " Yoga",
        planets=("Lagna", body),
        allowed_positions=(1, 4, 7, 10),
        allowed_signs=signs,
        source=RAO + f"11.4.{section}",
        methodology="natal-d1-v2",
    )


MANGLIK = YogaRule(
    id="manglik",
    name="Manglik placement",
    planets=("Lagna", "Mars"),
    allowed_positions=(2, 4, 7, 8, 12),
    source="B. V. Raman, Muhurtha, The So-called Kuja Dosha (Kerala verse)",
    methodology="manglik-lagna-v1",
)

RULES = (
    YogaRule(
        id="gajakesari",
        name="Gajakesari Yoga",
        planets=("Moon", "Jupiter"),
        allowed_positions=(1, 4, 7, 10),
        source="B. V. Raman, Three Hundred Important Combinations, no. 1",
    ),
    YogaRule(
        id="budhaditya",
        name="Budhaditya Yoga",
        planets=("Sun", "Mercury"),
        allowed_positions=(1,),
        source="P. V. R. Narasimha Rao, Vedic Astrology: An Integrated Approach, §11.2.4",
    ),
    _angular("Ruchaka", "Mars", (0, 7, 9), 1),
    _angular("Bhadra", "Mercury", (2, 5), 2),
    _angular("Hamsa", "Jupiter", (8, 11, 3), 5),
    _angular("Malavya", "Venus", (1, 6, 11), 4),
    _angular("Shasha", "Saturn", (9, 10, 6), 3),
    YogaRule(
        id="chandra_mangala",
        name="Chandra-Mangala Yoga",
        planets=("Moon", "Mars"),
        allowed_positions=(1,),
        source=RAO + "11.3.5",
        methodology="natal-d1-v2",
    ),
)


class SignEvidence(BaseModel, frozen=True):
    fact_id: str
    planet: str
    longitude: float
    candidate_signs: tuple[int, ...]


class YogaResult(BaseModel, frozen=True):
    rule: YogaRule
    status: Literal["detected", "not_detected", "ambiguous", "unavailable"]
    evidence: tuple[SignEvidence, ...] = ()
    positions: tuple[int, ...] = ()
    reason: (
        Literal[
            "unknown_time",
            "missing_placement",
            "invalid_placement",
            "sign_boundary",
            "approximate_time",
        ]
        | None
    ) = None


def _evaluate(rule: YogaRule, placements: Sequence[Fact] | None, approximate: bool) -> YogaResult:
    if placements is None:
        return YogaResult(rule=rule, status="unavailable", reason="unknown_time")
    evidence = []
    for planet in rule.planets:
        matches = [
            p
            for p in placements
            if (p.planet if isinstance(p, ChartFactPlacement) else "Lagna") == planet
            or p.id == f"f_{planet.lower()}"
        ]
        if not matches:
            return YogaResult(rule=rule, status="unavailable", reason="missing_placement")
        p = matches[0]
        if (
            len(matches) != 1
            or isinstance(p, ChartFactLagna) != (planet == "Lagna")
            or (isinstance(p, ChartFactPlacement) and p.planet != planet)
            or p.id != f"f_{planet.lower()}"
            or not 0 <= p.longitude < 360
            or round(p.longitude, 6) != p.longitude
            or sign_of(p.longitude) != p.sign_index
            or sign_name(p.sign_index) != p.sign
        ):
            return YogaResult(rule=rule, status="unavailable", reason="invalid_placement")
        # Rounding can hide an ingress, including the Pisces/Aries seam.
        signs: tuple[int, ...] = (p.sign_index,)
        if p.longitude % 30 == 0:
            signs = ((p.sign_index - 1) % 12, p.sign_index)
        evidence.append(
            SignEvidence(fact_id=p.id, planet=planet, longitude=p.longitude, candidate_signs=signs)
        )

    positions = tuple(
        sorted(
            {
                (b - a) % 12 + 1
                for a, b in product(evidence[0].candidate_signs, evidence[1].candidate_signs)
            }
        )
    )
    if rule.planets[0] == "Lagna":
        lagna = evidence[0].longitude
        if (
            not isinstance(p, ChartFactPlacement)
            or p.house != (p.sign_index - sign_of(lagna)) % 12 + 1
        ):
            return YogaResult(rule=rule, status="unavailable", reason="invalid_placement")
    # Dignity and position must hold for the same candidate, never independent sets.
    outcomes = {
        (b - a) % 12 + 1 in rule.allowed_positions
        and (not rule.allowed_signs or b in rule.allowed_signs)
        for a, b in product(evidence[0].candidate_signs, evidence[1].candidate_signs)
    }

    return YogaResult(
        rule=rule,
        evidence=tuple(evidence),
        positions=positions,
        status="ambiguous"
        if len(outcomes) > 1
        else "detected"
        if True in outcomes
        else "not_detected",
        reason="sign_boundary"
        if len(outcomes) > 1
        else "approximate_time"
        if approximate
        else None,
    )


def detect_yogas(placements: Sequence[Fact] | None, *, approximate: bool) -> tuple[YogaResult, ...]:
    """None denotes a civil window without timed D1 evidence."""
    return tuple(_evaluate(rule, placements, approximate) for rule in RULES)


def assess_manglik(placements: Sequence[Fact] | None, *, approximate: bool) -> YogaResult:
    return _evaluate(MANGLIK, placements, approximate)
