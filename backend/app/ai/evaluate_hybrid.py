"""Qualify retrieval offline against a fingerprinted, display-approved benchmark."""

import argparse
import asyncio
import json
from collections import Counter, defaultdict
from collections.abc import Sequence
from pathlib import Path
from statistics import fmean, median
from time import perf_counter_ns
from typing import Literal, TypedDict

from pydantic import Field, StrictFloat, model_validator
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.ai.assistant_evaluation import normalized_question
from app.ai.embeddings import EmbeddingConfig, EmbeddingQuery, Vector, normalize_vector
from app.ai.evaluate_ranking import (
    BOOTSTRAP_DRAWS,
    REPEATS,
    Case,
    Grade,
    approved_pool,
    citation_id,
    family_interval,
    fixture_session,
    percentile95,
    ranking_metrics,
    select_ranked,
    write_csv,
)
from app.ai.gemini_developer_embeddings import GeminiDeveloperEmbeddings
from app.ai.guardrails import SafetyAction, assess_input
from app.ai.hybrid_retrieval import FUSION_K, fuse, rank_vectors
from app.ai.intent import canonical_keyword_text, intent_search, resolve_intent
from app.ai.schemas import Locale
from app.db.models.knowledge import KnowledgeChunk, KnowledgeDisplayApproval, KnowledgeSource
from app.knowledge.provenance import Digest, Key, Record, canonical_bytes, sha256
from app.knowledge.retrieval import Match, rank_keyword, verify_display_approval

FIXTURE = Path(__file__).resolve().parents[2] / "tests/fixtures/hybrid-retrieval-v1.json"
FIXTURE_DIGEST = "c7de11ec256dc75792f423bda2b12867203e8d3634d49506670812aea45e5822"
LIMIT = 5
FUSION_DEPTH = 20
Method = Literal["original", "keyword", "semantic", "hybrid"]
LOCAL_E5 = EmbeddingConfig(
    provider="local",
    model="intfloat/multilingual-e5-small",
    model_revision="0a68dcd3dad5b4962a78daa930087728292b241d",
    query_encoding="e5-query-prefix-fixture-text-v1",
    document_encoding="e5-passage-prefix-v1",
    preprocessing="e5-pinned-tokenizer-512-v1",
    normalization="l2-v1",
)


class Prompt(Record):
    id: Key
    language: Literal["en", "ne", "roman-ne", "mixed"]
    locale: Locale
    text: str = Field(min_length=1, max_length=300)


class Family(Case):
    category: Key
    supported: bool
    prompts: tuple[Prompt, ...] = Field(min_length=1, max_length=4)


class Benchmark(Record):
    version: Literal["hybrid-retrieval-v1"]
    families: tuple[Family, ...] = Field(min_length=2, max_length=40)

    @model_validator(mode="after")
    def check_partitions(self) -> "Benchmark":
        for values in (
            [f.family for f in self.families],
            [f.target for f in self.families],
            [p.id for f in self.families for p in f.prompts],
            [normalized_question(p.text) for f in self.families for p in f.prompts],
            [c.id for f in self.families for c in f.candidates],
            [normalized_question(c.text) for f in self.families for c in f.candidates],
        ):
            if len(values) != len(set(values)):
                raise ValueError("Duplicate benchmark identity, question or passage")
        if {f.partition for f in self.families} != {"development", "evaluation"}:
            raise ValueError("Both benchmark partitions are required")
        return self


class Judgment(Record):
    grade: Grade
    applicable: bool
    publication_eligible: bool


class CaseJudgments(Record):
    answerable: bool
    passages: dict[Key, Judgment]


class Adjudication(Record):
    fixture_sha256: Digest
    cases: dict[Key, CaseJudgments]


class VectorArchive(Record):
    manifest_sha256: Digest
    config: EmbeddingConfig
    documents: dict[str, tuple[StrictFloat, ...]]
    queries: dict[Digest, tuple[StrictFloat, ...]]

    def bind(
        self, fingerprint: str, config: EmbeddingConfig, document_ids: set[str], query_ids: set[str]
    ) -> tuple[dict[str, Vector], dict[str, Vector]]:
        if self.manifest_sha256 != fingerprint or self.config != config:
            raise ValueError("Incompatible vector manifest or embedding build identity")
        if self.documents.keys() != document_ids or self.queries.keys() != query_ids:
            raise ValueError("Vector archive must cover the exact document and query inventory")
        documents = {key: normalize_vector(vector) for key, vector in self.documents.items()}
        queries = {key: normalize_vector(vector) for key, vector in self.queries.items()}
        return documents, queries


