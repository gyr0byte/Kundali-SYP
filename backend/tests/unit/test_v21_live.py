"""Live-driver checks use disposable Windows DPAPI records and HTTPX doubles only."""

import asyncio
import os
import time
from dataclasses import replace
from pathlib import Path
from unittest.mock import patch

import httpx
import pytest

from tests import v21_live as live
from tests.v21_packets import MODELS, URLS
from tests.v21_review import review
from tests.v21_scores import render
from tests.v21_study import approved

pytestmark = pytest.mark.skipif(os.name != "nt", reason="Windows DPAPI custody")
NOW = live.END - 30 * 86400


@pytest.fixture(autouse=True)
def fixed_clock(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr(time, "time", lambda: NOW)


def account(v: int) -> live.Account:
    return live.Account(MODELS[v], NOW, 10, 8000, 100, 200000, True, True, bool(v))


def test_eligibility_and_pacing() -> None:
    a = account(1)
    for invalid in (
        replace(a, zdr=False),
        replace(a, eligible=False),
        replace(a, free_only=False),
        replace(a, requests_left=0),
        replace(a, checked=NOW - 7201),
        replace(a, tpm=5000),
        replace(a, tokens_left=None),
        replace(a, model="other"),
    ):
        with pytest.raises(ValueError):
            invalid.validate()
    row = dict(finished=NOW, usage=dict(total_tokens=2000), remaining_tokens=6100)
    assert live.delay(a, [row], NOW) == 61
    row["usage"] = dict(total_tokens=900)
    assert live.delay(a, [row], NOW) == pytest.approx(6.1)
    assert live.delay(a, [row], NOW + 62) == 0
    with patch.object(time, "time", return_value=live.END):
        with pytest.raises(ValueError):
            a.validate()


def test_both_caps_restart_custody(tmp_path: Path) -> None:
    assert tmp_path.drive == "D:"
    seen: set[tuple[int, str]] = set()
    bodies = [approved(m) for m in MODELS]

    def reply(req: httpx.Request) -> httpx.Response:
        vendor = URLS.index(str(req.url))
        n = sum(x[0] == vendor for x in seen)
        key = list(bodies[vendor])[n]
        assert req.content == bodies[vendor][key]
        assert (tmp_path / f"{vendor}-{n:02}.reserved").exists()
        assert (vendor, key) not in seen
        seen.add((vendor, key))
        text = (
            render(int(key[1]), key[2:])[1].model_dump_json()
            if key.startswith("E")
            else '{"goals":[]}'
        )
        if vendor:
            return httpx.Response(
                200,
                json=dict(
                    model=MODELS[1],
                    choices=[dict(finish_reason="stop", message=dict(content=text))],
                    usage=dict(prompt_tokens=100, completion_tokens=50, total_tokens=150),
                ),
            )
        return httpx.Response(
            200,
            json=dict(
                modelVersion=MODELS[0],
                candidates=[dict(finishReason="STOP", content=dict(parts=[dict(text=text)]))],
                usageMetadata=dict(
                    promptTokenCount=100, candidatesTokenCount=30, totalTokenCount=150
                ),
            ),
        )

    with patch.object(live, "delay", return_value=0):
        for v in range(2):

            def execute(a: live.Account) -> int:
                return asyncio.run(live.run(a, mock=httpx.MockTransport(reply), directory=tmp_path))

            limited = replace(account(v), requests_left=1)
            assert execute(limited) == execute(limited) == 1
            assert execute(account(v)) == execute(account(v)) == 68
            rows = live.history(tmp_path, v)
            assert rows[0]["status"] == "schema" and rows[-1]["status"] == "valid"
            draft = tmp_path / f"{v}-00.draft"
            assert b"goals" not in draft.read_bytes()
            assert live.read_record(draft)["final"] == '{"goals":[]}'
            stats = review(MODELS[v], tmp_path)
            assert stats["attempted"] == 68 and stats["remaining"] == 0
            assert stats["semantic"]["groups"]["all"]["baseline"] == (8, 54)
            assert not any(stats["numeric_gates"].values())
            assert len(stats["explanations"]) == 8 and stats["tokens"]["total_tokens"] == 10200
            assert "Tradition T" not in str(stats)
    assert len(seen) == 136
    live.purge(tmp_path, now=live.END + 7 * 86400)
    assert not list(tmp_path.glob("*.draft"))
    assert len(list(tmp_path.glob("*.reserved"))) == 136


@pytest.mark.parametrize(
    "reason",
    [
        "rate_limit",
        "transport",
        "timeout",
        "integrity",
        "interrupted",
        "redirect",
        "oversize",
        "cost",
        "secret",
    ],
)
def test_halt(tmp_path: Path, reason: str) -> None:
    calls = []

    def fail(request: httpx.Request) -> httpx.Response:
        calls.append(1)
        if reason == "transport":
            raise httpx.ConnectError("mock-secret-canary")
        if reason == "timeout":
            raise httpx.ReadTimeout("mock-secret-canary")
        if reason == "interrupted":
            raise asyncio.CancelledError()
        if reason == "redirect":
            return httpx.Response(307, headers={"location": "https://invalid.invalid"})
        if reason == "oversize":
            return httpx.Response(200, content=b"x" * 32769)
        if reason in ("cost", "secret"):
            return httpx.Response(
                200,
                json=dict(
                    modelVersion=MODELS[0],
                    cost=int(reason == "cost"),
                    candidates=[
                        dict(
                            finishReason="STOP",
                            content=dict(parts=[dict(text="mock-secret-canary")]),
                        )
                    ],
                    usageMetadata=dict(
                        promptTokenCount=100, candidatesTokenCount=30, totalTokenCount=150
                    ),
                ),
            )
        return httpx.Response(
            429 if reason == "rate_limit" else 200, json={"modelVersion": "other"}
        )

    def execute() -> int:
        return asyncio.run(live.run(account(0), mock=httpx.MockTransport(fail), directory=tmp_path))

    if reason == "interrupted":
        with pytest.raises(asyncio.CancelledError):
            execute()
    else:
        assert execute() == 1
    with pytest.raises(ValueError):
        execute()
    rows = live.history(tmp_path, 0)
    assert calls == [1] and "mock-secret-canary" not in str(rows)
    assert rows[0]["status"] == (
        "integrity" if reason in {"redirect", "oversize", "cost", "secret"} else reason
    )
    assert not list(tmp_path.glob("*.draft"))


def test_unsettled(tmp_path: Path) -> None:
    (tmp_path / "0-00.reserved").write_bytes(b"uncertain")
    with pytest.raises(ValueError):
        live.history(tmp_path, 0)
