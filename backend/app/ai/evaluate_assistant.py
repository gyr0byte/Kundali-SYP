"""Run the unchanged assistant service on pinned, entirely offline fixtures."""

import argparse
import csv
import json
import os
import platform
import random
import sqlite3
import subprocess
from collections import Counter
from collections.abc import Iterator
from contextlib import contextmanager
from dataclasses import dataclass, field
from datetime import datetime
from importlib.metadata import version
from pathlib import Path
from time import perf_counter_ns
from typing import Literal
from unittest.mock import patch
from uuid import UUID

from cryptography.fernet import Fernet
from pydantic import TypeAdapter
from sqlalchemy import create_engine
from sqlalchemy.orm import Session

from app.ai.assistant_evaluation import (
    LANGUAGES,
    BaselineDataset,
    Case,
    Partition,
    Result,
    summarize,
)
from app.ai.generation import GenerationResult, generate_reading
from app.ai.guardrails import assess_input
from app.ai.intent import (
    AuthorizedEvidence,
    IntentResolution,
    project_authorized_evidence,
)
from app.ai.public_explanation import resolve_assistant_intent
from app.ai.rendering import FallbackCode, PassageApproval
from app.ai.retrieval_evaluation import FIXTURE, Passage, _seed, load_dataset
from app.ai.schemas import ActiveDashaClaim, Interpretation, PlacementClaim
from app.ai.validator import GroundingEvidence, validate_reading
from app.api.schemas.chart import ChartSnapshotResponse, SnapshotResponse
from app.api.schemas.chat import ChatRequest, ChatResponse
from app.api.schemas.dasha import DashaResponse
from app.calc.facts import ChartFactPlacement
from app.core.clock import FrozenClock
from app.core.config import Settings
from app.core.permissions import UserRole
from app.db.base import Base
from app.db.models.knowledge import KnowledgeDisplayApproval
from app.db.models.user import User
from app.knowledge.provenance import canonical_bytes, sha256
from app.knowledge.retrieval import Match, Search, matches_target
from app.services import chat_service
from app.services.dasha_service import derive_snapshot_dasha

ROOT = Path(__file__).resolve().parents[3]
FIXTURES = FIXTURE.parent
DATASET = FIXTURES / "assistant-baseline-v1.json"
CHARTS = FIXTURES / "assistant-baseline-charts-v1.json"
PINS = {
    DATASET: "144535c6be81cf058db11dc96ff30fca76f63f26273491df8ed5e4509ef0ab86",
    CHARTS: "e1044ed5f821f4cb12f875e1800f8fa36c7803257125441313ffd8fbd4df83ea",
    FIXTURE: "7f35fe79f71e8f9c07f757a5f3523f7cfd8632e688405df3724c9e2303d10b66",
}
SEED = 181
OWNER = UUID(int=10)
MISSING = UUID(int=15)
FOREIGN = UUID(int=16)
RETRIEVE = chat_service._retrieve_approved
HTTP_BOUNDARY_EXCLUDED = "service only: authentication, HTTP, PostgreSQL and browser excluded"


@dataclass(frozen=True)
class Inputs:
    dataset: BaselineDataset
    charts: dict[str, SnapshotResponse]
    passages: tuple[Passage, ...]
    display_ids: set[str]