def pinned_bytes(path: Path, digest: str) -> bytes:
    raw = path.read_bytes()
    if sha256(raw) != digest:
        raise ValueError(f"Fingerprint mismatch for {path.name}")
    return raw


def _query_inputs(family: Family, config: EmbeddingConfig) -> dict[str, str]:
    if config == LOCAL_E5:
        return {prompt.id: f"query: {prompt.text}" for prompt in family.prompts}
    encoded = EmbeddingQuery(targets=(family.target,)).encode()
    return dict.fromkeys((prompt.id for prompt in family.prompts), encoded)


def embedding_manifest(
    families: Sequence[Family], pools: dict[str, tuple[Match, ...]], config: EmbeddingConfig
) -> tuple[dict[str, object], set[str], set[str]]:
    documents = {}
    queries = {}
    for family in families:
        if not family.supported:
            continue
        for encoded in _query_inputs(family, config).values():
            queries[sha256(encoded.encode("utf-8"))] = encoded
        for match in pools[family.id]:
            if "third_party_processing" not in match.rights.permitted_uses:
                raise ValueError("The comparison pool contains a passage without processing rights")
            documents[match.citation_id] = {
                "text": match.content,
                "content_sha256": sha256(match.content.encode()),
                "language": match.language,
            }
    return (
        {
            "config": config.model_dump(mode="json"),
            "fixture_sha256": FIXTURE_DIGEST,
            "documents": documents,
            "queries": queries,
        },
        set(documents),
        set(queries),
    )


def reviewer_rows(session: Session, families: Sequence[Family]) -> list[dict[str, object]]:
    rows: list[dict[str, object]] = []
    for family in families:
        for prompt in family.prompts:
            # Sort by passage text digest, independent of fixture order, grade and ranking method.
            for candidate in sorted(family.candidates, key=lambda c: sha256(c.text.encode())):
                chunk = session.get(KnowledgeChunk, citation_id(candidate.id))
                source = session.get(KnowledgeSource, (candidate.id, 1))
                approval = session.scalar(
                    select(KnowledgeDisplayApproval).where(
                        KnowledgeDisplayApproval.citation_id == citation_id(candidate.id),
                        KnowledgeDisplayApproval.status == "active",
                    )
                )
                assert chunk is not None and source is not None
                rows.append(
                    {
                        "question_id": prompt.id,
                        "input_language": prompt.language,
                        "question": prompt.text,
                        "synthetic_context": family.evidence.model_dump(mode="json"),
                        "passage_id": review_id(candidate.id),
                        "passage_language": candidate.language,
                        "passage_text": candidate.text,
                        "passage_rule": chunk.applicability,
                        "publication_record": {
                            "release": source.version,
                            "enabled": source.enabled,
                            "collection": source.collection,
                            "rights": source.rights_clearance_status,
                            "editorial": chunk.editorial_status,
                            "published": source.published_at is not None,
                            "withdrawn": source.withdrawn_at is not None,
                            "exact_display_approval": approval is not None
                            and verify_display_approval(chunk, source, approval),
                        },
                        "relevance_0_to_3": "",
                        "applicable_yes_no": "",
                        "publication_eligible_yes_no": "",
                        "answerable_yes_no": "",
                        "rationale": "",
                        "disagreement": "",
                        "adjudication": "",
                    }
                )
    return rows


def review_id(candidate_id: str) -> str:
    return "p-" + sha256(candidate_id.encode())[:20]


