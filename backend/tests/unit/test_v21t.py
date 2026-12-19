"""Prototype regressions with synthetic chart evidence."""

from datetime import timedelta
from types import SimpleNamespace
from typing import Any
from uuid import uuid4

import pytest

from app.ai.context_router import route
from app.ai.tool_scope import Operation
from app.api.v1 import chat as api
from app.core import dependencies
from app.core.clock import FrozenClock
from tests.unit.test_conversation_context import chart as chart
from tests.unit.test_conversation_context import run as run
from tests.unit.test_conversation_context import synthetic as synthetic
from tests.unit.test_conversation_context import thread as thread
from tests.unit.test_grounding import AT
from tests.v21s1_lab import CASES, Case
from tests.v21t import ask, label


@pytest.mark.parametrize("case", CASES)
def test_history(case: Case) -> None:
    prior = ask(f"my {case.parent} sign")[1] if case.parent else ()
    data, _, code = ask(case.question, prior)
    gold = "+".join(
        label(x) if isinstance(x, Operation) else "clarify" if x == "clarify_level" else "stop"
        for x in case.expected
    )
    assert code == gold
    if gold == "stop":
        assert data.get("outcome") not in {"partial", "answered"}


@pytest.mark.parametrize("change", ["owner", "session", "snapshot", "expiry", "digest", "valid"])
def test_prototype_context(
    thread: SimpleNamespace, monkeypatch: pytest.MonkeyPatch, change: str
) -> None:
    s = thread
    monkeypatch.setattr(api, "_prototype_enabled", lambda *a: True)

    def send(question: str) -> dict[str, Any]:
        r = s.client.post(
            "/chat?format=prototype",
            json=dict(
                question=question, snapshot_id=str(s.snapshot.snapshot_id), context_token=s.token
            ),
        )
        assert r.status_code == 200
        s.token = r.headers.get("X-Kundali-Context")
        return dict(r.json())

    send("my Mercury sign")
    assert s.token
    if change == "owner":
        s.actor.id = uuid4()
    if change == "session":
        s.session = uuid4()
    if change == "snapshot":
        s.snapshot.snapshot_id = uuid4()
    if change == "expiry":
        s.app.dependency_overrides[dependencies.get_clock] = lambda: FrozenClock(
            AT + timedelta(minutes=15)
        )
    if change == "digest":
        s.stamp.ciphertext_sha256 = b"b" * 32
    result = send("Can you show its house too?")
    if change == "valid":
        assert result["parts"][0]["claim"]["target"]["planet"] == "Mercury"
    else:
        assert not result["parts"] and not s.token


def test_menu() -> None:
    menu = route("Could I get the span of my Antardasha?", ())
    assert menu and not menu.automatic
    assert [label(s.baseline[0]) for s in menu.options] == ["AD.active", "AD.timeline"]
    assert [key for key, _ in menu.choices()] == [0, 1]
    assert not any(menu.choose(i) for i in (-1, 2, True))
    unsupported = route("my antardasha in 2030", ())
    assert unsupported and not unsupported.options
    assert not route("my antardasha and her mahadasha", ())
    assert not route("my mars sign and predict a promotion", ())


def test_context_compound() -> None:
    prior = ask("my Venus sign")[1]
    data, _, code = ask("its house and nakshatra", prior)
    assert code == "Venus.house+Venus.nakshatra" and data["outcome"] == "answered"
    assert ask("its house and predict my future", prior)[0]["outcome"] not in {
        "answered",
        "partial",
    }


def test_fresh_reproducible() -> None:
    from tests.v21t import ROOT, evaluate

    # V2.1T.1 presents ambiguous action pairs as inline prompts. Preserve the
    # frozen artifact and compare every other field, including the candidate set.
    expected = (ROOT / "results.tsv").read_text().splitlines()
    for i, row in enumerate(expected):
        if ".active|" in row and ".timeline" in row:
            expected[i] = row.replace("\tclarify\tfallback\t", "\tclarify\tprompt\t")
    assert evaluate() == expected


@pytest.mark.parametrize(
    "text", ["When does my Dasha end?", "मेरो दशा कहिले सकिन्छ?", "mero dasha kahile sakkinchha?"]
)
def test_level_choice_preserves_end(text: str) -> None:
    from app.api.schemas.chat import ChatRequest
    from app.services.interactive_chat import Choice, recognize
    from app.services.tool_chat import TurnContext

    choice = recognize(ChatRequest(question=text, snapshot_id=uuid4()), TurnContext())
    assert isinstance(choice, Choice)
    assert [label(s.baseline[0]) for s in choice.options.values()] == [
        "MD.timeline",
        "AD.timeline",
        "PD.timeline",
    ]
