"""One authorized V2.1S-L batch. Invoked only by the signed Windows launcher."""

import json
import logging
import os
import sys
import tempfile
import time
from hashlib import sha256
from pathlib import Path
from typing import Any

import httpx

from app.ai.hosted_transport import _text
from app.ai.validator import decode_response
from tests.v21_live import credential, read_record, require, seal
from tests.v21h_packets import MODEL
from tests.v21s import Plan, Route, ideal
from tests.v21s_lab import prior, sample, wires
from tests.v21s_mock import Rehearsal
from tests.v21s_review import manifest
from tests.v21sl_app import CACHE, Prototype
from tests.v21sl_custody import BUDGET, LIFETIME, SLOTS, STORE, Ledger, crash_check, hold, watchdog

URL = "https://api.groq.com/openai/v1/chat/completions"
BASE = "aeb56b760f1a7c75edd2ea9221f7cbfb324845d44283f4b2a02f451cacc89ad4"
READY = STORE.parent / "v21sl-rehearsal.dpapi"


def records() -> list[dict[str, Any]]:
    raw = (CACHE / "v21s" / "fresh.jsonl").read_bytes()
    require(sha256(raw).hexdigest() == BASE and MODEL == "openai/gpt-oss-120b")
    rows = [json.loads(line) for line in raw.splitlines()]
    require(manifest(rows) == SLOTS and len(SLOTS) == 19)
    for slot in SLOTS:
        n = int(slot) - 1
        require(prior(sample()[n], rows[n - 1]["base"]) == rows[n]["focus"])
        # Byte-level BPE upper estimate includes serialized schema and redundant
        # envelope. Add Harmony role/control markers and 2048 framing headroom.
        require(len(wires()[slot]) + 128 + 2048 <= 5000)
    return rows


def judge(slot: str, raw: bytes, gate: Rehearsal) -> tuple[Route, dict[str, Any]]:
    route = gate.simulated(slot, raw)
    _, obj = decode_response(raw)
    require(isinstance(obj, dict))
    content, usage = _text(obj, True)
    actual = Plan.model_validate_json(content)
    expected = Plan.model_validate_json(ideal(sample()[int(slot) - 1]["code"]))
    mismatch = [
        field
        for field in ("subject", "action", "field", "time")
        if [getattr(x, field) for x in actual.steps] != [getattr(x, field) for x in expected.steps]
    ]
    return route, dict(
        semantic=actual == expected,
        differences=mismatch,
        length=len(actual.steps),
        mode=route.mode,
        input=usage.input_tokens,
        output=usage.output_tokens,
        total=usage.total_tokens,
        digest=sha256(content).hexdigest(),
    )


def send(client: httpx.Client, body: bytes, key: str) -> tuple[bytes, int, float]:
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
    ) as response:
        if response.status_code != 200:
            return b"", response.status_code, round(1000 * (time.perf_counter() - start), 2)
        require(response.headers.get("content-encoding", "identity") == "identity")
        require(response.headers.get("content-type", "").split(";")[0] == "application/json")
        buf = bytearray()
        for fragment in response.iter_bytes():
            buf.extend(fragment)
            require(len(buf) <= 24576)
        return bytes(buf), 200, round(1000 * (time.perf_counter() - start), 2)


def rehearsal(commit: str) -> None:
    data = records()
    crash_check(STORE.parent)
    gate = Rehearsal(data)

    def echo(req: httpx.Request) -> httpx.Response:
        require(str(req.url) == URL and req.content == wires()[slot])
        return httpx.Response(
            200,
            json={
                "model": MODEL,
                "choices": [
                    {
                        "finish_reason": "stop",
                        "message": {
                            "role": "assistant",
                            "content": ideal(sample()[int(slot) - 1]["code"]).decode(),
                        },
                    }
                ],
                "usage": {"prompt_tokens": 5000, "completion_tokens": 1024, "total_tokens": 6024},
            },
        )

    with (
        tempfile.TemporaryDirectory(dir=STORE.parent) as tmp,
        httpx.Client(transport=httpx.MockTransport(echo), trust_env=False) as client,
    ):
        root = Path(tmp)
        book = Ledger(root, commit, int(time.time()))
        for expected in SLOTS:
            slot, body = gate.reserve()
            require(slot == expected)
            book.last = 0  # mock clock only
            book.reserve(slot, body)
            raw, status, _ = send(client, body, "synthetic")
            require(status == 200)
            route, metrics = hold(root, raw, lambda b: judge(slot, b, gate))
            require(route.query == data[int(slot) - 1]["query"] and metrics["semantic"])
            book.finish(slot, metrics)
        require(not list(root.glob("*.sealed")) and gate.used == gate.reserved == BUDGET)
        require(len(list(root.glob("*.reserved"))) == len(list(root.glob("*.result"))) == 19)
    require(not any(STORE.iterdir()))
    ready = READY.with_suffix(".pending")
    seal(ready, dict(commit=commit, at=time.time(), budget=BUDGET))
    ready.replace(READY)
    print(
        "19 mock first attempts reconciled. Forced exit, expiry, purge and restart denial passed."
    )


