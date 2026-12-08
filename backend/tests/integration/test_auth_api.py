from datetime import timedelta
from secrets import token_urlsafe
from typing import Any
from urllib.parse import parse_qs, urlsplit

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.core.clock import FrozenClock
from app.core.config import Settings
from app.core.dependencies import get_mailer
from app.core.permissions import UserRole
from app.core.security import hash_token
from app.db.models import PasswordResetToken

_EMAIL = "password-workflow@example.com"


def _password() -> str:
    return token_urlsafe(24)


def _login(client: TestClient, password: str) -> dict[str, str]:
    response = client.post("/api/v1/auth/login", json={"email": _EMAIL, "password": password})
    assert response.status_code == 200
    return response.json()  # type: ignore[no-any-return]


def _refresh(client: TestClient, tokens: dict[str, str]) -> int:
    return client.post(
        "/api/v1/auth/refresh", json={"refresh_token": tokens["refresh_token"]}
    ).status_code


def test_reset_validation_does_not_echo_the_request_body(client: TestClient) -> None:
    submitted_token = token_urlsafe(32)
    invalid_password = token_urlsafe(3)
    response = client.post(
        "/api/v1/auth/reset-password",
        json={"token": [submitted_token], "new_password": invalid_password},
    )
    assert response.status_code == 422
    if submitted_token in response.text or invalid_password in response.text:
        raise AssertionError("Password reset validation returned submitted credentials")


def test_register_flow(client: TestClient) -> None:
    """POST /api/v1/auth/register creates user and returns 201."""
    resp = client.post(
        "/api/v1/auth/register",
        json={"email": "asha@example.com", "password": "SecurePassword2026!"},
    )
    assert resp.status_code == 201
    data = resp.json()
    assert data["email"] == "asha@example.com"
    assert data["role"] == "user"
    assert "password" not in data

    # Duplicate registration returns 400
    dup_resp = client.post(
        "/api/v1/auth/register",
        json={"email": "asha@example.com", "password": "SecurePassword2026!"},
    )
    assert dup_resp.status_code == 400


def test_login_and_me_flow(client: TestClient, user_factory: Any) -> None:
    """POST /api/v1/auth/login returns token pair; GET /api/v1/me returns user."""
    user_factory(email="asha@example.com", password="SecurePassword2026!")

    # Login with valid credentials
    resp = client.post(
        "/api/v1/auth/login",
        json={"email": "asha@example.com", "password": "SecurePassword2026!"},
    )
    assert resp.status_code == 200
    data = resp.json()
    assert "access_token" in data
    assert "refresh_token" in data

    token = data["access_token"]

    # Access GET /api/v1/me
    me_resp = client.get("/api/v1/me", headers={"Authorization": f"Bearer {token}"})
    assert me_resp.status_code == 200
    assert me_resp.json()["email"] == "asha@example.com"

    # GET /api/v1/me without token returns 401
    anon_resp = client.get("/api/v1/me")
    assert anon_resp.status_code == 401


def test_token_refresh_flow(client: TestClient, user_factory: Any) -> None:
    """POST /api/v1/auth/refresh returns new token pair and revokes previous token."""
    user_factory(email="asha@example.com", password="SecurePassword2026!")

    login_resp = client.post(
        "/api/v1/auth/login",
        json={"email": "asha@example.com", "password": "SecurePassword2026!"},
    )
    tokens = login_resp.json()
    refresh_token = tokens["refresh_token"]

    # Refresh
    ref_resp = client.post(
        "/api/v1/auth/refresh",
        json={"refresh_token": refresh_token},
    )
    assert ref_resp.status_code == 200
    new_tokens = ref_resp.json()
    assert "access_token" in new_tokens
    assert "refresh_token" in new_tokens
    assert new_tokens["refresh_token"] != refresh_token


def test_logout_endpoints(client: TestClient, user_factory: Any) -> None:
    """POST /api/v1/auth/logout (public 204) and POST /api/v1/auth/logout-all (auth 204)."""
    user_factory(email="asha@example.com", password="SecurePassword2026!")

    login_resp = client.post(
        "/api/v1/auth/login",
        json={"email": "asha@example.com", "password": "SecurePassword2026!"},
    )
    tokens = login_resp.json()

    # Public logout with refresh token
    logout_resp = client.post(
        "/api/v1/auth/logout",
        json={"refresh_token": tokens["refresh_token"]},
    )
    assert logout_resp.status_code == 204

    # Logout with unknown token still returns 204
    anon_logout = client.post(
        "/api/v1/auth/logout",
        json={"refresh_token": "unknown-token-string"},
    )
    assert anon_logout.status_code == 204

    # Authenticated logout-all
    logout_all_resp = client.post(
        "/api/v1/auth/logout-all",
        headers={"Authorization": f"Bearer {tokens['access_token']}"},
    )
    assert logout_all_resp.status_code == 204


