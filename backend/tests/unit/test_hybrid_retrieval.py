"""Offline fusion mechanics, publication controls and vector evidence binding."""

import asyncio

import pytest

from app.ai.embeddings import DIMENSION, InvalidEmbedding
from app.ai.evaluate_hybrid import (
    FIXTURE,
    FIXTURE_DIGEST,
    LOCAL_E5,
    Adjudication,
    Benchmark,
    CaseJudgments,
    Judgment,
    VectorArchive,
    effective_grades,
    embedding_manifest,
    evaluate,
    pinned_bytes,
    review_id,
    reviewer_rows,
)
from app.ai.evaluate_ranking import approved_pool, fixture_session
from app.ai.gemini_developer_embeddings import GeminiDeveloperEmbeddings
from app.ai.hybrid_retrieval import fuse, rank_vectors
from app.knowledge.provenance import canonical_bytes, sha256
from app.knowledge.retrieval import rank_keyword


def basis(index: int) -> tuple[float, ...]:
    return tuple(float(i == index) for i in range(DIMENSION))


@pytest.fixture(scope="module")
def benchmark():
    return Benchmark.model_validate_json(pinned_bytes(FIXTURE, FIXTURE_DIGEST))


@pytest.fixture
def pool(benchmark):
    family = benchmark.families[0]
    with fixture_session((family,)) as session:
        return approved_pool(session, family.search(), [c.id for c in family.candidates])


def test_fusion_identical_disagreeing_tied_and_missing_rankings(pool):
    first, second, third = sorted(pool, key=lambda match: match.citation_id)[:3]
    lexical = (first, second, third)
    assert fuse(pool, lexical, lexical, limit=3) == lexical
    assert fuse(pool, lexical, (), limit=3) == lexical
    assert fuse(pool, (), lexical, limit=3) == lexical
    assert fuse(pool, lexical, (third, second, first), limit=2) == (first, third)
    assert fuse(pool, (second,), (first,), limit=1) == (first,)
    assert fuse((), lexical, lexical, limit=3) == ()
    assert fuse(pool, (), (), limit=3) == ()


def test_fusion_never_adds_outside_or_modified_matches(pool):
    allowed, another = pool[:2]
    foreign = allowed.model_copy(update={"citation_id": "outside@1/passage@1"})
    changed_text = allowed.model_copy(update={"content": "Changed after approval."})
    assert fuse(pool, (foreign, changed_text, another, another), (allowed,), limit=5) == tuple(
        sorted((allowed, another), key=lambda match: match.citation_id)
    )
    assert rank_vectors(pool, basis(0), {foreign.citation_id: basis(0)}, limit=5) == ()
    for ranker in (
        lambda: fuse((*pool, allowed), (), (), limit=5),
        lambda: rank_vectors((*pool, allowed), basis(0), {}, limit=5),
    ):
        with pytest.raises(ValueError, match="Duplicate citation"):
            ranker()
    with pytest.raises(ValueError, match="Result limit"):
        fuse(pool, (), (), limit=21)


def test_controlled_cosine_orders_ties_independently_of_input_order(pool):
    first, second, third = sorted(pool, key=lambda match: match.citation_id)[:3]
    documents = {
        first.citation_id: basis(1),
        second.citation_id: basis(0),
        third.citation_id: basis(0),
    }
    assert rank_vectors(pool, basis(0), documents, limit=2) == (second, third)
    assert rank_vectors(tuple(reversed(pool)), basis(0), documents, limit=2) == (second, third)
    keyword = (first,)
    assert fuse(pool, keyword, rank_vectors(pool, basis(0), {}, limit=5), limit=5) == keyword


@pytest.mark.parametrize("vector", [(0.0,) * DIMENSION, (float("nan"),) * DIMENSION, (1.0,)])
def test_invalid_vector_archive_fails_before_ranking(vector):
    fingerprint = "1" * 64
    query = "2" * 64
    config = GeminiDeveloperEmbeddings.config
    archive = VectorArchive(
        manifest_sha256=fingerprint,
        config=config,
        documents={"document": vector},
        queries={query: basis(0)},
    )
    with pytest.raises(InvalidEmbedding):
        archive.bind(fingerprint, config, {"document"}, {query})


def test_archive_requires_matching_config_input_digest_and_full_inventory():
    fingerprint = "1" * 64
    query = "2" * 64
    config = GeminiDeveloperEmbeddings.config
    archive = VectorArchive(
        manifest_sha256=fingerprint,
        config=config,
        documents={"document": basis(1)},
        queries={query: basis(0)},
    )
    assert archive.bind(fingerprint, config, {"document"}, {query})[1][query] == basis(0)
    for alternate in (
        config.model_copy(update={"model_revision": "other"}),
        config.model_copy(update={"query_encoding": "other"}),
    ):
        with pytest.raises(ValueError, match="Incompatible"):
            archive.bind(fingerprint, alternate, {"document"}, {query})
    with pytest.raises(ValueError, match="Incompatible"):
        archive.bind("3" * 64, config, {"document"}, {query})
    with pytest.raises(ValueError, match="exact document and query inventory"):
        archive.bind(fingerprint, config, {"document", "stale-revision"}, {query})


