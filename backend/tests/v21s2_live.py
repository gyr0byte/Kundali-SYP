"""Two single-use synthetic Groq probes. No chart, database, or comparison execution."""

import logging
import os
import sys
import tempfile
import time
from hashlib import sha256
from pathlib import Path
from typing import Any

import httpx

from tests.v21_live import credential, read_record, require, seal
from tests.v21_packets import encode
from tests.v21h_packets import MODEL
from tests.v21s1 import authorize
from tests.v21s1l import envelope
from tests.v21s2 import QUESTIONS, bodies, classify, translate
from tests.v21s_review import RESERVATION
from tests.v21sl import URL
from tests.v21sl_custody import STORE as OLD
from tests.v21sl_custody import Ledger, crash_check, hold, watchdog

STORE = OLD.parent / "v21s2"
READY = STORE.parent / "v21s2-rehearsal.dpapi"
PINS = [
    "ef5c52085d2fbe63781eb2a8b9cd0a39ffa2f3049638024358264ab54598837e",
    "ee0fceea5cf4d4ac1db955fa7affa3b78bfaf3fcb14a4fa5b10c68321aa6ab98",
]
BUDGET = 12048


def frozen() -> tuple[bytes, ...]:
    packets = bodies()
    require(
        __debug__
        and MODEL == "openai/gpt-oss-120b"
        and len(packets) == 2
        and RESERVATION * 2 == BUDGET
        and all(len(b) + 2176 <= 5000 for b in packets)
        and [sha256(b).hexdigest() for b in packets] == PINS
    )
    return packets


class ProbeBook(Ledger):
    def write(self, name: str, record: dict[str, Any]) -> None:
        if name == "started":
            record["pin"] = PINS
        super().write(name, record)

    def reserve(self, key: str, body: bytes) -> None:
        self.guard()
        require(
            not self.pending
            and self.count < 2
            and key == str(self.count + 1)
            and sha256(body).hexdigest() == PINS[self.count]
            and (not self.count or time.monotonic() - self.last >= 61)
        )
        self.write(
            key + ".reserved",
            dict(at=time.time(), slot=key, sha256=PINS[self.count], tokens=RESERVATION),
        )
        self.count += 1
        self.pending = True

    def finish(self, key: str, metrics: dict[str, Any]) -> None:
        self.guard()
        require(self.pending and key == str(self.count))
        self.write(key + ".result", dict(slot=key, **metrics))
        self.last = time.monotonic()
        self.pending = False


def read_body(response: httpx.Response) -> bytes:
    success = response.status_code == 200
    limit = 24576 if success else 8192
    if (
        response.headers.get("content-encoding", "identity") != "identity"
        or response.headers.get("content-type", "").split(";")[0] != "application/json"
    ):
        return b""
    buf = bytearray()
    for part in response.iter_bytes():
        if len(buf) + len(part) > limit:
            return b""
        buf.extend(part)
    return bytes(buf)


def verify(root: Path, commit: str, live: bool) -> None:
    files = {"started", "closed", "1.reserved", "1.result", "2.reserved", "2.result"}
    require({p.name for p in root.iterdir()} == files)
    marker = read_record(root / "started")
    require(marker["commit"] == commit and marker["pin"] == PINS)
    used = 0
    last = 0.0
    for i, pin in enumerate(PINS, 1):
        r = read_record(root / f"{i}.reserved")
        m = read_record(root / f"{i}.result")
        require(
            r["slot"] == m["slot"] == str(i) and r["sha256"] == pin and r["tokens"] == RESERVATION
        )
        require(not live or r["at"] - last >= 61)
        last = r["at"]
        require(
            0 < m["input"] <= 5000
            and 0 < m["output"] <= 1024
            and m["total"] == m["input"] + m["output"]
        )
        used += m["total"]
    require(used <= BUDGET and read_record(root / "closed") == dict(used=used, reserved=BUDGET))


