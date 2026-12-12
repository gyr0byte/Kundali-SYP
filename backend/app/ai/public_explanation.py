"""Resolve narrowly scoped explanatory wording using the existing typed resolver."""

import re

from app.ai.embeddings import EmbeddingQuery
from app.ai.guardrails import SafetyAction, assess_input
from app.ai.hosted_general import _target, verified_general_span
from app.ai.intent import (
    AuthorizedEvidence,
    IntentResolution,
    _lookup,
    _ordinal_or_number,
    _parse,
    _words,
    resolve_intent,
)
from app.knowledge.chunking import HouseGeneral, PlanetGeneral, SignGeneral

_SUBJECT = r"(?P<subject>.+?)"
_CONCEPT = r"(?:meaning|symbolism|significance|role|themes|definition|concept)"
_MODIFIER = r"(?:(?:general|basic|traditional|symbolic)\s+)?(?:(?:astrological|jyotish)\s+)?"
_STUDY_SUFFIX = r"(?:\s+(?:for (?:my )?notes|for beginners|in (?:jyotish|vedic astrology)))?"
_ENGLISH_LEAD = r"(?:(?:in (?:plain|simple) language|in (?:jyotish|vedic astrology)),?\s+)?"
_NE_LEAD = (
    r"(?:(?:ज्योतिषमा|वैदिक ज्योतिषमा|परम्परामा|परम्परागत ज्योतिषमा|"
    r"(?:ज्योतिषको )?शब्दावलीमा|(?:टिपोट|नोट|notes|glossary)\s*का लागि)\s+)?"
)
_NE_SCOPE = (
    r"(?:(?:परम्परागत|प्रतीकात्मक|ज्योतिषीय|सामान्य|छोटो)\s+)*"
    r"(?:अर्थ|भूमिका|महत्त्व|परिभाषा|परिचय|अवधारणा|concept|symbolism|meaning|role)"
)
_NE_DETAIL = r"(?:\s+(?:सरल|छोटो|सजिलो)\s+भाषामा|\s+छोटकरीमा)?"
_NE_REQUEST = (
    r"(?:बुझाउनुहोस्|बुझाइदिनुहोस्|बताउनुहोस्|बताइदिनुहोस्|खोलिदिनुहोस्|"
    r"व्याख्या गर्नुहोस्|दिनुहोस्|के हो|चाहियो)"
)
_ROMAN_SCOPE = (
    r"(?:(?:paramparagat|paramparik|samanya|sadharan|sadhaaran|jyotishiya|sano|chhoto)\s+)*"
    r"(?:artha|arth|matlab|bhumika|parichaya|symbolism|meaning|concept|dharana)"
)
_ROMAN_REQUEST = (
    r"(?:bujhaunus|bujhaidinus|bujhaidinuhos|bhannus|bhannuhos|dinus|dinuhos|ke ho|k ho)"
)
_FORMS = tuple(
    re.compile(form, re.IGNORECASE)
    for form in (
        _ENGLISH_LEAD
        + r"(?:(?:could|can|would) (?:you|someone)\s+)?(?:please\s+)?"
        + r"(?:explain|unpack|describe)\s+(?:the\s+)?"
        + _MODIFIER
        + _CONCEPT
        + r"\s+(?:of|(?:traditionally\s+)?associated with)\s+"
        + _SUBJECT
        + _STUDY_SUFFIX,
        _ENGLISH_LEAD
        + r"what\s+"
        + _MODIFIER
        + _CONCEPT
        + r"\s+(?:is|are)\s+(?:traditionally\s+)?associated with\s+"
        + _SUBJECT,
        _ENGLISH_LEAD
        + r"what\s+(?:is|are)\s+(?:the\s+)?"
        + _MODIFIER
        + _CONCEPT
        + r"\s+of\s+"
        + _SUBJECT,
        _ENGLISH_LEAD
        + r"what does\s+"
        + _SUBJECT
        + r"\s+(?:(?:traditionally|generally)\s+)?(?:mean|represent|symbolize|stand for)"
        + r"(?:\s+in (?:jyotish|vedic astrology))?",
        _NE_LEAD + _SUBJECT + r"\s*को\s+" + _NE_SCOPE + _NE_DETAIL + r"\s+" + _NE_REQUEST,
        _NE_LEAD + _SUBJECT + r"\s*ले\s+(?:सामान्यतया\s+)?के\s+(?:जनाउँछ|बुझाउँछ)",
        r"(?:(?:(?:jyotish|vedic astrology) ma|notes ko lagi)\s+)?"
        + _SUBJECT
        + r"\s+(?:ko|bare)\s+"
        + _ROMAN_SCOPE
        + r"(?:\s+(?:halka|sajilo tarikale|chhoto ma))?(?:\s+kholera)?\s+"
        + _ROMAN_REQUEST,
        r"(?:(?:jyotish(?: ko glossary)?|glossary) ma\s+)?"
        + _SUBJECT
        + r"\s+le\s+(?:ke|k)\s+(?:janaauchha|janauchha|bujhauchha)",
    )
)
_SUBJECT_TERMS = {"planet_name", "planet", "sign_name", "sign", "house", "number", "grammar"}
_ENTITIES = {"planet_name", "sign_name", "number"}


def _subject_count(span: str) -> int:
    count = 0
    for word in _words(span):
        term = _lookup((word,))
        count += bool(_ordinal_or_number(word) or (term and term[0] in _ENTITIES))
    return count


def resolve_assistant_intent(
    question: str, evidence: AuthorizedEvidence = AuthorizedEvidence()
) -> IntentResolution:
    """Give the original parser priority, then try an explicit public explanation."""
    deterministic = resolve_intent(question, evidence)
    if deterministic.reason != "outside_supported_vocabulary" or not 0 < len(question) <= 300:
        return deterministic
    wording = question.strip().rstrip("?!।？！.").rstrip()
    for form in _FORMS:
        match = form.fullmatch(wording)
        if match is None:
            continue
        span = match["subject"].strip()
        parsed = _parse(span)
        if (
            not parsed
            or parsed.keys() - _SUBJECT_TERMS
            or parsed.get("grammar", set()) - {"the"}
            or _subject_count(span) != 1
            or assess_input(question).action != SafetyAction.ALLOWED
        ):
            continue
        target = _target(f"What is {span}?")
        if isinstance(target, (PlanetGeneral, SignGeneral, HouseGeneral)) and verified_general_span(
            question, span, target
        ):
            return IntentResolution(
                "resolved", scope="general", intent=EmbeddingQuery(targets=(target,))
            )
    return deterministic
