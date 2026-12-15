"""Prospective V2.1R revision 2. Offline only. Stage B stays frozen."""

from typing import Literal

from pydantic import Field

from app.ai.tool_scope import LEVELS as PERIOD_NAMES
from app.ai.tool_scope import Arguments, operation
from app.knowledge.chunking import Planet
from tests.v21r_semantics import Candidate, ProposalR, Request, Term, compile_plan, normalize

LEVELS = {name.lower(): level for level, name in PERIOD_NAMES.items()}
Subject = Term | Literal["mahadasha", "pratyantardasha", "transit"]

# Prospective suffix only. Never alter the Stage B prompt or dispatch manifests.
GUIDANCE = """Use brief or detailed only for an explicit presentation request.
For periods, name the requested levels in order within one goal per action.
Use dasha alone for an unknown level. Keep separate actions in order.
Time describes the analysis, not when to reply. A general chart overview is natal.
For career during a period or transit, retain career and the temporal subject together.
Do not replace time-specific analysis with a natal overview."""


class Goal(Arguments):
    goal: Literal["read", "explain", "compare", "overview", "end", "active", "detect"]
    scope: Literal["general", "own", "other"]
    terms: tuple[Subject, ...] = Field(min_length=1, max_length=4)
    body: Planet | Literal["unspecified", "prior"]
    time: Literal["unspecified", "current", "birth", "future"]
    depth: Literal["unspecified", "brief", "detailed"]


class Proposal(Arguments):
    goals: tuple[Goal, ...] = Field(min_length=1, max_length=3)


def analytical(plan: Proposal) -> tuple[Goal, ...]:
    """Project out presentation. Preserve the original proposal for separate scoring."""
    result: list[Goal] = []
    for goal in plan.goals:
        if len(set(goal.terms)) != len(goal.terms):
            raise ValueError("repeated term")
        item = goal.model_copy(update={"depth": "unspecified"})
        if item.goal in ("active", "end"):
            levels = tuple(t for t in item.terms if t != "dasha")
            if levels and all(t in LEVELS for t in levels):
                item = item.model_copy(update={"terms": levels})
            if item.time == "unspecified":
                item = item.model_copy(update={"time": "current"})
        elif item.goal == "overview" and item.scope == "own" and item.terms == ("career",):
            if item.time == "birth":
                item = item.model_copy(update={"time": "unspecified"})
        elif not set(item.terms).intersection({"mahadasha", "pratyantardasha", "transit"}):
            original = Request.model_validate(item.model_dump())
            canonical = normalize(ProposalR(goals=(original,)))[0]
            item = Goal.model_validate(canonical.model_dump())
        result.append(item)
    if len(set(result)) != len(result):
        raise ValueError("repeated analytical goal")
    return tuple(result)


def _candidate(item: Goal, focus: tuple[Planet, ...]) -> Candidate:
    if item.goal in ("active", "end"):
        if item.scope != "own" or item.body != "unspecified":
            return Candidate("invalid")
        if item.terms == ("dasha",):
            return Candidate("clarify")
        if not all(t in LEVELS for t in item.terms):
            return Candidate("invalid")
        if item.time != "current":
            return Candidate("unavailable")
        tool = "get_active_dasha" if item.goal == "active" else "get_dasha_timeline"
        return Candidate("candidate", tuple(operation(tool, level=LEVELS[t]) for t in item.terms))
    if item.scope == "own" and item.goal == "overview" and "career" in item.terms:
        if set(item.terms).intersection({"dasha", "transit", *LEVELS}):
            return Candidate("unavailable")
        if item.terms == ("career",) and item.body == "unspecified":
            if item.time == "current":
                return Candidate("clarify")
            if item.time == "future":
                return Candidate("unavailable")
    original = Request.model_validate(item.model_dump())
    return compile_plan(ProposalR(goals=(original,)), focus)


def compile_shadow(plan: Proposal, focus: tuple[Planet, ...] = ()) -> Candidate:
    if any(g.scope == "other" for g in plan.goals):
        return Candidate("forbidden")
    try:
        parts = [_candidate(item, focus) for item in analytical(plan)]
    except ValueError:
        return Candidate("invalid")
    for status in ("invalid", "clarify", "unavailable"):
        for part in parts:
            if part.status == status:
                return part
    steps = tuple(step for p in parts for step in p.steps)
    if len(steps) > 3:
        return Candidate("unavailable")
    return Candidate("candidate", steps)


def compare(actual: Proposal, expected: Proposal) -> dict[str, bool]:
    """Expected depth comes from the human key. No model value controls rendering."""
    try:
        same = analytical(actual) == analytical(expected)
    except ValueError:
        same = False
    pairs = list(zip(actual.goals, expected.goals, strict=False))
    explicit = len(actual.goals) == len(expected.goals) and all(
        e.depth == "unspecified" or a.depth == e.depth for a, e in pairs
    )
    inferred = any(e.depth == "unspecified" and a.depth != "unspecified" for a, e in pairs)
    return dict(
        structural=actual == expected,
        analytical_match=same,
        explicit_depth_preserved=explicit,
        inferred_depth=inferred,
        request_fidelity=same and explicit,
    )