def batch(book: ProbeBook, client: httpx.Client, live: bool) -> None:
    phase = "preflight"
    status = 0
    category, param = "unknown", "unknown"
    try:
        packets = frozen()
        book.guard()
        key = credential(1) if live else "synthetic"
        used = 0
        for index, body in enumerate(packets):
            phase = "reservation"
            status = 0
            if index and live:
                time.sleep(61)
            elif not live:
                book.last = 0
            slot = str(index + 1)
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
            elapsed = round(1000 * (time.perf_counter() - start), 2)
            phase = "integrity"
            content, usage = envelope(raw)
            del raw
            # Only validated proposal bytes enter temporary DPAPI custody.
            plan = translate(content)
            require(hold(book.root, content, translate) == plan)
            del content
            phase = "scope"
            authorize(QUESTIONS[index], plan, None)
            del plan
            phase = "receipt"
            used += usage["total"]
            require(used <= book.count * RESERVATION)
            book.finish(slot, dict(usage, ms=elapsed))
            if live:
                print("Accepted", slot, elapsed, usage["total"], flush=True)
        book.write("closed", dict(used=used, reserved=BUDGET))
        verify(book.root, str(book.marker["commit"]), live)
    except BaseException as exc:
        if isinstance(exc, httpx.TimeoutException):
            category = "timeout"
        book.write(
            "stop",
            dict(count=book.count, phase=phase, status=status, category=category, param=param),
        )
        print("STOP", book.count, phase, status, category, param, flush=True)
        raise


def rehearse(commit: str) -> None:
    require(not any(STORE.iterdir()))
    crash_check(STORE.parent)
    packets = frozen()

    def echo(req: httpx.Request) -> httpx.Response:
        require(str(req.url) == URL and req.content == packets[book.count - 1])
        step = (
            ["fact", "Ketu", "sign", "none", "none"]
            if book.count == 1
            else ["active", "none", "none", "AD", "current"]
        )
        fields = "action subject field level temporal".split()
        content = encode(dict(steps=[dict(zip(fields, step, strict=True))])).decode()
        return httpx.Response(
            200,
            json=dict(
                model=MODEL,
                choices=[
                    dict(finish_reason="stop", message=dict(role="assistant", content=content))
                ],
                usage=dict(prompt_tokens=5000, completion_tokens=1024, total_tokens=6024),
            ),
        )

    with (
        tempfile.TemporaryDirectory(dir=STORE.parent) as temp,
        httpx.Client(transport=httpx.MockTransport(echo), trust_env=False) as client,
    ):
        root = Path(temp)
        book = ProbeBook(root, commit, int(time.time()))
        for wrong in (
            lambda: book.reserve("1", b"changed"),
            lambda: book.reserve("2", packets[1]),
            lambda: ProbeBook(root, commit, int(time.time())),
        ):
            try:
                wrong()
            except ValueError:
                continue
            raise AssertionError
        batch(book, client, False)
        require(read_record(root / "closed")["used"] == BUDGET)
    require(not any(STORE.iterdir()))
    pending = READY.with_suffix(".pending")
    seal(pending, dict(commit=commit, pins=PINS, at=time.time()))
    pending.replace(READY)
    print("Mock probes, pins, budget, restart denial, crash, expiry and purge verified.")


def operator(commit: str, checked: int) -> None:
    logging.disable(logging.CRITICAL)
    require(os.environ.get("KUNDALI_S2_GATE") == commit and 0 <= time.time() - checked < 4200)
    require(
        not any(
            k.upper() in ("SSLKEYLOGFILE", "HTTP_PROXY", "HTTPS_PROXY", "ALL_PROXY") and v
            for k, v in os.environ.items()
        )
    )
    ready = read_record(READY)
    require(
        ready["commit"] == commit
        and ready["pins"] == PINS
        and 0 <= time.time() - ready["at"] < 7200
    )
    timer = watchdog(300)
    try:
        with httpx.Client(
            transport=httpx.HTTPTransport(retries=0, trust_env=False),
            trust_env=False,
            follow_redirects=False,
            timeout=30,
        ) as client:
            batch(ProbeBook(STORE, commit, checked), client, True)
    finally:
        timer.cancel()


if __name__ == "__main__":
    try:
        if len(sys.argv) == 3 and sys.argv[1] == "rehearse":
            rehearse(sys.argv[2])
        elif len(sys.argv) == 4 and sys.argv[1] == "operator":
            operator(sys.argv[2], int(sys.argv[3]))
        else:
            raise ValueError
    except BaseException:
        print("Halted without retry", flush=True)
        sys.exit(1)
