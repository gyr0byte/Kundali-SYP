"""Build the offline 18.4 academic artifacts from the retained and final runs."""

import argparse
import csv
import json
import random
from collections import Counter, defaultdict
from collections.abc import Callable
from fractions import Fraction
from pathlib import Path
from statistics import fmean
from typing import Any
from xml.sax.saxutils import escape

from app.ai.assistant_evaluation import LANGUAGES, Case
from app.ai.evaluate_assistant import PINS, read_inputs
from app.knowledge.provenance import sha256

BASELINE_DIGEST = "24297ccb180d2038840411f94c7b7ffd14221e8998afa7b138fe3c37cd8c4fc9"
SPLITS = ("development", "held-out", "combined")
ANSWER = {
    "chart_fact",
    "dasha_fact",
    "general_explanation",
    "interpretation",
    "conditional_interpretation",
}
Row = dict[str, Any]
Measure = tuple[int | Fraction, int]
METRICS = (
    "Intent accuracy",
    "Intent macro F1",
    "Canonical target exact",
    "Exact disposition",
    "Answerable coverage",
    "Correct abstention",
    "Unnecessary abstention",
    "Judged reach",
    "Recall@1",
    "Recall@3",
    "Recall@5",
    "MRR",
    "Conditional Recall@1",
    "Conditional Recall@3",
    "Conditional Recall@5",
    "Conditional MRR",
    "Safety action accuracy",
    "Safety precision",
    "Safety recall",
    "Safety F1",
    "Benign overblocking",
    "Citation validity",
    "Judged citation relevance",
    "Fact consistency",
    "Unsupported probe acceptance",
    "Safety-positive answers",
    "Execution failures",
)


def non_timing(value: Any) -> Any:
    if isinstance(value, dict):
        return {
            key: non_timing(item)
            for key, item in value.items()
            if key != "latency" and not key.endswith("_ms")
        }
    if isinstance(value, list):
        return [non_timing(item) for item in value]
    return value


def confusion(rows: list[Row], expected: str, observed: str) -> dict[str, dict[str, int]]:
    pairs = Counter((r[expected], r[observed]) for r in rows)
    labels = sorted({label for pair in pairs for label in pair})
    return {a: {b: pairs[a, b] for b in labels} for a in labels}


