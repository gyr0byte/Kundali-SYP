"""Operator failure-path tests with synthetic records, no provider or local login."""

import time
from pathlib import Path
from typing import Any

import httpx
import pytest

from tests.v21s_review import RESERVATION
from tests.v21sl import send
from tests.v21sl_app import verify
from tests.v21sl_custody import BUDGET, SLOTS, Ledger, hold


def test_once(tmp_path: Path) -> None:
    now = int(time.time())
    book = Ledger(tmp_path, "test", now)
    assert len(SLOTS) == len(set(SLOTS)) == 19 and BUDGET == 19 * RESERVATION
    with pytest.raises(ValueError):
        book.reserve("01", b"x")
    book.reserve("02", b"x")
    with pytest.raises(ValueError):
        Ledger(tmp_path, "test", now)
    with pytest.raises(ValueError):
        book.reserve("02", b"x")
    book.finish("02", dict(status=200))
    with pytest.raises(ValueError):
        book.reserve("03", b"x")
    book.last = 0
    book.checked = now - 7201
    with pytest.raises(ValueError):
        book.reserve("03", b"x")


def test_custody(tmp_path: Path) -> None:
    def fail(_: bytes) -> None:
        raise ValueError

    with pytest.raises(ValueError):
        hold(tmp_path, b"mock response", fail)
    assert not list(tmp_path.iterdir())


@pytest.mark.parametrize("status", [302, 401, 429, 500, 503])
def test_no_retries(status: int) -> None:
    seen = []

    def mock(request: httpx.Request) -> httpx.Response:
        seen.append(request.content)
        return httpx.Response(status, headers={"location": "https://invalid.example"})

    with httpx.Client(
        transport=httpx.MockTransport(mock), trust_env=False, follow_redirects=False
    ) as client:
        assert send(client, b"mock", "unused")[:2] == (b"", status)
    assert seen == [b"mock"]


def test_reconcile() -> None:
    from tests.v21sl_score import summarize

    rows = [
        dict(
            slot=k,
            semantic=True,
            executed=k not in {"06", "09", "17", "24"},
            citations=0,
            mode="shadow",
            input=1,
            output=1,
            total=2,
            host_ms=2,
        )
        for k in SLOTS
    ]
    assert summarize(rows)["complete"] == 19 and summarize(rows)["substantive"] == 11
    for r in rows:
        r["executed"] = False
    assert summarize(rows)["complete"] == 5
    with pytest.raises(ValueError):
        summarize(rows[:-1])


def test_stable() -> None:
    expected: dict[str, Any] = {"answer": "demo", "evaluated_at": "earlier"}
    assert verify({**expected, "evaluated_at": "later"}, expected) == 0
    for delta in ({"generation": "unexpected"}, {"answer": "wrong"}, {"citations": ["fake"]}):
        with pytest.raises(ValueError):
            verify({**expected, **delta}, expected)