def test_adjudication_cannot_override_approved_pool(benchmark, pool):
    family = benchmark.families[0]
    prompt = family.prompts[0]
    pool_ids = {match.source_id for match in pool}
    grades = {
        review_id(c.id): Judgment(
            grade=c.grade, applicable=True, publication_eligible=c.id in pool_ids
        )
        for c in family.candidates
    }
    case = CaseJudgments(answerable=True, passages=grades)
    labels = Adjudication(fixture_sha256=FIXTURE_DIGEST, cases={prompt.id: case})
    assert set(effective_grades(family, prompt, pool, labels)) == pool_ids
    excluded = next(key for key, label in grades.items() if not label.publication_eligible)
    grades[excluded] = Judgment(grade=3, applicable=True, publication_eligible=True)
    labels = Adjudication(
        fixture_sha256=FIXTURE_DIGEST,
        cases={prompt.id: CaseJudgments(answerable=True, passages=grades)},
    )
    with pytest.raises(ValueError, match="disagrees with deterministic eligibility"):
        effective_grades(family, prompt, pool, labels)


def test_all_methods_share_approved_pool_and_reviewer_export_is_blind(benchmark):
    families = benchmark.families
    with fixture_session(families) as session:
        pools = {
            f.id: approved_pool(session, f.search(), [c.id for c in f.candidates]) for f in families
        }
        config = GeminiDeveloperEmbeddings.config
        manifest, docs, query_ids = embedding_manifest(families, pools, config)
        archive = VectorArchive(
            manifest_sha256=sha256(canonical_bytes(manifest)),
            config=config,
            documents=dict.fromkeys(docs, basis(0)),
            queries=dict.fromkeys(query_ids, basis(0)),
        )
        observations, intents = asyncio.run(
            evaluate(
                session,
                families,
                pools,
                vectors=archive.bind(archive.manifest_sha256, config, docs, query_ids),
            )
        )
        worksheet = reviewer_rows(session, families)
        for family in families:
            allowed = {m.source_id for m in pools[family.id]}
            excluded = {c.id for c in family.candidates if c.eligibility != "eligible"}
            assert not allowed & excluded
            if family.supported:
                # Give every ineligible candidate the best cosine score and tie the eligible rows.
                controlled = {citation: basis(1) for citation in docs}
                controlled.update({f"{key}@1/passage@1": basis(0) for key in excluded})
                search = family.search()
                lexical = rank_keyword(search, pools[family.id])
                semantic = rank_vectors(pools[family.id], basis(0), controlled, limit=20)
                assert {
                    match.source_id for match in fuse(pools[family.id], lexical, semantic, limit=5)
                } <= allowed
            if family.category == "conditional":
                assert all(match.conditional for match in pools[family.id])
                uncertain = family.search().model_copy(update={"placements": ()})
                assert not approved_pool(session, uncertain, [c.id for c in family.candidates])
    assert len(intents) == 52 and len(observations) == 4 * len(intents)
    assert all(row["candidate_pool"] <= 7 and len(row["ranked"]) <= 5 for row in observations)
    assert not any(row["false_intent"] for row in intents)
    assert len(worksheet) == 360
    assert all(row["relevance_0_to_3"] == row["adjudication"] == "" for row in worksheet)
    assert all(str(row["passage_id"]).startswith("p-") for row in worksheet)
    assert "grade" not in worksheet[0] and "method" not in worksheet[0]


def test_local_e5_archive_binds_individual_fixture_wordings(benchmark):
    families = benchmark.families
    with fixture_session(families) as session:
        pools = {
            f.id: approved_pool(session, f.search(), [c.id for c in f.candidates]) for f in families
        }
        manifest, docs, query_ids = embedding_manifest(families, pools, LOCAL_E5)
        expected = {
            sha256(f"query: {prompt.text}".encode()): f"query: {prompt.text}"
            for family in families
            if family.supported
            for prompt in family.prompts
        }
        assert manifest["queries"] == expected and query_ids == expected.keys()
        canonical, canonical_docs, canonical_ids = embedding_manifest(
            families, pools, GeminiDeveloperEmbeddings.config
        )
        assert canonical_docs == docs
        assert query_ids.isdisjoint(canonical_ids)
        assert canonical["documents"] == manifest["documents"]
        fingerprint = sha256(canonical_bytes(manifest))
        archive = VectorArchive(
            manifest_sha256=fingerprint,
            config=LOCAL_E5,
            documents=dict.fromkeys(docs, basis(0)),
            queries=dict.fromkeys(query_ids, basis(0)),
        )
        with pytest.raises(ValueError, match="Incompatible"):
            archive.bind(fingerprint, GeminiDeveloperEmbeddings.config, docs, query_ids)
        vectors = archive.bind(fingerprint, LOCAL_E5, docs, query_ids)
        rows, intents = asyncio.run(
            evaluate(session, families, pools, vectors=vectors, config=LOCAL_E5)
        )
    assert len(rows) == 4 * len(intents)
    assert {row["language"] for row in rows if row["method"] == "hybrid"} == {
        "en",
        "ne",
        "roman-ne",
        "mixed",
    }
