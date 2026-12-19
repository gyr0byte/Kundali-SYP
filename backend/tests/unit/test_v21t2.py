"""V2.1T.2 synthetic provider and application boundaries."""

import json
from hashlib import sha256
from types import SimpleNamespace
from unittest.mock import Mock

import pytest
from fastapi.testclient import TestClient
from httpx2 import Response

from app.ai.hosted_selector import GroqSelector
from app.ai.semantic_fallback import ChoiceRequest, options
from app.api.v1 import chat as api
from app.core.config import Settings
from app.services import chat_service as chat
from tests.unit.test_conversation_context import chart as chart
from tests.unit.test_conversation_context import run as run
from tests.unit.test_conversation_context import synthetic as synthetic
from tests.unit.test_conversation_context import thread as thread
from tests.v21t2 import FrozenBatch, mock_exchange, packets


@pytest.mark.parametrize(
    "value",
    [
        b'{"choice":"house","planet":"Mars"}',
        b'{"choice":"sign","choice":"house"}',
        b'{"choice":"get_active_dasha"}',
        b'{"choice":true}',
        b'{"choice":"sign"}',
        b'{"choice":"abstain"}',
        b"x" * 25000,
    ],
)
def test_untrusted_choice(value: bytes) -> None:
    q = "my moon house pls"
    menu = options(q, ())
    assert menu and menu.select(lambda _: value, q) is None


def test_only_reviewed_synthetic_bytes() -> None:
    bodies = packets()
    exchange = Mock(side_effect=mock_exchange)
    provider = GroqSelector(exchange, frozenset(sha256(b).hexdigest() for b in bodies.values()))
    for body in bodies.values():
        packet = json.loads(body)
        assert len(body) < 1500
        assert set(json.loads(packet["messages"][1]["content"])) == {"anchor", "question"}
        assert json.loads(provider(body))["choice"] in {
            "sign",
            "house",
            "nakshatra",
            "pada",
            "lord",
            "dates",
        }
    with pytest.raises(ValueError):
        provider(next(iter(bodies.values())) + b" ")
    assert exchange.call_count == len(bodies)


@pytest.mark.parametrize(
    "q",
    [
        "my friend's Venus house",
        "her Moon sign",
        "my Moon sign and my Mars house",
        "my AD next year",
        "my AD 2029",
        "my email a@b.com",
        "my Moon sign predict marriage",
        "oops swap for Mercury",
        "my MD and AD",
        "my Mars sign house",
    ],
)
def test_no_menu(q: str) -> None:
    assert options(q, ()) is None


@pytest.mark.parametrize("mode", ["enabled", "off", "ordinary", "timeout", "malformed", "changed"])
def test_application(
    thread: SimpleNamespace, test_settings: Settings, monkeypatch: pytest.MonkeyPatch, mode: str
) -> None:
    s = thread
    monkeypatch.setattr(api, "_prototype_enabled", lambda *a: True)
    monkeypatch.setattr(test_settings, "ENVIRONMENT", "dev")
    monkeypatch.setattr(test_settings, "ASSISTANT_PROTOTYPE_ENABLED", True)
    monkeypatch.setattr(test_settings, "ASSISTANT_SEMANTIC_FALLBACK_ENABLED", mode != "off")

    def select(request: ChoiceRequest) -> bytes:
        assert isinstance(request, ChoiceRequest)
        if mode == "timeout":
            raise TimeoutError
        if mode == "changed":
            monkeypatch.setattr(chat, "recheck_owned_snapshot_evidence", lambda *a, **kw: None)
        return b'{"choice":"house"}' if mode != "malformed" else b'{"choice":"sign"}'

    s.app.state.semantic_selector = Mock(side_effect=select)

    client: TestClient = s.client

    def post(q: str) -> Response:
        return client.post(
            "/chat?format=" + ("parts-v1" if mode == "ordinary" else "prototype"),
            json={"question": q, "snapshot_id": str(s.snapshot.snapshot_id)},
        )

    for q in (
        "my Moon sign",
        "my Mercury sign and Saturn house",
        "Where is my Moon?",
        "Tell me her AD dates pls",
        "my Moon sign and predict my exam score",
        "What does my chart say about my studies?",
    ):
        post(q)
    s.app.state.semantic_selector.assert_not_called()
    response = post("mero budh kun ghar ma xa ni?")
    assert s.app.state.semantic_selector.call_count == int(mode not in {"off", "ordinary"})
    if mode == "changed":
        assert response.status_code == 404
    elif mode == "enabled":
        data = response.json()
        assert data["outcome"] == "answered"
        assert data["parts"][0]["claim"]["target"]["planet"] == "Mercury"
        assert response.headers["X-Kundali-Context"]
    else:
        assert response.json()["outcome"] == "unavailable"


@pytest.mark.parametrize("mode", ["replay", "out_of_order", "timeout", "bad_model", "all"])
def test_frozen_batch(mode: str) -> None:
    exchange = Mock(side_effect=mock_exchange)
    batch = FrozenBatch(exchange)
    first, *rest = packets().values()
    if mode == "all":
        for body in (first, *rest):
            batch(body)
    elif mode == "replay":
        batch(first)
    elif mode == "timeout":
        exchange.side_effect = TimeoutError
        with pytest.raises(TimeoutError):
            batch(first)
    elif mode == "bad_model":
        exchange.side_effect = lambda _: b'{"model":"other"}'
        with pytest.raises(ValueError):
            batch(first)
    else:
        with pytest.raises(ValueError):
            batch(rest[0])
    with pytest.raises(ValueError):
        batch(first)
    with pytest.raises(ValueError):
        batch(rest[0])
    assert exchange.call_count == (13 if mode == "all" else int(mode != "out_of_order"))
