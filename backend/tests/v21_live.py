"""Windows operator only. No CLI defaults, automatic discovery or serving imports."""

import asyncio
import json
import logging
import os
import time
from dataclasses import asdict, dataclass
from datetime import UTC, datetime
from hashlib import sha256
from pathlib import Path
from typing import Any

import httpx

from app.ai.hosted_transport import _failure, _text
from app.ai.llm_adapter import HostedUsage, ProviderError
from app.recovery.journal import dpapi, persist
from tests.v21_packets import MODELS, URLS, encode
from tests.v21_scores import fingerprint
from tests.v21_study import approved, decode, list_nanodollars, parse

ROOT = Path("D:/DevSecrets/Kundali")
STORE = ROOT / "v21-202612"
END = datetime(2027, 1, 1, tzinfo=UTC).timestamp()
PIN = "3f22b4c0d1775099c161269b2d35e7bb62bc4c2f9ac7814006769a1eeabe109c"
MAX_TOKENS = 6024
OK = {"valid", "schema", "fields", "decode"}


def require(condition: object) -> None:
    if not condition:
        raise ValueError("V2.1 dispatch guard")


@dataclass(frozen=True)
class Account:
    model: str
    checked: float
    rpm: int
    tpm: int
    requests_left: int
    tokens_left: int | None
    eligible: bool
    free_only: bool
    zdr: bool

    def validate(self) -> None:
        vendor = MODELS.index(self.model)
        require(self.eligible is True and self.free_only is True)
        require(not vendor or (self.zdr is True and self.tokens_left is not None))
        require(all(type(x) is int and x > 0 for x in (self.rpm, self.tpm, self.requests_left)))
        require(self.tpm >= MAX_TOKENS)
        if self.tokens_left is not None:
            require(type(self.tokens_left) is int and self.tokens_left >= MAX_TOKENS)
        now = time.time()
        require(now + 31 < END and 0 <= now - self.checked < 7200)


def credential(vendor: int) -> str:
    path = ROOT / (("gemini", "groq")[vendor] + "-api-key.dpapi")
    require(path.resolve(strict=True) == path)
    key = dpapi(bytes.fromhex(path.read_text()), protect=False).decode("utf-16le")
    require(key.isascii() and key.isprintable() and len(key) > 20 and " " not in key)
    return key


def read_record(path: Path) -> dict[str, Any]:
    require(path.resolve(strict=True) == path)
    data = json.loads(dpapi(path.read_bytes(), protect=False))
    require(isinstance(data, dict))
    return dict(data)


def seal(path: Path, data: dict[str, Any]) -> None:
    raw = encode(data)
    protected = dpapi(raw, protect=True)
    require(dpapi(protected, protect=False) == raw)
    persist(path, protected)


def history(root: Path, vendor: int) -> list[dict[str, Any]]:
    # Each manifest position has one exclusive pre-send file, even across restarts.
    records: list[dict[str, Any]] = []
    for index in range(68):
        stem = root / f"{vendor}-{index:02}"
        receipt = stem.with_suffix(".reserved")
        result = stem.with_suffix(".result")
        if not receipt.exists():
            require(not result.exists())
            continue
        require(index == len(records) and result.exists())
        row = read_record(result)
        require(row["slot"] == stem.name and row["model"] == MODELS[vendor])
        require(row["receipt"] == sha256(receipt.read_bytes()).hexdigest())
        records.append(row)
    return records


def purge(root: Path, *, now: float) -> None:
    require(root.resolve(strict=True) == root and root.drive.upper() == "D:")
    for vendor in range(2):
        for i in range(68):
            path = root / f"{vendor}-{i:02}.draft"
            if path.exists():
                require(path.resolve(strict=True) == path)
                if now >= min(path.stat().st_mtime + 7 * 86400, END + 6 * 86400):
                    path.unlink()


def delay(account: Account, records: list[dict[str, Any]], now: float) -> float:
    if not records:
        return 0
    require(records[-1]["finished"] <= now)
    recent = [r for r in records if now - r["finished"] < 61]
    if not recent:
        return 0
    if (
        len(recent) >= account.rpm
        or sum(r["usage"]["total_tokens"] for r in recent) + MAX_TOKENS > account.tpm
    ):
        return float(recent[0]["finished"]) + 61 - now
    if records[-1]["remaining_tokens"] < MAX_TOKENS:
        return float(records[-1]["finished"]) + 61 - now
    return max(0.0, float(records[-1]["finished"]) + 61 / account.rpm - now)


