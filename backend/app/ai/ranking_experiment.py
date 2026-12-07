"""Local ranking alternatives for an already authorised, fixed candidate pool."""

from collections import Counter
from math import log1p
from typing import Literal

from app.ai.schemas import Locale
from app.knowledge.retrieval import Match, Search, keyword_document, keyword_words, rank_keyword

Strategy = Literal["keyword", "bm25", "metadata", "hybrid"]
STRATEGIES: tuple[Strategy, ...] = ("keyword", "bm25", "metadata", "hybrid")


def bm25_term(frequency: int, df: int, count: int, relative_length: float) -> float:
    k1, b = 1.2, 0.75
    idf = log1p((count - df + 0.5) / (df + 0.5))
    return idf * frequency * (k1 + 1) / (frequency + k1 * (1 - b + b * relative_length))


def rank(
    strategy: Strategy, search: Search, candidates: tuple[Match, ...], locale: Locale
) -> tuple[Match, ...]:
    if strategy == "keyword":
        return rank_keyword(search, candidates)
    terms = set(keyword_words(search.query))
    if not terms or not candidates:
        return ()
    use_bm25 = strategy in {"bm25", "hybrid"}
    documents = [Counter(keyword_words(keyword_document(candidate))) for candidate in candidates]
    average = 0.0
    frequencies: Counter[str] = Counter()
    if use_bm25:
        average = sum(document.total() for document in documents) / len(documents)
        frequencies.update(term for document in documents for term in terms & document.keys())
    scored = []
    for candidate, document in zip(candidates, documents, strict=True):
        # A sorted sum avoids hash-seed differences in floating-point ties.
        overlap = sorted(terms & document.keys())
        if not overlap:
            continue
        score = float(len(overlap))
        if use_bm25:
            relative_length = document.total() / average
            score = sum(
                bm25_term(document[term], frequencies[term], len(documents), relative_length)
                for term in overlap
            )
        preferred = candidate.language == locale
        exact = candidate.applicability in search.targets
        if strategy == "metadata":
            score += float(preferred) + 0.5 * exact
        if strategy == "hybrid":
            score += 0.35 * preferred + 0.20 * exact
        scored.append((-score, candidate.tier, candidate.citation_id, candidate))
    scored.sort(key=lambda item: item[:3])
    return tuple(item[3] for item in scored[: search.limit])
