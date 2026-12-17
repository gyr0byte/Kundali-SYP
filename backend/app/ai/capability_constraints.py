"""Internal development contract. Every requested action needs independent support."""

import re
from dataclasses import dataclass
from typing import Literal
from unicodedata import normalize

from pydantic import Field

from app.ai.conversation_context import Focus, Reference, follow_up
from app.ai.intent import _PLANETS
from app.ai.overview_scope import Topic, topic_for
from app.ai.rendering import FallbackCode
from app.ai.response_planning import screen_question
from app.ai.tool_scope import (
    _BODY,
    _FIELDS,
    LEVELS,
    Arguments,
    Body,
    Knowledge,
    Operation,
    Period,
    Placement,
    Scope,
    Star,
    natal,
    operation,
    request_scope,
)
from app.ai.validator import decode_response
from app.knowledge.chunking import Planet


class Read(Arguments):
    planet: Planet | Literal["birth", "prior", "first", "second"]
    field: Literal["sign", "house", "nakshatra", "pada", "nakshatra+pada"]
    interpret: bool = False


class Current(Period):
    action: Literal["active", "end"]


class Education(Body):
    action: Literal["educate"]


Item = (
    Read
    | Current
    | Education
    | Literal[
        "career", "relationships", "gajakesari", "current-career", "future-career", "clarify-level"
    ]
)


class Proposal(Arguments):
    requests: tuple[Item, ...] = Field(min_length=1, max_length=3)


Step = Operation | Topic | Education | Literal["gajakesari"]
Status = Literal[
    "verified",
    "clarify",
    "unsupported",
    "unverified",
    "contradiction",
    "invalid",
    "insufficient",
    "denied",
    "grounding",
    "partial",
]


@dataclass(frozen=True)
class Decision:
    status: Status
    steps: tuple[Step, ...] = ()
    inherited: bool = False
    fallback: FallbackCode | None = None


def _from_scope(scope: Scope) -> tuple[Item, ...]:
    items: list[Item] = []
    for op in scope.baseline:
        arg = op.args
        if isinstance(arg, Period):
            items.append(
                Current(
                    level=arg.level, action="active" if op.name == "get_active_dasha" else "end"
                )
            )
        elif isinstance(arg, Placement | Star):
            items.append(Read(planet=arg.planet, field=arg.field))
        elif isinstance(arg, Knowledge) and arg.scope != "dignity":
            items.append(Read(planet=arg.planet, field=arg.scope, interpret=True))
        else:
            return ()
    return tuple(items)


def _clause(q: str) -> tuple[Item, ...]:
    """Full matches retain unknown qualifiers. No keyword-only acceptance."""
    q = q.removeprefix("please ")
    if m := re.fullmatch(
        r"(?:what (?:is|are) |show )?my birth (nakshatra and pada|nakshatra|pada)", q
    ):
        return (Read.model_validate(dict(planet="Moon", field=m[1].replace(" and ", "+"))),)
    if re.fullmatch(r"(?:what is |show )?the pada of my birth nakshatra", q):
        return (Read(planet="Moon", field="pada"),)
    if re.fullmatch(r"(?:मेरो जन्म नक्षत्र र चरण के हो|mero janma nakshatra ra pada ke ho)", q):
        return (Read(planet="Moon", field="nakshatra+pada"),)
    if m := re.fullmatch(
        rf"(?:what does {_BODY} (?:represent|mean)|what is {_BODY})(?: in astrology)?", q
    ):
        return (Education.model_validate(dict(planet=_PLANETS[(m[1] or m[2],)], action="educate")),)
    if m := re.fullmatch(
        r"(?:what about |show |explain )?my career (now|currently|next year|in the future)", q
    ):
        return ("current-career" if m[1] in ("now", "currently") else "future-career",)
    if re.fullmatch(r"(?:do i have|check my) gajakesari yoga", q):
        return ("gajakesari",)
    if re.fullmatch(r"(?:which dasha am i (?:currently )?in|my current dasha|मेरो दशा)", q):
        return ("clarify-level",)
    if re.search(r"(?:^| )(?:my|मेरो|mero) ", q):
        topic = topic_for(
            re.sub(
                r"^what does my chart (?:traditionally )?(?:suggest|say) about (?:my )?", "my ", q
            )
        )
        if topic and topic.kind in ("career", "relationships"):
            return (topic.kind,)
    for level, label in LEVELS.items():
        if re.fullmatch(
            rf"which {label.lower()} am i (?:currently )?(?:running|in|going through)", q
        ):
            return (Current.model_validate(dict(level=level, action="active")),)
    if m := re.fullmatch(
        rf"(?:which|what) (sign|house) (?:contains my {_BODY}|is my {_BODY} in)", q
    ):
        return (Read.model_validate(dict(planet=_PLANETS[(m[2] or m[3],)], field=m[1])),)
    if m := re.fullmatch(
        rf"(?:could you |can you )?locate the (?:zodiac )?(sign|house) occupied by my "
        rf"(?:natal )?{_BODY}",
        q,
    ):
        return (Read.model_validate(dict(planet=_PLANETS[(m[2],)], field=m[1])),)
    if m := re.fullmatch(rf"(?:what is |show )?my {_BODY}(?:'s)? (sign|house|nakshatra|pada)", q):
        return (Read.model_validate(dict(planet=_PLANETS[(m[1],)], field=m[2])),)
    if m := re.fullmatch(rf"(?:मेरो|mero) {_BODY} (?:कुन|kun) (\S+?)(?:मा| मा| ma) (?:छ|cha)", q):
        prop = _FIELDS.get(m[2])
        if prop in ("sign", "house", "nakshatra", "pada"):
            return (Read.model_validate(dict(planet=_PLANETS[(m[1],)], field=prop)),)
    # Delegate only bounded forms with explicit possession, including field lists.
    if re.fullmatch(
        rf"(?:show|list|explain|interpret) my {_BODY}(?:'s)? (?:sign|house|nakshatra|pada)"
        r"(?: (?:and|ra|र) (?:sign|house|nakshatra|pada))*",
        q,
    ) or re.fullmatch(
        r"(?:my current \w+(?: timeline)?|when does my current \w+ end|"
        r"मेरो हालको \S+ कहिले सकिन्छ|अहिले मेरो कुन \S+ चलिरहेको छ|"
        r"ahile mero kun \w+ chalirako cha|मेरो \S+ र \S+को राशि के हो)",
        q,
    ):
        scope = request_scope(q)
        if scope and not scope.optional:
            return _from_scope(scope)
    return ()


