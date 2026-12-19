"""Frozen pairing, shared control, hard stops and local semantic misses."""

import json
import time
from pathlib import Path
from types import SimpleNamespace

import httpx
import pytest

from tests.v21_live import read_record
from tests.v21_packets import encode
from tests.v21s1_lab import CASES
from tests.v21s1_lab import manifest as previous
from tests.v21s1l import synthetic
from tests.v21s2 import Wire
from tests.v21s3_live import (
    MANIFEST,
    Book,
    batch,
    check,
    components,
    evaluate,
    manifest,
    mock_plan,
    packet,
)


def test_pairs() -> None:
    pins = manifest()
    assert len(set(pins.values())) == 22
    assert list(pins.items()) == list(json.loads(MANIFEST.read_bytes()).items())
    historical = previous()
    assert all((historical[k] == v) == k.endswith("-0") for k, v in pins.items())
    assert not any(k.startswith("01") for k in pins)
    for c in CASES[1:]:
        a, b = (json.loads(packet(c.question, c.parent, r)) for r in (False, True))
        for x in (a, b):
            x.pop("response_format")
            x["messages"].pop(0)
        assert a == b


def test_control() -> None:
    with synthetic() as chart:
        assert len(check(chart)) == 22
        for c in (CASES[2], CASES[5]):
            for arm in (False, True):
                m = evaluate(chart, c, arm, c.parent, mock_plan(c, arm))
                assert m["complete"] == arm and m["grounded"] and m["equivalent"]
        c = CASES[4]
        obj = json.loads(mock_plan(c, True))
        obj["steps"][0]["subject"] = "Sun"
        wire = Wire.model_validate_json(encode(obj))
        assert all(components(c, wire).values())
        result = evaluate(chart, c, True, None, encode(obj))
        assert result["valid"] and not result["translated"] and not result["executed"]
        assert not result["equivalent"] and not result["grounded"]


def test_stop(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    book = Book(tmp_path, "mock", int(time.time()))
    attempts = []

    def reject(request: httpx.Request) -> httpx.Response:
        attempts.append(request.content)
        return httpx.Response(
            400,
            json=dict(
                error=dict(message="hidden", param="response_format", type="invalid_request_error")
            ),
        )

    client = httpx.Client(transport=httpx.MockTransport(reject))
    monkeypatch.setattr(httpx, "Client", lambda **kwargs: client)
    c = CASES[1]
    monkeypatch.setattr("tests.v21s3_live.lab.parent_focus", lambda *args: c.parent)
    first = packet(c.question, c.parent, True)
    with pytest.raises(ValueError):
        batch(
            SimpleNamespace(),
            book,
            {"02-1": first, "02-0": packet(c.question, c.parent, False)},
            False,
        )
    assert attempts == [first]
    assert read_record(tmp_path / "stop") == dict(
        count=1,
        status=400,
        category="invalid_request",
        param="response_format",
        timeout=False,
        phase="transport",
    )
    with pytest.raises(ValueError):
        Book(tmp_path, "mock", int(time.time()))
