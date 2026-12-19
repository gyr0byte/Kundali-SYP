"""Single, pinned T.2-L run inside an isolated instance of the real academic API."""

import json
import logging
import os
import secrets
import sys
import time
from datetime import UTC, datetime
from hashlib import sha256
from pathlib import Path
from typing import Any

import httpx
from fastapi import FastAPI
from fastapi.testclient import TestClient
from sqlalchemy import URL

from app.ai.hosted_selector import adapt_selector
from app.ai.hosted_transport import _text
from app.ai.validator import decode_response
from app.core.config import Settings, set_settings
from app.main import create_app
from app.recovery.journal import dpapi
from tests.v21_live import ROOT, credential, read_record, require, seal
from tests.v21sl import send
from tests.v21sl_app import stable
from tests.v21sl_custody import hold, watchdog
from tests.v21t2 import CASES, FrozenBatch, mock_exchange, packets

DEMO = Path("D:/DevCache/Kundali/academic-demo-v21t2")
ORIGIN = "http://127.0.0.1:3201"
VAULT = ROOT / "v21t2l"
PERIODS = {
    "MD": ("Ketu", "2023-06-18T08:21:29.175840+00:00", "2030-06-18T02:21:29.175840+00:00"),
    "AD": ("Rahu", "2026-05-18T15:51:29.175840+00:00", "2027-06-06T04:09:29.175840+00:00"),
    "PD": ("Mercury", "2026-11-04T01:05:26.175840+00:00", "2026-12-28T09:01:59.175840+00:00"),
}


def local(name: str) -> str:
    path = DEMO / (name + ".dpapi")
    require(path.resolve(strict=True) == path)
    return dpapi(bytes.fromhex(path.read_text()), protect=False).decode("utf-16le")


def setup() -> TestClient:
    pid = (DEMO / "cluster/postmaster.pid").read_text().splitlines()
    require(Path(pid[1]).resolve() == DEMO / "cluster" and pid[3:6] == ["56607", "", "127.0.0.1"])
    private = json.loads(local("secrets"))

    def dsn(role: str, field: str) -> str:
        return URL.create(
            "postgresql+psycopg",
            username="kundali_dev_" + role,
            password=private[field],
            host="127.0.0.1",
            port=56607,
            database="kundali_tier1_unified",
        ).render_as_string(hide_password=False)

    settings = Settings(
        ENVIRONMENT="dev",
        DATABASE_URL=dsn("app", "runtime"),
        KUNDALI_EDITORIAL_DATABASE_URL=dsn("editorial", "editorial"),
        TIER1_ACADEMIC_DEMO_DATABASE=f"kundali_tier1_unified:{private['oid']}",
        KUNDALI_DB_CA_FILE=str(DEMO / "ca.crt"),
        JWT_SECRET=secrets.token_urlsafe(48),
        ENCRYPTION_KEY=private["fernet"],
        KUNDALI_FRONTEND_ORIGIN=ORIGIN,
        ASSISTANT_PROTOTYPE_ENABLED=True,
        ASSISTANT_SEMANTIC_FALLBACK_ENABLED=True,
    )
    set_settings(settings)
    return TestClient(
        create_app(settings),
        base_url="http://127.0.0.1:8426/api/v1/",
        headers={"origin": ORIGIN},
        client=("127.0.0.1", 50123),
        follow_redirects=False,
    )


def login(client: TestClient) -> None:
    res = client.post(
        "auth/login", json={"email": "conversation-lab@example.com", "password": local("student")}
    )
    client.headers["Authorization"] = "Bearer " + res.raise_for_status().json()["access_token"]


def schedule(client: TestClient, sid: str) -> None:
    data = (
        client.get(f"charts/{sid}/dasha", params={"as_of": datetime.now(UTC).isoformat()})
        .raise_for_status()
        .json()
    )
    require(
        {
            p["level"]: (p["lord"], p["start_utc"], p["end_utc_exclusive"])
            for p in data["lookup"]["periods"].values()
        }
        == PERIODS
    )


def mock(req: httpx.Request) -> httpx.Response:
    data = json.loads(mock_exchange(req.content))
    data["usage"] = {"prompt_tokens": 250, "completion_tokens": 30, "total_tokens": 280}
    return httpx.Response(200, json=data)


