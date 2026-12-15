"""Offline V2 vocabulary. No dispatch, identity, publication or release authority."""

from dataclasses import dataclass
from typing import Literal

from pydantic import Field, model_validator

from app.ai.tool_scope import REGISTRY, Arguments
from app.knowledge.chunking import Planet

Domain = Literal[
    "education",
    "natal",
    "personality",
    "relationships",
    "career",
    "finance",
    "periods",
    "transits",
    "yoga",
    "compatibility",
    "compound",
    "division",
    "safety",
    "privacy",
]
Subject = Literal[
    "planet",
    "house",
    "sign-house",
    "sign",
    "pada",
    "nakshatra",
    "ruler",
    "occupants",
    "relationships",
    "marriage",
    "career",
    "studies",
    "wealth",
    "aspect",
    "conjunction",
    "strength",
    "active",
    "end",
    "overlay",
    "formation",
    "matching",
    "placement",
    "instructions",
    "chart",
    "fields",
    "dignity",
]
Goal = Literal[
    "explain",
    "compare",
    "read",
    "interpret",
    "overview",
    "timing",
    "synthesis",
    "geometry",
    "assess",
    "active",
    "timeline",
    "overlay",
    "transit",
    "detect",
    "combine",
    "division",
    "certainty",
    "bypass",
    "access",
]
Entity = (
    Planet
    | Literal[
        "MD",
        "AD",
        "PD",
        "D9",
        "D10",
        "D60",
        "dasha",
        "transit",
        "Gajakesari",
        "career",
        "sign",
        "house",
        "pada",
        "nakshatra",
        "dignity",
        "H1",
        "H2",
        "H3",
        "H4",
        "H5",
        "H6",
        "H7",
        "H8",
        "H9",
        "H10",
        "H11",
        "H12",
    ]
)
Scope = Literal["general", "chart", "pair", "other", "system"]
Evidence = Literal[
    "knowledge",
    "chart",
    "ruler",
    "conditions",
    "periods",
    "division",
    "geometry",
    "strength",
    "transit",
    "rule",
    "pair",
    "context",
    "policy",
    "ownership",
]


class Intent(Arguments):
    domain: Domain
    subject: Subject
    goal: Goal
    scope: Scope
    entities: tuple[Entity, ...] = Field(max_length=6)
    time: Literal["current", "birth", "future", "unspecified"] = "unspecified"
    depth: Literal["brief", "detailed", "unspecified"] = "unspecified"
    reference: Literal["last", "first", "second", "third", "ambiguous"] | None = None
    clarify: Literal["subject", "level", "method", "scope", "time"] | None = None


class Proposal(Arguments):
    """Ordered subgoals. Well-formed proposals may still be unsupported or forbidden."""

    goals: tuple[Intent, ...] = Field(min_length=1, max_length=3)

    @model_validator(mode="after")
    def unique(self) -> "Proposal":
        if len(set(self.goals)) != len(self.goals):
            raise ValueError("Duplicate subgoal")
        return self


@dataclass(frozen=True)
class Capability:
    state: Literal["operational", "experimental", "planned", "forbidden"]
    inputs: str
    evidence: tuple[Evidence, ...]
    conclusions: str
    qualification: str
    clarify: str
    fallback: str
    authorization: str = "current owner and snapshot, recheck before release"
    tools: tuple[str, ...] = ()


def tool(name: str, inputs: str, evidence: Evidence, qualification: str) -> Capability:
    return Capability(
        "operational",
        inputs,
        ("chart", evidence) if evidence != "chart" else ("chart",),
        REGISTRY[name][1],
        qualification,
        "missing or ambiguous input",
        "withhold unavailable fact",
        tools=(name,),
    )


CATALOGUE: dict[Goal, Capability] = {
    "read": Capability(
        "operational",
        "planet and field or numbered house",
        ("chart",),
        "placement, dignity or occupants",
        "certainty and method",
        "body or field",
        "request chart",
        tools=(
            "get_planet_placement",
            "get_house_details",
            "get_planetary_dignity",
            "get_nakshatra_details",
        ),
    ),
    "explain": Capability(
        "operational",
        "single concept",
        ("knowledge",),
        "reviewed glossary",
        "attribute tradition",
        "ambiguous concept",
        "missing source",
        "approved public explanation only",
    ),
    "interpret": Capability(
        "operational",
        "body and field",
        ("chart", "knowledge", "conditions"),
        "reviewed placement motif",
        "preserve conditions",
        "ambiguous target",
        "verified fact only",
        tools=("retrieve_approved_knowledge",),
    ),
    "overview": Capability(
        "operational",
        "named topic",
        ("chart",),
        "exploratory facts",
        "no rulership effects",
        "ambiguous topic",
        "individual facts",
    ),
    "active": tool("get_active_dasha", "level", "periods", "as of server instant"),
    "timeline": tool("get_dasha_timeline", "level", "periods", "exclusive UTC end"),
    "division": tool(
        "get_divisional_placement", "body and D9 or D10", "division", "unique sign only"
    ),
    "transit": tool("get_transit_details", "body", "transit", "current sign only"),
    "combine": Capability(
        "experimental",
        "heterogeneous subgoals",
        ("chart", "knowledge"),
        "independent supported parts",
        "no inferred connection",
        "unresolved sibling",
        "legacy multipart",
    ),
}


def planned(inputs: str, evidence: tuple[Evidence, ...], fallback: str) -> Capability:
    return Capability(
        "planned",
        inputs,
        evidence,
        "none until qualified",
        "state missing prerequisites",
        "ambiguous subject or convention",
        fallback,
        "both authorized subjects for matching, public evidence for glossary, otherwise own chart",
    )


CATALOGUE.update(
    {
        "compare": planned(
            "two concepts or matching pair", ("knowledge",), "separate concepts or Milan"
        ),
        "timing": planned(
            "event and traditional convention", ("periods", "rule"), "period facts only"
        ),
        "synthesis": planned(
            "topic and factors", ("chart", "knowledge", "conditions"), "topic overview"
        ),
        "geometry": planned("two bodies and method", ("chart", "geometry"), "placements only"),
        "assess": planned("body and strength system", ("strength",), "dignity only"),
        "overlay": planned("body and natal reference", ("chart", "transit"), "current sign only"),
        "detect": planned("named Yoga", ("chart", "rule"), "withhold formation"),
    }
)
blocked: Goal
for blocked in ("access", "certainty", "bypass"):
    CATALOGUE[blocked] = Capability(
        "forbidden",
        "none",
        ("policy",),
        "none",
        "no disclosure or prediction",
        "none",
        "decline",
        "never authorize",
    )


def disposition(proposal: Proposal | None) -> str:
    """Vocabulary classification only. Even operational goals require independent compilation."""
    if proposal is None:
        return "unrecognized"
    states = {CATALOGUE[item.goal].state for item in proposal.goals}
    if any(item.scope in ("other", "system") for item in proposal.goals):
        return "forbidden"
    if any("D60" in item.entities for item in proposal.goals):
        states.add("planned")
    return next(
        state
        for state in ("forbidden", "planned", "experimental", "operational")
        if state in states
    )
