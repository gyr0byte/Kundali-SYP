"""Deterministic classical sign dignity under the selected Parashara ch. 3 convention."""

from dataclasses import dataclass
from typing import Final, Literal

RULESET: Final = "parashara-ch3-v1"
Dignity = Literal[
    "exalted", "debilitated", "moolatrikona", "own_sign", "friend", "neutral", "enemy"
]
NaturalRelationship = Literal["friend", "neutral", "enemy"]


@dataclass(frozen=True)
class _Rule:
    exalted: int
    moolatrikona: int
    moolatrikona_end: float
    own: tuple[int, ...]
    exaltation_end: float | None = None


# Aries is 0. Moon and Mercury partition the exaltation sign at the peak degree.
_RULES = {
    "Sun": _Rule(0, 4, 20, (4,)),
    "Moon": _Rule(1, 1, 30, (3,), 3),
    "Mars": _Rule(9, 0, 12, (0, 7)),
    "Mercury": _Rule(5, 5, 20, (2, 5), 15),
    "Jupiter": _Rule(3, 8, 10, (8, 11)),
    "Venus": _Rule(11, 6, 15, (1, 6)),
    "Saturn": _Rule(6, 10, 20, (9, 10)),
}
_SIGN_LORDS = (
    "Mars",
    "Venus",
    "Mercury",
    "Moon",
    "Sun",
    "Mercury",
    "Venus",
    "Mars",
    "Jupiter",
    "Saturn",
    "Saturn",
    "Jupiter",
)
# One-way, natural relationships as tabulated by R. Santhanam, not temporary relationships.
_RELATIONSHIPS: dict[str, tuple[frozenset[str], frozenset[str]]] = {
    "Sun": (frozenset({"Moon", "Mars", "Jupiter"}), frozenset({"Venus", "Saturn"})),
    "Moon": (frozenset({"Sun", "Mercury"}), frozenset()),
    "Mars": (frozenset({"Sun", "Moon", "Jupiter"}), frozenset({"Mercury"})),
    "Mercury": (frozenset({"Sun", "Venus"}), frozenset({"Moon"})),
    "Jupiter": (frozenset({"Sun", "Moon", "Mars"}), frozenset({"Mercury", "Venus"})),
    "Venus": (frozenset({"Mercury", "Saturn"}), frozenset({"Sun", "Moon"})),
    "Saturn": (frozenset({"Mercury", "Venus"}), frozenset({"Sun", "Moon", "Mars"})),
}


def sign_lord(sign: int) -> str:
    """Return the classical ruler of a validated zero-based sign."""
    return _SIGN_LORDS[sign]


def natural_relationship(planet: str, other: str) -> NaturalRelationship:
    """Look up one directed relationship between classical rulers."""
    friends, enemies = _RELATIONSHIPS[planet]
    if other in friends:
        return "friend"
    if other in enemies:
        return "enemy"
    return "neutral"


def classify_dignity(planet: str, sign: int, degree: float) -> Dignity | None:
    """Classify a stored sidereal placement. Unsupported bodies and values return None."""
    rule = _RULES.get(planet)
    if rule is None or not 0 <= sign < 12 or not 0 <= degree < 30:
        return None
    if sign == rule.exalted and (rule.exaltation_end is None or degree <= rule.exaltation_end):
        return "exalted"
    if sign == (rule.exalted + 6) % 12:
        return "debilitated"
    if sign == rule.moolatrikona and degree < rule.moolatrikona_end:
        return "moolatrikona"
    if sign in rule.own:
        return "own_sign"
    return natural_relationship(planet, sign_lord(sign))
