"""Internal eight-component Milan scoring over feasible Moon classifications."""

from collections.abc import Callable
from dataclasses import dataclass
from itertools import product
from operator import attrgetter
from typing import Final, Literal

from app.calc.dignity import natural_relationship, sign_lord
from app.calc.milan_geometry import MoonClass

METHODOLOGY: Final = "ashtakoota-maitreya8-eight-v1"
NATIVE_REVISION: Final = "dc468ded92798638f36a318838fc34eaf8623640"
TableComponent = Literal["vashya", "yoni", "gana"]
ComponentId = Literal["varna", "vashya", "tara", "yoni", "graha_maitri", "gana", "bhakoot", "nadi"]
UnavailableReason = Literal[
    "ruleset_unavailable", "ambiguous", "invalid_classification", "invalid_score"
]
Certainty = Literal["established", "conditional", "unavailable"]

COMPONENTS: Final[tuple[tuple[ComponentId, int], ...]] = (
    ("varna", 2),
    ("vashya", 4),
    ("tara", 6),
    ("yoni", 8),
    ("graha_maitri", 10),
    ("gana", 12),
    ("bhakoot", 14),
    ("nadi", 16),
)
# Inputs are groom first. Yoni and Gana receive star indices so all disputed
# assignments and matrices can remain in one independently qualified data source.
TableLookup = Callable[[TableComponent, int, int], int | None]


@dataclass(frozen=True)
class ComponentScore:
    id: ComponentId
    max_half_points: int
    half_points: int | None
    status: Literal["established", "unavailable"]
    reason: UnavailableReason | None


@dataclass(frozen=True)
class MilanScore:
    methodology: str
    methodology_revision: str
    certainty: Certainty
    components: tuple[ComponentScore, ...]
    total_half_points: int | None


def _varna(groom: int, bride: int) -> int:
    rank = (2, 1, 0, 3)
    return 2 * (rank[groom % 4] >= rank[bride % 4])


def _tara(groom: int, bride: int) -> int:
    return 3 * sum(delta % 9 not in (3, 5, 7) for delta in (bride - groom, groom - bride))


def _maitri(groom: int, bride: int) -> int:
    first, second = sign_lord(groom), sign_lord(bride)
    if first == second:
        return 10
    relations = sorted((natural_relationship(first, second), natural_relationship(second, first)))
    scores = {
        ("friend", "friend"): 10,
        ("friend", "neutral"): 8,
        ("neutral", "neutral"): 4,
        ("enemy", "friend"): 4,
        ("enemy", "neutral"): 2,
        ("enemy", "enemy"): 0,
    }
    return scores[relations[0], relations[1]]


def _bhakoot(groom: int, bride: int) -> int:
    return 14 * ((groom - bride) % 12 in (0, 2, 3, 6, 9, 10))


def _nadi(groom: int, bride: int) -> int:
    group = (0, 1, 2, 2, 1, 0)
    return 16 * (group[groom % 6] != group[bride % 6])


# Each component reads one projection of the joint Moon evidence.
_FORMULAS: Final[dict[ComponentId, Callable[[int, int], int]]] = {
    "varna": _varna,
    "tara": _tara,
    "graha_maitri": _maitri,
    "bhakoot": _bhakoot,
    "nadi": _nadi,
}
_PROJECTIONS: Final[dict[ComponentId, Callable[[MoonClass], int | None]]] = {
    "varna": attrgetter("sign"),
    "vashya": attrgetter("vashya"),
    "tara": attrgetter("nakshatra"),
    "yoni": attrgetter("yoni_star"),
    "graha_maitri": attrgetter("sign"),
    "gana": attrgetter("nakshatra"),
    "bhakoot": attrgetter("sign"),
    "nadi": attrgetter("nakshatra"),
}


def _valid_classes(classes: frozenset[MoonClass]) -> bool:
    return bool(classes) and all(
        all(
            type(value) is int and 0 <= value < limit
            for value, limit in (
                (moon.sign, 12),
                (moon.nakshatra, 27),
                (moon.vashya, 5),
            )
        )
        and (moon.yoni_star is None or (type(moon.yoni_star) is int and 0 <= moon.yoni_star < 28))
        and moon.sign in {pada // 9 for pada in range(moon.nakshatra * 4, moon.nakshatra * 4 + 4)}
        for moon in classes
    )


def _unavailable(component: ComponentId, maximum: int, reason: UnavailableReason) -> ComponentScore:
    return ComponentScore(component, maximum, None, "unavailable", reason)


def _evaluate(
    component: ComponentId,
    maximum: int,
    groom: frozenset[MoonClass],
    bride: frozenset[MoonClass],
    tables: TableLookup | None,
) -> ComponentScore:
    scores: set[int] = set()
    evaluate: Callable[[int, int], int | None]
    projection = _PROJECTIONS[component]
    groom_values = {projection(moon) for moon in groom}
    bride_values = {projection(moon) for moon in bride}
    if None in groom_values or None in bride_values:
        return _unavailable(component, maximum, "invalid_classification")
    if component == "vashya" or component == "yoni" or component == "gana":
        if tables is None:
            return _unavailable(component, maximum, "ruleset_unavailable")
        table_component: TableComponent = component

        def evaluate(first: int, second: int) -> int | None:
            return tables(table_component, first, second)
    else:
        evaluate = _FORMULAS[component]

    missing = False
    for first, second in product(
        (value for value in groom_values if value is not None),
        (value for value in bride_values if value is not None),
    ):
        score = evaluate(first, second)
        if score is None:
            missing = True
        elif (
            type(score) is not int
            or not 0 <= score <= maximum
            or (component != "vashya" and score % 2 and component != "tara")
        ):
            return _unavailable(component, maximum, "invalid_score")
        else:
            scores.add(score)
    if missing:
        return _unavailable(component, maximum, "ruleset_unavailable")
    if len(scores) != 1:
        return _unavailable(component, maximum, "ambiguous")
    return ComponentScore(component, maximum, scores.pop(), "established", None)


def score_milan(
    *,
    bride: frozenset[MoonClass],
    groom: frozenset[MoonClass],
    approximate: bool,
    tables: TableLookup | None = None,
) -> MilanScore:
    if _valid_classes(bride) and _valid_classes(groom):
        components = tuple(
            _evaluate(component, maximum, groom, bride, tables) for component, maximum in COMPONENTS
        )
    else:
        components = tuple(
            _unavailable(component, maximum, "invalid_classification")
            for component, maximum in COMPONENTS
        )
    established = tuple(part.half_points for part in components if part.half_points is not None)
    if len(established) != len(COMPONENTS):
        return MilanScore(METHODOLOGY, NATIVE_REVISION, "unavailable", components, None)
    return MilanScore(
        METHODOLOGY,
        NATIVE_REVISION,
        "conditional" if approximate else "established",
        components,
        sum(established),
    )


def unavailable_milan() -> MilanScore:
    """Return the inactive service response without releasing partial or synthetic scores."""
    return MilanScore(
        METHODOLOGY,
        NATIVE_REVISION,
        "unavailable",
        tuple(
            _unavailable(component, maximum, "ruleset_unavailable")
            for component, maximum in COMPONENTS
        ),
        None,
    )