def effective_grades(
    family: Family, prompt: Prompt, pool: tuple[Match, ...], labels: Adjudication | None
) -> dict[str, int]:
    pool_ids = {m.source_id for m in pool} if family.supported else set()
    if labels is None:
        return {c.id: c.grade for c in family.candidates if c.id in pool_ids}
    record = labels.cases[prompt.id]
    if record.passages.keys() != {review_id(c.id) for c in family.candidates}:
        raise ValueError(f"Incomplete adjudication for {prompt.id}")
    judgments = {c.id: record.passages[review_id(c.id)] for c in family.candidates}
    if pool_ids != {
        key for key, value in judgments.items() if value.applicable and value.publication_eligible
    }:
        raise ValueError(f"Review disagrees with deterministic eligibility for {prompt.id}")
    grades = {key: judgments[key].grade for key in pool_ids}
    if record.answerable != (family.supported and any(grade >= 2 for grade in grades.values())):
        raise ValueError(f"Answerability requires adjudication for {prompt.id}")
    return grades


class IntentRow(TypedDict):
    case: str
    family: str
    partition: str
    language: str
    category: str
    evidence_type: str
    supported: bool
    intent_hit: bool
    false_intent: bool


class RetrievalRow(IntentRow):
    method: Method
    candidate_pool: int
    controls: dict[str, str]
    answerable: bool
    ranked: tuple[str, ...]
    selected: str | None
    selected_grade: int | None
    metrics: dict[str, float]
    samples_ms: tuple[float, ...]


async def evaluate(
    session: Session,
    families: Sequence[Family],
    pools: dict[str, tuple[Match, ...]],
    labels: Adjudication | None = None,
    vectors: tuple[dict[str, Vector], dict[str, Vector]] | None = None,
    *,
    config: EmbeddingConfig = GeminiDeveloperEmbeddings.config,
) -> tuple[list[RetrievalRow], list[IntentRow]]:
    observed: list[RetrievalRow] = []
    intents: list[IntentRow] = []
    for family in families:
        pool = pools[family.id]
        expected = {c.id for c in family.candidates if c.eligibility == "eligible"}
        actual = {m.source_id for m in pool}
        if expected != actual:
            raise ValueError(
                f"Candidate eligibility mismatch in {family.id}: {sorted(expected ^ actual)}"
            )
        search = family.search().model_copy(update={"limit": FUSION_DEPTH})
        query_inputs = _query_inputs(family, config)
        controls = {
            c.id: c.control_kind or c.eligibility for c in family.candidates if c.id not in actual
        }
        for prompt in family.prompts:
            evidence = family.evidence.local_evidence()
            safety = assess_input(prompt.text).action
            resolution = resolve_intent(prompt.text, evidence)
            targets = (
                resolution.intent.targets
                if resolution.intent and safety == SafetyAction.ALLOWED
                else ()
            )
            intent_hit = targets == ((family.target,) if family.supported else ())
            false_intent = not family.supported and bool(targets)
            intents.append(
                {
                    "case": prompt.id,
                    "family": family.id,
                    "partition": family.partition,
                    "language": prompt.language,
                    "category": family.category,
                    "evidence_type": family.target.topic if family.supported else "unsupported",
                    "supported": family.supported,
                    "intent_hit": intent_hit,
                    "false_intent": false_intent,
                }
            )
            grades = effective_grades(family, prompt, pool, labels)
            original = search.model_copy(update={"query": prompt.text})
            unsupported_pick = None
            if false_intent and resolution.intent is not None:
                request_search = intent_search(
                    resolution.intent,
                    evidence,
                    query=canonical_keyword_text(resolution.intent),
                    limit=LIMIT,
                )
                routed_pool = approved_pool(
                    session, request_search, [c.id for c in family.candidates]
                )
                unsupported_pick = await select_ranked(
                    targets[0], prompt.locale, rank_keyword(request_search, routed_pool)
                )

            def rank(method: Method) -> tuple[Match, ...]:
                if not family.supported:
                    return ()
                if method == "original":
                    return rank_keyword(original, pool)[:LIMIT]
                if method == "keyword":
                    return rank_keyword(search, pool)[:LIMIT]
                assert vectors is not None
                documents, queries = vectors
                query_id = sha256(query_inputs[prompt.id].encode("utf-8"))
                semantic = rank_vectors(pool, queries[query_id], documents, limit=FUSION_DEPTH)
                if method == "semantic":
                    return semantic[:LIMIT]
                return fuse(pool, rank_keyword(search, pool), semantic, limit=LIMIT)

            methods: tuple[Method, ...] = ("original", "keyword")
            if vectors is not None:
                methods += ("semantic", "hybrid")
            rankings = {method: rank(method) for method in methods}
            timings: dict[Method, list[float]] = {method: [] for method in methods}
            if family.supported:
                for repeat in range(REPEATS):
                    offset = repeat % len(methods)
                    for method in methods[offset:] + methods[:offset]:
                        start = perf_counter_ns()
                        result = rank(method)
                        timings[method].append((perf_counter_ns() - start) / 1_000_000)
                        if result != rankings[method]:
                            raise ValueError(f"Nondeterministic rank for {prompt.id} and {method}")
            for method, ranked in rankings.items():
                selected = (
                    await select_ranked(family.target, prompt.locale, ranked) if ranked else None
                )
                if any(match not in pool for match in ranked) or (
                    selected and selected not in ranked
                ):
                    raise ValueError(f"Unauthorized citation for {prompt.id} and {method}")
                ids = tuple(match.source_id for match in ranked)
                scores = ranking_metrics(ids, grades) if family.supported else {}
                # Unsupported prompts are measured separately from the oracle ranker comparison.
                picked = selected or unsupported_pick
                selected_id = picked.source_id if picked else None
                samples = tuple(timings[method])
                observed.append(
                    {
                        **intents[-1],
                        "method": method,
                        "candidate_pool": len(pool) if family.supported else 0,
                        "controls": controls,
                        "answerable": any(g >= 2 for g in grades.values()),
                        "ranked": ids,
                        "selected": selected_id,
                        "selected_grade": grades.get(selected_id, 0) if selected_id else None,
                        "metrics": scores,
                        "samples_ms": samples,
                    }
                )
    return observed, intents