@pytest.mark.parametrize("role", list(UserRole))
def test_change_password_flow(client: TestClient, user_factory: Any, role: UserRole) -> None:
    old_password, new_password = _password(), _password()
    user_factory(email=_EMAIL, password=old_password, role=role)
    tokens, peer_session = _login(client, old_password), _login(client, old_password)
    headers = {"Authorization": f"Bearer {tokens['access_token']}"}
    endpoint = "/api/v1/auth/change-password"
    valid = {"old_password": old_password, "new_password": new_password}
    assert client.post(endpoint, json=valid).status_code == 401
    wrong = client.post(endpoint, headers=headers, json={**valid, "old_password": _password()})
    assert wrong.status_code == 400
    assert wrong.json() == {"detail": "Invalid current password"}
    assert (
        client.post(endpoint, headers=headers, json={**valid, "new_password": "short"}).status_code
        == 422
    )
    assert _refresh(client, tokens) == 200
    latest_session = _login(client, old_password)

    change = client.post(endpoint, headers=headers, json=valid)
    assert change.status_code == 204
    assert change.headers["cache-control"] == "no-store"
    assert _refresh(client, latest_session) == _refresh(client, peer_session) == 401
    # Access JWTs are signed, short-lived credentials without a revocation lookup.
    assert client.get("/api/v1/me", headers=headers).status_code == 200
    assert (
        client.post(
            "/api/v1/auth/login", json={"email": _EMAIL, "password": old_password}
        ).status_code
        == 401
    )
    assert _login(client, new_password)["token_type"] == "bearer"


def test_forgot_and_reset_password_flow(
    client: TestClient,
    user_factory: Any,
    db_session: Session,
    test_clock: FrozenClock,
    test_settings: Settings,
) -> None:
    old_password, new_password = _password(), _password()
    user_factory(email=_EMAIL, password=old_password)
    messages: list[tuple[str, str]] = []

    class TestMailer:
        def send_password_reset_email(
            self, to_email: str, reset_token: str, reset_url: str
        ) -> None:
            if to_email != _EMAIL:
                raise AssertionError("Unexpected recovery recipient")
            messages.append((reset_token, reset_url))

    client.app.dependency_overrides[get_mailer] = TestMailer
    unknown = client.post(
        "/api/v1/auth/forgot-password", json={"email": "different-user@example.com"}
    )
    assert not messages
    known = client.post("/api/v1/auth/forgot-password", json={"email": _EMAIL})
    assert known.status_code == unknown.status_code == 202
    assert known.content == unknown.content == b""
    assert known.headers["cache-control"] == unknown.headers["cache-control"] == "no-store"
    assert len(messages) == 1
    first_token, url = messages[0]
    parsed = urlsplit(url)
    assert parsed.path == "/auth/reset-password"
    assert not parsed.query
    if parse_qs(parsed.fragment).get("token") != [first_token]:
        raise AssertionError("The issued password reset credential must be in the fragment")
    token_row = db_session.scalar(
        select(PasswordResetToken).where(PasswordResetToken.token_hash == hash_token(first_token))
    )
    assert token_row is not None and token_row.used_at is None
    endpoint = "/api/v1/auth/reset-password"
    invalid = client.post(endpoint, json={"token": token_urlsafe(32), "new_password": new_password})
    assert invalid.status_code == 400
    test_clock.advance(timedelta(minutes=test_settings.RESET_TOKEN_EXPIRE_MINUTES))
    expired = client.post(endpoint, json={"token": first_token, "new_password": new_password})
    assert expired.status_code == 400

    assert client.post("/api/v1/auth/forgot-password", json={"email": _EMAIL}).status_code == 202
    assert len(messages) == 2
    raw_token = messages[1][0]
    tokens, another_session = _login(client, old_password), _login(client, old_password)
    rejected = client.post(endpoint, json={"token": raw_token, "new_password": "password123"})
    # This policy rejection must leave the link usable.
    assert rejected.status_code == 400
    valid = {"token": raw_token, "new_password": new_password}
    reset = client.post(endpoint, json=valid)
    assert reset.status_code == 204
    assert reset.headers["cache-control"] == "no-store"
    assert client.post(endpoint, json=valid).status_code == 400
    assert _refresh(client, tokens) == _refresh(client, another_session) == 401
    assert (
        client.post(
            "/api/v1/auth/login", json={"email": _EMAIL, "password": old_password}
        ).status_code
        == 401
    )
    assert _login(client, new_password)["token_type"] == "bearer"


def test_login_rate_limit_preserves_retry_after(client: TestClient) -> None:
    data = {"email": "test-rate-limit@example.com", "password": _password()}
    for _ in range(5):
        assert client.post("/api/v1/auth/login", json=data).status_code == 401
    limited = client.post("/api/v1/auth/login", json=data)
    assert limited.status_code == 429
    assert int(limited.headers["retry-after"]) > 0
