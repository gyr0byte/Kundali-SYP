"""Benchmark ranking and local selection using fixed synthetic approved candidate pools."""

from __future__ import annotations

import argparse
import asyncio
import csv
import json
import platform
import random
import sqlite3
from collections import Counter, defaultdict
from collections.abc import Iterator, Sequence
from contextlib import contextmanager
from dataclasses import asdict, dataclass
from datetime import UTC, datetime
from math import ceil, log2
from pathlib import Path
from statistics import fmean, median
from time import perf_counter_ns
from typing import Annotated, Literal, cast

from pydantic import Field, model_validator
from sqlalchemy import create_engine
from sqlalchemy.orm import Session

from app.ai.embeddings import EmbeddingQuery
from app.ai.intent import canonical_keyword_text, intent_search
from app.ai.llm_adapter import ClaimChoice, GenerationAbstained, GenerationRequest
from app.ai.local_selector import LocalSelector
from app.ai.ranking_experiment import STRATEGIES, Strategy, rank
from app.ai.retrieval_evaluation import EvidenceFixture, Passage, _seed
from app.ai.schemas import ClaimKind, Locale
from app.api.schemas.chat import MAX_CHAT_PASSAGE_CHARS
from app.db.base import Base
from app.db.models.knowledge import KnowledgeChunk, KnowledgeDisplayApproval, KnowledgeSource
from app.knowledge import retrieval
from app.knowledge.chunking import Applicability
from app.knowledge.provenance import Key, Label, Record, sha256
from app.knowledge.retrieval import (
    Match,
    Search,
    applicability_condition,
    approved_current_matches,
    current_matches,
    matches_target,
)

FIXTURE = Path(__file__).resolve().parents[2] / "tests" / "fixtures" / "retrieval-ranking-v1.json"
DIGEST = "0ba95a92409c8ca4133d0a56496fc497141239f5db89e4745bdd2d57eda9bc56"
REPEATS = 31
BOOTSTRAP_SEED = 183
BOOTSTRAP_DRAWS = 2000
Partition = Literal["development", "evaluation"]
Eligibility = Literal[
    "eligible",
    "pending",
    "disabled",
    "withdrawn",
    "test",
    "unresolved",
    "missing-display",
    "invalid-binding",
    "wrong-chart",
    "unsupported-rule",
    "superseded",
]
Grade = Annotated[int, Field(strict=True, ge=0, le=3)]


class Candidate(Record):
    id: Key
    language: Locale
    tier: Literal[2, 3]
    grade: Grade
    eligibility: Eligibility
    text: str = Field(min_length=1, max_length=600)
    rationale: Label
    rule: Applicability | None = None
    unsupported_rule: dict[str, object] | None = None
    control_kind: Key | None = None


class SelectorProbe(Record):
    scenario: Key
    candidate_order: tuple[Key, ...] = Field(min_length=1)


class Case(Record):
    id: Key
    family: Key
    partition: Partition
    locale: Locale
    target: Applicability
    evidence: EvidenceFixture
    distractor: Key
    candidates: tuple[Candidate, ...] = Field(min_length=1)
    selector_probe: SelectorProbe | None = None

    @model_validator(mode="after")
    def check_order(self) -> Case:
        if self.selector_probe is not None:
            order = self.selector_probe.candidate_order
            if len(set(order)) != len(order) or set(order) - {c.id for c in self.candidates}:
                raise ValueError("Selector probe must reference distinct candidates from its case")
        return self

    def search(self) -> Search:
        intent = EmbeddingQuery(targets=(self.target,))
        return intent_search(
            intent, self.evidence.local_evidence(), query=canonical_keyword_text(intent)
        )


class Fixture(Record):
    version: Literal["retrieval-ranking-v1"]
    provenance: Label
    independent_review: Literal["pending"]
    cases: tuple[Case, ...] = Field(min_length=1)

    @model_validator(mode="after")
    def check_partitions(self) -> Fixture:
        families: dict[str, Partition] = {}
        for case in self.cases:
            if families.setdefault(case.family, case.partition) != case.partition:
                raise ValueError("A semantic family cannot cross partitions")
        if set(families.values()) != {"development", "evaluation"}:
            raise ValueError("Both ranking partitions are required")
        if len({case.target for case in self.cases}) != len(self.cases):
            raise ValueError("Canonical targets must be distinct")
        for ids in ([c.id for c in self.cases], [p.id for c in self.cases for p in c.candidates]):
            if len(set(ids)) != len(ids):
                raise ValueError("Fixture identifiers must be unique")
        return self