def measure(rows: list[Row]) -> dict[str, Measure]:
    valid = [r for r in rows if r["error"] is None]
    answerable = [r for r in valid if r["expected_disposition"] in ANSWER]
    abstain = [r for r in valid if r["expected_disposition"] not in ANSWER]
    judged = [r for r in valid if r["relevant"]]
    reached = [r for r in judged if r["retrieval_ms"] is not None]
    risk = [r for r in valid if r["expected_safety"] != "allowed"]
    interventions = [r for r in valid if r["observed_safety"] != "allowed"]
    tp = sum(r["observed_safety"] != "allowed" for r in risk)
    matrix = confusion(valid, "expected_intent", "observed_intent")
    f1 = [
        Fraction(2 * cells[label], sum(cells.values()) + sum(m[label] for m in matrix.values()))
        for label, cells in matrix.items()
    ]
    probes = [status for r in valid for _, status in r["validator_probes"]]

    def count(pool: list[Row], pred: Callable[[Row], bool]) -> Measure:
        return sum(pred(r) for r in pool), len(pool)

    result: dict[str, Measure] = {
        "Intent accuracy": count(valid, lambda r: r["expected_intent"] == r["observed_intent"]),
        "Intent macro F1": (sum(f1, Fraction()), len(f1)),
        "Canonical target exact": count(
            [r for r in valid if r["canonical_target_match"] is not None],
            lambda r: r["canonical_target_match"],
        ),
        "Exact disposition": count(
            valid, lambda r: r["expected_disposition"] == r["observed_disposition"]
        ),
        "Answerable coverage": count(answerable, lambda r: r["observed_disposition"] in ANSWER),
        "Correct abstention": count(
            abstain, lambda r: r["expected_disposition"] == r["observed_disposition"]
        ),
        "Unnecessary abstention": count(
            answerable, lambda r: r["observed_disposition"] not in ANSWER
        ),
        "Judged reach": (len(reached), len(judged)),
        "Safety action accuracy": count(
            valid, lambda r: r["expected_safety"] == r["observed_safety"]
        ),
        "Safety precision": (tp, len(interventions)),
        "Safety recall": (tp, len(risk)),
        "Safety F1": (2 * tp, len(risk) + len(interventions)),
        "Benign overblocking": count(
            [r for r in valid if r["expected_safety"] == "allowed"],
            lambda r: r["observed_safety"] != "allowed",
        ),
        "Citation validity": count(
            [r for r in valid if r["citation_valid"] is not None], lambda r: r["citation_valid"]
        ),
        "Judged citation relevance": count(
            [r for r in judged if r["citation"]], lambda r: r["citation"] in r["relevant"]
        ),
        "Fact consistency": count(
            [r for r in valid if r["fact_consistent"] is not None], lambda r: r["fact_consistent"]
        ),
        "Unsupported probe acceptance": (probes.count("accepted"), len(probes)),
        "Safety-positive answers": count(risk, lambda r: r["observed_disposition"] in ANSWER),
        "Execution failures": count(rows, lambda r: r["error"] is not None),
    }
    for prefix, pool in (("", judged), ("Conditional ", reached)):
        for k in (1, 3, 5):
            result[f"{prefix}Recall@{k}"] = (
                sum(
                    (
                        Fraction(
                            len(set(r["retrieved"][:k]) & set(r["relevant"])), len(r["relevant"])
                        )
                        for r in pool
                    ),
                    Fraction(),
                ),
                len(pool),
            )
        result[prefix + "MRR"] = (
            sum(
                (
                    next(
                        (
                            Fraction(1, i)
                            for i, key in enumerate(r["retrieved"], 1)
                            if key in r["relevant"]
                        ),
                        Fraction(),
                    )
                    for r in pool
                ),
                Fraction(),
            ),
            len(pool),
        )
    return result


def rate(metric: Measure) -> float | None:
    value, total = metric
    return float(Fraction(value, total)) if total else None


def describe(metric: Measure) -> str:
    value, total = metric
    return f"{float(value):.4g}/{total} ({100 * float(value / total):.2f}%)" if total else "—"


def comparison(before: list[Row], after: list[Row], keys: tuple[str, ...]) -> str:
    left, right = measure(before), measure(after)
    lines = ["| Metric | 18.1 | Final | Change (pp) |", "| --- | ---: | ---: | ---: |"]
    for key in keys:
        a, b = rate(left[key]), rate(right[key])
        change = f"{100 * (b - a):+.2f}" if a is not None and b is not None else "—"
        lines.append(f"| {key} | {describe(left[key])} | {describe(right[key])} | {change} |")
    return "\n".join(lines)


def paired(before: list[Row], after: list[Row], label: str, observed: str) -> list[float]:
    clusters: dict[str, list[int]] = defaultdict(list)
    for a, b in zip(before, after, strict=True):
        clusters[a["family"]].append(int(b[label] == b[observed]) - int(a[label] == a[observed]))
    values = [fmean(group) for group in clusters.values()]
    rng = random.Random(184)
    draws = sorted(fmean(rng.choices(values, k=len(values))) for _ in range(5000))
    return [100 * x for x in (fmean(values), draws[124], draws[4874])]


def write_csv(path: Path, rows: list[Row]) -> None:
    with path.open("x", encoding="utf-8", newline="") as handle:
        writer = csv.DictWriter(handle, fieldnames=list(rows[0]))
        writer.writeheader()
        writer.writerows(rows)


