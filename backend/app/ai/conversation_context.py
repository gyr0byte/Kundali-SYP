"""One released turn of references. No questions, answers, facts or passages."""

import re
from unicodedata import normalize
from uuid import UUID

from pydantic import AwareDatetime, Field

from app.ai.intent import _PLANETS, general_question
from app.ai.overview_scope import Topic
from app.ai.schemas import GeneralExplanation, GeneralTarget, Interpretation
from app.ai.tool_scope import (
    _BODY,
    LEVELS,
    Body,
    House,
    Knowledge,
    Operation,
    Placement,
    Scope,
    Star,
    natal,
    operation,
)
from app.api.schemas.chat import MultipartChatResponse, SupportedChatPart, UnavailableChatPart
from app.knowledge.chunking import DashaRule, PlanetGeneral, PlanetInHouse, PlanetInSign
from app.knowledge.provenance import Record


class Reference(Record):
    part: int = Field(ge=1, le=3)
    name: str
    arguments: dict[str, str | int]

    @classmethod
    def capture(cls, op: Operation, part: int = 1) -> "Reference":
        return cls(part=part, name=op.name, arguments=op.args.model_dump())

    def resolve(self) -> Operation:
        return operation(self.name, **self.arguments)


class Concept(Record):
    part: int
    target: GeneralTarget


Focus = tuple[Reference | Concept | Topic, ...]


class Temporary(Record):
    session: UUID
    owner: UUID
    snapshot: UUID | None
    revision: int | None
    digest: str | None
    issued: AwareDatetime
    focus: Focus = Field(min_length=1, max_length=3)


def references(response: MultipartChatResponse) -> Focus:
    if type(response) is not MultipartChatResponse or response.outcome not in {
        "answered",
        "partial",
    }:
        return ()
    overview = (response.overview.topic,) if response.overview else ()
    # A supported fragment cannot establish the subject or operation of an
    # unresolved sibling. This also applies when reconstructing saved history.
    if any(
        isinstance(part, UnavailableChatPart) and part.reason == "unsupported_request"
        for part in response.parts
    ):
        return overview
    items: list[Reference | Concept] = []
    for i, part in enumerate(response.parts, 1):
        if not isinstance(part, SupportedChatPart):
            continue
        claim = part.reviewable_claim
        if isinstance(claim, GeneralExplanation):
            items.append(Concept(part=i, target=claim.target))
            continue
        if not part.snapshot or not part.snapshot.is_current_profile_revision:
            return ()
        explain = isinstance(claim, Interpretation)
        target = (claim.basis if isinstance(claim, Interpretation) else claim).target
        if isinstance(target, DashaRule):
            if explain:
                return overview
            op = operation("get_active_dasha", level=target.level)
        elif isinstance(target, PlanetInSign):
            op = natal(target.planet, "dignity" if target.dignity else "sign", explain)
        elif isinstance(target, PlanetInHouse):
            op = natal(target.planet, "house", explain)
        else:
            op = natal(target.body, target.topic, explain)
        items.append(Reference.capture(op, i))
    return (*overview, *items)


_FIELDS = {
    "sign": "sign",
    "rashi": "sign",
    "राशि": "sign",
    "house": "house",
    "भाव": "house",
    "dignity": "dignity",
    "अवस्था": "dignity",
    "nakshatra": "nakshatra",
    "नक्षत्र": "nakshatra",
    "pada": "pada",
    "चरण": "pada",
}
_LEVEL = {v.lower(): k for k, v in LEVELS.items()} | {
    "महादशा": "MD",
    "अन्तर्दशा": "AD",
    "प्रत्यन्तर्दशा": "PD",
}


def follow_up(question: str, focus: Focus) -> Scope | Topic | str | None:
    """None delegates a new question. Empty string asks for clarification."""
    q = " ".join(normalize("NFKC", question).casefold().split()).rstrip("?.।")
    try:
        return _resolve(q, focus)
    except ValueError:
        return ""


