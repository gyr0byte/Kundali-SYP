"""Deletion request boundary and fail-closed behavior on non-PostgreSQL."""

from datetime import timedelta
from typing import Any

import pytest
from fastapi.testclient import TestClient
from sqlalchemy.orm import Session

from app.api.v1 import privacy
from app.core.config import Settings
from app.core.security import create_access_token
from app.db.models import User
from app.services.account_erasure import ErasureUnauthorized


def test_requires_real_erasure_support(
    client: TestClient, db_session: Session, user_factory: Any, test_settings: Settings
) -> None:
    user = user_factory()
    identifier = user.id
    token = create_access_token(
        str(identifier), user.role, test_settings.JWT_SECRET, timedelta(minutes=5)
    )
    response = client.request(
        "DELETE",
        "/api/v1/me",
        headers={"Authorization": f"Bearer {token}"},
        json={"password": "fixture password", "confirm": True},
    )
    assert response.status_code == 503
    assert response.headers["Cache-Control"] == "no-store"
    assert db_session.get(User, identifier) is not None


def test_credential_rate_limit_and_bounded_json(
    client: TestClient,
    user_factory: Any,
    test_settings: Settings,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    user = user_factory()
    token = create_access_token(
        str(user.id), user.role, test_settings.JWT_SECRET, timedelta(minutes=5)
    )
    headers = {"Authorization": f"Bearer {token}"}
    calls = []

    def deny(*args: object) -> None:
        calls.append(True)
        raise ErasureUnauthorized

    monkeypatch.setattr(privacy, "erase_account", deny)
    malformed = client.request(
        "DELETE", "/api/v1/me", headers=headers, content=b'{"password":"private-marker", "confirm":'
    )
    assert malformed.status_code == 422 and "private-marker" not in malformed.text
    for expected in (401, 401, 401, 429):
        result = client.request(
            "DELETE",
            "/api/v1/me",
            headers=headers,
            json={"password": "private-marker", "confirm": True},
        )
        assert result.status_code == expected and "private-marker" not in result.text
        assert result.headers["Cache-Control"] == "no-store"
    assert len(calls) == 3 and int(result.headers["Retry-After"]) > 0
