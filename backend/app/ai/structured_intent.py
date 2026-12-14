"""One offline planning response. Only independently resolved requests can execute."""

import re
from dataclasses import dataclass
from typing import Annotated, Literal
from unicodedata import normalize

from langchain_core.messages import AIMessage, ToolCall
from pydantic import Field, TypeAdapter

from app.ai.chart_tools import validate
from app.ai.conversation_context import Focus, follow_up
from app.ai.intent import _PLANETS
from app.ai.overview_scope import Topic, needs_period_level, topic_for
from app.ai.rendering import FallbackCode
from app.ai.response_planning import screen_question
from app.ai.tool_scope import (
    _BODY,
    Arguments,
    Body,
    House,
    Period,
    Scope,
    Varga,
    natal,
    operation,
    request_scope,
)
from app.ai.validator import decode_response


class Fields(Body):
    intent: Literal["read", "interpret"]
    fields: list[Literal["sign", "house", "nakshatra", "pada", "dignity"]] = Field(
        min_length=1, max_length=3, json_schema_extra={"uniqueItems": True}
    )


class Occupants(House):
    intent: Literal["occupants"]


class Timing(Period):
    intent: Literal["active", "timeline"]


class Division(Varga):
    intent: Literal["division"]


class Transit(Body):
    intent: Literal["transit"]


class Overview(Arguments):
    intent: Literal["overview"]
    topic: Topic


class Control(Arguments):
    intent: Literal["clarify", "abstain"]


CONTRACT = TypeAdapter(
    Annotated[
        Fields | Occupants | Timing | Division | Transit | Overview | Control,
        Field(discriminator="intent"),
    ]
)
Target = Scope | Topic | Literal["clarify", "abstain"]


def compile_response(raw: bytes) -> Target:
    _, data = decode_response(raw)
    item = CONTRACT.validate_python(data, strict=True)
    if isinstance(item, Control):
        return item.intent
    if isinstance(item, Overview):
        return item.topic
    if isinstance(item, Fields):
        if len(set(item.fields)) != len(item.fields):
            raise ValueError("Duplicate field")
        return Scope(tuple(natal(item.planet, f, item.intent == "interpret") for f in item.fields))
    if isinstance(item, Timing):
        name = "get_active_dasha" if item.intent == "active" else "get_dasha_timeline"
    elif isinstance(item, Occupants):
        name = "get_house_details"
    elif isinstance(item, Division):
        name = "get_divisional_placement"
    else:
        name = "get_transit_details"
    return Scope((operation(name, **item.model_dump(exclude={"intent"})),))


def resolve(question: str, focus: Focus = ()) -> Target | None:
    """None means unverified, even for a well-formed, plausible proposal."""
    if isinstance(screen_question(question), FallbackCode):
        return "abstain"
    q = " ".join(normalize("NFKC", question).casefold().replace("’", "'").split()).rstrip("?.।")
    if re.search(r"(?<![a-z0-9])d\s*(?!(?:9|10)(?!\d))\d+", q):
        return "abstain"
    if scope := request_scope(question):
        return scope
    if topic := topic_for(question):
        if needs_period_level(question, topic):
            return "clarify"
        return topic
    previous = follow_up(question, focus)
    if isinstance(previous, (Scope, Topic)):
        return previous
    if previous == "":
        return "clarify"
    # A shared subject and verb can govern a list. Consume the entire clause.
    if m := re.fullmatch(rf"(show|list|explain|interpret) my {_BODY}(?:'s)? (.+)", q):
        fields = re.split(r", (?:and )?| and ", m[3])
        explain = m[1] in {"explain", "interpret"}
        body = _PLANETS[(m[2],)]
        if (
            not 1 <= len(fields) <= (2 if explain else 3)
            or len(set(fields)) != len(fields)
            or set(fields) - {"sign", "house", "nakshatra", "pada", "dignity"}
            or ("dignity" in fields and body in {"Rahu", "Ketu"})
        ):
            return "clarify"
        return Scope(tuple(natal(body, f, explain) for f in fields))
    if re.search(r"dasha|दशा|period|running|चलिरहेको", q):
        return "clarify"
    return None


@dataclass(frozen=True)
class Decision:
    target: Target
    status: Literal["matched", "fallback", "unverified", "blocked"]
    selected: AIMessage | None = None


def assess(question: str, raw: bytes, focus: Focus = ()) -> Decision:
    expected = resolve(question, focus)
    try:
        proposed = compile_response(raw)
    except ValueError:
        proposed = None
    if expected is None:
        return Decision("abstain" if proposed == "abstain" else "clarify", "unverified")
    if isinstance(expected, str):
        return Decision(expected, "matched" if proposed == expected else "blocked")
    if isinstance(expected, Topic):
        return Decision(expected, "matched" if proposed == expected else "fallback")
    if isinstance(proposed, Scope) and expected.permits(proposed.baseline):
        # Preserve server order for citations and numbered follow-ups.
        calls = [
            ToolCall(name=op.name, args=op.args.model_dump(), id=f"intent-{i}", type="tool_call")
            for i, op in enumerate(expected.baseline + expected.optional)
            if op in proposed.baseline
        ]
        message = AIMessage(content="", tool_calls=calls)
        validate(message, expected)
        return Decision(expected, "matched", message)
    return Decision(expected, "fallback")
