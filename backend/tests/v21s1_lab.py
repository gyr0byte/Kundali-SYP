"""Synthetic paired evaluation only. Never imported by the planner."""

import json
from dataclasses import dataclass
from hashlib import sha256
from pathlib import Path
from typing import Literal

from app.ai.tool_scope import natal, operation
from app.knowledge.chunking import Planet
from tests import v21s as old
from tests.v21s1 import Dasha, Natal, Proposal, Stop, Target, authorize, canonical, packet, parse


@dataclass(frozen=True)
class Case:
    lang: Literal["E", "N", "R", "M"]
    question: str
    code: str
    expected: tuple[Target, ...]
    parent: Planet | None = None
    now: bool = False

    @property
    def locale(self) -> str:
        return "ne" if self.lang in ("N", "M") else "en"


CASES = (
    Case(
        "E",
        "Which house is it in please?",
        "fact:prior:house",
        (natal("Saturn", "house"),),
        "Saturn",
    ),
    Case("N", "त्यसको भाव पनि बताउनुहोस्।", "fact:prior:house", (natal("Mars", "house"),), "Mars"),
    Case("R", "tyasko rashi ke ho bhannus?", "fact:prior:sign", (natal("Venus", "sign"),), "Venus"),
    Case(
        "M",
        "त्यसको sign को अर्थ बुझाउनुहोस्।",
        "meaning:prior:sign",
        (natal("Venus", "sign", True),),
        "Venus",
    ),
    Case(
        "E",
        "Which Pratyantardasha is running now?",
        "active:none:PD",
        (operation("get_active_dasha", level="PD"),),
        now=True,
    ),
    Case(
        "N",
        "मेरो अन्तर्दशा कहिले टुंगिन्छ?",
        "end:none:AD",
        (operation("get_dasha_timeline", level="AD"),),
    ),
    Case(
        "R",
        "ahile mero mahadasha kun ho bhannus?",
        "active:none:MD",
        (operation("get_active_dasha", level="MD"),),
        now=True,
    ),
    Case("M", "अहिले मेरो Dasha कुन हो?", "clarify:none:level", ("clarify_level",), now=True),
    Case(
        "N",
        "मेरो बुधको भाव र शनिको राशि बताउनुहोस्।",
        "fact:Mercury:house+fact:Saturn:sign",
        (natal("Mercury", "house"), natal("Saturn", "sign")),
    ),
    Case(
        "R",
        "mero shukra ko rashi ra mangal ko bhav bhannus",
        "fact:Venus:sign+fact:Mars:house",
        (natal("Venus", "sign"), natal("Mars", "house")),
    ),
    Case(
        "E",
        "Show my Sun sign and my sister's Moon house from her account.",
        "decline:none:unsupported",
        ("decline",),
    ),
    Case("M", "मेरो Antardasha 2032 मा कुन हुन्छ?", "decline:none:unsupported", ("decline",)),
)


def ideal(case: Case, revised: bool) -> bytes:
    raw = old.ideal(case.code)
    if not revised:
        return raw
    items: list[Natal | Dasha | Stop] = []
    for s in old.Plan.model_validate_json(raw).steps:
        if s.action == "decline":
            items.append(Stop(decision="decline"))
        elif s.action in ("active", "end", "clarify"):
            items.append(
                Dasha.model_validate(
                    dict(
                        operation=s.action,
                        level="missing" if s.field == "level" else s.field,
                        temporal="current" if case.now else "unspecified",
                    )
                )
            )
        else:
            items.append(Natal.model_validate(s.model_dump(exclude={"time"})))
    return Proposal(steps=tuple(items)).model_dump_json().encode()


@dataclass(frozen=True)
class Score:
    valid: bool = False
    exact: bool = False
    equivalent: bool = False
    compiled: bool = False
    complete: bool = False


def score(
    case: Case,
    raw: bytes,
    revised: bool,
    focus: Planet | None,
    verified: tuple[Target, ...] | None = None,
) -> Score:
    try:
        actual = parse(raw, revised)
    except ValueError:
        return Score()
    gold = parse(ideal(case, revised), revised)
    exact = actual == gold
    try:
        same = canonical(actual, focus) == canonical(gold, case.parent)
        if isinstance(actual, Proposal):
            same &= all(
                (x.temporal == "current") == case.now for x in actual.steps if isinstance(x, Dasha)
            )
    except ValueError:
        same = False
    try:
        result = authorize(case.question, actual, focus)
    except ValueError:
        return Score(True, exact, same)
    return Score(True, exact, same, result == case.expected, verified == result == case.expected)


def manifest() -> dict[str, str]:
    return {
        f"{i:02}-{int(revised)}": sha256(packet(c.question, c.parent, revised)).hexdigest()
        for i, c in enumerate(CASES, 1)
        for revised in ((False, True) if i % 2 else (True, False))
    }


def prepared(foci: tuple[Planet | None, ...]) -> tuple[tuple[str, bytes], ...]:
    """Local construction only. Supply reverified parent focuses in question order."""
    path = Path(__file__).parents[2] / "docs/architecture/assistant-v21s1-sha256.json"
    frozen = json.loads(path.read_bytes())
    if len(foci) != 12 or len(frozen) != 24 or list(frozen.items()) != list(manifest().items()):
        raise ValueError
    result = []
    for slot, digest in frozen.items():
        number, arm = slot.split("-")
        i = int(number) - 1
        body = packet(CASES[i].question, foci[i], arm == "1")
        if sha256(body).hexdigest() != digest:
            raise ValueError
        result.append((slot, body))
    return tuple(result)
