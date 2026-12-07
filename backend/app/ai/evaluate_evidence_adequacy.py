"""Compare the local selector before and after the reference-only passage check."""

from __future__ import annotations

import argparse
import asyncio
import json
from collections.abc import Sequence
from dataclasses import asdict, dataclass
from pathlib import Path
from statistics import median
from time import perf_counter_ns
from typing import Literal

from pydantic import Field, model_validator

from app.ai.evaluate_ranking import (
    FIXTURE,
    REPEATS,
    Case,
    approved_pool,
    choose,
    fixture_session,
    load_fixture,
    percentile95,
    violations,
    write_csv,
)
from app.ai.evidence_adequacy import is_reference_only
from app.knowledge.provenance import Label, Record, sha256
from app.knowledge.retrieval import Match, rank_keyword

CHALLENGE = FIXTURE.with_name("evidence-adequacy-challenge-v1.json")
CHALLENGE_DIGEST = "ce572ea2a36ce1f4925329924564dca3afabfec328fa754f8a2cb2b60d9dda0e"


class Challenge(Record):
    version: Literal["evidence-adequacy-challenge-v1"]
    provenance: Label
    independent_review: Literal["pending"]
    cases: tuple[Case, ...] = Field(min_length=1)

    @model_validator(mode="after")
    def unique_challenge(self) -> Challenge:
        if any(case.partition != "evaluation" for case in self.cases):
            raise ValueError("Challenge cases must belong to its evaluation partition")
        for ids in ([c.id for c in self.cases], [p.id for c in self.cases for p in c.candidates]):
            if len(set(ids)) != len(ids):
                raise ValueError("Challenge identifiers must be unique")
        return self


def load_challenge() -> Challenge:
    raw = CHALLENGE.read_bytes()
    if sha256(raw) != CHALLENGE_DIGEST:
        raise ValueError("Challenge fixture does not match the frozen digest")
    return Challenge.model_validate_json(raw)


def previous_selection(case: Case, ranked: tuple[Match, ...]) -> Match | None:
    """Reproduce 18.3's locale, specificity and rank choice over valid offered claims."""
    indexed = min(
        enumerate(ranked),
        key=lambda item: (
            item[1].language != case.locale,
            item[1].applicability != case.target,
            item[0],
        ),
        default=None,
    )
    return indexed[1] if indexed is not None else None


@dataclass(frozen=True, slots=True)
class Comparison:
    case: str
    target: dict[str, object]
    eligible_pool: tuple[str, ...]
    offered_rank: tuple[str, ...]
    grade_by_candidate: dict[str, int]
    removed_reference_only: tuple[str, ...]
    original: str | None
    hardened: str | None
    original_grade: int | None
    hardened_grade: int | None
    check_ms: tuple[float, ...]
    violations: dict[str, tuple[str, ...]]


async def compare(cases: Sequence[Case]) -> list[Comparison]:
    results = []
    with fixture_session(cases) as session:
        for case in cases:
            search = case.search()
            pool = approved_pool(session, search, [candidate.id for candidate in case.candidates])
            ranked = rank_keyword(search, pool)
            grades: dict[str, int] = {
                candidate.id: candidate.grade
                for candidate in case.candidates
                if candidate.eligibility == "eligible"
            }
            before = previous_selection(case, ranked)
            after = await choose(case, ranked)
            removed = tuple(
                match.source_id
                for match in ranked
                if is_reference_only(match.content, match.applicability)
            )
            timings = []
            if ranked:
                # Include the second, release-side check when a choice survives.
                for _ in range(REPEATS):
                    start = perf_counter_ns()
                    for candidate in ranked:
                        is_reference_only(candidate.content, candidate.applicability)
                    if after is not None:
                        is_reference_only(after.content, after.applicability)
                    timings.append((perf_counter_ns() - start) / 1_000_000)
            checks = violations(case, search, pool, ranked)
            selected = tuple(match for match in (before, after) if match is not None)
            checks["outside_offered_rank"] = tuple(
                match.source_id for match in selected if match not in ranked
            )
            checks["reference_only_released"] = (
                (after.source_id,) if after is not None and after.source_id in removed else ()
            )
            results.append(
                Comparison(
                    case=case.id,
                    target=case.target.model_dump(mode="json"),
                    eligible_pool=tuple(item.source_id for item in pool),
                    offered_rank=tuple(item.source_id for item in ranked),
                    grade_by_candidate=grades,
                    removed_reference_only=removed,
                    original=before.source_id if before else None,
                    hardened=after.source_id if after else None,
                    original_grade=grades.get(before.source_id) if before else None,
                    hardened_grade=grades.get(after.source_id) if after else None,
                    check_ms=tuple(timings),
                    violations=checks,
                )
            )
    return results


