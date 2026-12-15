"""Synthetic Stage C freeze and operator checks. Never use live credentials."""

import asyncio
import os
import time
from pathlib import Path
from unittest.mock import AsyncMock, patch

import httpx
import pytest

from tests import v21rc as c
from tests.v21_live import END, Account, read_record
from tests.v21_packets import MODELS, URLS
from tests.v21_study import decode
from tests.v21r_live import run
from tests.v21rc_review import review, summarize


def test_freeze() -> None:
    assert tuple(c.KEYS) == c.ORDER
    g, r = c.approved(0), c.approved(1)
    for name, (key, target) in c.KEYS.items():
        google, groq = decode(g[name]), decode(r[name])
        user = google["contents"][0]["parts"][0]["text"]
        assert user == groq["messages"][1]["content"]
        assert set(decode(user.encode())) == {"question", "prior", "locale"}
        assert name not in user and decode(user.encode())["prior"] == []
        assert (
            google["generationConfig"]["responseJsonSchema"]
            == groq["response_format"]["json_schema"]["schema"]
        )
        assert google["systemInstruction"]["parts"][0]["text"] == groq["messages"][0]["content"]
        response = key.model_dump(mode="json")
        metrics = c.score(name, response, owned=True, evidence=True)
        assert metrics["disposition"] and metrics["request_fidelity"] and not metrics["release"]
        assert metrics["compiled"] is (True if target.steps else None)
        assert not c.score(name, response, owned=True, evidence=False)["eligible"]
        if name != "R05":
            assert not c.score(name, response, owned=False, evidence=True)["eligible"]
    with patch.object(c, "bodies", return_value=dict(reversed(list(g.items())))):
        with pytest.raises(ValueError):
            c.approved(0)


def test_independence() -> None:
    rows = [
        dict(
            vendor=0,
            name="R02",
            slot="x",
            status="valid",
            proposal=c.KEYS["R02"][0].model_dump(mode="json"),
        )
    ]
    for role, exposed in (("owner", False), ("bilingual", True)):
        totals = summarize(rows, {"x": dict(role=role, exposed=exposed, choice="yes")})
        assert totals["0-first"]["independent"] == 0 and "joint" not in totals["0-first"]


@pytest.mark.skipif(os.name != "nt", reason="DPAPI")
def test_live_mock(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
) -> None:
    monkeypatch.setattr(time, "time", lambda: END - 20 * 86400)
    sleep = AsyncMock()
    monkeypatch.setattr(asyncio, "sleep", sleep)
    plans = [c.approved(i) for i in range(2)]
    calls = [0, 0]

    def reply(req: httpx.Request) -> httpx.Response:
        v = URLS.index(str(req.url))
        n = calls[v]
        calls[v] += 1
        name = c.ORDER[max(0, n - 1)]
        assert req.content == plans[v][name]
        assert (tmp_path / f"{v}-{n:02}.reserved").exists()
        if n == 0:
            return httpx.Response(503, json={}, headers={"Retry-After": "130" if v else "70"})
        content = c.KEYS[name][0].model_dump_json()
        if v:
            return httpx.Response(
                200,
                json=dict(
                    model=MODELS[v],
                    choices=[dict(finish_reason="stop", message=dict(content=content))],
                    usage=dict(prompt_tokens=100, completion_tokens=20, total_tokens=120),
                ),
            )
        return httpx.Response(
            200,
            json=dict(
                modelVersion=MODELS[v],
                candidates=[dict(finishReason="STOP", content=dict(parts=[dict(text=content)]))],
                usageMetadata=dict(
                    promptTokenCount=100, candidatesTokenCount=20, totalTokenCount=120
                ),
            ),
        )

    def execute() -> list[str]:
        a, b = [Account(m, time.time(), 1, 6024, 9, 54216, True, True, True) for m in MODELS]
        return asyncio.run(
            run((a, b), mock=httpx.MockTransport(reply), directory=tmp_path, stage_c=True)
        )

    assert execute().count("valid") == 16 and calls == [9, 9]
    assert [x.args[0] for x in sleep.await_args_list] == [120] + [61] * 8 + [130] + [61] * 7
    assert decode((tmp_path / "stage.lock").read_bytes())["tokens"] == 108432
    with pytest.raises(ValueError):
        execute()
    with patch("builtins.input", side_effect=["bilingual", "n", "s", "q"]):
        review(tmp_path)
    assert len(list(tmp_path.glob("*.draft"))) == 16
    vote = next(tmp_path.glob("*.judgment"))
    assert read_record(vote)["choice"] == "skipped" and b"skipped" not in vote.read_bytes()
    with patch("builtins.input", side_effect=["bilingual", "n", "n"] + ["y"] * 14):
        review(tmp_path)
    assert len(list(tmp_path.glob("*.judgment"))) == 16 and not list(tmp_path.glob("*.draft"))
    total = read_record(tmp_path / "review.aggregate")
    assert sum(x.get("joint", 0) for x in total.values()) == 14
    assert total["0-first"]["valid"] == 7 and total["1-retry"]["valid"] == 1
    out = capsys.readouterr().out
    assert not any(word in out for word in (*MODELS, "request_fidelity", "R01", "expected"))