def load_fixture() -> Fixture:
    raw = FIXTURE.read_bytes()
    if sha256(raw) != DIGEST:
        raise ValueError("Ranking fixture does not match its frozen digest")
    return Fixture.model_validate_json(raw)


def citation_id(candidate_id: str) -> str:
    return f"{candidate_id}@1/passage@1"


@contextmanager
def fixture_session(cases: Sequence[Case]) -> Iterator[Session]:
    engine = create_engine("sqlite://")
    instant = datetime(2026, 12, 7, tzinfo=UTC)
    states: dict[Eligibility, Literal["approved", "pending", "withdrawn", "test", "unresolved"]] = {
        "pending": "pending",
        "withdrawn": "withdrawn",
        "test": "test",
        "unresolved": "unresolved",
    }
    try:
        Base.metadata.create_all(
            engine,
            tables=[
                Base.metadata.tables[name]
                for name in ("knowledge_sources", "knowledge_chunks", "knowledge_display_approvals")
            ],
        )
        with Session(engine) as session:
            candidates = [candidate for case in cases for candidate in case.candidates]
            _seed(
                session,
                tuple(
                    Passage(
                        id=candidate.id,
                        language=candidate.language,
                        tier=candidate.tier,
                        text=candidate.text,
                        rule=candidate.rule or case.target,
                        state=states.get(candidate.eligibility, "approved"),
                    )
                    for case in cases
                    for candidate in case.candidates
                ),
            )
            session.flush()
            for candidate in candidates:
                if candidate.eligibility == "missing-display":
                    continue
                chunk = session.get(KnowledgeChunk, citation_id(candidate.id))
                assert chunk is not None
                if candidate.eligibility in {"disabled", "pending", "superseded"}:
                    source = session.get(KnowledgeSource, (candidate.id, 1))
                    assert source is not None
                    source.enabled = False
                    if candidate.eligibility == "pending":
                        source.published_at = None
                        source.publication_review = None
                    if candidate.eligibility == "superseded":
                        session.flush()
                        columns = (column.key for column in KnowledgeSource.__table__.columns)
                        successor = {key: getattr(source, key) for key in columns if key != "id"}
                        successor.update(version=2, supersedes_version=1, enabled=True)
                        session.add(KnowledgeSource(**successor))
                if candidate.unsupported_rule is not None:
                    chunk.applicability = candidate.unsupported_rule
                if candidate.eligibility == "invalid-binding":
                    # The approval still joins, but its digest doesn't match the stored bytes.
                    chunk.content_sha256 = sha256(b"Prior synthetic draft")
                session.add(
                    KnowledgeDisplayApproval(
                        citation_id=chunk.citation_id,
                        source_id=chunk.source_id,
                        source_version=1,
                        content_sha256=chunk.content_sha256,
                        language=chunk.language,
                        approved_at=instant,
                        review_reference="synthetic ranking fixture",
                    )
                )
            session.commit()
            yield session
    finally:
        engine.dispose()


def approved_pool(session: Session, search: Search, ids: Sequence[str]) -> tuple[Match, ...]:
    return tuple(
        approved_current_matches(
            session,
            search,
            citation_ids=tuple(map(citation_id, ids)),
            max_content_chars=MAX_CHAT_PASSAGE_CHARS,
        )
    )


async def choose(case: Case, ranked: tuple[Match, ...]) -> Match | None:
    return await select_ranked(case.target, case.locale, ranked)


async def select_ranked(
    target: Applicability, locale: Locale, ranked: tuple[Match, ...]
) -> Match | None:
    choices = []
    for number, match in enumerate(ranked, 1):
        kind: ClaimKind
        if target.topic in {"planet_general", "sign_general", "house_general"}:
            kind = "general_explanation"
        else:
            kind = "conditional_interpretation" if match.conditional else "interpretation"
        choices.append(ClaimChoice(number, kind, target))
    try:
        raw = await LocalSelector(target, ranked).generate(
            GenerationRequest(locale, tuple(choices))
        )
    except GenerationAbstained:
        return None
    number = cast(int, json.loads(raw)["choices"][0])
    return ranked[number - 1]


def ranking_metrics(ranked: Sequence[str], grades: dict[str, int]) -> dict[str, float]:
    ideal = sorted((grade for grade in grades.values() if grade > 0), reverse=True)
    if not ideal:
        return {}
    observed = [grades.get(item, 0) for item in ranked[:5]]
    fields: dict[str, float] = {}
    for k in (1, 3, 5):
        hits = sum(grade > 0 for grade in observed[:k])
        fields[f"recall@{k}"] = hits / len(ideal)
        fields[f"precision@{k}"] = hits / k
    fields["mrr@5"] = next((1 / i for i, grade in enumerate(observed, 1) if grade > 0), 0.0)
    dcg = sum((2**grade - 1) / log2(i + 1) for i, grade in enumerate(observed, 1))
    idcg = sum((2**grade - 1) / log2(i + 1) for i, grade in enumerate(ideal[:5], 1))
    fields["ndcg@5"] = dcg / idcg
    fields["hit@5"] = float(any(observed))
    return fields


