"""No accounts, network transport or live provider results."""

import time
from hashlib import sha256
from pathlib import Path
from typing import Any
from unittest.mock import patch

import httpx
import pytest

from tests.v21_live import read_record
from tests.v21_study import decode
from tests.v21h import EXPECTED, LESSON, evaluate, ideal
from tests.v21h_mock import approved, finish_mock, judgment, parse, rehearse
from tests.v21h_packets import CASES, MODEL, URL, manifest
from tests.v21r_expiry import sweep


def structural(spec: dict[str, Any]) -> None:
    if "anyOf" in spec:
        for branch in spec["anyOf"]:
            structural(branch)
    elif spec["type"] == "object":
        assert set(spec["required"]) == set(spec["properties"])
        assert spec["additionalProperties"] is False
        for value in spec["properties"].values():
            structural(value)
    elif spec["type"] == "array":
        structural(spec["items"])
    else:
        assert spec["type"] == "boolean" or spec["type"] == "string" and spec["enum"]


def test_packets() -> None:
    frozen = Path(__file__).parents[1] / "fixtures/v21h-fingerprints.json"
    assert decode(frozen.read_bytes()) == decode(manifest())
    for name, body in approved().items():
        case = CASES[name[:-1]]
        packet = decode(body)
        assert packet["model"] == MODEL and not packet["stream"]
        assert packet["max_completion_tokens"] == 1024 and not packet["include_reasoning"]
        assert packet["reasoning_effort"] == "low" and "tools" not in packet
        system, user = packet["messages"]
        assert system["role"] == "system" and user["role"] == "user"
        assert decode(user["content"].encode()) == dict(
            question=case.question, locale=case.locale, prior=list(case.prior)
        )
        assert all(
            x.encode() not in body
            for x in (
                LESSON,
                "synthetic-3@1",
                "snapshot_id",
                "1999-10-19",
                "2006-10-19",
                "Cancer राशिमा छ।",
            )
        )
        fmt = packet["response_format"]["json_schema"]
        assert fmt["strict"]
        structural(fmt["schema"])


@pytest.mark.parametrize("name", CASES)
def test_paired(name: str) -> None:
    with (
        patch("httpx.Client.send", side_effect=AssertionError),
        patch("httpx.AsyncClient.send", side_effect=AssertionError),
        patch("tests.v21h.ideal", side_effect=AssertionError),
    ):
        a = evaluate(name + "A")
        b = evaluate(name + "B")
    assert a.correct == (name not in ("H01", "H05"))
    assert b.correct == (name != "H08")
    assert a.tools_match == (name != "H01")
    assert b.tools_match == (name != "H08")
    assert not a.extra and not b.extra
    for arm in "CD":
        r = evaluate(name + arm, ideal(name + arm))
        assert r.intent and not r.extra
        assert r.false_rejection == (name == "H08")
        if arm == "C" and name == "H01":
            assert not r.correct and not r.tools and r.status == "unsupported"
        else:
            assert (r.correct, r.slots, r.tools) == (b.correct, b.slots, b.tools)
    if b.correct:
        assert b.covered == len(EXPECTED[name])


def test_no_override() -> None:
    for arm in "CD":
        wrong = evaluate("H07" + arm, ideal("H08" + arm))
        assert not wrong.intent and not wrong.correct and not wrong.tools and not wrong.slots
    assert not evaluate("H08D", ideal("H08D")).tools


def test_no_dispatch_after_integrity_failure(tmp_path: Path) -> None:
    with patch("tests.v21h_mock.evaluate") as check:
        check.return_value.grounded = False
        with pytest.raises(ValueError):
            rehearse(tmp_path, httpx.MockTransport(lambda req: response("H01C")))
    assert len(list(tmp_path.glob("*.reserved"))) == 1
    assert sweep(tmp_path, time.time() + 604801) is None


def response(name: str, **changes: Any) -> httpx.Response:
    data = dict(
        model=MODEL,
        choices=[
            dict(finish_reason="stop", message=dict(role="assistant", content=ideal(name).decode()))
        ],
        usage=dict(prompt_tokens=100, completion_tokens=50, total_tokens=150),
    )
    data.update(changes)
    return httpx.Response(200, json=data)


def test_custody(tmp_path: Path) -> None:
    sequence = iter(approved().items())

    def dispatch(req: httpx.Request) -> httpx.Response:
        name, body = next(sequence)
        assert str(req.url) == URL and req.content == body and "authorization" not in req.headers
        stem = tmp_path / f"{int(name[-1] == 'D')}-{int(name[1:3]) - 1:02}"
        ticket = decode(stem.with_suffix(".reserved").read_bytes())
        assert ticket["sha256"] == sha256(body).hexdigest() and ticket["tokens"] == 6024
        return response(name)

    transport = httpx.MockTransport(dispatch)
    rehearse(tmp_path, transport)
    with pytest.raises(ValueError):
        rehearse(tmp_path, transport)
    results = [read_record(p) for p in tmp_path.glob("*.result")]
    assert len(results) == 16 and sum(r["correct"] for r in results) == 13
    assert sum(r["false_rejection"] for r in results) == 2
    assert all(r["usage"]["total_tokens"] == 150 and r["ms"] >= 0 for r in results)
    for path in tmp_path.glob("*.draft"):
        assert b'"proposal"' not in path.read_bytes()
        judgment(path, "owner", True, "yes", "skip")
    with pytest.raises(FileNotFoundError):
        finish_mock(tmp_path)
    assert len(list(tmp_path.glob("*.draft"))) == 16
    for path in tmp_path.glob("*.draft"):
        judgment(path, "bilingual", False, "skip", "skip")
    finish_mock(tmp_path)
    assert len(read_record(tmp_path / "review.complete")) == 32
    assert not list(tmp_path.glob("*.draft"))


@pytest.mark.parametrize("code", [401, 402, 403, 429, 503])
def test_no_retry(tmp_path: Path, code: int) -> None:
    calls = []

    def fail(req: httpx.Request) -> httpx.Response:
        calls.append(req)
        return httpx.Response(code, json={})

    with pytest.raises(ValueError):
        rehearse(tmp_path, httpx.MockTransport(fail))
    assert len(calls) == len(list(tmp_path.glob("*.reserved"))) == 1
    assert read_record(tmp_path / "0-00.result")["http"] == code


def test_expiry_and_integrity(tmp_path: Path) -> None:
    changes: list[dict[str, Any]] = [
        dict(model="other"),
        dict(cost=1),
        dict(error={"code": "privacy"}),
        dict(usage=dict(prompt_tokens=5001, completion_tokens=1, total_tokens=5002)),
    ]
    for change in changes:
        with pytest.raises(ValueError):
            parse("H01D", response("H01D", **change))

    def stop(req: httpx.Request) -> httpx.Response:
        if len(list(tmp_path.glob("*.reserved"))) == 1:
            return response("H01C")
        raise httpx.ReadTimeout("mock timeout")

    with pytest.raises(httpx.ReadTimeout):
        rehearse(tmp_path, httpx.MockTransport(stop))
    assert len(list(tmp_path.glob("*.reserved"))) == 2
    assert sweep(tmp_path, time.time()) is not None
    assert sweep(tmp_path, time.time() + 604801) is None
    assert not list(tmp_path.glob("*.draft"))
