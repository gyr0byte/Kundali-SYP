"""Unit tests for factory-only FastAPI startup and sanitised configuration errors."""

import importlib

import pytest
from fastapi import FastAPI
from fastapi.testclient import TestClient

from app import main as app_main
from app.core import config as app_config
from app.core.config import Settings
from tests.conftest import TEST_ENCRYPTION_KEY


def test_main_module_import_is_credential_independent_and_factory_only(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """Importing app.main requires no runtime credentials and exposes no module-level app."""
    for name in ("DATABASE_URL", "JWT_SECRET", "ENCRYPTION_KEY", "CORS_ALLOWED_ORIGINS"):
        monkeypatch.delenv(name, raising=False)
    monkeypatch.setattr(app_config, "_settings", None)

    reloaded = importlib.reload(app_main)
    assert callable(reloaded.create_app)
    assert not hasattr(reloaded, "app")
    assert not hasattr(reloaded, "__getattr__")


def test_create_app_factory_with_explicit_settings_succeeds() -> None:
    """create_app(settings) constructs a valid FastAPI application."""
    settings = Settings(
        ENVIRONMENT="test",
        JWT_SECRET="s" * 32,
        DATABASE_URL="sqlite:///:memory:",
        ENCRYPTION_KEY=TEST_ENCRYPTION_KEY,
        CORS_ALLOWED_ORIGINS=["http://localhost:3000"],
    )
    app = app_main.create_app(settings)
    assert isinstance(app, FastAPI)
    paths = set(app.openapi()["paths"])
    assert "/health" in paths
    assert "/api/v1/reviews" in paths
    assert "/api/v1/admin/audit" in paths


def test_create_app_factory_from_environment_succeeds(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """create_app() initializes cleanly from valid process environment variables."""
    monkeypatch.setattr(app_config, "_settings", None)
    monkeypatch.setenv("ENVIRONMENT", "dev")
    monkeypatch.setenv("DATABASE_URL", "sqlite:///:memory:")
    monkeypatch.setenv("JWT_SECRET", "k" * 32)
    monkeypatch.setenv("ENCRYPTION_KEY", TEST_ENCRYPTION_KEY)
    monkeypatch.setenv("CORS_ALLOWED_ORIGINS", '["http://localhost:3000"]')

    app = app_main.create_app()
    assert isinstance(app, FastAPI)
    assert "/health" in app.openapi()["paths"]


def test_create_app_fails_fast_with_sanitised_error_when_credentials_missing(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """Missing required settings fail fast without leaving an unusable None app."""
    for name in ("DATABASE_URL", "JWT_SECRET", "ENCRYPTION_KEY", "CORS_ALLOWED_ORIGINS"):
        monkeypatch.delenv(name, raising=False)
    monkeypatch.setattr(app_config, "_settings", None)

    with pytest.raises(RuntimeError, match="Application refused to start") as exc_info:
        app_main.create_app()

    message = str(exc_info.value)
    assert "DATABASE_URL" in message
    assert "ENCRYPTION_KEY" in message
    assert "JWT_SECRET" in message
    assert exc_info.value.__cause__ is None


def test_create_app_fails_fast_without_leaking_invalid_secret_values(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """Invalid secret values fail fast without echoing credential material."""
    bad_jwt = "short-jwt-SENTINEL-123"
    bad_fernet = "not-a-fernet-SENTINEL-456"
    dsn_secret = "postgresql://user:SUPER_SECRET_DB_PASS@example.invalid/db"

    monkeypatch.setattr(app_config, "_settings", None)
    monkeypatch.setenv("DATABASE_URL", dsn_secret)
    monkeypatch.setenv("JWT_SECRET", bad_jwt)
    monkeypatch.setenv("ENCRYPTION_KEY", bad_fernet)

    with pytest.raises(RuntimeError, match="Application refused to start") as exc_info:
        app_main.create_app()

    message = str(exc_info.value)
    assert "ENCRYPTION_KEY" in message
    assert "JWT_SECRET" in message
    assert bad_jwt not in message
    assert bad_fernet not in message
    assert "SUPER_SECRET_DB_PASS" not in message
    assert exc_info.value.__cause__ is None


def test_create_app_fails_fast_on_malformed_cors_json_without_leaking_secrets(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """Malformed list-typed env vars fail fast with sanitised diagnostics."""
    dsn_secret = "postgresql://user:ANOTHER_SECRET_PASS@example.invalid/db"
    monkeypatch.setattr(app_config, "_settings", None)
    monkeypatch.setenv("DATABASE_URL", dsn_secret)
    monkeypatch.setenv("JWT_SECRET", "m" * 32)
    monkeypatch.setenv("ENCRYPTION_KEY", TEST_ENCRYPTION_KEY)
    monkeypatch.setenv("CORS_ALLOWED_ORIGINS", "http://localhost:3000")

    with pytest.raises(RuntimeError, match="Application refused to start") as exc_info:
        app_main.create_app()

    message = str(exc_info.value)
    assert "ANOTHER_SECRET_PASS" not in message
    assert exc_info.value.__cause__ is None


def test_production_failure_keeps_private_diagnostics_out_of_logs(
    caplog: pytest.LogCaptureFixture,
) -> None:
    settings = Settings(
        ENVIRONMENT="prod",
        JWT_SECRET="s" * 32,
        DATABASE_URL="sqlite://",
        ENCRYPTION_KEY=TEST_ENCRYPTION_KEY,
    )
    app = app_main.create_app(settings)
    marker = "private-input-marker"

    @app.get("/failure")
    def failure() -> None:
        raise RuntimeError(marker)

    with TestClient(app) as client:
        response = client.get("/failure")
    assert response.status_code == 500
    assert response.headers["cache-control"] == "no-store"
    assert marker not in response.text + caplog.text
    assert "request_failed RuntimeError" in caplog.text
