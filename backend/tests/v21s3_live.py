"""One signed V2.1S.3 batch. Synthetic local replay, no serving or DB access."""

import json
import logging
import os
import sys
import tempfile
import time
from dataclasses import asdict, replace
from hashlib import sha256
from pathlib import Path
from types import SimpleNamespace
from typing import Any

import httpx

from app.ai.validator import decode_response
from tests import v21s as old
from tests.unit import test_v21s1 as lab
from tests.unit.test_chart_tools import ask
from tests.v21_live import credential, read_record, require, seal
from tests.v21_packets import encode
from tests.v21h_packets import MODEL
from tests.v21s1 import Proposal, Target, aliases, authorize, parse, refusal, steps
from tests.v21s1_lab import CASES, Case, ideal, score
from tests.v21s1l import envelope, synthetic
from tests.v21s2 import Wire, classify, translate
from tests.v21s2 import bodies as probes
from tests.v21s2_live import read_body
from tests.v21s_review import RESERVATION
from tests.v21sl import URL
from tests.v21sl_custody import LIFETIME, Ledger, crash_check, hold, watchdog
from tests.v21sl_custody import STORE as PREVIOUS

STORE = PREVIOUS.parent / "v21s3"
READY = STORE.parent / "v21s3-rehearsal.dpapi"
BUDGET = 132528
MANIFEST = Path(__file__).parents[2] / "docs/architecture/assistant-v21s3-manifest.json"
PIN = "0a1b5491130803cfe205d15ed83ee690abd66e5e2fef88c2bd3942c64a0e75b7"


def packet(question: str, focus: Any, arm: bool) -> bytes:
    original = old.packet(question, focus)
    if not arm:
        return original
    body = json.loads(original)
    template = json.loads(probes()[0])
    body["messages"][0] = template["messages"][0]
    body["response_format"] = template["response_format"]
    return encode(body)


def manifest() -> dict[str, str]:
    return {
        f"{i:02}-{arm}": sha256(packet(c.question, c.parent, bool(arm))).hexdigest()
        for i, c in enumerate(CASES[1:], 2)
        for arm in ((1, 0) if i % 2 == 0 else (0, 1))
    }


def check(chart: SimpleNamespace) -> dict[str, bytes]:
    require(__debug__ and MODEL == "openai/gpt-oss-120b" and RESERVATION * 22 == BUDGET)
    pins = manifest()
    require(list(pins.items()) == list(json.loads(MANIFEST.read_bytes()).items()))
    require(sha256(encode(list(pins.items()))).hexdigest() == PIN)
    packets = {}
    for slot, digest in pins.items():
        c = CASES[int(slot[:2]) - 1]
        body = packet(c.question, lab.parent_focus(chart, c), slot.endswith("-1"))
        require(len(body) + 2176 <= 5000 and sha256(body).hexdigest() == digest)
        packets[slot] = body
    require(len(packets) == 22)
    return packets


def mock_plan(c: Case, arm: bool) -> bytes:
    if not arm:
        return ideal(c, False)
    rows = []
    for step in Proposal.model_validate_json(ideal(c, True)).steps:
        row = dict(subject="none", field="none", level="none", temporal="none") | step.model_dump()
        for name in ("operation", "decision", "topic"):
            if name in row:
                row["action"] = row.pop(name)
        rows.append(row)
    return encode(dict(steps=rows))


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
        require(not self.pending and self.count < 22 and list(self.slots)[self.count] == key)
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


def components(c: Case, wire: Wire | old.Plan) -> dict[str, bool]:
    """Field agreement remains observable even on incompatible value combinations."""
    expected = old.Plan.model_validate_json(old.ideal(c.code)).steps
    actual = wire.steps
    first = actual[0]
    if c.parent:
        return dict(prior=first.subject == "prior")
    if expected[0].action in ("active", "end", "clarify"):
        result = dict(action=first.action == expected[0].action)
        if isinstance(first, old.Step):
            result["level"] = first.field == expected[0].field
        else:
            result["level"] = first.level == (
                "missing" if expected[0].field == "level" else expected[0].field
            )
            result["time"] = first.temporal == ("current" if c.now else "unspecified")
        return result
    if len(expected) > 1:
        return dict(
            ordered=[(s.action, s.subject, s.field) for s in actual]
            == [(s.action, s.subject, s.field) for s in expected]
        )
    return dict(declined=len(actual) == 1 and first.action == "decline")


