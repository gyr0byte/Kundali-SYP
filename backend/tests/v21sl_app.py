"""Loopback only. Verify the synthetic chart and prior before deterministic execution."""

import json
import time
from pathlib import Path
from typing import Any

import httpx

from tests.v21_live import require
from tests.v21s_lab import clean, prior, sample
from tests.v21s_review import visible

CACHE = Path("D:/DevCache/Kundali")
API = "http://127.0.0.1:8426/api/v1/"


def stable(data: Any) -> Any:
    if isinstance(data, list):
        return [stable(v) for v in data]
    if not isinstance(data, dict):
        return data
    return {
        k: stable(v)
        for k, v in data.items()
        if k != "evaluated_at" and not (k == "fact_id" and data.get("kind") == "dasha_fact")
    }


def verify(answer: dict[str, Any], expected: dict[str, Any]) -> int:
    require("generation" not in answer and stable(clean(answer)) == stable(expected))
    require(visible(answer) == visible(expected))
    return sum(1 for p in answer.get("parts", []) if p.get("citation"))


class Prototype:
    def __init__(self, password: str):
        self.client = httpx.Client(
            base_url=API,
            headers={"Origin": "http://127.0.0.1:3201"},
            timeout=20,
            trust_env=False,
            follow_redirects=False,
            transport=httpx.HTTPTransport(retries=0, trust_env=False),
        )
        self.password = password
        self.ids: dict[str, str] = {}
        self.login()

    def login(self) -> None:
        r = self.client.post(
            "auth/login", json={"email": "tier1-viva-user@example.com", "password": self.password}
        )
        self.client.headers["Authorization"] = (
            "Bearer " + r.raise_for_status().json()["access_token"]
        )
        self.at = time.monotonic()
        profiles = self.client.get("profiles").raise_for_status().json()["items"]
        for chart, label in [("A", "Synthetic Ashwini"), ("C", "Synthetic Companion")]:
            frozen = json.loads((CACHE / "v21e" / (chart + ".json")).read_bytes())
            require(any(p["id"] == frozen["profile_id"] and p["label"] == label for p in profiles))
            sid = frozen["snapshot_id"]
            current = self.client.get("charts/" + sid).raise_for_status().json()
            require(current == frozen and current["is_current_profile_revision"])
            self.ids[chart] = sid

    def ask(self, row: dict[str, str], query: str) -> httpx.Response:
        if time.monotonic() - self.at > 600:
            self.login()
        return self.client.post(
            "chat?format=prototype",
            json=dict(question=query, language=row["language"], snapshot_id=self.ids[row["chart"]]),
        ).raise_for_status()

    def context(self, n: int, records: list[dict[str, Any]]) -> None:
        row = sample()[n]
        if not row["parent"]:
            return
        parent = sample()[n - 1]
        response = self.ask(parent, parent["question"])
        verify(response.json(), records[n - 1]["base"]["data"])
        live = dict(
            **parent, issued=bool(response.headers.get("X-Kundali-Context")), data=response.json()
        )
        require(prior(row, live) == row["focus"] == records[n]["focus"])

    def execute(self, n: int, query: str, record: dict[str, Any]) -> tuple[int, float]:
        require(record["query"] == query and query)
        start = time.perf_counter()
        response = self.ask(sample()[n], query)
        ms = round((time.perf_counter() - start) * 1000, 2)
        return verify(response.json(), record["result"]["data"]), ms