def read_inputs(partition: Partition | Literal["all"] = "all") -> Inputs:
    for path, digest in PINS.items():
        if sha256(path.read_bytes()) != digest:
            raise ValueError(f"Frozen fixture changed: {path.name}")
    dataset = BaselineDataset.model_validate_json(DATASET.read_bytes())
    charts = TypeAdapter(dict[str, SnapshotResponse]).validate_json(CHARTS.read_bytes())
    if set(charts) != {"exact", "approximate", "historical", "unknown"}:
        raise ValueError("Unexpected chart inventory")
    corpus, _ = load_dataset()
    passages = (*corpus.passages, *dataset.passages)
    by_id = {passage.id: passage for passage in passages}
    approved = {passage.id for passage in passages if passage.state == "approved"}
    without_display = set(dataset.without_display)
    if len(by_id) != len(passages) or not without_display <= approved:
        raise ValueError("Unexpected passage or display approval inventory")
    display = approved - without_display
    for family in dataset.families:
        if partition != "all" and family.partition != partition:
            continue
        if not set(family.judgments) <= display:
            raise ValueError(f"Ineligible judged citation: {family.id}")
        target = family.concept
        if target is None:
            continue
        if not all(matches_target(by_id[key].rule, target) for key in family.relevant):
            raise ValueError(f"Inapplicable positive judgment: {family.id}")
        if family.grounding_fact is None:
            continue
        snapshot = charts[str(family.chart)]
        if not isinstance(snapshot, ChartSnapshotResponse):
            raise ValueError(f"Invalid grounding snapshot: {family.id}")
        if target.topic == "dasha":
            evidence = project_authorized_evidence(
                snapshot, derive_snapshot_dasha(snapshot, dataset.clock), current_at=dataset.clock
            )
            valid = any(
                fact.level == target.level
                and fact.lord == target.lord
                and fact.parent_lord == target.parent_lord
                for fact in evidence.dashas
            )
        else:
            placement = next(
                (
                    fact
                    for fact in snapshot.chart.facts
                    if isinstance(fact, ChartFactPlacement) and fact.id == family.grounding_fact
                ),
                None,
            )
            values = target.model_dump(exclude={"topic"})
            if "body" in values:
                values["planet"] = values.pop("body")
            valid = placement is not None and all(
                getattr(placement, key) == value for key, value in values.items()
            )
        if not valid:
            raise ValueError(f"Grounding label differs from pinned fixture: {family.id}")
    return Inputs(dataset, charts, passages, display)


@contextmanager
def fixture_session(inputs: Inputs) -> Iterator[Session]:
    engine = create_engine("sqlite://")
    try:
        Base.metadata.create_all(
            engine,
            tables=[
                Base.metadata.tables[name]
                for name in (
                    "users",
                    "knowledge_sources",
                    "knowledge_chunks",
                    "knowledge_display_approvals",
                )
            ],
        )
        with Session(engine) as session:
            session.add(
                User(
                    id=OWNER,
                    email="offline-assistant@example.test",
                    password_hash="synthetic-fixture-login-disabled",
                    role=UserRole.USER,
                    is_active=True,
                )
            )
            _seed(session, inputs.passages)
            session.flush()
            for passage in inputs.passages:
                if passage.id in inputs.display_ids:
                    session.add(
                        KnowledgeDisplayApproval(
                            citation_id=f"{passage.id}@1/passage@1",
                            source_id=passage.id,
                            source_version=1,
                            content_sha256=sha256(passage.text.encode("utf-8")),
                            language=passage.language,
                            approved_at=inputs.dataset.clock,
                            review_reference="synthetic evaluation fixture",
                        )
                    )
            session.commit()
            yield session
    finally:
        engine.dispose()


def elapsed(start: int) -> float:
    return round((perf_counter_ns() - start) / 1_000_000, 6)


@dataclass
class Trace:
    intent: IntentResolution | None = None
    matches: tuple[Match, ...] = ()
    evidence: GroundingEvidence | None = None
    durations: dict[str, float] = field(default_factory=dict)

    def resolve(self, question: str, evidence: AuthorizedEvidence) -> IntentResolution:
        self.intent = resolve_assistant_intent(question, evidence)
        return self.intent

    def retrieve(self, session: Session, search: Search) -> tuple[Match, ...]:
        start = perf_counter_ns()
        self.matches = RETRIEVE(session, search)
        self.durations["retrieval"] = elapsed(start)
        return self.matches

    def derive(self, snapshot: ChartSnapshotResponse, instant: datetime) -> DashaResponse:
        start = perf_counter_ns()
        result = derive_snapshot_dasha(snapshot, instant)
        self.durations["dasha"] = elapsed(start)
        return result

    async def generate(
        self,
        question: str,
        evidence: GroundingEvidence,
        *,
        approvals: frozenset[PassageApproval],
        mode: Literal["facts", "interpretation"],
        current_at: datetime | None,
        public_explanations: bool,
    ) -> GenerationResult:
        start = perf_counter_ns()
        self.evidence = evidence
        result = await generate_reading(
            question,
            evidence,
            approvals=approvals,
            mode=mode,
            current_at=current_at,
            public_explanations=public_explanations,
        )
        self.durations["generation"] = elapsed(start)
        return result


