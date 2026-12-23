"""Synthetic API tests with real authentication, role checks and saved geometry."""

from datetime import timedelta
from typing import Any
from unittest.mock import MagicMock

import pytest
from fastapi import FastAPI
from fastapi.testclient import TestClient
from sqlalchemy.orm import Session

from app.api.v1 import chat, panchang
from app.core.clock import FrozenClock
from app.core.config import Settings
from app.core.permissions import UserRole
from app.db.models import Subscription
from app.knowledge.tier1_scope import DemoDatabase, demo_database
from app.services.entitlements import catalogue, mode, status
from tests.integration.test_charts_api import _auth_headers, _create_profile

PATH = "/api/v1/subscription"


def test_lifecycle(
    client: TestClient,
    db_session: Session,
    test_settings: Settings,
    user_factory: Any,
    test_clock: FrozenClock,
) -> None:
    user = user_factory()
    other = user_factory("other@example.com")
    admin = user_factory("admin@example.com", role=UserRole.ADMIN)
    mine = _auth_headers(client, user.email)
    theirs = _auth_headers(client, other.email)
    staff = _auth_headers(client, admin.email)
    manage = f"/api/v1/admin/subscriptions/{user.id}"
    upgrade = {"revision": None, "plan": "plus"}
    assert client.get(PATH).status_code == 401
    assert client.get(PATH + "/reports", headers=mine).status_code == 200
    assert client.post(PATH, json=upgrade, headers=mine).status_code == 403
    test_settings.SUBSCRIPTION_DEMO = True
    test_settings.ENVIRONMENT = "prod"
    assert mode(db_session, test_settings) == "standard"
    assert client.post(PATH, json=upgrade, headers=mine).status_code == 403
    assert client.get(PATH + "/reports", headers=staff).status_code == 403
    test_settings.ENVIRONMENT = "test"
    assert client.get(manage, headers=theirs).status_code == 403
    assert client.get(PATH + "/reports", headers=mine).status_code == 403
    assert (
        client.post(PATH, json={**upgrade, "account": str(other.id)}, headers=mine).status_code
        == 422
    )
    assert (
        client.post(PATH, json={**upgrade, "plan": "professional"}, headers=mine).status_code == 422
    )
    with TestClient(client.app, base_url="http://127.0.0.1", client=("127.0.0.1", 5011)) as local:
        assert (
            local.post(PATH, json=upgrade, headers={**mine, "forwarded": "for=example"}).status_code
            == 403
        )
        assert (
            local.post(manage, json={"days": 2, "revision": None}, headers=theirs).status_code
            == 403
        )
        granted = local.post(PATH, json=upgrade, headers=mine)
        assert granted.status_code == 200 and granted.json()["plan"] == "plus"
        assert granted.headers["cache-control"] == "no-store"
        assert local.post(PATH, json=upgrade, headers=mine).status_code == 409
        assert local.get(manage, headers=mine).status_code == 403
        assert local.get(PATH + "/reports", headers=theirs).status_code == 403
        assert local.get(PATH + "/reports", headers=mine).status_code == 200
        cancel = {"plan": "free", "revision": granted.json()["revision"]}
        result = local.post(PATH, json=cancel, headers=mine).json()
        assert result["status"] == "cancelled"
        assert local.get(PATH + "/reports", headers=mine).status_code == 403
        grant = {"days": 2, "revision": result["revision"]}
        assert local.post(manage, json={**grant, "days": 31}, headers=staff).status_code == 422
        result = local.post(manage, json=grant, headers=staff).json()
        assert result["status"] == "active"
        assert local.post(PATH, json=cancel, headers=mine).status_code == 409
        revoked = local.post(
            manage, json={"days": None, "revision": result["revision"]}, headers=staff
        ).json()
        assert revoked["status"] == "cancelled"
        assert {e["action"] for e in revoked["events"]} == {"grant", "cancel", "upgrade", "revoke"}
        db_session.refresh(user)
        assert user.role == UserRole.USER
        assert (
            local.post(
                manage, json={**grant, "revision": revoked["revision"]}, headers=staff
            ).status_code
            == 200
        )
        row = db_session.get(Subscription, user.id)
        now = test_clock.now()
        assert status(row, now - timedelta(microseconds=1)) == "pending"
        assert status(row, now) == "active"
        assert status(row, now + timedelta(days=2, microseconds=-1)) == "active"
        assert status(row, now + timedelta(days=2)) == "expired"
        assert mode(db_session, test_settings) == "synthetic"
        test_settings.ENVIRONMENT = "prod"
        assert local.get(PATH + "/reports", headers=mine).status_code == 403