def live(commit: str, checked: int) -> None:
    logging.disable(logging.CRITICAL)
    require(
        not any(
            k.upper() in ("SSLKEYLOGFILE", "HTTP_PROXY", "HTTPS_PROXY", "ALL_PROXY") and v
            for k, v in os.environ.items()
        )
    )
    receipt = read_record(READY)
    require(
        receipt["commit"] == commit
        and receipt["budget"] == BUDGET
        and 0 <= time.time() - receipt["at"] < 7200
    )
    require(0 <= time.time() - checked < 7200 - LIFETIME)
    timer = watchdog(LIFETIME)
    data = records()
    gate = Rehearsal(data)
    app = Prototype(sys.stdin.readline().strip())
    book = Ledger(STORE, commit, checked)
    phase = "custody"
    status = 0
    start = time.perf_counter()
    try:
        with httpx.Client(
            transport=httpx.HTTPTransport(retries=0, trust_env=False),
            trust_env=False,
            follow_redirects=False,
            timeout=30,
        ) as client:
            key = credential(1)
            for expected in SLOTS:
                if book.count:
                    time.sleep(61)
                status = 0
                phase = "preflight"
                book.guard()
                slot, body = gate.reserve()
                require(slot == expected and body == wires()[slot])
                n = int(slot) - 1
                app.context(n, data)
                book.reserve(slot, body)
                phase = "transport"
                start = time.perf_counter()
                raw, status, ms = send(client, body, key)
                require(status == 200)
                phase = "integrity"
                route, metrics = hold(STORE, raw, lambda b: judge(slot, b, gate))
                del raw
                book.guard()
                phase = "application"
                # Only the signed study's explicitly bounded canonical request is
                # eligible for replay. A disagreement is scored, never repaired.
                execute = bool(route.query and route.query == data[n]["query"])
                refs, local = app.execute(n, route.query, data[n]) if execute else (0, 0.0)
                metrics.update(host_ms=ms, executed=execute, local_ms=local, citations=refs)
                phase = "ledger"
                book.finish(slot, metrics)
                print(slot, ms, metrics["total"], route.mode, execute, flush=True)
            require(gate.reserved == BUDGET and gate.used <= BUDGET and not book.pending)
            require(not list(STORE.glob("*.sealed")))
            book.write("closed", dict(count=book.count, used=gate.used, reserved=gate.reserved))
    except BaseException as err:
        book.write(
            "stop",
            dict(
                phase=phase,
                status=status,
                count=book.count,
                timeout=isinstance(err, httpx.TimeoutException),
                ms=round(1000 * (time.perf_counter() - start), 2),
            ),
        )
        print("STOP", phase, status, book.count, flush=True)
        raise
    finally:
        app.client.close()
        timer.cancel()


if __name__ == "__main__":
    try:
        if len(sys.argv) == 3 and sys.argv[1] == "rehearse":
            rehearsal(sys.argv[2])
        elif (
            len(sys.argv) == 4
            and sys.argv[1] == "operator"
            and os.environ.get("KUNDALI_SL_GATE") == sys.argv[2]
        ):
            live(sys.argv[2], int(sys.argv[3]))
        else:
            raise ValueError
    except BaseException as failure:
        print("Halted", type(failure).__name__, flush=True)
        sys.exit(1)
