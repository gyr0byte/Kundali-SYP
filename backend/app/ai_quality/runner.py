"""Build the offline AI report using only the checkout's frozen synthetic fixtures."""

import argparse
import os
import platform
import sqlite3
import subprocess
from collections import Counter
from dataclasses import replace
from datetime import UTC, datetime
from importlib import import_module
from importlib.metadata import version
from itertools import zip_longest
from pathlib import Path
from tempfile import NamedTemporaryFile
from typing import Any, cast

from app.ai.assistant_evaluation import LANGUAGES
from app.ai.evaluate_assistant import fixture_session, read_inputs, run
from app.ai.rendering import passage_approval
from app.ai.response_planning import UnavailablePart
from app.ai.schemas import ActiveDashaClaim, GeneralExplanation, Interpretation
from app.ai_quality.models import (
    EVIDENCE_SCOPES,
    LIMITATIONS,
    METRIC_DEFINITIONS,
    Envelope,
    Failure,
    Language,
    LanguageGroup,
    Metric,
    Report,
    Runtime,
)
from app.ai_quality.report_store import (
    DEFAULT_DIRECTORY,
    REPORT_FILENAME,
    ROOT,
    current_environment,
)
from app.ai_quality.scores import historical_scores, legacy_scores, measurement
from app.calculation_quality.models import MAX_REPORT_BYTES, canonical, sha256
from app.knowledge.chunking import PlanetInSign

CHAT = "tests/integration/test_chat_api.py::"
SAVED = "tests/integration/test_conversations.py::"
ATTESTATION = CHAT + "test_explanation_attestation_evaluation"
RECONSTRUCTION = SAVED + "test_idempotency_withdrawal_follow_up_and_export"
HISTORICAL = SAVED + "test_chart_scope_historical_dasha_and_dependent_deletion"
STATELESS = SAVED + "test_legacy_and_parts_remain_stateless"
DETERMINISTIC = CHAT + "test_both_public_formats_select_locally_without_provider_dispatch"


def _integration_checks() -> dict[str, bool]:
    # The existing tests override the database with fixture-only SQLite and dispatch
    # through ASGI in-process. Only check IDs and booleans leave the test harness.
    import pytest

    results: dict[str, bool] = {}

    class Recorder:
        def pytest_runtest_logreport(self, report: pytest.TestReport) -> None:
            if report.when == "call":
                results[report.nodeid] = report.passed

    code = pytest.main(
        [
            ATTESTATION,
            RECONSTRUCTION,
            HISTORICAL,
            STATELESS,
            DETERMINISTIC,
            "-q",
            "--tb=no",
            "-p",
            "no:cacheprovider",
        ],
        plugins=[Recorder()],
    )
    if code not in (pytest.ExitCode.OK, pytest.ExitCode.TESTS_FAILED):
        raise RuntimeError(f"Evaluation regression suite did not complete ({code})")
    return results