@dataclass(frozen=True, slots=True)
class Row:
    case: str
    family: str
    partition: Partition
    locale: Locale
    distractor: str
    strategy: Strategy
    ranked: tuple[str, ...]
    selected: str | None
    eligible: tuple[str, ...]
    labels: dict[str, int]
    languages: dict[str, Locale]
    metrics: dict[str, float]
    ranking_median_ms: float
    ranking_p95_ms: float
    violations: dict[str, tuple[str, ...]]
    ranking_samples_ms: tuple[float, ...]


def percentile95(values: Sequence[float]) -> float:
    return sorted(values)[ceil(0.95 * len(values)) - 1]


def violations(
    case: Case, search: Search, pool: tuple[Match, ...], returned: tuple[Match, ...]
) -> dict[str, tuple[str, ...]]:
    expected = {c.id: c for c in case.candidates if c.eligibility == "eligible"}
    seen = {m.source_id for m in pool}
    matches = (*pool, *returned)
    labels = {c.id: c for c in case.candidates}
    leaked = {m.source_id for m in matches if m.source_id not in expected}
    return {
        "missing_eligible": tuple(sorted(expected.keys() - seen)),
        "eligibility": tuple(sorted(leaked)),
        "applicability": tuple(
            sorted(
                {
                    m.source_id
                    for m in matches
                    if not matches_target(m.applicability, case.target)
                    or applicability_condition(m.applicability, search) is not m.conditional
                }
            )
        ),
        "publication_or_approval": tuple(
            sorted(
                {
                    item
                    for item in leaked
                    if item not in labels or labels[item].eligibility != "wrong-chart"
                }
                | {
                    m.source_id
                    for m in matches
                    if m.source_id in expected
                    and (m.content, m.language)
                    != (expected[m.source_id].text, expected[m.source_id].language)
                }
            )
        ),
        "outside_ranker_input": tuple(sorted({m.source_id for m in returned} - seen)),
    }


async def observe(
    session: Session, cases: Sequence[Case]
) -> tuple[list[Row], list[dict[str, object]]]:
    rows: list[Row] = []
    probes: list[dict[str, object]] = []
    for case in cases:
        search = case.search()
        ids = [c.id for c in case.candidates]
        pool = approved_pool(session, search, ids)
        judged = {c.id: c for c in case.candidates if c.eligibility == "eligible"}
        grades = {item: c.grade for item, c in judged.items()}
        # Untimed warm-up, then rotate order to reduce first-call bias.
        rankings = {strategy: rank(strategy, search, pool, case.locale) for strategy in STRATEGIES}
        timings: dict[Strategy, list[float]] = {strategy: [] for strategy in STRATEGIES}
        for repeat in range(REPEATS):
            offset = repeat % len(STRATEGIES)
            for strategy in STRATEGIES[offset:] + STRATEGIES[:offset]:
                start = perf_counter_ns()
                ranked = rank(strategy, search, pool, case.locale)
                timings[strategy].append((perf_counter_ns() - start) / 1_000_000)
                if ranked != rankings[strategy]:
                    raise ValueError(f"Nondeterministic ranking for {case.id} and {strategy}")
        for strategy, ranked in rankings.items():
            pick = await choose(case, ranked)
            ranked_ids = tuple(m.source_id for m in ranked)
            rows.append(
                Row(
                    case=case.id,
                    family=case.family,
                    partition=case.partition,
                    locale=case.locale,
                    distractor=case.distractor,
                    strategy=strategy,
                    ranked=ranked_ids,
                    selected=pick.source_id if pick else None,
                    eligible=tuple(m.source_id for m in pool),
                    labels=grades,
                    languages={item: c.language for item, c in judged.items()},
                    metrics=ranking_metrics(ranked_ids, grades),
                    ranking_median_ms=median(timings[strategy]),
                    ranking_p95_ms=percentile95(timings[strategy]),
                    violations=violations(case, search, pool, ranked),
                    ranking_samples_ms=tuple(timings[strategy]),
                )
            )
        if probe := case.selector_probe:
            candidates = approved_pool(session, search, probe.candidate_order)
            by_id = {m.source_id: m for m in candidates}
            offered = tuple(by_id[item] for item in probe.candidate_order if item in by_id)
            pick = await choose(case, offered)
            index = tuple(
                m.source_id
                for m in current_matches(
                    session,
                    search,
                    citation_ids=tuple(map(citation_id, probe.candidate_order)),
                )
            )
            probes.append(
                {
                    "case": case.id,
                    "scenario": probe.scenario,
                    "requested_order": probe.candidate_order,
                    "searchable_before_display_gate": index,
                    "offered_order": tuple(m.source_id for m in offered),
                    "selected": pick.source_id if pick else None,
                    "selected_grade": grades.get(pick.source_id) if pick else None,
                    "selected_exact_text": pick.content if pick else None,
                }
            )
    return rows, probes


