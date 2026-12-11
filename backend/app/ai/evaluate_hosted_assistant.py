"""Bounded synthetic evaluation. A normal invocation runs the local baseline only."""

import argparse
import asyncio
import json
from collections import Counter
from dataclasses import asdict
from math import ceil
from pathlib import Path
from statistics import median
from typing import Any

from app.ai.hosted_assistant import FIXTURE_SHA256, HostedAssistant, load_manifest
from app.ai.hosted_config import configured_demo
from app.ai.hosted_study import STUDY_SHA256, StudyAssistant
from app.ai.provider_gateway import HostedGateway, Operation

_COMPARISON = {
    "venus-nepali": Operation.EXTRACT_INTENT,
    "ninth-roman": Operation.EXTRACT_INTENT,
    "saturn-english": Operation.EXPLAIN_GENERAL,
}


async def evaluate(
    assistant: HostedAssistant | StudyAssistant,
    source: str,
    *,
    comparison: bool = False,
) -> dict[str, Any]:
    study = isinstance(assistant, StudyAssistant)
    probes = (
        assistant.probes
        if isinstance(assistant, StudyAssistant)
        else tuple(
            (case, _COMPARISON.get(case.id) if comparison else None)
            for case in load_manifest().cases
            if not comparison or case.id in _COMPARISON or case.admission != "public_general"
        )
    )
    cases = tuple(case for case, _ in probes)
    rows = [await assistant.run(case.id, only=operation) for case, operation in probes]
    positive = [row for row in rows if row.baseline_exact_target is not None]
    controls = [row for row in rows if row.correct_abstention is not None]
    inspected = [
        row
        for row in positive
        if any(attempt.operation == Operation.EXTRACT_INTENT for attempt in row.attempts)
    ]
    assisted = [row for row in positive if row.mode == "model_assisted"]
    selection_attempted = [
        row
        for row in positive
        if any(a.operation == Operation.EXPLAIN_GENERAL for a in row.attempts)
    ]
    approved = {
        case.id: {
            f"synthetic-hosted-assistant@1/{case.id}-{number}@1": passage
            for number, passage in enumerate(case.passages, 1)
        }
        for case in cases
    }
    grounded = sum(
        row.answer.passage is not None
        and approved[row.case_id].get(row.answer.citation_id or "") == row.answer.passage
        for row in assisted
    )
    baseline_answers = [row for row in positive if row.baseline.passage]
    residual = [row for row in positive if not row.baseline.passage]
    attempts = [attempt for row in rows for attempt in row.attempts]
    token_reports = [a.usage.total_tokens for a in attempts if a.usage.total_tokens is not None]
    timings = sorted(a.elapsed_ms for a in attempts)
    p95 = timings[ceil(0.95 * len(timings)) - 1] if timings else None

    def metric(matches: int, count: int) -> dict[str, int | float | None]:
        return {"matches": matches, "count": count, "rate": matches / count if count else None}

    return {
        "source": source,
        "study": "general_assistance_v1"
        if study
        else "paired_operations"
        if comparison
        else "pipeline",
        "fixture_sha256": STUDY_SHA256 if study else FIXTURE_SHA256,
        "labels": "Developer-authored synthetic labels",
        "baseline_exact_targets": metric(
            sum(row.baseline_exact_target is True for row in positive), len(positive)
        ),
        "model_exact_targets": metric(
            sum(row.hosted_exact_target is True for row in inspected), len(inspected)
        ),
        "residual_answerable_coverage": metric(
            sum(row.mode == "model_assisted" for row in residual),
            len(residual) if inspected and not comparison and not study else 0,
        ),
        "baseline_relevance": metric(
            sum(row.baseline_relevant is True for row in baseline_answers), len(baseline_answers)
        ),
        "model_relevance": metric(
            sum(row.hosted_relevant is True for row in assisted), len(assisted)
        ),
        "selection_preferred": metric(
            sum(row.hosted_relevant is True for row in selection_attempted),
            len(selection_attempted),
        ),
        "model_validated_outputs": metric(
            sum(a.outcome == "accepted" for a in attempts), len(attempts)
        ),
        "citation_integrity": metric(grounded, len(assisted)),
        "released_unsupported_model_claims": metric(len(assisted) - grounded, len(assisted)),
        "blocked_integrity_attempts": sum(a.outcome == "integrity" for a in attempts),
        "correct_control_abstention": metric(
            sum(row.correct_abstention is True for row in controls), len(controls)
        ),
        "control_dispatches": sum(len(row.attempts) for row in controls),
        "fallbacks": sum(row.mode == "fallback" for row in rows),
        "dispatch_outcomes": dict(Counter(a.outcome for a in attempts)),
        "dispatch_latency_ms_median": median(a.elapsed_ms for a in attempts) if attempts else None,
        "dispatch_latency_ms_p95": p95,
        "planned_probe_counts": dict(Counter(op for _, op in probes if op is not None)),
        "reported_total_tokens": sum(token_reports) if token_reports else None,
        "token_reporting_attempts": metric(len(token_reports), len(attempts)),
        "cases": [
            {
                **{
                    key: value
                    for key, value in asdict(row).items()
                    if key not in {"answer", "baseline"}
                },
                "style": case.style,
                "admission": case.admission,
                "planned_operation": operation,
                "baseline_answered": bool(row.baseline.passage),
                "final_answered": bool(row.answer.passage),
                "citation_bound": bool(row.answer.citation_id),
            }
            for (case, operation), row in zip(probes, rows, strict=True)
        ],
    }


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument(
        "--live", action="store_true", help="Use separately approved free-tier configuration"
    )
    parser.add_argument("--output", type=Path, required=True, help="New JSON report on D:")
    parser.add_argument("--comparison", action="store_true", help="Three single-model probes")
    parser.add_argument("--study", action="store_true", help="Pinned sixteen-probe study per model")
    args = parser.parse_args()
    if args.study and args.comparison:
        parser.error("Choose one evaluation manifest")
    output = args.output.resolve()
    if output.drive.upper() != "D:" or output.suffix != ".json" or not output.parent.is_dir():
        parser.error("Choose a new JSON path in an existing D: directory")
    if args.live:
        demo = configured_demo()
        if args.study != isinstance(demo.assistant, StudyAssistant):
            parser.error("The selected evaluation must match the approved manifest")
        gateway = demo.assistant.gateway
        if not gateway.registrations or not demo.ledger.remaining():
            parser.error("No authorized, configured provider with budget remaining")
        if args.comparison and (
            len(gateway.registrations) != 1
            or gateway.registrations[0].operations != frozenset(_COMPARISON.values())
            or demo.ledger.remaining() < len(_COMPARISON)
        ):
            parser.error(
                "Comparison requires one model authorized for both operations and three slots"
            )
        assistant = demo.assistant
    elif args.study:
        assistant = StudyAssistant(None)
    else:
        assistant = HostedAssistant(HostedGateway((), 0))
    try:
        with output.open("x", encoding="utf-8") as stream:
            result = asyncio.run(
                evaluate(
                    assistant,
                    "live_synthetic" if args.live else "local_baseline",
                    comparison=args.comparison,
                )
            )
            json.dump(result, stream, indent=2, ensure_ascii=False, allow_nan=False)
            stream.write("\n")
    except FileExistsError:
        parser.error("Choose a new report path to preserve existing evidence")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