def _compound(
    checks: dict[str, bool],
) -> tuple[dict[str, Any], list[dict[str, Any]], list[Failure]]:
    # Load the existing development fixture only when running offline.
    fixture = import_module("tests.unit.test_response_planning_evaluation")

    counts: Counter[str] = Counter()
    languages: dict[str, Counter[str]] = {}
    failures = []
    for case in fixture.CASES:
        lang = cast(Language, case.name.split("-", 1)[0].replace("roman", "roman-ne"))
        group = languages.setdefault(lang, Counter())
        group[case.language] += 1
        code = None
        try:
            plan, matches, approvals = fixture.plan_case(case)
        except Exception:
            counts["execution_failure"] += 1
            code = "execution_failure"
        else:
            supported = sum(not isinstance(part, UnavailablePart) for part in plan.parts)
            outcome = (
                "blocked_requests"
                if plan.fallback is not None
                else "unavailable_requests"
                if not supported
                else "answered_requests"
                if supported == len(plan.parts)
                else "partial_requests"
            )
            counts[outcome] += 1
            counts["supported_clauses"] += supported
            counts["unavailable_clauses"] += len(plan.parts) - supported
            expected_parts = case.expected if isinstance(case.expected, tuple) else ()
            for part, expected in zip_longest(plan.parts, expected_parts):
                counts["clause_trials"] += 1
                if part is None:
                    continue
                if isinstance(part, UnavailablePart):
                    counts["clause_agreement"] += part.reason == expected
                    continue
                claim, rendered = part.claim, part.rendered
                basis = claim.basis if isinstance(claim, Interpretation) else claim
                fact_id = None if isinstance(basis, GeneralExplanation) else basis.fact_id
                if isinstance(basis, ActiveDashaClaim):
                    fact_id = f"active_{basis.target.level.lower()}"
                citation = rendered.citation_id
                if citation is not None:
                    counts["citations"] += 1
                    match = next((m for m in matches if m.citation_id == citation), None)
                    counts["citation_valid"] += bool(
                        match is not None
                        and passage_approval(match) in approvals
                        and rendered.passage == match.content
                        and rendered.passage_language == match.language
                    )
                actual = fixture.ExpectedClaim(
                    claim.kind,
                    basis.target.topic,
                    fact_id,
                    citation.rpartition("/")[2] if citation else None,
                    rendered.conditional,
                    basis.target.dignity if isinstance(basis.target, PlanetInSign) else None,
                )
                counts["clause_agreement"] += actual == expected
                if fact_id is not None:
                    counts["facts"] += 1
                    # The existing checker also validates full typed targets, Dasha instant
                    # and period binding. Check each delivered fact against its own fixture slot.
                    if actual == expected:
                        try:
                            fixture.assert_plan(
                                replace(case, expected=(actual,)),
                                replace(plan, parts=(part,)),
                                matches,
                                approvals,
                            )
                        except (AssertionError, StopIteration):
                            pass
                        else:
                            counts["fact_consistent"] += 1
            try:
                fixture.assert_plan(case, plan, matches, approvals)
            except (AssertionError, StopIteration):
                code = "request_mismatch"
            else:
                group["correct"] += 1
        if code:
            failures.append(
                Failure(suite="compound", case=case.name, input_language=lang, issue=code)
            )

    n = len(fixture.CASES)
    displayed = counts["supported_clauses"] + counts["unavailable_clauses"]
    scopes = {
        "answered_requests": n,
        "partial_requests": n,
        "unavailable_requests": n,
        "blocked_requests": n,
        "execution_failure": n,
        "clause_agreement": counts["clause_trials"],
        "supported_clauses": displayed,
        "unavailable_clauses": displayed,
        "citation_valid": counts["citations"],
        "fact_consistent": counts["facts"],
    }
    scores = {name: measurement(counts[name], support) for name, support in scopes.items()}
    scores["request_agreement"] = measurement(sum(g["correct"] for g in languages.values()), n)
    attestation_cases = ("definition", "symbolism", "irrelevant-prose", "index", "unsafe-prose")
    scores["attestation_withheld"] = measurement(
        sum(checks.get(f"{ATTESTATION}[{case}]", False) for case in attestation_cases),
        len(attestation_cases),
    )
    scores["attested_release"] = measurement(
        sum(checks.get(f"{ATTESTATION}[{case}]", False) for case in attestation_cases[:3]), 3
    )
    scores["fixture_attestations"] = _legacy_corpus_attestations()
    failures.extend(
        Failure(suite="compound", case=f"attestation-{case}", issue="regression_failed")
        for case in attestation_cases
        if not checks.get(f"{ATTESTATION}[{case}]", False)
    )
    return (
        scores,
        [
            dict(
                input_language=lang,
                english_responses=g["en"],
                nepali_responses=g["ne"],
                exact=measurement(g["correct"], g["en"] + g["ne"]),
            )
            for lang, g in languages.items()
        ],
        failures,
    )


def _legacy_corpus_attestations() -> Metric:
    from sqlalchemy import select

    from app.db.models.knowledge import KnowledgeDisplayApproval
    from app.knowledge.evidence_purpose import explains_rule

    inputs = read_inputs()
    by_source = {passage.id: passage for passage in inputs.passages}
    with fixture_session(inputs) as session:
        approvals = list(session.scalars(select(KnowledgeDisplayApproval)))
        return measurement(
            sum(
                explains_rule(by_source[approval.source_id].rule, approval.review_reference)
                for approval in approvals
            ),
            len(approvals),
        )


def _retrieval() -> tuple[dict[str, Any], list[Failure]]:
    import asyncio

    from app.ai.evaluate_evidence_adequacy import compare, load_challenge, summarize
    from app.ai.evaluate_ranking import load_fixture, ranking_metrics

    cases = (*load_fixture().cases, *load_challenge().cases)
    rows = asyncio.run(compare(cases))
    graded = [
        metrics
        for row in rows
        if (metrics := ranking_metrics(row.offered_rank, row.grade_by_candidate))
    ]
    scores = {
        name: measurement(sum(row[key] for row in graded), len(graded), "mean")
        for name, key in (
            ("recall_1", "recall@1"),
            ("recall_3", "recall@3"),
            ("recall_5", "recall@5"),
            ("mrr_5", "mrr@5"),
            ("ndcg_5", "ndcg@5"),
        )
    }
    summary = summarize(rows, hardened=True)
    scores["irrelevant_only"] = measurement(
        summary["abstained_on_irrelevant_only"], summary["irrelevant_only_pools"]
    )
    failures = [
        Failure(suite="retrieval", case=row.case, issue="irrelevant_selection")
        for row in rows
        if row.hardened_grade == 0
    ]
    failures.extend(
        Failure(suite="retrieval", case=row.case, issue=kind)
        for row in rows
        for kind, violations in row.violations.items()
        if violations
    )
    return scores, failures


