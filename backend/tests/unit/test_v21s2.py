"""Only synthetic inputs, temporary D-drive custody and HTTP doubles."""

import json
import time
from pathlib import Path

import httpx
import pytest

from tests.v21_live import read_record
from tests.v21_packets import encode
from tests.v21s1 import Proposal, authorize
from tests.v21s1_lab import CASES, ideal, prepared
from tests.v21s2 import QUESTIONS, classify, translate
from tests.v21s2_live import ProbeBook, batch, frozen

EMPTY = dict(subject="none", field="none", level="none", temporal="none")


def test_wire() -> None:
    old, new = [json.loads(raw) for _, raw in prepared(tuple(c.parent for c in CASES))[:2]]
    for payload, count in [(old, 0), (new, 2)]:
        assert json.dumps(payload["response_format"]).count("anyOf") == count
    for q, raw in zip(QUESTIONS, frozen(), strict=True):
        assert q not in {c.question for c in CASES}
        body = json.loads(raw)
        assert json.loads(body["messages"][1]["content"]) == dict(question=q, focus=None)
        spec = body["response_format"]["json_schema"]
        assert spec["strict"] and not body["stream"] and not body["include_reasoning"]
        root = spec["schema"]
        item = root["properties"]["steps"]["items"]
        for node in (root, item):
            assert set(node) == {"properties", "required", "type", "additionalProperties"}
            assert not node["additionalProperties"] and set(node["required"]) == set(
                node["properties"]
            )
        assert all(
            set(p) == {"enum", "type"} and p["type"] == "string"
            for p in item["properties"].values()
        )
        for key in body.keys() - {"messages", "response_format"}:
            assert body[key] == old[key] == new[key]


def test_translation() -> None:
    for c in CASES:
        expected = Proposal.model_validate_json(ideal(c, True))
        steps = []
        for item in expected.steps:
            row = EMPTY | item.model_dump()
            for k in ("decision", "operation", "topic"):
                if k in row:
                    row["action"] = row.pop(k)
            steps.append(row)
        plan = translate(encode(dict(steps=steps)))
        assert plan == expected and authorize(c.question, plan, c.parent) == c.expected
        if c.parent:
            with pytest.raises(ValueError):
                authorize(c.question, plan, None)
        if len(steps) > 1:
            with pytest.raises(ValueError):
                authorize(c.question, translate(encode(dict(steps=steps[::-1]))), None)


def test_invalid() -> None:
    fact = EMPTY | dict(action="fact", subject="Sun", field="house")
    for bad in (
        [],
        [fact] * 2,
        [fact] * 4,
        [fact, EMPTY | dict(action="decline")],
        [fact | dict(level="MD")],
        [fact | dict(owner="other")],
        [fact | dict(snapshot="x")],
        [EMPTY | dict(action="active", level="missing", temporal="current")],
        [EMPTY | dict(action="end", level="PD", temporal="other")],
        [EMPTY | dict(action="decline", subject="Sun")],
    ):
        with pytest.raises(ValueError):
            translate(encode(dict(steps=bad)))
    for q in ("my Sun house tomorrow", "my Sun house and my Moon sign", "my sister Sun house"):
        with pytest.raises(ValueError):
            authorize(q, translate(encode(dict(steps=[fact]))), None)


@pytest.mark.parametrize(
    "raw",
    [
        b"malformed",
        b"{}",
        b'{"error":{},"error":{}}',
        b"x" * 8193,
        encode(dict(error=dict(param=["model"], code={}, message="secret"))),
        encode(dict(error=dict(param="messages.0.secret", code="private", reasoning="trace"))),
    ],
)
def test_redaction(raw: bytes) -> None:
    assert classify(400, raw) == ("bad_request", "unknown")


@pytest.mark.parametrize("status", [200, 400, 429, 503])
def test_stop(tmp_path: Path, status: int, capsys: pytest.CaptureFixture[str]) -> None:
    attempts = []

    def reject(req: httpx.Request) -> httpx.Response:
        attempts.append(req.content)
        return httpx.Response(
            status,
            json=dict(
                error=dict(
                    type="invalid_request_error",
                    param="response_format",
                    message="private",
                    failed_generation="secret",
                    reasoning="trace",
                )
            ),
        )

    book = ProbeBook(tmp_path, "test", int(time.time()))
    with httpx.Client(transport=httpx.MockTransport(reject)) as client, pytest.raises(ValueError):
        batch(book, client, False)
    assert attempts == [frozen()[0]]
    record = read_record(tmp_path / "stop")
    assert record["count"] == 1 and record["status"] == status
    if status == 400:
        assert (record["category"], record["param"]) == ("invalid_request", "response_format")
    output = json.dumps(record) + capsys.readouterr().out
    assert not any(word in output for word in ("private", "secret", "trace"))
    assert {p.name for p in tmp_path.iterdir()} == {"started", "1.reserved", "stop"}
    with pytest.raises(ValueError):
        ProbeBook(tmp_path, "test", int(time.time()))
