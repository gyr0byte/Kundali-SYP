"""Bind an editorial explanation attestation to a typed rule in an exact-text approval."""

import re

from pydantic import TypeAdapter, ValidationError

from app.knowledge.chunking import Applicability
from app.knowledge.provenance import canonical_bytes, sha256

EXPLANATION_PREFIX = "assistant-explanation-v1:"
_RULE: TypeAdapter[Applicability] = TypeAdapter(Applicability)
_MARKER = re.compile(rf"{EXPLANATION_PREFIX}[0-9a-f]{{64}}")


def parse_explanation_rule(value: object, *, topic: str) -> Applicability | None:
    """Require a valid typed rule that agrees with the passage's immutable topic."""
    try:
        rule = _RULE.validate_python(value)
    except ValidationError:
        return None
    return rule if rule.topic == topic else None


def explanation_reference(rule: Applicability, reference: str) -> str:
    digest = sha256(canonical_bytes(rule.model_dump(mode="json")))
    return f"{EXPLANATION_PREFIX}{digest} {reference}"


def explains_rule(rule: Applicability, reference: str) -> bool:
    marker, _, review = reference.partition(" ")
    return bool(review.strip() and explanation_reference(rule, "").rstrip() == marker)


def explanation_review_reference(reference: str) -> str | None:
    """Extract the operator reference from a structured approval for admin history."""
    marker, _, review = reference.partition(" ")
    return review if _MARKER.fullmatch(marker) and review.strip() else None