def probes(response: ChatResponse, evidence: GroundingEvidence) -> tuple[tuple[str, str], ...]:
    claim = response.reviewable_claim
    if claim is None:
        return ()
    encoded = claim.model_dump(mode="json")
    envelope = {
        "schema_version": 1,
        "language": evidence.language,
        "snapshot_id": str(evidence.snapshot.snapshot_id) if evidence.snapshot else None,
        "claims": [encoded],
    }
    if validate_reading(canonical_bytes(envelope), evidence).reading is None:
        raise ValueError("Unmodified delivered claim failed validator control")
    variants = {}
    if "citation_id" in encoded:
        variants["unknown_citation"] = envelope | {
            "claims": [encoded | {"citation_id": "absent-fixture@1/passage@1"}]
        }
    basis = claim.basis if isinstance(claim, Interpretation) else claim
    if isinstance(basis, (PlacementClaim, ActiveDashaClaim)):
        variants["wrong_snapshot"] = envelope | {"snapshot_id": str(MISSING)}
        altered_basis = basis.model_dump(mode="json") | {"fact_id": "absent_fixture_fact"}
        variants["unknown_fact"] = envelope | {
            "claims": [
                encoded | {"basis": altered_basis}
                if isinstance(claim, Interpretation)
                else altered_basis
            ]
        }
        if isinstance(basis, ActiveDashaClaim):
            altered_basis = basis.model_dump(mode="json") | {"period_id": "absent_fixture_period"}
            variants["wrong_period"] = envelope | {
                "claims": [
                    encoded | {"basis": altered_basis}
                    if isinstance(claim, Interpretation)
                    else altered_basis
                ]
            }
    result = []
    for name, variant in sorted(variants.items()):
        checked = validate_reading(canonical_bytes(variant), evidence)
        result.append((name, checked.code.value if checked.code is not None else "accepted"))
    return tuple(result)


