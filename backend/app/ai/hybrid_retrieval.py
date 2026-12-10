"""Rank an already display-approved pool without giving vectors publication authority."""

from collections.abc import Mapping, Sequence
from fractions import Fraction
from math import fsum

from app.ai.embeddings import Vector
from app.knowledge.retrieval import Match

FUSION_K = 60


def cosine_distance(query: Vector, document: Vector) -> float:
    """Distance between normalized vectors with roundoff clamped at the endpoints."""
    return 1 - max(-1.0, min(1.0, fsum(a * b for a, b in zip(query, document, strict=True))))


def _index(pool: Sequence[Match]) -> dict[str, Match]:
    by_id = {match.citation_id: match for match in pool}
    if len(by_id) != len(pool):
        raise ValueError("Duplicate citation in eligible pool")
    return by_id


def rank_vectors(
    pool: Sequence[Match], query: Vector, documents: Mapping[str, Vector], *, limit: int
) -> tuple[Match, ...]:
    """Use normalized, identity-checked vectors only for members of the supplied pool."""
    if not 1 <= limit <= 20:
        raise ValueError("Result limit must be between 1 and 20")
    by_id = _index(pool)
    scored = (
        (cosine_distance(query, documents[citation_id]), match.tier, citation_id)
        for citation_id, match in by_id.items()
        if citation_id in documents
    )
    return tuple(by_id[citation_id] for _, _, citation_id in sorted(scored)[:limit])


def fuse(
    pool: Sequence[Match],
    lexical: Sequence[Match],
    semantic: Sequence[Match],
    *,
    limit: int,
) -> tuple[Match, ...]:
    """Equal-weight reciprocal rank fusion with one-based ranks and stable tie breaks."""
    if not 1 <= limit <= 20:
        raise ValueError("Result limit must be between 1 and 20")
    by_id = _index(pool)
    scores: dict[str, Fraction] = {}
    for ranking in (lexical, semantic):
        seen: set[str] = set()
        for match in ranking:
            citation_id = match.citation_id
            # Ignore foreign or changed rows and count only the first occurrence of each ID.
            if by_id.get(citation_id) != match or citation_id in seen:
                continue
            seen.add(citation_id)
            scores[citation_id] = scores.get(citation_id, Fraction()) + Fraction(
                1, FUSION_K + len(seen)
            )
    ranked = sorted(scores, key=lambda key: (-scores[key], by_id[key].tier, key))
    return tuple(by_id[key] for key in ranked[:limit])
