"""No network. Validate the unified switch independently of historical fixtures."""

import secrets
from pathlib import Path
from unittest.mock import Mock

import pytest
from cryptography.fernet import Fernet
from pydantic import ValidationError
from sqlalchemy import URL

from app.core.config import Settings
from app.db.connection import DatabaseConfigurationError
from app.services.entitlements import mode
from app.services.payment_providers import providers


def test_unified_requires_exact_settings_and_restricted_connection(tmp_path: Path) -> None:
    ca = tmp_path / "ca.crt"
    ca.touch()
    url = URL.create(
        "postgresql+psycopg",
        username="kundali_dev_app",
        password=secrets.token_urlsafe(),
        host="127.0.0.1",
        port=49152,
        database="kundali_test_v2k",
    )
    origin = "http://127.0.0.1:3271"
    config = {
        "ENVIRONMENT": "test",
        "UNIFIED_V2_DEMO": True,
        "JWT_SECRET": secrets.token_urlsafe(40),
        "ENCRYPTION_KEY": Fernet.generate_key().decode(),
        "DATABASE_URL": url.render_as_string(hide_password=False),
        "KUNDALI_EDITORIAL_DATABASE_URL": url.set(
            username="kundali_dev_editorial"
        ).render_as_string(hide_password=False),
        "KUNDALI_DB_CA_FILE": str(ca),
        "KUNDALI_FRONTEND_ORIGIN": origin,
        "CORS_ALLOWED_ORIGINS": [origin],
        "BILLING_SANDBOX": True,
        "GROWTH_DEMO": True,
        "SUBSCRIPTION_DEMO": True,
        "ANALYTICS_DEMO": True,
        "MARKETPLACE_DEMO": True,
    }
    for overrides in (
        {"ENVIRONMENT": "prod", "CORS_ALLOWED_ORIGINS": [], "KUNDALI_FRONTEND_ORIGIN": None},
        {"ENVIRONMENT": "dev"},
        {"UNIFIED_V2_DEMO": False},
        {"BILLING_SANDBOX": False},
        {"GROWTH_DEMO": False},
        {"HOSTED_ASSISTANT_DEMO_ENABLED": True},
        {"TRANSIT_EMAIL_ENABLED": True},
        {"ESEWA_SANDBOX_KEY": "unused"},
        {"KHALTI_SANDBOX_KEY": "unused"},
        {"TIER1_ACADEMIC_DEMO_DATABASE": "unused"},
        {"CORS_ALLOWED_ORIGINS": [origin, "http://localhost:3000"]},
        {
            "DATABASE_URL": url.set(database="kundali_test_v2j").render_as_string(
                hide_password=False
            )
        },
    ):
        with pytest.raises((ValidationError, DatabaseConfigurationError)):
            Settings.model_validate(config | overrides)
    settings = Settings.model_validate(config)
    assert list(providers(settings)) == ["mock"]
    db = Mock()
    db.get_bind.return_value.engine.url = url
    db.scalar.return_value = False
    assert mode(db, settings) == "standard"
    db.scalar.return_value = True
    assert mode(db, settings) == "synthetic"
    for wrong in (url.set(host="localhost"), url.set(database="kundali_test_v2h")):
        db.get_bind.return_value.engine.url = wrong
        assert mode(db, settings) == "standard"
