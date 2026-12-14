"""Offline deterministic realization of complete, freshly bound evidence sections."""

import json
from dataclasses import dataclass
from typing import Literal

from pydantic import Field

from app.ai.personalized import Plan, Unit
from app.ai.reading_language import matches_language
from app.ai.reading_semantics import PROPOSITIONS, supported
from app.ai.reading_validation import normalize_prose
from app.ai.tool_scope import Arguments
from app.ai.validator import decode_response
from app.knowledge.provenance import sha256


class Section(Arguments):
    evidence: Literal["k1", "k2", "k3"]
    first: Literal["relation", "qualification"]


class Outline(Arguments):
    sections: list[Section] = Field(min_length=1, max_length=3)


@dataclass(frozen=True)
class Preview:
    unit: Unit
    text: str


def preview(original: Plan, fresh: Plan | None, raw: bytes) -> tuple[Preview, ...]:
    """Both plans come from server evidence binding. Never a generated response."""
    if fresh != original or fresh is None:
        return ()
    _, data = decode_response(raw)
    outline = Outline.model_validate(data)
    payload = json.loads(fresh.payload)
    if sorted(s.evidence for s in outline.sections) != sorted(fresh.units):
        return ()
    result = []
    for section in outline.sections:
        unit = fresh.units[section.evidence]
        passage = payload["evidence"][section.evidence]["passage"]
        prop = PROPOSITIONS.get(unit.digest)
        if not prop or sha256(passage.encode()) != unit.digest:
            return ()
        parts = (prop.attributed_relation, prop.qualification)
        text = normalize_prose(" ".join(parts if section.first == "relation" else reversed(parts)))
        if not matches_language(text, payload["language"]) or not supported(unit, text):
            return ()
        result.append(Preview(unit, text))
    return tuple(result)
