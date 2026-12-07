import asyncio
from math import log, log2

import pytest
from pydantic import ValidationError

from app.ai.evaluate_ranking import (
    REPEATS,
    Candidate,
    Fixture,
    approved_pool,
    choose,
    fixture_session,
    load_fixture,
    observe,
    ranking_metrics,
)
from app.ai.ranking_experiment import STRATEGIES, bm25_term, rank
from app.knowledge.retrieval import Search, keyword_words


@pytest.fixture(scope="module")
def fixture() -> Fixture:
    return load_fixture()


def test_frozen_fixture_and_strict_labels(fixture: Fixture) -> None:
    assert len(fixture.cases) == 48
    assert sum(len(case.candidates) for case in fixture.cases) == 129
    assert len({case.family for case in fixture.cases}) == 24
    assert fixture.independent_review == "pending"
    raw = fixture.model_dump()
    raw["cases"][0]["partition"] = raw["cases"][2]["partition"]
    with pytest.raises(ValidationError, match="family cannot cross partitions"):
        Fixture.model_validate(raw)
    candidate = fixture.cases[0].candidates[0].model_dump()
    with pytest.raises(ValidationError):
        Candidate.model_validate({**candidate, "grade": True})
    with pytest.raises(ValidationError):
        Search.model_validate({"query": "", "topics": ["made-up"], "languages": ["en"]})


def test_bm25_parameters_and_multilingual_normalization() -> None:
    assert keyword_words("ＭＯＯＮ/moon, चन्द्र चन्द्र। २") == ["moon", "moon", "चन्द्र", "चन्द्र", "२"]
    assert bm25_term(1, 1, 2, 1) == pytest.approx(log(2))
    assert bm25_term(2, 1, 2, 0.5) == pytest.approx(log(2) * 4.4 / 2.75)
    assert bm25_term(1, 1, 2, 2) < bm25_term(1, 1, 2, 1)
    assert bm25_term(0, 1, 2, 1) == 0


def test_metrics_with_multiple_relevant_misses_and_empty_relevance() -> None:
    grades = {"index": 0, "partial": 1, "direct": 2}
    measured = ranking_metrics(("index", "partial", "direct"), grades)
    assert measured == pytest.approx(
        {
            "recall@1": 0,
            "recall@3": 1,
            "recall@5": 1,
            "precision@1": 0,
            "precision@3": 2 / 3,
            "precision@5": 2 / 5,
            "mrr@5": 0.5,
            "ndcg@5": (1 / log2(3) + 3 / log2(4)) / (3 + 1 / log2(3)),
            "hit@5": 1,
        }
    )
    assert all(value == 0 for value in ranking_metrics((), grades).values())
    assert ranking_metrics(("index",), {"index": 0}) == {}
    assert ranking_metrics((), {}) == {}


def test_deterministic_ties_overlap_and_locale_weight(fixture: Fixture) -> None:
    case = next(c for c in fixture.cases if c.id == "moon-general")
    search = case.search()
    with fixture_session([case]) as session:
        pool = approved_pool(session, search, [c.id for c in case.candidates])
    en, ne = (next(match for match in pool if match.language == locale) for locale in ("en", "ne"))
    # Equal text and rule isolate metadata from BM25 length and frequency.
    ne = ne.model_copy(update={"content": en.content})
    for strategy in STRATEGIES:
        tied = (en, ne.model_copy(update={"language": "en"}))
        first = rank(strategy, search, tied, "en")
        assert first == rank(strategy, search, tuple(reversed(tied)), "en")
        assert [m.citation_id for m in first] == sorted(m.citation_id for m in tied)
        assert not rank(strategy, search, (), "en")
        assert not rank(strategy, search.model_copy(update={"query": "…"}), pool, "en")
        assert not rank(strategy, search.model_copy(update={"query": "unmatched"}), pool, "en")
    for strategy in ("metadata", "hybrid"):
        assert rank(strategy, search, (en, ne), "ne")[0] == ne


def test_approved_pool_and_controlled_selector_outputs(fixture: Fixture) -> None:
    with fixture_session(fixture.cases) as session:
        rows, probes = asyncio.run(observe(session, fixture.cases))
    assert len(rows) == 48 * len(STRATEGIES)
    assert all(not any(row.violations.values()) for row in rows)
    assert all(len(row.ranking_samples_ms) == REPEATS for row in rows)
    controls = {c.eligibility for case in fixture.cases for c in case.candidates}
    assert controls == {
        "eligible",
        "pending",
        "disabled",
        "withdrawn",
        "test",
        "unresolved",
        "missing-display",
        "invalid-binding",
        "wrong-chart",
    }
    by_scenario = {probe["scenario"]: probe for probe in probes}
    for scenario, expected_grade in (
        ("irrelevant-top", 0),
        ("partial-top", 1),
        ("multiple-relevant", 2),
        ("all-irrelevant", 0),
        ("no-eligible", None),
        ("exact-versus-wildcard", 1),
    ):
        assert by_scenario[scenario]["selected_grade"] == expected_grade
    assert by_scenario["no-eligible"]["offered_order"] == ()
    for scenario in ("index-versus-display", "wrong-chart"):
        probe = by_scenario[scenario]
        assert isinstance(probe["requested_order"], tuple)
        assert isinstance(probe["offered_order"], tuple)
        assert probe["requested_order"][0] not in probe["offered_order"]
    index = by_scenario["index-versus-display"]
    assert isinstance(index["searchable_before_display_gate"], tuple)
    case = next(c for c in fixture.cases if c.id == index["case"])
    crowding_index = next(c for c in case.candidates if c.eligibility == "missing-display")
    assert crowding_index.id in index["searchable_before_display_gate"]
    chosen = next(c for c in case.candidates if c.id == index["selected"])
    assert index["selected_exact_text"] == chosen.text != crowding_index.text
    exact = by_scenario["exact-versus-wildcard"]
    case = next(c for c in fixture.cases if c.id == exact["case"])
    assert isinstance(exact["offered_order"], tuple)
    wildcard = next(c for c in case.candidates if c.id == exact["offered_order"][0])
    selected = next(c for c in case.candidates if c.id == exact["selected"])
    assert wildcard.rule is not None and wildcard.rule != case.target
    assert (selected.rule or case.target) == case.target
    loss = next(r for r in rows if r.case == "moon-anuradha" and r.strategy == "keyword")
    assert loss.labels[loss.ranked[0]] == 0
    assert loss.metrics["recall@5"] == 1


def test_selector_rejects_inapplicable_offer_if_injected(fixture: Fixture) -> None:
    case = next(c for c in fixture.cases if c.id == "saturn-house-six")
    wrong = next(c for c in case.candidates if c.eligibility == "wrong-chart")
    assert wrong.rule is not None
    search = case.search()
    with fixture_session([case]) as session:
        pool = approved_pool(session, search, [c.id for c in case.candidates])
    injected = pool[0].model_copy(update={"applicability": wrong.rule})
    assert asyncio.run(choose(case, (injected, *pool))) is None