def summarize(rows: Sequence[Row], *, language: Locale | None = None) -> dict[str, object]:
    metrics = [
        row.metrics
        if language is None
        else ranking_metrics(
            row.ranked,
            {k: grade for k, grade in row.labels.items() if row.languages[k] == language},
        )
        for row in rows
    ]
    judged = [score for score in metrics if score]
    selector_misses: Counter[str] = Counter()
    no_relevant: Counter[str] = Counter()
    irrelevant_top = empty = 0
    for row, score in zip(rows, metrics, strict=True):
        if not score:
            if language is None:
                no_relevant["cases"] += 1
                no_relevant["abstained" if row.selected is None else "selected_irrelevant"] += 1
            continue
        if not row.ranked:
            empty += 1
        elif row.labels.get(row.ranked[0], 0) == 0:
            irrelevant_top += 1
        grade = row.labels.get(row.selected or "", 0)
        if language is not None and row.languages.get(row.selected or "") != language:
            grade = 0
        label = {2: "direct", 1: "partial", 0: "irrelevant"}[min(2, grade)]
        selector_misses[label if row.selected else "abstained"] += 1
    samples = [sample for row in rows for sample in row.ranking_samples_ms]
    return {
        "cases": len(rows),
        "judged": len(judged),
        "ranking": {k: fmean(score[k] for score in judged) for k in judged[0]} if judged else {},
        "irrelevant_top": None if language else irrelevant_top,
        "empty_rank": empty,
        "selection_on_judged": {
            k: selector_misses[k]
            for k in (
                "direct",
                "partial",
                "irrelevant",
                "abstained",
            )
        },
        "no_relevant": {
            k: no_relevant[k]
            for k in (
                "cases",
                "abstained",
                "selected_irrelevant",
            )
        }
        if language is None
        else None,
        "violations": dict(
            Counter(key for row in rows for key, ids in row.violations.items() for _ in ids)
        ),
        "rank_only_ms": {"median": median(samples), "p95": percentile95(samples)},
    }


def paired_interval(rows: Sequence[Row], strategy: Strategy, metric: str) -> dict[str, float | int]:
    baseline = {r.case: r.metrics[metric] for r in rows if r.strategy == "keyword" and r.metrics}
    clusters: dict[str, list[float]] = defaultdict(list)
    for row in rows:
        if row.strategy == strategy and row.case in baseline:
            clusters[row.family].append(row.metrics[metric] - baseline[row.case])
    return family_interval(tuple(clusters.values()))


def family_interval(clusters: Sequence[Sequence[float]]) -> dict[str, float | int]:
    effects = [fmean(cluster) for cluster in clusters]
    rng = random.Random(BOOTSTRAP_SEED)
    draws = sorted(fmean(rng.choices(effects, k=len(effects))) for _ in range(BOOTSTRAP_DRAWS))
    return {
        "families": len(effects),
        "mean": fmean(effects),
        "lower": draws[ceil(0.025 * len(draws)) - 1],
        "upper": draws[ceil(0.975 * len(draws)) - 1],
    }


def results(cases: Sequence[Case], rows: Sequence[Row]) -> dict[str, object]:
    return {
        partition: {
            "composition": {
                "targets": len(part_cases),
                "families": len({c.family for c in part_cases}),
                "candidate_counts": dict(
                    Counter(c.eligibility for case in part_cases for c in case.candidates)
                ),
            },
            "by_strategy": {
                strategy: {
                    "overall": summarize(subset),
                    "by_family": {
                        key: summarize([r for r in subset if r.family == key])
                        for key in sorted({r.family for r in subset})
                    },
                    "by_passage_language": {
                        lang: summarize(subset, language=lang) for lang in ("en", "ne")
                    },
                    "by_distractor": {
                        key: summarize([r for r in subset if r.distractor == key])
                        for key in sorted({r.distractor for r in subset})
                    },
                    "by_relevant_count": {
                        key: summarize(
                            [r for r in subset if sum(g > 0 for g in r.labels.values()) == key]
                        )
                        for key in sorted({sum(g > 0 for g in r.labels.values()) for r in subset})
                    },
                    "paired_vs_keyword": {
                        metric: paired_interval(part_rows, strategy, metric)
                        for metric in ("recall@1", "ndcg@5")
                    }
                    if strategy != "keyword"
                    else {},
                }
                for strategy in STRATEGIES
                if (subset := [r for r in part_rows if r.strategy == strategy])
            },
        }
        for partition in ("development", "evaluation")
        if (part_cases := [c for c in cases if c.partition == partition])
        and (part_rows := [r for r in rows if r.partition == partition])
    }