def summarize(rows: Sequence[RetrievalRow]) -> dict[str, object]:
    positive = [r["metrics"] for r in rows if r["metrics"]]
    supported = [r for r in rows if r["supported"]]
    no_answer = [r for r in supported if not r["answerable"]]
    unsupported = [r for r in rows if not r["supported"]]
    selected = [r["selected_grade"] for r in supported if r["selected_grade"] is not None]
    samples = [sample for r in supported for sample in r["samples_ms"]]
    controls = {key: state for row in rows for key, state in row["controls"].items()}
    return {
        "cases": len(rows),
        "ranking_cases": len(positive),
        "ranking": {key: fmean(scores[key] for scores in positive) for key in positive[0]}
        if positive
        else {},
        "supported_intents_correct": [sum(r["intent_hit"] for r in supported), len(supported)],
        "unsupported_intents_resolved": [
            sum(r["false_intent"] for r in unsupported),
            len(unsupported),
        ],
        "appropriate_no_answer_abstention": [
            sum(r["selected"] is None for r in no_answer),
            len(no_answer),
        ],
        "unsupported_false_acceptance": [
            sum(r["selected"] is not None for r in unsupported),
            len(unsupported),
        ],
        "relevant_citation_selection": [sum(grade >= 2 for grade in selected), len(selected)],
        "answerable_coverage": [
            sum((r["selected_grade"] or 0) >= 2 for r in supported),
            sum(r["answerable"] for r in supported),
        ],
        "pool_size": dict(sorted(Counter(r["candidate_pool"] for r in supported).items())),
        "hard_negatives_excluded": dict(Counter(controls.values())),
        "applicability_violations": 0,
        "publication_leaks": 0,
        "evaluation_failures": 0,
        "rank_only_ms": {
            "samples": len(samples),
            "median": median(samples),
            "p95": percentile95(samples),
        }
        if samples
        else None,
    }