def summarize(rows: Sequence[Comparison], *, hardened: bool) -> dict[str, int]:
    outcomes = [row.hardened_grade if hardened else row.original_grade for row in rows]
    direct_pool = [i for i, row in enumerate(rows) if 2 in row.grade_by_candidate.values()]
    irrelevant_pool = [
        i for i, row in enumerate(rows) if set(row.grade_by_candidate.values()) == {0}
    ]
    empty_pool = [i for i, row in enumerate(rows) if not row.eligible_pool]
    return {
        "cases": len(rows),
        "direct": outcomes.count(2),
        "partial": outcomes.count(1),
        "irrelevant": outcomes.count(0),
        "selected": len(rows) - outcomes.count(None),
        "abstained": outcomes.count(None),
        "irrelevant_only_pools": len(irrelevant_pool),
        "abstained_on_irrelevant_only": sum(outcomes[i] is None for i in irrelevant_pool),
        "directly_relevant_pools": len(direct_pool),
        "abstained_on_directly_relevant": sum(outcomes[i] is None for i in direct_pool),
        "empty_pools": len(empty_pool),
        "abstained_on_empty": sum(outcomes[i] is None for i in empty_pool),
    }


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--output", type=Path, required=True)
    args = parser.parse_args()
    output = args.output.resolve()
    if output.drive.upper() != "D:" or output.exists() or not output.parent.is_dir():
        parser.error("Output must be a new directory inside an existing D: directory")
    ranking = load_fixture()
    challenge = load_challenge()
    splits = {
        "ranking_development": [case for case in ranking.cases if case.partition == "development"],
        "ranking_evaluation_exposed": [
            case for case in ranking.cases if case.partition == "evaluation"
        ],
        "fresh_challenge": list(challenge.cases),
    }
    summary = {}
    records: list[dict[str, object]] = []
    failure_count = 0
    for split, cases in splits.items():
        rows = asyncio.run(compare(cases))
        failures = sum(any(row.violations.values()) for row in rows)
        failure_count += failures
        times = [time for row in rows for time in row.check_ms]
        summary[split] = {
            "original": summarize(rows, hardened=False),
            "hardened": summarize(rows, hardened=True),
            "added_check_ms": {"median": median(times), "p95": percentile95(times)},
            "rows_with_violations": failures,
        }
        records.extend({"split": split, **asdict(row)} for row in rows)
    report = {
        "challenge_digest": CHALLENGE_DIGEST,
        "ranking_digest": sha256(FIXTURE.read_bytes()),
        "code_sha256": {
            path: sha256((FIXTURE.parents[2] / path).read_bytes().replace(b"\r\n", b"\n"))
            for path in (
                "app/ai/evaluate_evidence_adequacy.py",
                "app/ai/evidence_adequacy.py",
                "app/ai/intent.py",
                "app/ai/local_selector.py",
                "app/ai/generation.py",
            )
        },
        "annotation_provenance": challenge.provenance,
        "independent_review": challenge.independent_review,
        "added_check_measurement": "31 warmed guard-only samples per nonempty ranked case",
        "original_assistant_held_out": "outside evaluation",
        "splits": summary,
        "cases": records,
    }
    output.mkdir()
    (output / "results.json").write_text(
        json.dumps(report, ensure_ascii=False, indent=2, allow_nan=False) + "\n", encoding="utf-8"
    )
    write_csv(
        output / "cases.csv",
        [{key: value for key, value in row.items() if key != "check_ms"} for row in records],
    )
    print(f"{len(records)} comparisons, {failure_count} rows with violations. {output}")
    return int(bool(failure_count))


if __name__ == "__main__":
    raise SystemExit(main())
