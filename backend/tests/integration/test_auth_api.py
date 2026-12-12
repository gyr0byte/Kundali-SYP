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
from app.core.mailer import EmailMessage
from app.core.permissions import UserRole
from app.core.security import create_access_token, decode_access_token, decrypt_text, hash_token
from app.db.models import EmailOutbox, EmailPriority, PasswordResetToken

_EMAIL = "password-workflow@example.com"


def _password() -> str:
    return token_urlsafe(24)


def _login(client: TestClient, password: str) -> dict[str, str]:
    response = client.post("/api/v1/auth/login", json={"email": _EMAIL, "password": password})
    assert response.status_code == 200
    return response.json()  # type: ignore[no-any-return]


def _refresh(client: TestClient, tokens: dict[str, str]) -> int:
    return int(
        client.post(
            "/api/v1/auth/refresh", json={"refresh_token": tokens["refresh_token"]}
        ).status_code
    )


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
    for pair in (tokens, new_tokens):
        headers = {"Authorization": f"Bearer {pair['access_token']}"}
        assert client.get("/api/v1/me", headers=headers).status_code == 200
    assert _refresh(client, tokens) == 401
    for pair in (tokens, new_tokens):
        headers = {"Authorization": f"Bearer {pair['access_token']}"}
        assert client.get("/api/v1/me", headers=headers).status_code == 401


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

    assert (
        client.get(
            "/api/v1/me", headers={"Authorization": f"Bearer {tokens['access_token']}"}
        ).status_code
        == 401
    )
    tokens = client.post(
        "/api/v1/auth/login", json={"email": "asha@example.com", "password": "SecurePassword2026!"}
    ).json()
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
    assert client.get("/api/v1/me", headers=headers).status_code == 401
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
    user_factory(email="inactive@example.com", password=old_password, is_active=False)
    key = test_settings.MAIL_OUTBOX_KEY
    assert key is not None

    def current_link() -> tuple[str, str]:
        job = db_session.scalars(
            select(EmailOutbox).where(EmailOutbox.priority == EmailPriority.RECOVERY)
        ).one()
        message = EmailMessage.model_validate_json(decrypt_text(job.payload_enc, key))
        if message.recipient != _EMAIL:
            raise AssertionError("Unexpected recovery recipient")
        link = next(line for line in message.text.splitlines() if line.startswith("http"))
        return parse_qs(urlsplit(link).fragment)["token"][0], link

    unknown = client.post(
        "/api/v1/auth/forgot-password", json={"email": "different-user@example.com"}
    )
    inactive = client.post("/api/v1/auth/forgot-password", json={"email": "inactive@example.com"})
    assert db_session.scalar(select(EmailOutbox.id)) is None
    known = client.post(
        "/api/v1/auth/forgot-password",
        json={"email": _EMAIL},
        headers={"Host": "untrusted.invalid", "X-Forwarded-Host": "untrusted.invalid"},
    )
    throttled = client.post("/api/v1/auth/forgot-password", json={"email": _EMAIL.upper()})
    assert (
        known.status_code
        == unknown.status_code
        == inactive.status_code
        == throttled.status_code
        == 202
    )
    assert known.content == unknown.content == inactive.content == throttled.content == b""
    assert known.headers["cache-control"] == unknown.headers["cache-control"] == "no-store"
    first_token, url = current_link()
    parsed = urlsplit(url)
    assert f"{parsed.scheme}://{parsed.netloc}" == test_settings.KUNDALI_FRONTEND_ORIGIN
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
    raw_token, _ = current_link()
    tokens, another_session = _login(client, old_password), _login(client, old_password)
    exported = client.get(
        "/api/v1/me/export", headers={"Authorization": f"Bearer {tokens['access_token']}"}
    )
    assert exported.status_code == 200
    if b"email_outbox" in exported.content or raw_token.encode() in exported.content:
        raise AssertionError("Export included recovery internals")
    rejected = client.post(endpoint, json={"token": raw_token, "new_password": "password123"})
    # This policy rejection must leave the link usable.
    assert rejected.status_code == 400
    valid = {"token": raw_token, "new_password": new_password}
    reset = client.post(endpoint, json=valid)
    assert reset.status_code == 204
    assert reset.headers["cache-control"] == "no-store"
    assert client.post(endpoint, json=valid).status_code == 400
    for session in (tokens, another_session):
        headers = {"Authorization": f"Bearer {session['access_token']}"}
        assert client.get("/api/v1/me", headers=headers).status_code == 401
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


@pytest.mark.parametrize("route", ["register", "login", "refresh", "logout"])
def test_invalid_credentials_are_private(client: TestClient, route: str) -> None:
    marker = token_urlsafe(16)
    response = client.post(
        f"/api/v1/auth/{route}", json={"password": [marker], "refresh_token": [marker]}
    )
    assert response.status_code == 422
    assert marker not in response.text
    assert response.headers["cache-control"] == "no-store"


def test_configured_lockout_survives_rate_window(
    client: TestClient, test_settings: Settings, user_factory: Any, test_clock: FrozenClock
) -> None:
    test_settings.LOCKOUT_THRESHOLD = 2
    test_settings.LOCKOUT_MINUTES = 3
    password = _password()
    user_factory(email=_EMAIL, password=password)
    for address in (_EMAIL, _EMAIL.upper()):
        assert (
            client.post(
                "/api/v1/auth/login", json={"email": address, "password": _password()}
            ).status_code
            == 401
        )
    test_clock.advance(timedelta(minutes=2))
    assert (
        client.post("/api/v1/auth/login", json={"email": _EMAIL, "password": password}).status_code
        == 401
    )
    test_clock.advance(timedelta(minutes=1))
    assert _login(client, password)


def test_password_change_limit_spans_sessions(
    client: TestClient, user_factory: Any, test_clock: FrozenClock
) -> None:
    password = _password()
    user_factory(email=_EMAIL, password=password)
    sessions = [_login(client, password) for _ in range(2)]
    body = {"old_password": _password(), "new_password": _password()}
    for index in range(6):
        access = sessions[index % 2]["access_token"]
        response = client.post(
            "/api/v1/auth/change-password", json=body, headers={"Authorization": f"Bearer {access}"}
        )
        assert response.status_code == (400 if index < 5 else 429)
    assert int(response.headers["retry-after"]) == 60
    test_clock.advance(timedelta(seconds=60))
    body["old_password"] = password
    assert (
        client.post(
            "/api/v1/auth/change-password", json=body, headers={"Authorization": f"Bearer {access}"}
        ).status_code
        == 204
    )


def test_access_requires_matching_family_and_expiry(
    client: TestClient, test_settings: Settings, user_factory: Any
) -> None:
    password = _password()
    owner = user_factory(email=_EMAIL, password=password)
    peer = user_factory(email="unrelated-session@example.com")
    secret = test_settings.JWT_SECRET
    claims = decode_access_token(_login(client, password)["access_token"], secret)
    for user, sid, minutes in (
        (owner, {}, 5),
        (peer, {"sid": claims["sid"]}, 5),
        (owner, {"sid": claims["sid"]}, -1),
    ):
        access = create_access_token(
            str(user.id), user.role, secret, timedelta(minutes=minutes), sid
        )
        assert (
            client.get("/api/v1/me", headers={"Authorization": f"Bearer {access}"}).status_code
            == 401
        )
