"""One signed V2.1S.1-L batch. Synthetic local replay, no serving or DB access."""

import json
import logging
import os
import sys
import tempfile
import time
from collections.abc import Iterator
from contextlib import contextmanager
from dataclasses import asdict, replace
from hashlib import sha256
from pathlib import Path
from types import SimpleNamespace
from typing import Any

import httpx
import pytest

from app.ai.hosted_transport import _text
from app.ai.validator import decode_response
from tests import conftest
from tests import v21s as old
from tests.unit import test_v21s1 as lab
from tests.unit.test_chart_tools import ask
from tests.v21_live import credential, read_record, require, seal
from tests.v21h_packets import MODEL
from tests.v21s1 import Dasha, Natal, Target, aliases, authorize, packet, parse, refusal, steps
from tests.v21s1_lab import CASES, Case, ideal, manifest, prepared, score
from tests.v21s_review import RESERVATION
from tests.v21sl import URL, send
from tests.v21sl_custody import LIFETIME, Ledger, crash_check, hold, watchdog
from tests.v21sl_custody import STORE as PREVIOUS

STORE = PREVIOUS.parent / "v21s1l"
READY = STORE.parent / "v21s1l-rehearsal.dpapi"
PIN = "e4bad2852fbe76072854bcc8d93b698c4a5673eae0630072a31666627575f5d1"
BUDGET = 144576


@contextmanager
def synthetic() -> Iterator[SimpleNamespace]:
    # Same in-process synthetic client, mocked auth, retrieval and persistence as the freeze.
    with tempfile.TemporaryDirectory(dir=STORE.parent) as temp, pytest.MonkeyPatch.context() as mp:
        settings = getattr(conftest.test_settings, "__wrapped__")()
        run = getattr(lab.run, "__wrapped__")(Path(temp), settings, mp)
        try:
            mock = getattr(lab.synthetic, "__wrapped__")(run, Path(temp), mp, settings)
            yield getattr(lab.chart, "__wrapped__")(mock)
        finally:
            run.client.close()


def check(chart: SimpleNamespace) -> dict[str, bytes]:
    require(__debug__ and MODEL == "openai/gpt-oss-120b" and RESERVATION * 24 == BUDGET)
    bodies = dict(prepared(tuple(lab.parent_focus(chart, c) for c in CASES)))
    digests = {k: sha256(v).hexdigest() for k, v in bodies.items()}
    require(len(bodies) == 24 and all(len(b) + 2176 <= 5000 for b in bodies.values()))
    require(sha256(json.dumps(digests, separators=(",", ":")).encode()).hexdigest() == PIN)
    return bodies


class Book(Ledger):
    def __init__(self, root: Path, commit: str, checked: int):
        # Initialize the inherited exclusive ledger with the paired manifest pin.
        self.slots = manifest()
        super().__init__(root, commit, checked)

    def write(self, name: str, record: dict[str, Any]) -> None:
        if name == "started":
            record["pin"] = PIN
        super().write(name, record)

    def reserve(self, key: str, body: bytes) -> None:
        self.guard()
        require(not self.pending and self.count < 24 and list(self.slots)[self.count] == key)
        require(not self.count or time.monotonic() - self.last >= 61)
        require(
            (self.count + 1) * RESERVATION <= BUDGET and sha256(body).hexdigest() == self.slots[key]
        )
        self.write(
            key + ".reserved",
            dict(
                at=time.time(),
                slot=key,
                sha256=self.slots[key],
                tokens=RESERVATION,
                ordinal=self.count + 1,
            ),
        )
        self.count += 1
        self.pending = True

    def finish(self, key: str, metrics: dict[str, Any]) -> None:
        self.guard()
        require(self.pending and list(self.slots)[self.count - 1] == key)
        self.write(key + ".result", dict(slot=key, **metrics))
        self.pending = False
        self.last = time.monotonic()


def envelope(raw: bytes) -> tuple[bytes, dict[str, Any]]:
    _, obj = decode_response(raw)
    require(
        isinstance(obj, dict)
        and obj.get("model") == MODEL
        and not {"billing", "cost", "error"} & obj.keys()
    )
    content, usage = _text(obj, True)
    assert isinstance(obj, dict)
    msg = obj["choices"][0]["message"]
    require(
        msg["role"] == "assistant" and not msg.get("reasoning") and not msg.get("function_call")
    )
    i, o, t = usage.input_tokens, usage.output_tokens, usage.total_tokens
    require(i and o and 0 < i <= 5000 and 0 < o <= 1024 and t == i + o)
    return content, dict(input=i, output=o, total=t)


