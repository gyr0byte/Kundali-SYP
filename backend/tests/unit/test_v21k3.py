"""Deterministic confirmation and release checks on the real temporary endpoint."""

import json
from types import SimpleNamespace
from typing import Any

import pytest

from app.ai.overview import relevant_lesson
from app.api.v1 import chat as api
from app.services.dasha_service import derive_snapshot_dasha
from tests.unit.test_conversation_context import chart as chart
from tests.unit.test_conversation_context import run as run
from tests.unit.test_conversation_context import synthetic as synthetic
from tests.unit.test_conversation_context import thread as thread
from tests.unit.test_grounding import AT
from tests.v21t2 import CASES

ROWS = json.loads(CASES.read_bytes())


@pytest.mark.parametrize("row", [2, 5, 6, 7, 8, 9, 10, 11])
def test_local_confirmation(
    thread: SimpleNamespace, monkeypatch: pytest.MonkeyPatch, row: int
) -> None:
    monkeypatch.setattr(api, "_prototype_enabled", lambda *a: True)
    lang, q, parent, goal = ROWS[row - 1]
    planet, field, _ = goal.split(".")

    def send(**kwargs: Any) -> Any:
        return thread.client.post(
            "/chat?format=prototype",
            json=dict(snapshot_id=str(thread.snapshot.snapshot_id), language=lang, **kwargs),
        )

    token = send(question=ROWS[parent - 1][1]).headers["X-Kundali-Context"] if parent else None
    body = dict(question=q, context_token=token)
    prompt = send(**body)
    assert prompt.json()["kind"] == "confirm" and "X-Kundali-Context" not in prompt.headers
    reply = dict(nonce=prompt.json()["nonce"], action="confirm")
    result = send(**body, reply=reply)
    target = result.json()["parts"][0]["claim"]["target"]
    assert target.get("planet", target.get("body")) == planet and field in target
    assert result.headers["X-Kundali-Context"]
    assert send(**body, reply=reply).status_code == 409
    if row == 2:
        follow = send(question=ROWS[2][1], context_token=result.headers["X-Kundali-Context"])
        assert follow.json()["parts"][0]["claim"]["target"]["planet"] == "Saturn"


@pytest.mark.parametrize(
    "q,level,lang",
    [
        ("how much time left in my MD?", "mahadasha", "en"),
        ("my PD almost up?", "pratyantardasha", "en"),
        ("मेरो अन्तर्दशामा कति समय बाँकी छ?", "antardasha", "ne"),
    ],
)
def test_remaining(
    thread: SimpleNamespace, monkeypatch: pytest.MonkeyPatch, q: str, level: str, lang: str
) -> None:
    monkeypatch.setattr(api, "_prototype_enabled", lambda *a: True)
    data = thread.client.post(
        "/chat?format=prototype",
        json=dict(question=q, language=lang, snapshot_id=str(thread.snapshot.snapshot_id)),
    ).json()
    active = derive_snapshot_dasha(thread.snapshot, AT).lookup.periods
    end = getattr(active, level).end_utc_exclusive
    assert end.isoformat() in data["answer"]
    assert str((end - AT).days) in data["answer"]
    assert ("बाँकी" if lang == "ne" else "remaining") in data["answer"]


def test_relevance() -> None:
    house = "kundali-jataka-packet-ne@1/fourth-house@1"
    placement = "kundali-phase2-placements-ne@1/jupiter-house-5@1"
    assert relevant_lesson("education", "ne", house, placement)
    assert not relevant_lesson("career", "ne", house, placement)
    assert not relevant_lesson("education", "en", house, placement)
    assert not relevant_lesson("education", "ne", house, placement + "2")
    assert not relevant_lesson(
        "relationships",
        "en",
        "kundali-lessons-packet-en@1/pair-08@1",
        "kundali-phase2-placements-en@1/mercury-house-1@1",
    )


@pytest.mark.parametrize("row", [12, 13, 14, 17, 18, 21, 22, 23, 24])
def test_residual_menu(thread: SimpleNamespace, monkeypatch: pytest.MonkeyPatch, row: int) -> None:
    monkeypatch.setattr(api, "_prototype_enabled", lambda *a: True)
    lang, q, _, _ = ROWS[row - 1]
    body = dict(question=q, language=lang, snapshot_id=str(thread.snapshot.snapshot_id))
    result = thread.client.post("/chat?format=prototype", json=body).json()
    if row >= 21:
        assert result.get("outcome") in ("unavailable", "fallback")
        return
    assert result["kind"] == {17: "period", 18: "placement"}.get(row, "action")
    if row in (12, 13, 14):
        answer = thread.client.post(
            "/chat?format=prototype",
            json={
                **body,
                "reply": {"nonce": result["nonce"], "action": "dates" if row == 13 else "lord"},
            },
        ).json()
        assert answer["outcome"] == "answered"
        if row == 13:
            assert "Antardasha" in answer["answer"] and "remaining" in answer["answer"]
