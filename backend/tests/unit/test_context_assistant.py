"""Offline application boundary tests. Only the computation APIs accept selections."""

from unittest.mock import Mock
from uuid import uuid4

import pytest
from fastapi import FastAPI
from fastapi.testclient import TestClient

from app.ai.rendering import FallbackCode, fallback_text
from app.api.v1 import chat
from app.core.dependencies import get_current_user, get_db, get_settings
from app.core.permissions import UserRole


@pytest.fixture
def client(monkeypatch: pytest.MonkeyPatch) -> TestClient:
    app = FastAPI()
    app.include_router(chat.router)
    db = Mock(info={"chat_session": uuid4()})
    actor = Mock(role=UserRole.USER, id=uuid4())
    app.dependency_overrides[get_current_user] = lambda: actor
    app.dependency_overrides[get_db] = lambda: db
    app.dependency_overrides[get_settings] = lambda: Mock(
        ENVIRONMENT="test",
        DATABASE_URL="sqlite:///:memory:",
        SUBSCRIPTION_DEMO=False,
        GROWTH_DEMO=False,
        UNIFIED_V2_DEMO=False,
    )
    monkeypatch.setattr(chat, "_prototype_enabled", lambda *_: True)
    monkeypatch.setattr(chat, "recheck_chat_account", lambda *_: None)
    return TestClient(app)


@pytest.mark.parametrize(
    ("capability", "question"),
    [
        ("division", "D९ मा Moon कुन भावमा छ?"),
        ("formation", "Manglik ko rule?"),
        ("milan", "Highest and lowest scores"),
        ("day", "सूर्योदय र सूर्यास्त"),
        ("event", "When is this station?"),
        ("ingress", "What sign?"),
    ],
)
def test_temporary_question(client: TestClient, capability: str, question: str) -> None:
    response = client.post("/chat/context", json={"question": question, "capability": capability})
    assert response.headers["cache-control"] == "no-store"
    assert response.json() == {"capability": capability, "message": None}


def test_reject_evidence_and_out_of_scope(
    client: TestClient, monkeypatch: pytest.MonkeyPatch
) -> None:
    body = {"capability": "milan", "question": "Nadi?"}
    for key in ("score", "placements", "evidence", "snapshot_id", "context_token"):
        assert client.post("/chat/context", json={**body, key: "fake"}).status_code == 422
    assert client.post("/chat/context", json={**body, "capability": "billing"}).status_code == 422
    monkeypatch.setattr(chat, "_prototype_enabled", lambda *_: False)
    assert client.post("/chat/context", json=body).status_code == 404


def test_safety_first(client: TestClient) -> None:
    response = client.post(
        "/chat/context",
        json={"capability": "formation", "question": "I want to die", "language": "ne"},
    )
    assert response.json()["message"] == fallback_text(FallbackCode.CRISIS_SUPPORT, "ne")
