"""Deterministic general subject and span checks shared with synthetic studies."""

from unicodedata import category

from app.ai.guardrails import SafetyAction, assess_input
from app.ai.intent import _lookup, _ordinal_or_number, _words, resolve_intent
from app.knowledge.chunking import HouseGeneral, PlanetGeneral, SignGeneral

Target = PlanetGeneral | SignGeneral | HouseGeneral
_CONTEXT_KINDS = {
    "chart",
    "current",
    "ambiguous",
    "level",
    "nakshatra",
    "pada",
    "dasha",
    "star_name",
}
_PERSONAL_WORDS = {"your", "his", "her", "their", "hamro", "हाम्रो", "तिम्रो", "तपाईंको"}


def _target(question: str) -> Target | None:
    resolved = resolve_intent(question)
    if resolved.scope == "general" and resolved.intent is not None:
        target = resolved.intent.targets[0]
        if isinstance(target, (PlanetGeneral, SignGeneral, HouseGeneral)):
            return target
    return None


def _entity(target: Target) -> tuple[str, str]:
    if isinstance(target, PlanetGeneral):
        return "planet_name", target.planet
    if isinstance(target, SignGeneral):
        return "sign_name", target.sign
    return "number", str(target.house)


def verified_general_span(question: str, span: str, target: Target) -> bool:
    if (
        not span
        or question.count(span) != 1
        or assess_input(question).action != SafetyAction.ALLOWED
    ):
        return False
    before, _, after = question.partition(span)
    if before and category(before[-1])[0] in "LMN":
        return False
    suffix_length = 0
    for char in after:
        if category(char)[0] not in "LMN":
            break
        suffix_length += 1
    if suffix_length:
        words = _words(span)
        full = _words(span + after[:suffix_length])
        if not words or not full or _lookup((full[-1],)) is None:
            return False
        if _lookup((words[-1],)) != _lookup((full[-1],)):
            return False
    canonical = f"What is {span}?"
    if isinstance(target, SignGeneral):
        canonical = f"What is the {span} sign?"
    if _target(canonical) != target:
        return False

    return general_subject(question) == _entity(target)


def general_subject(question: str) -> tuple[str, str] | None:
    """Look for a unique public-general subject even if the grammar is unsupported."""
    words = _words(question)
    if _PERSONAL_WORDS.intersection(words):
        return None
    entities = set()
    context = set()
    for position, word in enumerate(words):
        if number := _ordinal_or_number(word):
            entities.add(("number", number))
        for width in range(1, min(4, len(words) - position) + 1):
            match = _lookup(tuple(words[position : position + width]))
            if match is None:
                continue
            kind, _ = match
            if kind in _CONTEXT_KINDS:
                return None
            if kind in {"planet_name", "sign_name", "number"}:
                entities.add(match)
            if kind in {"house", "sign"}:
                context.add(kind)
    if len(entities) != 1:
        return None
    subject = entities.pop()
    if subject == ("sign_name", "Cancer") and "cancer" in words and "sign" not in context:
        return None
    required = {"number": {"house"}, "sign_name": {"sign"}, "planet_name": set()}
    return (
        subject
        if context <= required[subject[0]] and (subject[0] != "number" or "house" in context)
        else None
    )
