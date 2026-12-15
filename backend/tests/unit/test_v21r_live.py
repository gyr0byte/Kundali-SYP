"""Full Stage B rehearsal, only disposable encrypted synthetic fixtures."""

import asyncio
import os
import time
from dataclasses import replace
from pathlib import Path
from unittest.mock import AsyncMock, patch

import httpx
import pytest

from tests import v21r_live as live
from tests.v21_live import END, Account
from tests.v21_packets import MODELS, URLS
from tests.v21r_cases import KEYS
from tests.v21r_review import assess, review

pytestmark = pytest.mark.skipif(os.name != "nt", reason="DPAPI custody")


@pytest.fixture(autouse=True)
def clock(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr(time, "time", lambda: END - 20 * 86400)
    monkeypatch.setattr(asyncio, "sleep", AsyncMock())


def account(v: int) -> Account:
    return Account(MODELS[v], time.time(), 1, 6024, 13, 78312, True, True, True)


def test_full(tmp_path: Path, capsys: pytest.CaptureFixture[str]) -> None:
    plans = [live.approved(v) for v in range(2)]
    calls = [0, 0]

    def reply(req: httpx.Request) -> httpx.Response:
        v = URLS.index(str(req.url))
        i = calls[v]
        calls[v] += 1
        assert (tmp_path / f"{v}-{i:02}.reserved").exists()
        name = live.ORDER[max(i - 1, 0)]
        assert req.content == plans[v][name]
        if i == 0:
            return httpx.Response(503, json={}, headers={"retry-after": "84"})
        if v and i == 2:
            return httpx.Response(400, json=dict(error=dict(code="json_validate_failed")))
        text = KEYS[name].plan.model_dump_json()
        if v:
            return httpx.Response(
                200,
                json=dict(
                    model=MODELS[v],
                    choices=[dict(finish_reason="stop", message=dict(content=text))],
                    usage=dict(prompt_tokens=100, completion_tokens=20, total_tokens=120),
                ),
            )
        return httpx.Response(
            200,
            json=dict(
                modelVersion=MODELS[v],
                candidates=[dict(finishReason="STOP", content=dict(parts=[dict(text=text)]))],
                usageMetadata=dict(
                    promptTokenCount=100, candidatesTokenCount=20, totalTokenCount=120
                ),
            ),
        )

    def run() -> list[str]:
        return asyncio.run(
            live.run((account(0), account(1)), directory=tmp_path, mock=httpx.MockTransport(reply))
        )

    assert run().count("valid") == 23
    assert calls == [13, 13]
    sleep = asyncio.sleep
    assert isinstance(sleep, AsyncMock)
    assert [x.args[0] for x in sleep.await_args_list] == [84] + [61] * 12 + [84] + [61] * 11
    assert len(assess(tmp_path)) == 26
    assert all(r["metrics"]["understanding"] is None for r in assess(tmp_path))
    assert all(b"meaning" not in p.read_bytes() for p in tmp_path.glob("*.draft"))
    with pytest.raises(ValueError):
        run()
    with patch("builtins.input", return_value="q"):
        review(tmp_path)
    assert len(list(tmp_path.glob("*.draft"))) == 23
    with patch("builtins.input", return_value="y"):
        review(tmp_path)
    assert not list(tmp_path.glob("*.draft"))
    assert len(list(tmp_path.glob("*.judgment"))) == 23
    output = capsys.readouterr().out
    assert "question" in output and "prior" in output
    assert not any(x in output for x in (*MODELS, "metrics", "equivalent", "expected"))
    with patch("time.time", return_value=END - 10 * 86400):
        expired = [r for r in assess(tmp_path) if r.get("expired")]
        assert len(expired) == 23
        assert all(r["metrics"]["valid"] and r["metrics"]["equivalent"] is None for r in expired)


@pytest.mark.parametrize(
    "reason",
    [
        "large",
        "timeout",
        "privacy",
        "billing",
        "interrupted",
        "identity",
        "429",
        "schema",
        "repeat",
    ],
)
def test_stops(tmp_path: Path, reason: str) -> None:
    def respond(req: httpx.Request) -> httpx.Response:
        if reason == "large":
            return httpx.Response(200, content=b"a" * 32769)
        if reason == "timeout":
            raise httpx.ReadTimeout("mock")
        if reason == "privacy":
            return httpx.Response(400, json=dict(error=dict(code="privacy")))
        if reason == "billing":
            return httpx.Response(503, json=dict(cost=1))
        if reason == "interrupted":
            raise KeyboardInterrupt
        if reason == "identity":
            return httpx.Response(200, json=dict(modelVersion="unexpected"))
        if reason == "429":
            return httpx.Response(429, json={})
        if reason == "repeat":
            return httpx.Response(503, json={})
        return httpx.Response(400, json=dict(error=dict(code="invalid_json_schema")))

    def run() -> list[str]:
        return asyncio.run(
            live.run(
                (account(0), account(1)), directory=tmp_path, mock=httpx.MockTransport(respond)
            )
        )

    if reason == "interrupted":
        with pytest.raises(KeyboardInterrupt):
            run()
    else:
        result = run()
        assert len(result) == {"identity": 2, "429": 2, "schema": 2, "repeat": 4}.get(reason, 1)
    assert (tmp_path / "0-00.reserved").exists()
    with pytest.raises(ValueError):
        run()
    assert not list(tmp_path.glob("*.draft"))


def test_expiry(tmp_path: Path) -> None:
    stamp = time.time() - 604800
    receipt = tmp_path / "0-00.reserved"
    receipt.touch()
    os.utime(receipt, (stamp, stamp))
    draft = receipt.with_suffix(".draft")
    draft.touch()
    live.purge(tmp_path)
    assert not draft.exists() and receipt.exists()


def test_preflight(tmp_path: Path) -> None:
    a = account(1)
    for bad in (
        replace(a, requests_left=12),
        replace(a, tokens_left=78311),
        replace(a, zdr=False),
        replace(a, checked=time.time() - 7200),
        replace(a, free_only=False),
    ):
        with pytest.raises(ValueError):
            asyncio.run(
                live.run(
                    (account(0), bad),
                    directory=tmp_path,
                    mock=httpx.MockTransport(lambda req: pytest.fail("sent")),
                )
            )
    with patch.object(live, "packets", return_value={}):
        with pytest.raises(ValueError):
            live.approved(0)
    assert not list(tmp_path.iterdir())