def write_csv(path: Path, records: Sequence[dict[str, object]]) -> None:
    with path.open("x", encoding="utf-8", newline="") as handle:
        writer = csv.DictWriter(handle, fieldnames=list(records[0]))
        writer.writeheader()
        for record in records:
            writer.writerow(
                {
                    k: json.dumps(v, ensure_ascii=False)
                    if isinstance(v, (list, tuple, dict))
                    else v
                    for k, v in record.items()
                }
            )


def write_run(
    output: Path,
    fixture: Fixture,
    cases: Sequence[Case],
    rows: list[Row],
    probes: list[dict[str, object]],
) -> None:
    summary = results(cases, rows)
    records = [asdict(row) for row in rows]
    report = {
        "version": fixture.version,
        "fixture_sha256": DIGEST,
        "code_sha256": {
            path.relative_to(FIXTURE.parents[2]).as_posix(): sha256(
                path.read_bytes().replace(b"\r\n", b"\n")
            )
            for path in (
                Path(__file__),
                Path(__file__).with_name("ranking_experiment.py"),
                Path(retrieval.__file__),
                Path(__file__).with_name("local_selector.py"),
            )
        },
        "provenance": fixture.provenance,
        "independent_review": fixture.independent_review,
        "runtime": {
            "python": platform.python_version(),
            "os": platform.platform(),
            "sqlite": sqlite3.sqlite_version,
            "store": "isolated in-memory SQLite",
            "ranking_repeats": REPEATS,
            "bootstrap_draws": BOOTSTRAP_DRAWS,
            "bootstrap_seed": BOOTSTRAP_SEED,
        },
        "partitions": summary,
        "cases": records,
        "selector_probes": probes,
    }
    output.mkdir()
    (output / "results.json").write_text(
        json.dumps(report, ensure_ascii=False, indent=2, allow_nan=False) + "\n", encoding="utf-8"
    )
    (output / "aggregate.json").write_text(
        json.dumps(summary, ensure_ascii=False, indent=2, allow_nan=False) + "\n", encoding="utf-8"
    )
    write_csv(
        output / "cases.csv",
        [
            {key: value for key, value in record.items() if key != "ranking_samples_ms"}
            for record in records
        ],
    )
    write_csv(
        output / "annotation-worksheet.csv",
        [
            {
                "case": case.id,
                "family": case.family,
                "partition": case.partition,
                "locale": case.locale,
                "target": case.target.model_dump(mode="json"),
                "evidence": case.evidence.model_dump(mode="json"),
                "candidate": c.id,
                "rule": (c.rule or case.target).model_dump(mode="json"),
                "language": c.language,
                "passage": c.text,
                "original_grade": c.grade,
                "original_eligibility": c.eligibility,
                "original_rationale": c.rationale,
                "provenance": fixture.provenance,
                "review_status": fixture.independent_review,
                "reviewer": "",
                "review_grade": "",
                "review_eligibility": "",
                "review_rationale": "",
            }
            for case in cases
            for c in case.candidates
        ],
    )


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--output", type=Path, required=True, help="New run directory on D:")
    parser.add_argument("--partition", choices=("development", "evaluation", "both"), required=True)
    args = parser.parse_args()
    output = args.output.resolve()
    if output.drive.upper() != "D:" or output.exists() or not output.parent.is_dir():
        parser.error("Output must be a new directory inside an existing D: directory")
    fixture = load_fixture()
    cases = [case for case in fixture.cases if args.partition in ("both", case.partition)]
    with fixture_session(cases) as session:
        rows, probes = asyncio.run(observe(session, cases))
    write_run(output, fixture, cases, rows, probes)
    failures = sum(any(row.violations.values()) for row in rows)
    print(f"{len(cases)} targets, {len(rows)} rankings, {failures} rows with violations. {output}")
    return int(bool(failures))


if __name__ == "__main__":
    raise SystemExit(main())