def _resolve(q: str, focus: Focus) -> Scope | Topic | str | None:
    if focus and isinstance(focus[0], Topic):
        # Explicit part references may use released claims. Never infer the subject
        # of a pronoun from the subset of placements that happened to have citations.
        if re.fullmatch(
            r"(?:explain|repeat|what about) (?:the )?(?:first|second|third|[123])"
            r"(?: part| one| answer)?",
            q,
        ) or re.fullmatch(rf"(?:explain|repeat) (?:the )?{_BODY} (?:part|answer)", q):
            return _resolve(q, focus[1:])
        focus = focus[:1]
    prior = focus[0] if len(focus) == 1 else None
    ops = [ref.resolve() for ref in focus if isinstance(ref, Reference)]
    last = prior.resolve() if isinstance(prior, Reference) else None
    topic = prior if isinstance(prior, Topic) else None
    if q in {"where is its ruler", "where is its lord", "यसको स्वामी कहाँ छ", "yesko swami kaha cha"}:
        house = (
            topic.house_number
            if topic
            else last.args.house
            if last and isinstance(last.args, House)
            else None
        )
        return Topic(kind="ruler", house=house) if house else ""
    if q in {"is that planet exalted", "is it exalted", "त्यो ग्रह उच्च छ"}:
        if topic and topic.kind == "ruler":
            return Topic(kind="ruler_dignity", house=topic.house)
        return _resolve("its dignity", focus)
    if q in {"when does this mahadasha end", "यो महादशा कहिले सकिन्छ"}:
        return (
            Scope((operation("get_dasha_timeline", level="MD"),))
            if (topic and topic.timed) or any(op.level == "MD" for op in ops)
            else ""
        )
    if topic and topic.planet:
        ops = [natal(topic.planet, "sign")]
    if q in {
        "when does it end",
        "when does that end",
        "when does it start",
        "यो कहिले सकिन्छ",
        "कहिले सकिन्छ",
        "yo kahile sakincha",
    }:
        levels = {op.level for op in ops if op.level}
        return (
            Scope((operation("get_dasha_timeline", level=levels.pop()),))
            if len(levels) == 1
            else ""
        )
    if m := re.fullmatch(
        r"(?:what about|and|अनि|ani) (?:my |मेरो |mero )?("
        + "|".join(_LEVEL)
        + r")(?: चाहिँ| chai)?",
        q,
    ):
        return Scope((operation("get_active_dasha", level=_LEVEL[m[1]]),))
    if m := re.fullmatch(
        r"(?:what about |what is |what's |and |अनि |ani )?"
        r"(?:its |that planet’s |यसको |त्यसको |yesko |tesko )?("
        + "|".join(_FIELDS)
        + r")(?: के हो| ke ho| कुन हो)?",
        q,
    ):
        if any(isinstance(item, Concept) for item in focus) or any(
            op.name in {"get_transit_details", "get_divisional_placement"} for op in ops
        ):
            return ""
        planets = {op.args.planet for op in ops if isinstance(op.args, Body)}
        return Scope((natal(planets.pop(), _FIELDS[m[1]]),)) if len(planets) == 1 else ""
    if q == "where is it":
        return _resolve("its sign", focus)
    if m := re.fullmatch(
        rf"(?:what about |and |अनि |ani )?(?:my |मेरो |mero )?{_BODY}(?: चाहिँ| चाँहि| chai| chahi)?",
        q,
    ):
        planet = _PLANETS[(m[1],)]
        if topic and topic.kind in {"birth", "placements", "planet"}:
            return Topic.model_validate(dict(kind="planet", planet=planet))
        if isinstance(prior, Concept) and isinstance(prior.target, PlanetGeneral):
            return general_question(
                PlanetGeneral.model_validate(
                    dict(
                        topic="planet_general", planet=planet, association=prior.target.association
                    )
                )
            )
        if not ops or len(ops) != len(focus):
            return ""
        # Several subjects may share exactly one operation. Substitute into
        # every candidate and require agreement, including all qualifiers.
        replacements = set()
        for op in ops:
            if not isinstance(op.args, Body):
                return ""
            if isinstance(op.args, Knowledge):
                replacements.add(natal(planet, op.args.scope, True))
            else:
                replacements.add(operation(op.name, **(op.args.model_dump() | {"planet": planet})))
        return Scope(tuple(replacements)) if len(replacements) == 1 else ""
    repeat = q in {
        "again",
        "in nepali",
        "in english",
        "नेपालीमा",
        "नेपालीमा बुझाउनुहोस्",
        "अंग्रेजीमा",
        "nepali ma",
        "please answer in nepali",
        "please answer in english",
        "say that in nepali",
        "say that in english",
    }
    if topic and repeat:
        return topic
    if topic:
        return "" if q in {"explain", "tell me more", "explain it", "explain that"} else None
    if repeat and len(ops) == len(focus) > 1:
        return Scope(tuple(ops))
    if m := re.fullmatch(rf"(explain|repeat) (?:the )?{_BODY} (?:part|answer)", q):
        matches = [
            op for op in ops if isinstance(op.args, Body) and op.args.planet == _PLANETS[(m[2],)]
        ]
        if len(matches) != 1 or len(ops) != len(focus):
            return ""
        last = matches[0]
        repeat = m[1] == "repeat"
    elif m := re.fullmatch(
        r"(?:explain |repeat |what about )(?:the )?(first|second|third|1|2|3)"
        r"(?: part| one| answer)?",
        q,
    ):
        index = ["first", "second", "third", "1", "2", "3"].index(m[1]) % 3 + 1
        prior = next((r for r in focus if not isinstance(r, Topic) and r.part == index), None)
        last = prior.resolve() if isinstance(prior, Reference) else None
        repeat = not q.startswith("explain")
    elif not repeat and q not in {
        "explain",
        "explain it",
        "explain that",
        "explain that again",
        "can you explain that again",
        "can you explain that",
        "what does that mean",
        "what does it mean",
        "tell me more",
        "expand on that",
        "simplify that",
        "explain it simply",
        "explain that more simply",
        "explain that in simple terms",
        "can you simplify that",
        "can you expand on that",
        "explain more",
        "tell me more about it",
        "फेरि बुझाउनुहोस्",
        "यसको अर्थ के हो",
        "सरल भाषामा बुझाउनुहोस्",
        "yesko artha ke ho",
    }:
        return None
    if isinstance(prior, Concept):
        return general_question(prior.target)
    if not last:
        return ""
    args = last.args
    if repeat or isinstance(args, Knowledge):
        return Scope((last,))
    if isinstance(args, Placement | Star):
        return Scope((natal(args.planet, args.field, True),))
    if last.name == "get_planetary_dignity" and isinstance(args, Body):
        return Scope((natal(args.planet, "dignity", True),))
    return ""
