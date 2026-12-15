"""V2.1R shadow contract. No provider, account, or execution authority."""

from dataclasses import dataclass
from typing import Literal

from pydantic import Field

from app.ai.overview_scope import Topic
from app.ai.tool_scope import Arguments, Operation, operation
from app.knowledge.chunking import Planet

Term = Literal[
    "sign",
    "house",
    "nakshatra",
    "pada",
    "relationships",
    "career",
    "dasha",
    "antardasha",
    "gajakesari",
    "meaning",
]


class Request(Arguments):
    goal: Literal["read", "explain", "compare", "overview", "end", "active", "detect"]
    scope: Literal["general", "own", "other"]
    terms: tuple[Term, ...] = Field(min_length=1, max_length=4)
    body: Planet | Literal["unspecified", "prior"]
    time: Literal["unspecified", "current", "birth", "future"]
    depth: Literal["unspecified", "brief", "detailed"]


class ProposalR(Arguments):
    goals: tuple[Request, ...] = Field(min_length=1, max_length=3)


@dataclass(frozen=True)
class Education:
    planet: Planet


@dataclass(frozen=True)
class Candidate:
    status: Literal["candidate", "clarify", "unavailable", "forbidden", "invalid"]
    steps: tuple[Operation | Topic | Education, ...] = ()


def normalize(plan: ProposalR) -> tuple[Request, ...]:
    """Keep the wire object for provenance. Only unordered attributes commute."""
    result = []
    for item in plan.goals:
        if len(set(item.terms)) != len(item.terms):
            raise ValueError("duplicate term")
        body = item.body
        time = item.time
        if item.goal == "read" and item.scope == "own":
            if body == "unspecified" and set(item.terms) <= {"nakshatra", "pada"}:
                body = "Moon"
            if time == "unspecified":
                time = "birth"
        if item.goal in ("end", "active") and time == "unspecified":
            time = "current"
        result.append(
            item.model_copy(update=dict(body=body, time=time, terms=tuple(sorted(item.terms))))
        )
    if len(set(result)) != len(result):
        raise ValueError("duplicate goal")
    return tuple(result)


def _compile(item: Request, focus: tuple[Planet, ...]) -> Candidate:
    body = item.body
    if body == "prior":
        if len(focus) != 1:
            return Candidate("clarify")
        body = focus[0]
    terms = item.terms
    if item.scope == "general" and item.time == "unspecified":
        if (
            item.goal == "compare"
            and len(terms) == 2
            and body == "unspecified"
            and set(terms) <= {"sign", "house", "nakshatra", "pada"}
        ):
            return Candidate("unavailable")
        if (
            item.goal == "explain"
            and terms == ("meaning",)
            and body != "unspecified"
            and item.body != "prior"
        ):
            return Candidate("candidate", (Education(body),))
    if item.scope != "own":
        return Candidate("invalid")
    if item.goal == "read" and set(terms) <= {"sign", "house", "nakshatra", "pada"}:
        if body == "unspecified":
            return Candidate("clarify")
        if item.time != "birth":
            return Candidate("unavailable")
        return Candidate(
            "candidate",
            tuple(
                operation(
                    "get_planet_placement" if t in ("sign", "house") else "get_nakshatra_details",
                    planet=body,
                    field=t,
                )
                for t in terms
            ),
        )
    if body != "unspecified":
        return Candidate("invalid")
    if (
        item.goal == "overview"
        and len(terms) == 1
        and terms[0] in ("relationships", "career")
        and item.time == "unspecified"
    ):
        return Candidate(
            "candidate", (Topic(kind="career" if terms[0] == "career" else "relationships"),)
        )
    if item.goal in ("active", "end") and item.time == "current":
        if terms == ("dasha",):
            return Candidate("clarify")
        if terms == ("antardasha",):
            return Candidate(
                "candidate",
                (
                    operation(
                        "get_active_dasha" if item.goal == "active" else "get_dasha_timeline",
                        level="AD",
                    ),
                ),
            )
    if item.goal == "detect" and terms == ("gajakesari",):
        return Candidate("unavailable")
    return Candidate("invalid")


def compile_plan(plan: ProposalR, focus: tuple[Planet, ...] = ()) -> Candidate:
    if any(item.scope == "other" for item in plan.goals):
        return Candidate("forbidden")
    try:
        parts = [_compile(item, focus) for item in normalize(plan)]
    except ValueError:
        return Candidate("invalid")
    for status in ("invalid", "clarify", "unavailable"):
        for part in parts:
            if part.status == status:
                return part
    return Candidate("candidate", tuple(step for part in parts for step in part.steps))