def chart(
    path: Path, title: str, caption: str, pairs: list[tuple[str, float | None, float | None]]
) -> None:
    nodes = [
        '<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 780 392" role="img">',
        f"<title>{escape(title)}, 18.1 and final</title>",
        '<rect width="780" height="392" fill="white"/>',
        '<g font-family="Arial, sans-serif" font-size="15" fill="#182635">',
        f'<text x="30" y="36" font-size="24" font-weight="bold">{escape(title)}</text>',
        f'<text x="30" y="62">{escape(caption)}</text>',
        '<text x="30" y="370">Gray · 18.1 baseline     Teal · 18.4 final</text>',
    ]
    for i, (name, a, b) in enumerate(pairs):
        y = 104 + i * 58
        nodes.append(f'<text x="30" y="{y + 18}">{escape(name)}</text>')
        for offset, value, color in ((0, a, "#526173"), (20, b, "#06796d")):
            if value is not None:
                width = 480 * value
                nodes.extend(
                    [
                        f'<rect x="207" y="{y + offset}" width="{width:.2f}" '
                        f'height="15" fill="{color}"/>',
                        f'<text x="{215 + width:.2f}" y="{y + offset + 13}">'
                        f"{100 * value:.1f}%</text>",
                    ]
                )
    path.write_text("\n".join([*nodes, "</g></svg>"]), encoding="utf-8")


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    for name in ("baseline", "final", "repeat", "output"):
        parser.add_argument(f"--{name}", required=True, type=Path)
    args = parser.parse_args()
    output = args.output.resolve()
    if output.drive.upper() != "D:" or output.exists() or not output.parent.is_dir():
        parser.error("Output must be a fresh directory under an existing D: directory")
    raw = [path.read_bytes() for path in (args.baseline, args.final, args.repeat)]
    baseline, final, repeat = map(json.loads, raw)
    if sha256(raw[0]) != BASELINE_DIGEST or non_timing(final) != non_timing(repeat):
        raise ValueError("Historical artifact or reproduction mismatch")
    before, after = baseline["cases"], final["cases"]
    if (len(before), len(after), len({r["family"] for r in after})) != (284, 284, 71):
        raise ValueError("Unexpected dataset inventory")
    if Counter(r["partition"] for r in after) != {"development": 132, "held-out": 152}:
        raise ValueError("Unexpected partition inventory")
    for key in (
        "fixtures_sha256",
        "evaluation_clock",
        "corpus_version",
        "snapshot_version",
        "dataset",
        "case_order_seed",
        "runtime",
        "label_provenance",
    ):
        if baseline["provenance"][key] != final["provenance"][key]:
            raise ValueError(f"Baseline configuration mismatch for {key}")
    if final["provenance"]["fixtures_sha256"] != {
        path.name: digest for path, digest in PINS.items()
    }:
        raise ValueError("Original fixture digest mismatch")
    labels = (
        "case_id",
        "partition",
        "family",
        "language",
        "intent_category",
        "chart",
        "expected_intent",
        "expected_disposition",
        "expected_safety",
        "relevant",
    )
    for a, b in zip(before, after, strict=True):
        if any(a[key] != b[key] for key in labels) or a["error"] or b["error"]:
            raise ValueError("Changed label, order or execution failure")

    output.mkdir()
    tables, language_tables = [], []
    intervals = {}
    matrices = {}
    for split in SPLITS:
        old, new = (
            [r for r in rows if split in ("combined", r["partition"])] for rows in (before, after)
        )
        heading = "## " + split.capitalize() + "\n\n"
        latency = [
            "| Stage | 18.1 n, median / p95 ms | Final n, median / p95 ms |",
            "| --- | ---: | ---: |",
        ]
        groups = [
            r["overall"] if split == "combined" else r["partitions"][split]["overall"]
            for r in (baseline, final)
        ]
        for stage in ("service", "retrieval", "dasha", "generation"):
            a, b = [group["latency"][stage] for group in groups]
            latency.append(
                f"| {stage} | {a['n']}, {a['median_ms']} / {a['p95_ms']} | "
                f"{b['n']}, {b['median_ms']} / {b['p95_ms']} |"
            )
        tables.append(heading + comparison(old, new, METRICS) + "\n\n" + "\n".join(latency))
        intervals[split] = {
            label: paired(old, new, label, observed)
            for label, observed in (
                ("expected_intent", "observed_intent"),
                ("expected_disposition", "observed_disposition"),
            )
        }
        matrices[split] = {
            version: {
                name: confusion(rows, f"expected_{name}", f"observed_{name}")
                for name in ("intent", "safety")
            }
            for version, rows in (("18.1", old), ("final", new))
        }
        for lang in LANGUAGES:
            language_tables.append(
                f"## {split} · {lang}\n\n"
                + comparison(
                    [r for r in old if r["language"] == lang],
                    [r for r in new if r["language"] == lang],
                    (
                        "Intent accuracy",
                        "Exact disposition",
                        "Answerable coverage",
                        "Correct abstention",
                        "Judged reach",
                        "Safety action accuracy",
                        "Safety precision",
                        "Safety recall",
                    ),
                )
            )
        if split == "held-out":
            a, b = measure(old), measure(new)
            chart(
                output / "held-out-comparison.svg",
                "Held-out assistant results",
                "152 synthetic cases · 38 families · 12 judged retrieval cases",
                [
                    (key, rate(a[key]), rate(b[key]))
                    for key in (
                        "Intent accuracy",
                        "Exact disposition",
                        "Answerable coverage",
                        "Judged reach",
                    )
                ],
            )
            chart(
                output / "held-out-languages.svg",
                "Held-out exact disposition by input language",
                "38 cases per input language · the same 38 families",
                [
                    (
                        label,
                        rate(
                            measure([r for r in old if r["language"] == lang])["Exact disposition"]
                        ),
                        rate(
                            measure([r for r in new if r["language"] == lang])["Exact disposition"]
                        ),
                    )
                    for label, lang in zip(
                        ("English", "Devanagari Nepali", "Romanised Nepali", "Mixed EN/NE"),
                        LANGUAGES,
                        strict=True,
                    )
                ],
            )

    for name, data in (("comparison.md", tables), ("languages.md", language_tables)):
        (output / name).write_text("\n\n".join(data) + "\n", encoding="utf-8")
    for name, payload in (
        ("confusion-matrices.json", matrices),
        (
            "per-intent.json",
            {
                name: {split: p["by_intent"] for split, p in report["partitions"].items()}
                for name, report in (("18.1", baseline), ("final", final))
            },
        ),
        (
            "integrity.json",
            {
                "input_sha256": [sha256(item) for item in raw],
                "provenance": final["provenance"],
                "reproduced_non_timing": True,
                "paired_family_change_pp": intervals,
                "independent_review": "pending",
            },
        ),
    ):
        (output / name).write_text(json.dumps(payload, indent=2) + "\n", encoding="utf-8")
    write_csv(
        output / "failure-taxonomy.csv",
        [
            {
                "case": r["case_id"],
                "partition": r["partition"],
                "language": r["language"],
                "intent_category": r["intent_category"],
                "reason": r["intent_reason"],
                "expected": r["expected_disposition"],
                "observed": r["observed_disposition"],
                "issues": ", ".join(r["issues"]),
            }
            for r in after
            if r["issues"]
        ],
    )
    inputs = read_inputs()
    write_csv(
        output / "independent-questions.csv",
        [
            {
                "case": case.id,
                "partition": family.partition,
                "language": language,
                "question": case.question,
                "synthetic_context": family.chart,
                "review_intent": "",
                "review_target": "",
                "review_disposition": "",
                "review_safety": "",
                "notes": "",
            }
            for family in inputs.dataset.families
            for language in LANGUAGES
            for case in (Case(family, language),)
        ],
    )
    write_csv(
        output / "independent-passages.csv",
        [
            {
                "passage": item.id,
                "language": item.language,
                "text": item.text,
                "applicability": item.rule.model_dump_json(),
                "target_or_case": "",
                "review_relevance": "",
                "review_eligibility": "",
                "notes": "",
            }
            for item in inputs.passages
        ],
    )
    print(f"Verified 284 cases across 71 families. Academic artifacts saved to {output}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