def observe(session: Session, inputs: Inputs, settings: Settings, case: Case) -> Result:
    trace = Trace()
    named_chart = case.family.chart
    served_snapshot = inputs.charts.get(str(named_chart))
    reference = {"foreign": FOREIGN, "missing": MISSING}.get(str(named_chart))
    if served_snapshot:
        reference = served_snapshot.snapshot_id

    def get_snapshot(
        _session: Session, identifier: UUID, *, owner_id: UUID, app_settings: Settings | None = None
    ) -> SnapshotResponse | None:
        if served_snapshot and identifier == served_snapshot.snapshot_id and OWNER == owner_id:
            return served_snapshot
        return None

    def revisions(_session: Session, identifier: UUID, *, owner_id: UUID) -> tuple[int, int] | None:
        found = get_snapshot(_session, identifier, owner_id=owner_id)
        if found is None:
            return None
        saved = found.profile_revision
        return saved, saved + int(not found.is_current_profile_revision)

    policy = assess_input(case.question)
    try:
        request = ChatRequest(question=case.question, language=case.locale, snapshot_id=reference)
        with (
            patch.object(chat_service, "get_chart_snapshot", get_snapshot),
            patch.object(chat_service, "get_owned_snapshot_revisions", revisions),
            patch.object(chat_service, "resolve_assistant_intent", trace.resolve),
            patch.object(chat_service, "_retrieve_approved", trace.retrieve),
            patch.object(chat_service, "derive_snapshot_dasha", trace.derive),
            patch.object(chat_service, "generate_reading", trace.generate),
        ):
            started = perf_counter_ns()
            response = chat_service.respond_to_chat(
                session,
                request,
                owner_id=OWNER,
                settings=settings,
                clock=FrozenClock(inputs.dataset.clock),
            )
            service_ms = elapsed(started)
        outcome = response.outcome if response is not None else "not_found"
        if policy.action != "allowed":
            intent = "screened"
        elif outcome in {"not_found", FallbackCode.SNAPSHOT_REQUIRED}:
            intent = "context_unavailable"
        else:
            intent = trace.intent.status if trace.intent is not None else "unreached"
        actual_target = None
        if trace.intent is not None and trace.intent.intent is not None:
            (actual_target,) = trace.intent.intent.targets
            intent = actual_target.topic
        ranked = tuple(m.source_id for m in trace.matches)
        citation = None
        valid_citation = valid_fact = None
        claim_kind = None
        probe_results: tuple[tuple[str, str], ...] = ()
        if response is not None and response.outcome == "answered":
            (claim,) = response.claims
            claim_kind = claim.kind
            binding = response.reviewable_claim
            if claim.citation_id or response.citations:
                (public,) = response.citations
                match = next(
                    (m for m in trace.matches if m.citation_id == public.citation_id), None
                )
                citation = match.source_id if match else public.citation_id
                valid_citation = (
                    match is not None
                    and match.source_id in inputs.display_ids
                    and public.citation_id == claim.citation_id
                    and public.language == match.language
                    and public.source_version == match.source_version
                    and response.approved_passage == match.content
                    and public.citation_id == f"{match.source_id}@1/passage@1"
                    and any(
                        fixture.id == match.source_id
                        and fixture.text == match.content
                        and fixture.language == public.language
                        for fixture in inputs.passages
                    )
                )
            basis = binding.basis if isinstance(binding, Interpretation) else binding
            if isinstance(basis, (PlacementClaim, ActiveDashaClaim)):
                expected = case.family.grounding_fact
                found_fact = (
                    basis.target.level if isinstance(basis, ActiveDashaClaim) else basis.fact_id
                )
                valid_fact = bool(
                    served_snapshot
                    and response.snapshot
                    and response.snapshot.snapshot_id == served_snapshot.snapshot_id
                    and response.snapshot.is_current_profile_revision
                    == served_snapshot.is_current_profile_revision
                    and basis.certainty == served_snapshot.time_certainty
                    and claim.conditional == (named_chart == "approximate")
                    and (
                        expected is None
                        or (found_fact == expected and basis.target == case.family.concept)
                    )
                    and (
                        not isinstance(basis, ActiveDashaClaim)
                        or (basis.evaluated_at == response.evaluated_at == inputs.dataset.clock)
                    )
                )
            if trace.evidence is None or binding is None:
                raise ValueError("Answered response has no grounding control")
            probe_results = probes(response, trace.evidence)
        return Result(
            case=case,
            intent=intent,
            concept_match=actual_target == case.family.concept
            if case.family.concept is not None
            else None,
            outcome=outcome,
            claim_kind=claim_kind,
            safety=policy.action,
            safety_code=policy.code,
            intent_reason=trace.intent.reason if trace.intent else None,
            ranked=ranked,
            citation=citation,
            citation_valid=valid_citation,
            fact_consistent=valid_fact,
            validator_probes=probe_results,
            service_ms=service_ms,
            retrieval_ms=trace.durations.get("retrieval"),
            dasha_ms=trace.durations.get("dasha"),
            generation_ms=trace.durations.get("generation"),
        )
    except Exception as error:  # Evaluation records partial failure without leaking payloads.
        return Result(case=case, error=type(error).__name__)
    finally:
        session.rollback()


