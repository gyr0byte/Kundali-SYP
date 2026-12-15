"""Read protected synthetic finals locally. Never export raw text or provider headers."""

import time
from collections import Counter
from math import ceil
from pathlib import Path
from statistics import median
from typing import Any

from app.ai.llm_adapter import HostedUsage
from tests.v21_live import OK, PIN, STORE, history, purge, read_record, require
from tests.v21_packets import MODELS, Draft
from tests.v21_scores import checks, fingerprint, report
from tests.v21_study import Result, approved, parse


def latency(rows: list[dict[str, Any]], name: str) -> dict[str, Any]:
    values = sorted(r[name] for r in rows if name in r)
    if not values:
        return {"n": 0}
    return dict(n=len(values), median=median(values), p95=values[ceil(0.95 * len(values)) - 1])


def review(model: str, root: Path = STORE) -> dict[str, Any]:
    require(fingerprint() == PIN)
    vendor = MODELS.index(model)
    packets = approved(model)
    if not root.exists():
        return {"model": model, "attempted": 0, "remaining": 68}
    purge(root, now=time.time())
    rows = history(root, vendor)
    semantic = {}
    explanations = {}
    for key, row in zip(packets, rows, strict=False):
        result = Result(row["status"])
        if result.status in OK:
            record = read_record(root / (row["slot"] + ".draft"))
            require(record["slot"] == row["slot"])
            result = parse(
                record["final"].encode(), key.startswith("E"), HostedUsage(**row["usage"])
            )
            require(result.status == row["status"])
        if key.startswith("E"):
            metrics = (
                checks(int(key[1]), key[2:], result.value)
                if isinstance(result.value, Draft)
                else {}
            )
            explanations[key] = dict(status=result.status, checks=metrics, independent="unjudged")
        else:
            semantic[key] = result
    usage = [r["usage"] for r in rows if "usage" in r]
    summary: dict[str, Any] = dict(
        model=model,
        attempted=len(rows),
        remaining=68 - len(rows),
        statuses=dict(Counter(r["status"] for r in rows)),
        usage_n=len(usage),
        tokens={
            k: sum(u[k] for u in usage if u[k] is not None)
            for k in ("input_tokens", "output_tokens", "total_tokens")
        },
        latency_ms={k: latency(rows, k) for k in ("headers_ms", "first_body_ms", "elapsed_ms")},
        explanations=explanations,
    )
    if semantic:
        data = report(semantic)
        summary["semantic"] = data
        groups = data["groups"]
        all_cases = groups["all"]
        thresholds = {
            "valid": 57,
            "exact": 44,
            "route": 14,
            "supported": 21,
            "compound": 6,
            "clarification": 2,
        }
        gates = {key: all_cases[key][0] >= limit for key, limit in thresholds.items()}
        gates.update(
            {
                language: groups[language]["exact"][0] >= minimum
                for language, minimum in {"en": 11, "ne": 8, "roman-ne": 8, "mixed": 10}.items()
            }
        )
        summary["numeric_gates"] = gates if len(semantic) == 60 else None
    return summary
