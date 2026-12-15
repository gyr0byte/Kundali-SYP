"""Single-use V2.1R Stage B and C operator. No CLI or implicit live defaults."""

import asyncio
import logging
import os
import time
from dataclasses import asdict
from hashlib import sha256
from pathlib import Path
from typing import Any

import httpx

from app.ai.hosted_transport import _retry_after, _text
from app.ai.llm_adapter import ProviderError
from app.recovery.journal import persist
from tests import v21rc
from tests.v21_live import END, MAX_TOKENS, ROOT, Account, credential, read_record, require, seal
from tests.v21_packets import MODELS, URLS, encode
from tests.v21_study import decode
from tests.v21r_cases import packets
from tests.v21r_transport import LIMIT, PINS, RECOVERABLE, classify

STORE = ROOT / "v21r-202612"
ORDER = "01-NE 05-MX 04-RN 11-EN 14-MX 22-RN X21 X19 26-NE contrast pair compound".split()
SHARED = {"integrity", "privacy", "billing", "unknown", "timeout"}


def approved(vendor: int) -> dict[str, bytes]:
    require(MODELS == ("gemini-3.5-flash-lite", "openai/gpt-oss-120b"))
    require(
        URLS
        == (
            "https://generativelanguage.googleapis.com/v1beta/models/gemini-3.5-flash-lite:generateContent",
            "https://api.groq.com/openai/v1/chat/completions",
        )
    )
    bodies = packets(MODELS[vendor])
    hashes = {k: sha256(v).hexdigest() for k, v in bodies.items()}
    require(list(bodies) == ORDER and sha256(encode(hashes)).hexdigest() == PINS[vendor])
    return bodies


def purge(root: Path, *, complete: bool = False) -> None:
    require(root.resolve(strict=True) == root and root.drive.upper() == "D:")
    for path in root.glob("*.draft"):
        require(path.resolve(strict=True) == path)
        expiry = min(path.with_suffix(".reserved").stat().st_mtime + 604800, END + 6 * 86400 - 60)
        if complete or time.time() >= expiry:
            path.unlink()
            require(not path.exists())


async def exchange(
    client: httpx.AsyncClient,
    v: int,
    body: bytes,
    key: str,
    row: dict[str, Any],
    *,
    stage_c: bool = False,
) -> tuple[str, dict[str, Any]]:
    headers = {"Content-Type": "application/json", "Accept-Encoding": "identity"}
    if v:
        headers["Authorization"] = "Bearer " + key
    else:
        headers["x-goog-api-key"] = key
    start = time.monotonic()
    async with (
        asyncio.timeout(30),
        client.stream("POST", URLS[v], content=body, headers=headers) as reply,
    ):
        row["http"] = reply.status_code
        require(reply.headers.get("content-encoding", "identity") == "identity")
        buf = bytearray()
        async for chunk in reply.aiter_bytes():
            row.setdefault("first_ms", round(1000 * (time.monotonic() - start)))
            require(len(buf) + len(chunk) <= 32768)
            buf.extend(chunk)
        require(key.encode() not in buf)
        if reply.status_code == 200:
            require(reply.headers.get("content-type", "").split(";")[0] == "application/json")
        if reply.status_code == 503:
            row["backoff"] = max(
                120 if stage_c else 61, _retry_after(reply.headers.get("retry-after", ""))
            )
        for name in ("requests", "tokens"):
            value = reply.headers.get("x-ratelimit-remaining-" + name)
            if value is not None:
                require(value.isascii() and value.isdecimal())
                row[name] = int(value)
        response = httpx.Response(reply.status_code, content=bytes(buf))
        status, proposal = classify(response, v, stage_c=stage_c)
        if status in ("valid", "local_schema"):
            _, usage = _text(decode(bytes(buf)), bool(v))
            require((usage.total_tokens or 0) - (usage.input_tokens or 0) <= 1024)
            row["usage"] = asdict(usage)
        return status, proposal