async def exchange(
    client: httpx.AsyncClient, vendor: int, packet: bytes, token: str, row: dict[str, Any]
) -> bytes:
    headers = {"Content-Type": "application/json", "Accept-Encoding": "identity"}
    if vendor:
        headers["Authorization"] = "Bearer " + token
    else:
        headers["x-goog-api-key"] = token
    start = time.monotonic()
    async with (
        asyncio.timeout(30),
        client.stream("POST", URLS[vendor], content=packet, headers=headers) as response,
    ):
        row["headers_ms"] = round(1000 * (time.monotonic() - start))
        row["http"] = response.status_code
        require(response.headers.get("content-encoding", "identity") == "identity")
        buf = bytearray()
        async for chunk in response.aiter_bytes():
            row.setdefault("first_body_ms", round(1000 * (time.monotonic() - start)))
            require(len(buf) + len(chunk) <= 32768)
            buf.extend(chunk)
        if response.status_code != 200:
            raise _failure(
                response.status_code,
                response.headers,
                decode(bytes(buf)) if response.status_code == 400 else {},
            )
        require(response.headers.get("content-type", "").split(";")[0] == "application/json")
        data = decode(bytes(buf))
        require(
            isinstance(data, dict)
            and data.get("model" if vendor else "modelVersion") == MODELS[vendor]
        )
        require(not data.get("cost") and not data.get("billing"))
        for name in ("tokens", "requests"):
            value = response.headers.get("x-ratelimit-remaining-" + name)
            if value is not None:
                require(value.isascii() and value.isdecimal())
                row["remaining_" + name] = int(value)
        raw, usage = _text(data, bool(vendor))
        row["usage"] = asdict(usage)
        row["list_nanodollars"] = list_nanodollars(MODELS[vendor], usage)
        if vendor:
            require(usage.total_tokens == (usage.input_tokens or 0) + (usage.output_tokens or 0))
        return raw


async def run(
    account: Account, *, mock: httpx.MockTransport | None = None, directory: Path | None = None
) -> int:
    """One provider only. Confirmation covers the available quota at checked time."""
    account.validate()
    require(fingerprint() == PIN)
    vendor = MODELS.index(account.model)
    packets = approved(account.model)
    if mock is None:
        require(directory is None and not os.getenv("SSLKEYLOGFILE"))
        require(
            not any(logging.getLogger(n).isEnabledFor(logging.DEBUG) for n in ("httpx", "httpcore"))
        )
        root = STORE
        token = credential(vendor)
    else:
        require(type(mock) is httpx.MockTransport and directory is not None)
        assert directory is not None
        root = directory
        require(root != STORE)
        token = "mock-secret-canary"
    root.mkdir(exist_ok=True)
    require(root.resolve(strict=True) == root and root.drive.upper() == "D:")
    import msvcrt

    with (root / "session.lock").open("a+b") as lock:
        lock.seek(0)
        msvcrt.locking(lock.fileno(), msvcrt.LK_NBLCK, 1)
        purge(root, now=time.time())
        records = history(root, vendor)
        require(all(r["status"] in OK for r in records))
        current = [r for r in records if r["finished"] >= account.checked]
        left = account.requests_left - len(current)
        tokens = account.tokens_left
        if tokens is not None:
            tokens -= sum(r["usage"]["total_tokens"] for r in current)
        transport = mock or httpx.AsyncHTTPTransport(retries=0, trust_env=False)
        async with httpx.AsyncClient(
            transport=transport, trust_env=False, follow_redirects=False, timeout=30
        ) as client:
            for index, (key, packet) in enumerate(packets.items()):
                if index < len(records):
                    continue
                if left <= 0 or (tokens is not None and tokens < MAX_TOKENS):
                    break
                if current and current[-1]["remaining_requests"] == 0:
                    break
                while (wait := delay(account, records, time.time())) > 0:
                    await asyncio.sleep(wait)
                account.validate()
                stem = root / f"{vendor}-{index:02}"
                receipt = encode(
                    dict(
                        model=account.model,
                        slot=stem.name,
                        utc=time.time(),
                        sha256=sha256(packet).hexdigest(),
                    )
                )
                row: dict[str, Any] = dict(
                    slot=stem.name,
                    model=account.model,
                    status="interrupted",
                    receipt=sha256(receipt).hexdigest(),
                    remaining_requests=left,
                    remaining_tokens=0 if vendor else account.tpm,
                )
                persist(stem.with_suffix(".reserved"), receipt)
                start = time.monotonic()
                try:
                    raw = await exchange(client, vendor, packet, token, row)
                    require(token.encode() not in raw)
                    parsed = parse(raw, key.startswith("E"), HostedUsage(**row["usage"]))
                    seal(stem.with_suffix(".draft"), dict(slot=stem.name, final=raw.decode()))
                    row.update(status=parsed.status, errors=parsed.errors)
                except ProviderError as exc:
                    row["status"] = getattr(exc, "detail", None) or exc.reason.value
                except (TimeoutError, httpx.TimeoutException):
                    row["status"] = "timeout"
                except httpx.HTTPError:
                    row["status"] = "transport"
                except (ValueError, RecursionError):
                    row["status"] = "integrity"
                finally:
                    row.update(
                        finished=time.time(), elapsed_ms=round(1000 * (time.monotonic() - start))
                    )
                    seal(stem.with_suffix(".result"), row)
                if row["status"] not in OK:
                    break
                records.append(row)
                current.append(row)
                left -= 1
                if tokens is not None:
                    tokens -= row["usage"]["total_tokens"]
    return len(history(root, vendor))