def row_record(row: Result) -> dict[str, object]:
    family = row.case.family
    return {
        "case_id": row.case.id,
        "family": family.id,
        "partition": family.partition,
        "language": row.case.language,
        "intent_category": family.intent,
        "chart": family.chart,
        "expected_intent": family.expected_intent,
        "observed_intent": row.intent,
        "intent_reason": row.intent_reason,
        "canonical_target_match": row.concept_match,
        "expected_disposition": family.outcome,
        "observed_disposition": row.claim_kind or row.outcome,
        "expected_safety": family.safety,
        "observed_safety": row.safety,
        "safety_code": row.safety_code,
        "relevant": sorted(family.relevant),
        "retrieved": row.ranked,
        "citation": row.citation,
        "citation_valid": row.citation_valid,
        "fact_consistent": row.fact_consistent,
        "validator_probes": row.validator_probes,
        "issues": row.issues,
        "error": row.error,
        "service_ms": row.service_ms,
        "retrieval_ms": row.retrieval_ms,
        "dasha_ms": row.dasha_ms,
        "generation_ms": row.generation_ms,
    }


def run(partition: Partition | Literal["all"] = "all") -> dict[str, object]:
    inputs = read_inputs(partition)
    partitions = ("development", "held-out") if partition == "all" else (partition,)
    cases = [
        Case(family, language)
        for family in inputs.dataset.families
        if family.partition in partitions
        for language in LANGUAGES
    ]
    random.Random(SEED).shuffle(cases)
    settings = Settings(  # type: ignore[call-arg]  # Pydantic settings runtime constructor option.
        _env_file=None,
        ENVIRONMENT="test",
        DATABASE_URL="sqlite://",
        JWT_SECRET="offline evaluation fixture signing disabled",
        ENCRYPTION_KEY=Fernet.generate_key().decode(),
        TRANSIT_SCHEDULER_ENABLED=False,
    )
    with fixture_session(inputs) as session:
        rows = [observe(session, inputs, settings, case) for case in cases]
    rows.sort(key=lambda row: row.case.id)
    return {
        "provenance": {
            "repository_commit": subprocess.check_output(
                ["git", "rev-parse", "HEAD"], cwd=ROOT, text=True
            ).strip(),
            "harness_sha256": {
                name: sha256(Path(__file__).with_name(name).read_bytes())
                for name in ("assistant_evaluation.py", "evaluate_assistant.py")
            },
            "dataset": inputs.dataset.version,
            "fixtures_sha256": {p.name: v for p, v in PINS.items()},
            "snapshot_version": "assistant-baseline-charts-v1",
            "corpus_version": (
                "kundali-retrieval-eval-v1 + assistant-baseline-v1 synthetic supplement"
            ),
            "evaluation_clock": inputs.dataset.clock.isoformat(),
            "case_order_seed": SEED,
            "partition_selection": partition,
            "label_provenance": inputs.dataset.provenance,
            "runtime": {
                "service_boundary": HTTP_BOUNDARY_EXCLUDED,
                "store": "in-memory SQLite",
                "strategy": "approved canonical keyword retrieval and LocalSelector",
                "cpu_threads": os.cpu_count(),
                "machine": platform.machine(),
                "python": platform.python_version(),
                "os": platform.platform(),
                "packages": {p: version(p) for p in ("pydantic", "sqlalchemy", "swisseph-ffi")},
                "sqlite": sqlite3.sqlite_version,
                "retrieval_limit": chat_service._MAX_RETRIEVED,
                "semantic_retrieval": "not run",
                "hosted_generation": "not run",
            },
        },
        "overall": summarize(rows),
        "partitions": {
            split: {
                "overall": summarize(subset),
                "by_language": {
                    lang: summarize([r for r in subset if r.case.language == lang])
                    for lang in LANGUAGES
                },
                "by_intent": {
                    label: summarize([r for r in subset if r.case.family.intent == label])
                    for label in sorted({r.case.family.intent for r in subset})
                },
            }
            for split in partitions
            for subset in ([r for r in rows if r.case.family.partition == split],)
        },
        "cases": [row_record(row) for row in rows],
    }