class Batch:
    def __init__(self, live: bool, head: str, checked: int):
        self.live = live
        self.head = head
        self.checked = checked
        self.bodies = packets()
        self.guard = FrozenBatch(self.exchange)
        self.last = 0.0
        self.count = 0
        self.slot = 0
        self.metrics: dict[str, Any] = {}
        self.failed = False
        self.start = time.monotonic()
        self.deadline = self.start + 1800
        self.key = ""
        self.root = VAULT / ("live" if live else "offline")
        self.root.mkdir(exist_ok=not live)
        require(self.root.resolve() == self.root)
        if live:
            seal(self.root / "run", dict(commit=head, checked=checked, start=time.time()))

    def write(self, suffix: str, values: dict[str, Any]) -> None:
        if self.live:
            path = self.root / f"{self.slot:02}.{suffix}"
            seal(path, values)
            require(read_record(path) == values)

    def __call__(self, packet: bytes) -> bytes:
        self.failed = True
        require(self.slot in self.bodies and not self.metrics and self.bodies[self.slot] == packet)
        content = self.guard(packet)
        self.metrics["choice"] = json.loads(content)["choice"]
        self.failed = False
        return content

    def exchange(self, body: bytes) -> bytes:
        require(self.count < 13 and self.slot == list(self.bodies)[self.count])
        require(time.monotonic() < self.deadline - 35 and len(body) < 1500)
        if self.live:
            require(time.monotonic() - self.last >= 65 and 0 <= time.time() - self.checked < 7200)
            require(read_record(self.root / "run")["commit"] == self.head)
        self.write("reserved", dict(digest=sha256(body).hexdigest(), tokens=4096, utc=time.time()))
        self.count += 1
        if self.live and not self.key:
            self.key = credential(1)
        transport = (
            httpx.HTTPTransport(retries=0, trust_env=False)
            if self.live
            else httpx.MockTransport(mock)
        )

        def limits(response: httpx.Response) -> None:
            for name, needed in (("limit-tokens", 4096), ("remaining-requests", 13 - self.count)):
                value = response.headers.get("x-ratelimit-" + name)
                if value is not None:
                    require(value.isascii() and value.isdigit() and int(value) >= needed)
            self.metrics["status"] = response.status_code

        with httpx.Client(
            transport=transport,
            timeout=25,
            trust_env=False,
            follow_redirects=False,
            event_hooks={"response": [limits]},
        ) as client:
            start = time.perf_counter()
            try:
                raw, status, ms = send(client, body, self.key or "mock")
            except Exception as error:
                self.metrics.update(
                    transport_error=type(error).__name__,
                    host_ms=round((time.perf_counter() - start) * 1000, 2),
                )
                raise
        self.last = time.monotonic()
        self.metrics.update(status=status, host_ms=ms)
        require(status == 200)

        def inspect(data: bytes) -> bytes:
            _, obj = decode_response(data)
            try:
                _, usage = _text(obj, True)
            except Exception as error:
                self.metrics["envelope_error"] = type(error).__name__
                raise
            a, b, c = usage.input_tokens, usage.output_tokens, usage.total_tokens
            if (
                a is None
                or b is None
                or c is None
                or not (0 < a and 0 < b <= 128 and a + b == c <= 4096)
            ):
                raise ValueError("usage")
            self.metrics.update(prompt=a, completion=b, total=c)
            return data

        result: bytes = hold(self.root, raw, inspect)
        return result


