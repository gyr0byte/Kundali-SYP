"""Reconcile a completed one-use ledger. Print only nonidentifying measurements."""

import csv
import math
from statistics import median
from typing import Any

from tests.v21_live import read_record, require
from tests.v21s_lab import SAMPLE, hashes
from tests.v21s_review import RESERVATION
from tests.v21sl_custody import BUDGET, SLOTS, STORE


def summarize(rows: list[dict[str, Any]]) -> dict[str, Any]:
    require([x["slot"] for x in rows] == SLOTS)
    with SAMPLE.with_name("results.tsv").open(encoding="utf8") as f:
        baseline = {r["id"]: r for r in csv.DictReader(f, delimiter="\t")}
    original = {k for k, v in baseline.items() if v["base_full"] == "True"}
    ceiling = {k for k, v in baseline.items() if v["ideal_full"] == "True"}
    require(len(original) == 5 and len(ceiling) == 19 and original.isdisjoint(SLOTS))
    gains = set()
    for row in rows:
        k = row["slot"]
        require(row["input"] + row["output"] == row["total"] <= RESERVATION)
        if row["executed"]:
            require(baseline[k]["compiled"] != "-")
            if k in ceiling:
                gains.add(k)
    latency = sorted(r["host_ms"] for r in rows)
    return dict(
        baseline=len(original),
        ideal=len(ceiling),
        complete=len(original | gains),
        substantive=len(gains - {"05", "16", "22"}),
        semantic=sum(r["semantic"] for r in rows),
        executed=sum(r["executed"] for r in rows),
        cited=sum(r["citations"] for r in rows),
        prompts=sum(r["executed"] and r["mode"] == "clarify" for r in rows),
        reserved=BUDGET,
        input=sum(r["input"] for r in rows),
        output=sum(r["output"] for r in rows),
        median=median(latency),
        p95=latency[math.ceil(0.95 * len(rows)) - 1],
    )


if __name__ == "__main__":
    closed = read_record(STORE / "closed")
    require(not (STORE / "stop").exists() and not list(STORE.glob("*.sealed")))
    rows = []
    previous = 0.0
    for i, key in enumerate(SLOTS, 1):
        reservation = read_record(STORE / (key + ".reserved"))
        row = read_record(STORE / (key + ".result"))
        require(reservation["slot"] == row["slot"] == key and reservation["ordinal"] == i)
        require(reservation["tokens"] == RESERVATION and reservation["sha256"] == hashes()[key])
        require(reservation["at"] - previous >= 61)
        previous = reservation["at"]
        rows.append(row)
    metrics = summarize(rows)
    require(closed == dict(count=19, reserved=BUDGET, used=metrics["input"] + metrics["output"]))
    for row in rows:
        print({k: v for k, v in row.items() if k != "digest"})
    print(metrics)