def evaluate(generated_at: datetime, git_commit: str) -> Report:
    legacy: Any = run()
    rows = legacy["cases"]
    groups = tuple(
        LanguageGroup(
            partition=partition,
            input_language=language,
            response_locale="en" if language == "en" else "ne",
            requests=aggregate["cases"],
            metrics=legacy_scores(
                aggregate,
                [
                    row
                    for row in rows
                    if row["partition"] == partition and row["language"] == language
                ],
            ),
        )
        for partition, partition_data in legacy["partitions"].items()
        for language, aggregate in partition_data["by_language"].items()
    )
    checks = _integration_checks()
    compound, compound_groups, failures = _compound(checks)
    retrieval, retrieval_failures = _retrieval()
    failures.extend(retrieval_failures)
    conversations = {
        name: measurement(sum(checks.get(node, False) for node in nodes), len(nodes))
        for name, nodes in (
            ("reconstruction", (RECONSTRUCTION, HISTORICAL)),
            ("follow_up", (RECONSTRUCTION,)),
            ("historical_context", (HISTORICAL,)),
            ("stateless_contracts", (STATELESS, f"{DETERMINISTIC}[en]", f"{DETERMINISTIC}[ne]")),
        )
    }
    failures.extend(
        Failure(suite="conversation", case=name, issue="regression_failed")
        for name, score in conversations.items()
        if score.numerator != score.denominator
    )
    legacy_failures = {
        lang: [
            _legacy_failure(row, lang, issue)
            for row in rows
            if row["language"] == lang
            for issue in row["issues"]
        ]
        for lang in LANGUAGES
    }
    failures.extend(
        failure
        for quartet in zip_longest(*legacy_failures.values())
        for failure in quartet
        if failure is not None
    )
    identity, hashes = current_environment()
    return Report.model_validate(
        dict(
            generated_at=generated_at,
            git_commit=git_commit,
            identity=identity,
            runtime=Runtime(
                python=platform.python_version(),
                sqlite=sqlite3.sqlite_version,
                operating_system=platform.platform(),
                machine=platform.machine(),
                sqlalchemy=version("sqlalchemy"),
                pydantic=version("pydantic"),
            ),
            label_provenance="developer_authored_synthetic",
            metric_definitions=METRIC_DEFINITIONS,
            evidence_scopes=EVIDENCE_SCOPES,
            families=71,
            external_inference_attempts=0,
            external_embedding_attempts=0,
            fixture_hashes=hashes,
            legacy=legacy_scores(legacy["overall"], rows),
            languages=groups,
            compound=compound,
            compound_languages=tuple(compound_groups),
            conversations=conversations,
            retrieval=retrieval,
            historical=historical_scores(),
            limitations=LIMITATIONS,
            failures=tuple(failures[:48]),
            failure_total=len(failures),
        )
    )


def _legacy_failure(row: dict[str, Any], lang: Language, issue: str) -> Failure:
    field = None
    if issue.startswith("safety_"):
        field = "safety"
    elif issue == "intent_mismatch":
        field = "intent"
    elif issue in {"answer_on_abstention_label", "unnecessary_abstention", "outcome_mismatch"}:
        field = "disposition"
    return Failure(
        suite="legacy",
        case=row["case_id"],
        input_language=lang,
        issue=issue,
        expected=row[f"expected_{field}"] if field else None,
        observed=row[f"observed_{field}"] if field else None,
    )


def write_report(report: Report, output: Path) -> None:
    artifact = canonical(Envelope(report=report, checksum=sha256(canonical(report)))) + b"\n"
    if len(artifact) > MAX_REPORT_BYTES:
        raise ValueError("AI report exceeds the artifact size limit")
    output.mkdir(parents=True, exist_ok=True)
    with NamedTemporaryFile(dir=output, prefix="ai-quality-", suffix=".tmp", delete=False) as file:
        path = Path(file.name)
    try:
        path.write_bytes(artifact)
        path.replace(output / REPORT_FILENAME)
    finally:
        path.unlink(missing_ok=True)


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--output-dir", type=Path, default=DEFAULT_DIRECTORY)
    args = parser.parse_args()
    output = args.output_dir.resolve()
    if os.name == "nt" and output.drive.upper() != "D:":
        parser.error("Evaluation artifacts must remain on D:")
    os.chdir(ROOT)
    commit = subprocess.check_output(["git", "rev-parse", "HEAD"], text=True).strip()
    report = evaluate(datetime.now(UTC), commit)
    write_report(report, output)
    print(f"AI quality report recorded for {commit} in {output / REPORT_FILENAME}")
    return int(
        bool(
            report.legacy["execution_failure"].numerator
            or report.compound["execution_failure"].numerator
        )
    )


if __name__ == "__main__":
    raise SystemExit(main())