def run(batch: Batch, client: TestClient) -> None:
    cases = json.loads(CASES.read_bytes())
    sid = json.loads((DEMO / "ids").read_text())["exact"]
    mock_bytes = (DEMO / "after.txt").read_bytes()
    require(
        sha256(mock_bytes).hexdigest()
        == "cdc90c68c021b4d84780c58da35404d1bc079f4711ff01e4ebf0c6eebc1c4622"
    )
    require(
        sha256((DEMO / "before.txt").read_bytes()).hexdigest()
        == "ccb75f8bbcefc1ebf068ae9a662799c594e52ec4eff76213a329ec1dbf037ab2"
    )
    reference = [json.loads(line) for line in mock_bytes.splitlines()]
    login(client)
    logged = time.monotonic()
    snapshot = client.get("charts/" + sid).raise_for_status().json()
    require(snapshot["is_current_profile_revision"] and snapshot["time_certainty"] == "exact")
    require(snapshot["chart"] == json.loads((DEMO / "exact.json").read_bytes())["chart"])
    facts = {p["planet"]: p for p in snapshot["chart"]["facts"] if "planet" in p}
    schedule(client, sid)
    require(len(reference) == len(cases) == 24)
    for (lang, q, _, target), (text, a) in zip(cases, reference, strict=True):
        require(q == text and lang == a["language"])
        if a["outcome"] != "answered":
            require(target.startswith(("stop", "clarify", "knowledge")))
            continue
        if ".dates." in target:
            require(all(v in a["answer"] for v in PERIODS[target.split(".")[0]]))
        else:
            for code, p in zip(target.split("+"), a["parts"], strict=True):
                subject, field, value = code.split(".")
                t = p["claim"]["target"]
                require(p["reviewable_claim"] and p["snapshot"]["snapshot_id"] == sid)
                if field == "lord":
                    require(t["level"] == subject and t[field] == value == PERIODS[subject][0])
                else:
                    require(
                        t.get("planet", t.get("body")) == subject
                        and str(t[field]) == value == str(facts[subject][field])
                    )
    print("Verified snapshot, schedule and frozen targets", flush=True)
    assert isinstance(client.app, FastAPI)
    client.app.state.semantic_selector = adapt_selector(batch)
    tokens: dict[int, str | None] = {}
    sent: list[float] = []
    for i, (lang, q, parent, target) in enumerate(cases, 1):
        batch.slot = i
        batch.metrics = {}
        if i in batch.bodies and batch.live and batch.last:
            time.sleep(max(0, 65.1 + batch.last - time.monotonic()))
        if len(sent) >= 10:
            time.sleep(max(0, 61 + sent[-10] - time.monotonic()))
        if time.monotonic() - logged > 600:
            require(not parent)
            login(client)
            logged = time.monotonic()
        if i in batch.bodies:
            schedule(client, sid)
        require(not parent or tokens[parent])
        started = time.monotonic()
        r = client.post(
            "chat?format=prototype",
            json=dict(question=q, language=lang, snapshot_id=sid, context_token=tokens.get(parent)),
        ).raise_for_status()
        sent.append(time.monotonic())
        elapsed = round((sent[-1] - started) * 1000, 2)
        require(not batch.failed and bool(batch.metrics) == (i in batch.bodies))
        tokens[i] = r.headers.get("X-Kundali-Context")
        answer = r.json()
        expected = reference[i - 1][1]
        choice = batch.metrics.get("choice")
        match = not choice or choice == target.split(".")[1]
        same = stable(answer) == stable(expected)
        if match:
            require(same)
        elif choice in ("abstain", "clarify"):
            require(answer["outcome"] in ("unavailable", "fallback") and not tokens[i])
        else:
            # A wrong action must still be supported for the same verified level.
            level = target.split(".")[0]
            require(answer["outcome"] == "answered" and level in PERIODS)
            if choice == "dates":
                require(all(v in answer["answer"] for v in PERIODS[level]))
            else:
                part = answer["parts"][0]
                t = part["claim"]["target"]
                require(
                    part["reviewable_claim"]
                    and t["level"] == level
                    and t["lord"] == PERIODS[level][0]
                )
        row = dict(
            i=i,
            **batch.metrics,
            app_ms=elapsed,
            semantic=match,
            exact=same,
            complete=same and answer["outcome"] == "answered" and i not in (15, 16),
            outcome=answer["outcome"],
        )
        batch.write("result", row)
        print(json.dumps(row), flush=True)
    require(batch.count == 13 and not batch.failed)
    batch.write("closed", dict(count=batch.count, seconds=round(time.monotonic() - batch.start, 2)))


def main() -> None:
    logging.disable(logging.CRITICAL)
    mode, head, checked = sys.argv[1:]
    require(mode in ("offline", "live") and os.environ.pop("T2_GATE", None) == head)
    if mode == "live":
        require(
            0 <= time.time() - int(checked) < 5400
            and read_record(VAULT / "ready")["commit"] == head
        )
    timer = watchdog(1800)
    batch = Batch(mode == "live", head, int(checked))
    try:
        with setup() as client:
            run(batch, client)
        if (
            not batch.live
            and head != "6f3d19d0bfcc32ea56f5dd0c94917974334155e0"
            and not (VAULT / "ready").exists()
        ):
            seal(VAULT / "ready", dict(commit=head))
    except BaseException as error:
        batch.write("stop", dict(count=batch.count, reason=type(error).__name__, **batch.metrics))
        print("Stopped", batch.slot, batch.count, type(error).__name__, batch.metrics, flush=True)
        raise
    finally:
        timer.cancel()


if __name__ == "__main__":
    try:
        main()
    except BaseException as exc:
        import traceback

        print(
            [(Path(f.filename).name, f.lineno) for f in traceback.extract_tb(exc.__traceback__)][
                -5:
            ]
        )
        sys.exit(1)