async def run(
    accounts: tuple[Account, Account],
    *,
    mock: httpx.MockTransport | None = None,
    directory: Path | None = None,
    stage_c: bool = False,
) -> list[str]:
    """Reserve both budgets once. Never resume or reconstruct a dispatch after a crash."""
    require(tuple(a.model for a in accounts) == MODELS and LIMIT == 13 and MAX_TOKENS == 6024)
    plans = [approved(v) for v in range(2)]  # also checks the exact endpoints
    limit = LIMIT
    pins = PINS
    if stage_c:
        plans = [v21rc.approved(v) for v in range(2)]
        limit = 9
        pins = v21rc.PINS
    for account in accounts:
        account.validate()
        require(account.requests_left >= limit)
        require(account.tokens_left is None or account.tokens_left >= limit * MAX_TOKENS)
    if mock is None:
        require(directory is None and not os.getenv("SSLKEYLOGFILE"))
        require(
            not any(logging.getLogger(n).isEnabledFor(logging.DEBUG) for n in ("httpx", "httpcore"))
        )
        root = v21rc.STORE if stage_c else STORE
        keys = [credential(v) for v in range(2)]
    else:
        if type(mock) is not httpx.MockTransport or directory is None:
            raise ValueError("mock isolation")
        root = directory
        require(root not in (STORE, v21rc.STORE))
        keys = ["mock-secret-canary"] * 2
    require(root.resolve(strict=True) == root and root.drive.upper() == "D:")
    require(not any(root.iterdir()))
    persist(
        root / "stage.lock", encode(dict(pins=pins, limit=2 * limit, tokens=2 * limit * MAX_TOKENS))
    )
    transport = mock or httpx.AsyncHTTPTransport(retries=0, trust_env=False)
    statuses: list[str] = []
    wait = 0.0
    async with httpx.AsyncClient(
        transport=transport, trust_env=False, follow_redirects=False, timeout=30
    ) as client:
        for v, a in enumerate(accounts):
            seen: list[str] = []
            queue = list(plans[v].items())
            while queue:
                if time.time() + wait + 31 >= min(END, a.checked + 7200):
                    return statuses
                if wait:
                    await asyncio.sleep(wait)
                a.validate()
                require(len(seen) < limit and len(statuses) < 2 * limit)
                name, body = queue.pop(0)
                stem = root / f"{v}-{len(seen):02}"
                receipt = encode(
                    dict(
                        name=name,
                        slot=stem.name,
                        model=a.model,
                        utc=time.time(),
                        tokens=MAX_TOKENS,
                        sha256=sha256(body).hexdigest(),
                    )
                )
                persist(stem.with_suffix(".reserved"), receipt)
                row: dict[str, Any] = dict(
                    receipt=sha256(receipt).hexdigest(), slot=stem.name, name=name
                )
                start = time.monotonic()
                try:
                    status, proposal = await exchange(
                        client, v, body, keys[v], row, stage_c=stage_c
                    )
                except (TimeoutError, httpx.TimeoutException):
                    status, proposal = "timeout", {}
                except httpx.HTTPError:
                    status, proposal = "unknown", {}
                except (ValueError, RecursionError, ProviderError, TypeError, KeyError):
                    status, proposal = "integrity", {}
                row.update(
                    status=status, ms=round(1000 * (time.monotonic() - start)), finished=time.time()
                )
                if proposal:
                    draft = stem.with_suffix(".draft")
                    record = dict(receipt=row["receipt"], proposal=proposal)
                    seal(draft, record)
                    require(read_record(draft) == record)
                result = stem.with_suffix(".result")
                seal(result, row)
                require(read_record(result) == row)
                seen.append(status)
                statuses.append(status)
                wait = 61
                if status in SHARED:
                    return statuses
                if row.get("requests") == 0:
                    break
                if status == "valid":
                    continue
                if status not in RECOVERABLE or seen.count(status) > 1:
                    break
                if status == "unavailable":
                    wait = row["backoff"]
                    queue.insert(0, (name, body))
    return statuses
