"""Bind an editorial explanation attestation to a typed rule in an exact-text approval."""

from app.knowledge.chunking import Applicability
from app.knowledge.provenance import canonical_bytes, sha256

EXPLANATION_PREFIX = "assistant-explanation-v1:"


def explanation_reference(rule: Applicability, reference: str) -> str:
    digest = sha256(canonical_bytes(rule.model_dump(mode="json")))
    return f"{EXPLANATION_PREFIX}{digest} {reference}"


def explains_rule(rule: Applicability, reference: str) -> bool:
    marker, _, review = reference.partition(" ")
    return bool(review.strip() and explanation_reference(rule, "").rstrip() == marker)