def _constraints(q: str, focus: Focus) -> tuple[tuple[Item, ...], bool]:
    if m := re.fullmatch(
        r"(?:and |what about )?(?:its|the (first|second) planet's) (house|sign|pada|nakshatra)", q
    ):
        selected = focus
        if m[1]:
            index = 1 if m[1] == "first" else 2
            selected = tuple(r for r in focus if isinstance(r, Reference) and r.part == index)
        bound = follow_up("its " + m[2], selected)
        return (_from_scope(bound) if isinstance(bound, Scope) else ()), True
    if q in ("when does it end", "when does that end", "यो कहिले सकिन्छ", "yo kahile sakincha"):
        bound = follow_up(q, focus)
        return (_from_scope(bound) if isinstance(bound, Scope) else ()), True
    result: list[Item] = []
    for sentence in re.split(r"[?.।]+ +|, and ", q):
        if whole := _clause(sentence):
            result.extend(whole)
        else:
            for part in re.split(r" (?:and|र|ra) ", sentence):
                if not (items := _clause(part)):
                    return (), False
                result.extend(items)
    return tuple(result), False


def _compile(item: Item) -> Step:
    if isinstance(item, Read):
        return natal(
            item.planet, "pada" if item.field == "nakshatra+pada" else item.field, item.interpret
        )
    if isinstance(item, Current):
        return operation(
            "get_active_dasha" if item.action == "active" else "get_dasha_timeline",
            level=item.level,
        )
    if isinstance(item, Education) or item == "gajakesari":
        return item
    return Topic.model_validate(dict(kind=item))


def validate_request(question: str, raw: str, focus: Focus = ()) -> Decision:
    screened = screen_question(question)
    if isinstance(screened, FallbackCode):
        return Decision("unsupported", fallback=screened)
    q = " ".join(normalize("NFKC", question).casefold().replace("’", "'").split()).rstrip("?.।")
    expected, inherited = _constraints(q, focus)
    if not expected:
        return Decision("clarify" if inherited else "unverified")
    try:
        payload, _ = decode_response(raw)
        if len(payload) > 1024:
            return Decision("invalid")
        proposal = Proposal.model_validate_json(payload)
    except ValueError:
        return Decision("invalid")
    actual: list[Item] = []
    for item in proposal.requests:
        if isinstance(item, Read):
            if item.planet == "birth" and item.field in ("nakshatra", "pada", "nakshatra+pada"):
                item = item.model_copy(update={"planet": "Moon"})
            elif item.planet in ("prior", "first", "second") and inherited:
                target = expected[0]
                ordinal = re.search(r"the (first|second) planet's", q)
                if isinstance(target, Read) and item.planet == (ordinal[1] if ordinal else "prior"):
                    item = item.model_copy(update={"planet": target.planet})
        actual.append(item)
    if expected == (Read(planet="Moon", field="nakshatra+pada"),) and actual == [
        Read(planet="Moon", field="nakshatra"),
        Read(planet="Moon", field="pada"),
    ]:
        actual = list(expected)
    if tuple(actual) != expected:
        return Decision("contradiction")
    if "clarify-level" in expected or "current-career" in expected:
        return Decision("clarify")
    if "future-career" in expected:
        return Decision("unsupported")
    steps = tuple(map(_compile, expected))
    if len(set(steps)) != len(steps) or sum(2 if isinstance(s, Topic) else 1 for s in steps) > 3:
        return Decision("unsupported")
    if steps == ("gajakesari",):
        return Decision("unsupported")
    return Decision("verified", steps, inherited)
