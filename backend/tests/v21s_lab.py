"""Offline synthetic replay. No hosted transport. Authenticated prototype loopback only."""

import csv
import json
import sys
import time
from datetime import UTC, datetime
from hashlib import sha256
from pathlib import Path
from typing import Any

import httpx

from tests.v21s import fallback, hybrid, ideal, packet

ROOT = Path(__file__).resolve().parents[2]
SAMPLE = ROOT / "docs/architecture/assistant-v21s/sample.tsv"


def sample() -> list[dict[str, str]]:
    with SAMPLE.open(encoding="utf8") as f:
        return list(csv.DictReader(f, delimiter="\t"))


def wires() -> dict[str, bytes]:
    return {r["id"]: packet(r["question"], r["focus"] or None) for r in sample()}


def hashes() -> dict[str, str]:
    return {k: sha256(v).hexdigest() for k, v in wires().items()}


def prior(r: dict[str, str], previous: dict[str, Any]) -> str | None:
    if not r["parent"]:
        return None
    if not (
        previous["issued"]
        and previous["id"] == r["parent"]
        and previous["chart"] == r["chart"]
        and previous["language"] == r["language"]
    ):
        return None
    parts = previous["data"].get("parts", [])
    if len(parts) != 1 or previous["data"].get("outcome") != "answered":
        return None
    target = parts[0]["claim"]["target"]
    if target["topic"] not in ("planet_in_sign", "planet_in_house"):
        return None
    return r["focus"] if r["focus"] == target["planet"] else None


def clean(x: Any) -> Any:
    if isinstance(x, dict):
        return {
            k: clean(v)
            for k, v in x.items()
            if k
            not in {"nonce", "snapshot_id", "profile_id", "owner_id", "chart_id", "context_token"}
        }
    if isinstance(x, list):
        return [clean(v) for v in x]
    return x


def run(directory: Path) -> None:
    if directory.resolve().drive.upper() != "D:":
        raise ValueError("D: required")
    client = httpx.Client(
        base_url="http://127.0.0.1:8426/api/v1/",
        headers={"Origin": "http://127.0.0.1:3201"},
        trust_env=False,
        timeout=35,
        follow_redirects=False,
    )
    login = client.post(
        "auth/login",
        json=dict(email="tier1-viva-user@example.com", password=sys.stdin.readline().strip()),
    ).raise_for_status()
    client.headers["Authorization"] = "Bearer " + login.json()["access_token"]
    charts = {}
    for profile in client.get("profiles").raise_for_status().json()["items"]:
        if profile["label"] in ("Synthetic Ashwini", "Synthetic Companion"):
            snapshots = (
                client.get("charts", params={"profile_id": profile["id"]}).raise_for_status().json()
            )
            charts[profile["label"].split()[1][0]] = next(
                x["snapshot_id"]
                for x in snapshots["items"]
                if x["is_current_profile_revision"] and x["profile_id"] == profile["id"]
            )
    if set(charts) != {"A", "C"}:
        raise ValueError
    count = 0

    def ask(
        row: dict[str, str], question: str, context: str | None
    ) -> tuple[dict[str, Any], str | None]:
        nonlocal count
        if count and count % 10 == 0:
            time.sleep(61)
        count += 1
        payload = dict(
            language=row["language"], question=question, snapshot_id=charts[row["chart"]]
        )
        if context:
            payload["context_token"] = context
        stamp = datetime.now(UTC).isoformat()
        start = time.monotonic()
        response = client.post("chat?format=prototype", json=payload).raise_for_status()
        ms = round((time.monotonic() - start) * 1000, 2)
        data = response.json()
        if "generation" in data:
            raise ValueError
        token = response.headers.get("X-Kundali-Context")
        return dict(
            id=row["id"],
            language=row["language"],
            chart=row["chart"],
            ms=ms,
            at=stamp,
            issued=bool(token),
            data=clean(data),
        ), token

    previous: dict[str, Any] = {}
    token = None
    with (directory / "fresh.jsonl").open("x", encoding="utf8") as log:
        for row in sample():
            focus = prior(row, previous)
            base, token = ask(row, row["question"], token if focus else None)
            result = None
            query = ""
            mode = "keep"
            if fallback(row["question"], base["data"]):
                try:
                    route = hybrid(row["question"], base["data"], ideal(row["code"]), focus)
                    mode, query = route.mode, route.query
                except ValueError:
                    mode = "blocked"
                if query:
                    result, _ = ask(row, query, None)
            record = dict(base=base, mode=mode, query=query, result=result, focus=focus)
            print(json.dumps(record, ensure_ascii=False), file=log, flush=True)
            print(
                row["id"],
                base["data"].get("outcome", base["data"].get("kind")),
                mode,
                (result or base)["data"].get("outcome", (result or base)["data"].get("kind")),
                flush=True,
            )
            previous = base
    client.close()


if __name__ == "__main__":
    if len(sys.argv) == 1:
        print(json.dumps(hashes(), indent=2))
    elif len(sys.argv) == 3 and sys.argv[1] == "--local":
        run(Path(sys.argv[2]))
    else:
        raise SystemExit("Use --local D:/... for synthetic loopback evaluation only.")