def evaluate(chart: SimpleNamespace, c: Case, arm: bool, focus: Any, raw: bytes) -> dict[str, Any]:
    content, metrics = envelope(raw)
    plan = parse(content, arm)
    # Authorize first, without reading expected steps. Identical alias pass in the control.
    control = replace(c, question=aliases(old.norm(c.question).rstrip("?.।!")))
    verified: tuple[Target, ...] | None = None
    citations = 0
    try:
        ops = authorize(control.question, plan, focus)
    except ValueError:
        ops = ()
    if ops == ("decline",):
        try:
            message = refusal(c.question, c.locale)
        except ValueError:
            message = ""
        if message:
            require(
                ("हालको दशाबारे मात्र" if c.locale == "ne" else "another person’s account") in message
            )
            verified = ops
    elif ops:
        query = " and ".join(old.compile_step(s, focus).rstrip("?") for s in steps(plan))
        data = ask(chart, query, c.locale)
        lab.verify(chart, data, ops, c.locale)
        citations = sum(bool(p.get("citation")) for p in data["parts"]) if "parts" in data else 0
        verified = ops
    require(not chart.calls)
    native = score(c, content, arm, focus, verified)
    shared = score(control, content, arm, focus, verified)
    require(not native.compiled or shared.compiled)
    require(not ops or shared.compiled or ops == ("decline",))
    metrics.update(
        asdict(native),
        control=shared.compiled,
        grounded=shared.complete,
        executed=bool(verified),
        citations=citations,
        length=len(plan.steps),
    )
    item = plan.steps[0]
    expected = old.Plan.model_validate_json(old.ideal(c.code)).steps[0]
    if focus:
        metrics["prior"] = isinstance(item, (old.Step, Natal)) and item.subject == "prior"
    if expected.action in ("active", "end", "clarify"):
        metrics["action"] = (
            item.operation if isinstance(item, Dasha) else getattr(item, "action", None)
        ) == expected.action
        metrics["level"] = (
            item.level == ("missing" if expected.field == "level" else expected.field)
            if isinstance(item, Dasha)
            else getattr(item, "field", None) == expected.field
        )
        if arm:
            metrics["time"] = isinstance(item, Dasha) and item.temporal == (
                "current" if c.now else "unspecified"
            )
    return metrics


def reconcile(root: Path, commit: str) -> list[dict[str, Any]]:
    marker = read_record(root / "started")
    require(marker["commit"] == commit and marker["pin"] == PIN)
    slots = manifest()
    require(
        {p.name for p in root.iterdir()}
        == {"started", "closed"}
        | {k + suffix for k in slots for suffix in (".reserved", ".result")}
    )
    rows = []
    last = 0.0
    for i, (key, digest) in enumerate(slots.items(), 1):
        r = read_record(root / (key + ".reserved"))
        require(
            r["slot"] == key
            and r["sha256"] == digest
            and r["ordinal"] == i
            and r["tokens"] == RESERVATION
            and r["at"] >= last
        )
        last = r["at"]
        m = read_record(root / (key + ".result"))
        require(m["slot"] == key and m["input"] + m["output"] == m["total"] <= RESERVATION)
        rows.append(m)
    require(
        read_record(root / "closed")
        == dict(count=24, reserved=BUDGET, used=sum(m["total"] for m in rows))
    )
    return rows