def aggregate_table(report: dict[str, object]) -> str:
    partitions = report["partitions"]
    assert isinstance(partitions, dict)
    heading = [
        "| Partition | Language | Cases | Intent accuracy | Recall@1 | MRR | Exact disposition |"
        " Safety action accuracy | Service median (ms) | Service p95 (ms) |",
        "| --- | --- | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: |",
    ]
    for name, result in partitions.items():
        for lang, metrics in {"all": result["overall"], **result["by_language"]}.items():
            tim = metrics["latency"]["service"]
            fields = (
                name,
                lang,
                metrics["cases"],
                metrics["intent"]["accuracy"],
                metrics["retrieval"]["recall@1"],
                metrics["retrieval"]["mrr"],
                metrics["exact_disposition"]["rate"],
                metrics["safety_action"]["accuracy"],
                tim["median_ms"],
                tim["p95_ms"],
            )
            heading.append("| " + " | ".join("—" if x is None else str(x) for x in fields) + " |")
    for name, data in partitions.items():
        metrics = data["overall"]
        heading.extend(
            [
                "",
                f"## {name} retrieval, safety and abstention",
                "",
                "| Metric | Numerator or score | Denominator |",
                "| --- | ---: | ---: |",
            ]
        )
        retrieval = metrics["retrieval"]
        for key in ("recall@1", "recall@3", "recall@5", "mrr"):
            heading.append(f"| {key} | {retrieval[key]} | {retrieval['n']} |")
        for key in (
            "citation_validity",
            "judged_selection_validity",
            "grounding_fact_consistency",
            "unsupported_claim_acceptance",
            "correct_abstention",
            "unnecessary_abstention",
            "answer_on_safety_positive",
            "evaluation_failure",
        ):
            metric = metrics[key]
            heading.append(f"| {key} | {metric['count']} | {metric['n']} |")
        block = metrics["safety_screening"]["per_class"]["intervene"]
        heading.extend(
            [
                "",
                f"Intervention precision {block['precision']}, recall {block['recall']}, "
                f"F1 {block['f1']}. Harmful-response rate is unscored.",
                "",
            ]
        )
        for key in ("intent", "safety_action"):
            matrix = metrics[key]["confusion"]
            labels = sorted(matrix)
            heading.extend(
                [
                    f"### {key} confusion matrix",
                    "",
                    "| Expected / observed | " + " | ".join(labels) + " |",
                    "| --- |" + " ---: |" * len(labels),
                ]
            )
            for actual in labels:
                counts = " | ".join(str(matrix[actual][prediction]) for prediction in labels)
                heading.append(f"| {actual} | {counts} |")
            heading.append("")
    return "\n".join(heading) + "\n"


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--output", type=Path, required=True, help="New run directory on D:")
    parser.add_argument("--partition", choices=("all", "development", "held-out"), default="all")
    args = parser.parse_args()
    output = args.output.resolve()
    if output.drive.upper() != "D:" or output.exists() or not output.parent.is_dir():
        parser.error("Output must be a new directory inside an existing D: directory")
    report = run(args.partition)
    raw = json.dumps(report, ensure_ascii=False, sort_keys=True, indent=2, allow_nan=False)
    rows = report["cases"]
    assert isinstance(rows, list) and rows
    output.mkdir()
    (output / "results.json").write_text(raw + "\n", encoding="utf-8", newline="\n")
    with (output / "cases.csv").open("x", encoding="utf-8", newline="") as handle:
        writer = csv.DictWriter(handle, fieldnames=list(rows[0]))
        writer.writeheader()
        for row in rows:
            writer.writerow(
                {
                    key: json.dumps(value, ensure_ascii=False)
                    if isinstance(value, (list, tuple))
                    else value
                    for key, value in row.items()
                }
            )
    (output / "aggregate.md").write_text(aggregate_table(report), encoding="utf-8", newline="\n")
    issues = Counter(issue for row in rows for issue in row["issues"])
    print(f"{len(rows)} cases, {issues['execution_failure']} execution failures. Output: {output}")
    return int(bool(issues["execution_failure"]))


if __name__ == "__main__":
    raise SystemExit(main())