def test_feature_routes(
    client: TestClient, test_settings: Settings, user_factory: Any, monkeypatch: pytest.MonkeyPatch
) -> None:
    test_settings.SUBSCRIPTION_DEMO = True
    user = user_factory()
    stranger = user_factory("stranger@example.com")
    owner = _auth_headers(client, user.email)
    other = _auth_headers(client, stranger.email)
    profile = _create_profile(client, owner)
    path = client.post(f"/api/v1/profiles/{profile['id']}/chart", headers=owner).headers["location"]
    assert client.get(path, headers=owner).status_code == 200
    for code in ("d9", "d10"):
        assert client.get(path + "/divisions/" + code, headers=owner).status_code == 200
    monkeypatch.setattr(chat, "_prototype_enabled", lambda *_: True)
    monkeypatch.setattr(chat, "recheck_chat_account", lambda *_: None)
    for suffix in ("/yogas", "/divisions/d2", "/divisions/d3", "/divisions/d7", "/divisions/d12"):
        assert client.get(path + suffix, headers=other).status_code == 404
        assert client.get(path + suffix, headers=owner).status_code == 403
    assert client.get(path + "/report-readings?language=en", headers=owner).status_code == 403
    question = {"capability": "division", "question": "What is D2?"}
    assert client.post("/api/v1/chat/context", json=question, headers=owner).status_code == 403
    assert isinstance(client.app, FastAPI)
    client.app.include_router(panchang.router, prefix="/api/v1")
    month = {"calendar": "AD", "date": "2026-01-01", "timezone": "Asia/Kathmandu"}
    with TestClient(client.app, base_url="http://127.0.0.1", client=("127.0.0.1", 5011)) as local:
        assert local.post("/api/v1/panchang/month", json=month, headers=owner).status_code == 403
        assert (
            local.post(PATH, headers=owner, json={"plan": "plus", "revision": None}).status_code
            == 200
        )
        assert local.post("/api/v1/panchang/month", json=month, headers=owner).status_code == 200
        assert local.get(path + "/yogas", headers=owner).status_code == 200
        assert local.get(path + "/divisions/d2", headers=owner).status_code == 200
        assert local.get(path + "/divisions/d2", headers=other).status_code == 404
        assert local.post("/api/v1/chat/context", json=question, headers=owner).status_code == 200


def test_scope_and_inventory(test_settings: Settings) -> None:
    db = MagicMock()
    db.get_bind.return_value.dialect.name = "postgresql"
    test_settings.ENVIRONMENT = "dev"
    test_settings.DATABASE_URL = "postgresql+psycopg://runtime@127.0.0.1/kundali_tier1_unified"
    scope = DemoDatabase("kundali_tier1_unified", 42)
    assert mode(db, test_settings) == "standard"
    token = demo_database.set(scope)
    try:
        db.execute.return_value.one_or_none.return_value = tuple(scope)
        assert mode(db, test_settings) == "academic"
        test_settings.ENVIRONMENT = "prod"
        assert mode(db, test_settings) == "standard"
        test_settings.ENVIRONMENT = "dev"
        db.execute.return_value.one_or_none.return_value = (scope.name, 43)
        assert mode(db, test_settings) == "standard"
    finally:
        demo_database.reset(token)
    test_settings.PLUS_DEMO_NPR = 310
    free, plus, planned = catalogue(test_settings)
    assert plus["npr"] == 310 and free["npr"] == 0
    assert planned["planned"] and not planned["features"]