def batch(chart: SimpleNamespace, book: Book, bodies: dict[str, bytes], live: bool) -> None:
    def echo(req: httpx.Request) -> httpx.Response:
        require(str(req.url) == URL and req.content == bodies[slot])
        return httpx.Response(
            200,
            json=dict(
                model=MODEL,
                choices=[
                    dict(
                        finish_reason="stop",
                        message=dict(role="assistant", content=ideal(case, arm).decode()),
                    )
                ],
                usage=dict(prompt_tokens=5000, completion_tokens=1024, total_tokens=6024),
            ),
        )

    status = 0
    phase = "custody"
    used = 0
    try:
        with httpx.Client(
            transport=httpx.HTTPTransport(retries=0, trust_env=False)
            if live
            else httpx.MockTransport(echo),
            trust_env=False,
            follow_redirects=False,
            timeout=30,
        ) as client:
            book.guard()
            key = credential(1) if live else "synthetic"
            for slot, body in bodies.items():
                phase = "preflight"
                status = 0
                if live and book.count:
                    time.sleep(61)
                if not live:
                    book.last = 0
                case = CASES[int(slot[:2]) - 1]
                arm = slot.endswith("-1")
                focus = lab.parent_focus(chart, case)
                require(packet(case.question, focus, arm) == body)
                book.reserve(slot, body)
                phase = "transport"
                raw, status, ms = send(client, body, key)
                require(status == 200)
                phase = "integrity"
                metrics = hold(book.root, raw, lambda b: evaluate(chart, case, arm, focus, b))
                del raw
                if not live:
                    require(metrics["exact"] and metrics["grounded"])
                phase = "ledger"
                used += metrics["total"]
                require(used <= book.count * RESERVATION)
                book.finish(slot, dict(metrics, ms=ms))
                if live:
                    print(slot, ms, metrics["total"], flush=True)
            require(book.count == 24 and not book.pending and not list(book.root.glob("*.sealed")))
            book.write("closed", dict(count=24, reserved=BUDGET, used=used))
            reconcile(book.root, str(book.marker["commit"]))
    except BaseException as err:
        book.write(
            "stop",
            dict(
                phase=phase,
                status=status,
                count=book.count,
                timeout=isinstance(err, httpx.TimeoutException),
            ),
        )
        print("STOP", phase, status, book.count, flush=True)
        raise


def rehearse(commit: str) -> None:
    require(not any(STORE.iterdir()))
    crash_check(STORE.parent)
    with synthetic() as chart, tempfile.TemporaryDirectory(dir=STORE.parent) as tmp:
        bodies = check(chart)
        root = Path(tmp)
        book = Book(root, commit, int(time.time()))
        for wrong in (
            lambda: Book(root, commit, 0),
            lambda: book.reserve("01-0", b"tampered"),
            lambda: book.reserve("01-1", bodies["01-1"]),
            lambda: envelope(b"{}"),
        ):
            try:
                wrong()
            except ValueError:
                continue
            raise AssertionError
        batch(chart, book, bodies, False)
        rows = reconcile(root, commit)
        require(sum(r["complete"] for r in rows) == 22 and sum(r["grounded"] for r in rows) == 24)
        require(sum(r["total"] for r in rows) == BUDGET)
    require(not any(STORE.iterdir()))
    pending = READY.with_suffix(".pending")
    seal(pending, dict(commit=commit, at=time.time(), pin=PIN, budget=BUDGET))
    pending.replace(READY)
    print("Mock 24/24 reconciled. Integrity, crash, expiry, purge and restart checks passed.")


def operator(commit: str, checked: int) -> None:
    logging.disable(logging.CRITICAL)
    require(os.environ.get("KUNDALI_S1L_GATE") == commit)
    require(
        not any(
            k.upper() in ("SSLKEYLOGFILE", "HTTP_PROXY", "HTTPS_PROXY", "ALL_PROXY") and v
            for k, v in os.environ.items()
        )
    )
    ready = read_record(READY)
    require(
        ready["commit"] == commit
        and ready["budget"] == BUDGET
        and ready["pin"] == PIN
        and 0 <= time.time() - ready["at"] < 7200
        and 0 <= time.time() - checked < 7200 - LIFETIME
    )
    timer = watchdog(LIFETIME)
    try:
        with synthetic() as chart:
            bodies = check(chart)
            batch(chart, Book(STORE, commit, checked), bodies, True)
    finally:
        timer.cancel()


if __name__ == "__main__":
    try:
        if len(sys.argv) == 3 and sys.argv[1] == "rehearse":
            rehearse(sys.argv[2])
        elif len(sys.argv) == 4 and sys.argv[1] == "operator":
            operator(sys.argv[2], int(sys.argv[3]))
        elif len(sys.argv) == 3 and sys.argv[1] == "report":
            print(json.dumps(reconcile(STORE, sys.argv[2])))
        else:
            raise ValueError
    except BaseException as failure:
        print("Halted", type(failure).__name__, flush=True)
        sys.exit(1)