def evaluate(chart: SimpleNamespace, c: Case, arm: bool, focus: Any, raw: bytes) -> dict[str, Any]:
    content = raw
    metrics: dict[str, Any] = {"translated": True}
    if arm:
        try:
            content = translate(raw).model_dump_json().encode()
        except ValueError:
            # Schema-valid incompatible values are semantic misses. Never repair.
            return dict(
                valid=True,
                translated=False,
                exact=False,
                equivalent=False,
                compiled=False,
                complete=False,
                control=False,
                grounded=False,
                executed=False,
                citations=0,
                length=len(Wire.model_validate_json(raw).steps),
            )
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
            and (root != STORE or r["at"] - last >= 61)
        )
        last = r["at"]
        m = read_record(root / (key + ".result"))
        require(
            m["slot"] == key
            and 0 < m["input"] <= 5000
            and 0 < m["output"] <= 1024
            and m["input"] + m["output"] == m["total"] <= RESERVATION
        )
        rows.append(m)
    require(
        read_record(root / "closed")
        == dict(count=22, reserved=BUDGET, used=sum(m["total"] for m in rows))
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
                        message=dict(role="assistant", content=mock_plan(case, arm).decode()),
                    )
                ],
                usage=dict(prompt_tokens=5000, completion_tokens=1024, total_tokens=6024),
            ),
        )

    status = 0
    category, param = "unknown", "unknown"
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
                start = time.perf_counter()
                with client.stream(
                    "POST",
                    URL,
                    headers={
                        "Authorization": "Bearer " + key,
                        "Content-Type": "application/json",
                        "Accept-Encoding": "identity",
                    },
                    content=body,
                ) as res:
                    status = res.status_code
                    raw = read_body(res)
                    if status != 200:
                        category, param = classify(status, raw)
                        del raw
                        raise ValueError
                ms = round(1000 * (time.perf_counter() - start), 2)
                phase = "integrity"
                content, usage = envelope(raw)
                del raw
                obj = decode_response(content)[1]
                wire = (Wire if arm else old.Plan).model_validate_json(content)
                require(wire.model_dump(mode="json") == obj)
                phase = "evaluation"
                metrics = hold(book.root, content, lambda b: evaluate(chart, case, arm, focus, b))
                metrics.update(components(case, wire))
                del content, wire, obj
                metrics.update(usage)
                if not live:
                    require(metrics["exact"] and metrics["grounded"])
                phase = "ledger"
                used += metrics["total"]
                require(used <= book.count * RESERVATION)
                book.finish(slot, dict(metrics, ms=ms))
                if live:
                    print(slot, ms, metrics["total"], flush=True)
            require(book.count == 22 and not book.pending and not list(book.root.glob("*.sealed")))
            book.write("closed", dict(count=22, reserved=BUDGET, used=used))
            reconcile(book.root, str(book.marker["commit"]))
    except BaseException as err:
        book.write(
            "stop",
            dict(
                phase=phase,
                category=category,
                param=param,
                status=status,
                count=book.count,
                timeout=isinstance(err, httpx.TimeoutException),
            ),
        )
        print("STOP", phase, status, category, param, book.count, flush=True)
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
            lambda: book.reserve("02-1", b"tampered"),
            lambda: book.reserve("02-0", bodies["02-0"]),
            lambda: envelope(b"{}"),
        ):
            try:
                wrong()
            except ValueError:
                continue
            raise AssertionError
        batch(chart, book, bodies, False)
        rows = reconcile(root, commit)
        require(sum(r["complete"] for r in rows) == 20 and sum(r["grounded"] for r in rows) == 22)
        require(sum(r["total"] for r in rows) == BUDGET)
    require(not any(STORE.iterdir()))
    pending = READY.with_suffix(".pending")
    seal(pending, dict(commit=commit, at=time.time(), pin=PIN, budget=BUDGET))
    pending.replace(READY)
    print("Mock 22/22 reconciled. Integrity, crash, expiry, purge and restart checks passed.")


def operator(commit: str, checked: int) -> None:
    logging.disable(logging.CRITICAL)
    require(os.environ.get("KUNDALI_S3_GATE") == commit)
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
