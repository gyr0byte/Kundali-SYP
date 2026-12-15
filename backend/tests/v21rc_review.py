"""Private Stage C terminal. Run only after the operator ends inference."""

import secrets
import time
from collections import Counter
from pathlib import Path
from typing import Any

from tests.v21_live import END, read_record, require, seal
from tests.v21r_expiry import sweep
from tests.v21r_live import purge
from tests.v21r_review import records
from tests.v21rc import STORE, questions, score


def save(path: Path, data: dict[str, Any]) -> None:
    if not path.exists():
        seal(path, data)
    require(read_record(path) == data)


def judgments(root: Path, rows: list[dict[str, Any]]) -> dict[str, dict[str, Any]]:
    result = {}
    for row in rows:
        path = root / (row["slot"] + ".judgment")
        if not path.exists():
            continue
        entry = read_record(path)
        require(row["status"] == "valid" and entry["receipt"] == row["receipt"])
        require(entry["choice"] in ("yes", "no", "skipped"))
        require(entry["role"] in ("owner", "bilingual") and type(entry["exposed"]) is bool)
        result[row["slot"]] = entry
    return result


def summarize(rows: list[dict[str, Any]], votes: dict[str, dict[str, Any]]) -> dict[str, Any]:
    totals: dict[str, Any] = {}
    for vendor in (0, 1):
        seen = set()
        for row in rows:
            if row["vendor"] != vendor:
                continue
            name = row["name"]
            group = f"{vendor}-" + ("retry" if name in seen else "first")
            seen.add(name)
            counts = totals.setdefault(group, Counter())
            counts["attempted"] += 1
            counts[row["status"]] += 1
            if row["status"] != "valid":
                continue
            vote = votes.get(row["slot"])
            counts[vote["choice"] if vote else "unjudged"] += 1
            independent = bool(
                vote
                and vote["role"] == "bilingual"
                and not vote["exposed"]
                and vote["choice"] != "skipped"
            )
            counts["independent"] += int(independent)
            if "proposal" not in row:
                counts["expired"] += 1
                continue
            metrics = score(name, row["proposal"], owned=True, evidence=True)
            for metric, value in metrics.items():
                if value is not None:
                    counts[metric] += int(value)
            if name in ("R02", "R05"):
                counts["explicit_hits"] += int(bool(metrics["explicit_depth_preserved"]))
            if independent and vote and vote["choice"] == "yes" and metrics["request_fidelity"]:
                counts["joint"] += 1
    return {k: dict(v) for k, v in totals.items()}


def ask(prompt: str, options: tuple[str, ...]) -> str:
    while True:
        answer = input(prompt).strip().lower()
        if answer in options:
            return answer


def review(root: Path = STORE) -> None:
    sweep(root, time.time())
    final = root / "review.aggregate"
    if final.exists():
        read_record(final)
        purge(root, complete=True)
        print("Already finalized.")
        return
    rows = records(root, stage_c=True)
    require(rows and len(rows) == len(list(root.glob("*.result"))))
    votes = judgments(root, rows)
    pending = [r for r in rows if "proposal" in r and r["slot"] not in votes]
    secrets.SystemRandom().shuffle(pending)
    text = questions()
    if pending:
        role = ask(
            "Role [owner/bilingual independent reviewer, enter owner or bilingual] ",
            ("owner", "bilingual"),
        )
        exposed = (
            ask("Previously saw answer keys, provider mappings or results? [y/n] ", ("y", "n"))
            == "y"
        )
    print("Judge requested meaning, action, scope, subjects, time, order and explicit depth.")
    print("Terms describe subjects or properties. Ignore unsolicited length defaults only.")
    print("Mark material omissions or inventions no. Skip records an unjudged item.")
    for row in pending:
        deadline = min(row["utc"] + 604800, END + 6 * 86400 - 60)
        if time.time() >= deadline:
            continue
        print(text[row["name"]], row["proposal"], sep="\n")
        choice = ask("Meaning preserved? [y/n/s skip/q pause] ", ("y", "n", "s", "q"))
        if choice == "q":
            sweep(root, time.time())
            print("Paused. Saved decisions verified.")
            return
        if time.time() >= deadline:
            continue
        entry = dict(
            receipt=row["receipt"],
            role=role,
            exposed=exposed,
            choice={"y": "yes", "n": "no", "s": "skipped"}[choice],
        )
        save(root / (row["slot"] + ".judgment"), entry)
        print("Decision saved and verified.")
    sweep(root, time.time())
    rows = records(root, stage_c=True)
    votes = judgments(root, rows)
    require(all(r["slot"] in votes for r in rows if "proposal" in r))
    totals = summarize(rows, votes)
    require(sum(c["attempted"] for c in totals.values()) == len(rows))
    require(
        sum(c.get(k, 0) for c in totals.values() for k in ("yes", "no", "skipped")) == len(votes)
    )
    require(totals == summarize(records(root, stage_c=True), judgments(root, rows)))
    save(final, totals)
    purge(root, complete=True)
    require(not list(root.glob("*.draft")))
    print("Verified recorded decisions and aggregate. Drafts removed.", len(votes))


if __name__ == "__main__":
    review()