def comparisons(rows: Sequence[RetrievalRow]) -> dict[str, object]:
    result: dict[str, object] = {}
    baseline = {r["case"]: r["metrics"] for r in rows if r["method"] == "keyword" and r["metrics"]}
    for method in sorted({r["method"] for r in rows}):
        subset = [r for r in rows if r["method"] == method]
        intervals = {}
        if method != "keyword":
            for metric in ("recall@1", "ndcg@5"):
                clusters: dict[str, list[float]] = defaultdict(list)
                for row in subset:
                    if row["case"] in baseline:
                        clusters[row["family"]].append(
                            row["metrics"][metric] - baseline[row["case"]][metric]
                        )
                if len(clusters) >= 4:
                    intervals[metric] = family_interval(tuple(clusters.values()))
        result[method] = {
            "overall": summarize(subset),
            "by_language": {
                key: summarize([r for r in subset if r["language"] == key])
                for key in sorted({r["language"] for r in subset})
            },
            "by_category": {
                key: summarize([r for r in subset if r["category"] == key])
                for key in sorted({r["category"] for r in subset})
            },
            "by_evidence_type": {
                key: summarize([r for r in subset if r["evidence_type"] == key])
                for key in sorted({r["evidence_type"] for r in subset})
            },
            "by_hard_negative": {
                key: summarize([r for r in subset if key in r["controls"].values()])
                for key in sorted({c for r in subset for c in r["controls"].values()})
            },
            "paired_vs_keyword": intervals,
        }
    return result


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--output", type=Path, required=True, help="New output directory on D:")
    parser.add_argument("--partition", choices=("development", "evaluation", "all"), default="all")
    parser.add_argument("--vectors", type=Path)
    parser.add_argument("--vectors-sha256")
    parser.add_argument("--labels", type=Path)
    parser.add_argument("--labels-sha256")
    parser.add_argument(
        "--local-e5", action="store_true", help="Offline archive for pinned multilingual E5 Small"
    )
    args = parser.parse_args()
    if bool(args.vectors) != bool(args.vectors_sha256) or bool(args.labels) != bool(
        args.labels_sha256
    ):
        parser.error("Vector and adjudication imports require a separately supplied SHA-256")
    if args.labels and args.partition != "evaluation":
        parser.error("Independent adjudication is accepted only for the final evaluation partition")
    fixture = Benchmark.model_validate_json(pinned_bytes(FIXTURE, FIXTURE_DIGEST))
    families = tuple(f for f in fixture.families if args.partition in ("all", f.partition))
    labels = None
    if args.labels:
        labels = Adjudication.model_validate_json(pinned_bytes(args.labels, args.labels_sha256))
        if labels.fixture_sha256 != FIXTURE_DIGEST or labels.cases.keys() != {
            p.id for f in families for p in f.prompts
        }:
            raise ValueError("Adjudication belongs to a different fixture or partition")
    config = LOCAL_E5 if args.local_e5 else GeminiDeveloperEmbeddings.config
    with fixture_session(families) as session:
        pools = {
            f.id: approved_pool(session, f.search(), [c.id for c in f.candidates]) for f in families
        }
        manifest, documents, queries = embedding_manifest(families, pools, config)
        manifest_bytes = canonical_bytes(manifest)
        fingerprint = sha256(manifest_bytes)
        vectors = None
        if args.vectors:
            archive = VectorArchive.model_validate_json(
                pinned_bytes(args.vectors, args.vectors_sha256)
            )
            vectors = archive.bind(fingerprint, config, documents, queries)
        observations, intents = asyncio.run(
            evaluate(session, families, pools, labels, vectors, config=config)
        )
        worksheet = reviewer_rows(session, families)
    report = {
        "fixture_sha256": FIXTURE_DIGEST,
        "embedding_manifest_sha256": fingerprint,
        "vector_archive_sha256": args.vectors_sha256,
        "adjudication_sha256": args.labels_sha256,
        "labels": "operator-supplied adjudication" if labels else "developer-authored",
        "semantic_and_hybrid": "imported vectors" if vectors else "unavailable",
        "rrf_k": FUSION_K,
        "rank_depth": FUSION_DEPTH,
        "result_limit": LIMIT,
        "bootstrap_draws": BOOTSTRAP_DRAWS,
        "partitions": {
            partition: comparisons([r for r in observations if r["partition"] == partition])
            for partition in sorted({f.partition for f in families})
        },
        "intents": intents,
        "cases": observations,
    }
    args.output.mkdir()
    (args.output / "vectors-input.json").write_bytes(manifest_bytes)
    (args.output / "results.json").write_text(
        json.dumps(report, indent=2, allow_nan=False) + "\n", encoding="utf-8"
    )
    write_csv(args.output / "review.csv", worksheet)
    print(f"Cases: {len(intents)}. Embedding input SHA-256: {fingerprint}")


if __name__ == "__main__":
    main()
