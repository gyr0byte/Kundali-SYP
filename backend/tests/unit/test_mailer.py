"""Mocked Resend transport, provider redaction, bilingual email, and configuration."""

import json
from uuid import uuid4

import httpx
import pytest
from pydantic import ValidationError

from app.core.config import EmailWorkerSettings, Settings
from app.core.mailer import ConsoleMailer, DeliveryState
from app.core.resend_mailer import ResendMailer
from app.services.email_templates import account_email


@pytest.mark.parametrize(
    ("response", "state", "retry"),
    [
        (httpx.Response(200, json={"id": "fixture-id"}), DeliveryState.ACCEPTED, None),
        (httpx.Response(200, json={"id": ""}), DeliveryState.RETRY, None),
        (httpx.Response(401, json={"message": "private fixture"}), DeliveryState.REJECTED, None),
        (httpx.Response(429, headers={"Retry-After": "37"}), DeliveryState.THROTTLED, 37),
        (httpx.Response(429, headers={"ratelimit-reset": "19"}), DeliveryState.THROTTLED, 19),
        (
            httpx.Response(409, json={"name": "concurrent_idempotent_requests"}),
            DeliveryState.RETRY,
            None,
        ),
        (
            httpx.Response(409, json={"name": "invalid_idempotent_request"}),
            DeliveryState.REJECTED,
            None,
        ),
        (httpx.Response(503, headers={"Retry-After": "14"}), DeliveryState.RETRY, 14),
        (
            httpx.Response(307, headers={"Location": "https://outside.invalid"}),
            DeliveryState.REJECTED,
            None,
        ),
    ],
)
def test_resend_response_classes(
    response: httpx.Response, state: DeliveryState, retry: int | None, test_settings: Settings
) -> None:
    account = test_settings.model_copy(
        update={
            "MAIL_FROM": "sender@example.com",
            "MAIL_REPLY_TO": "support@example.com",
        }
    )
    message = account_email(account, recipient="synthetic@example.com", language="en")
    delivery_id = uuid4()
    calls = 0

    def handler(request: httpx.Request) -> httpx.Response:
        nonlocal calls
        calls += 1
        assert str(request.url) == "https://api.resend.com/emails"
        assert request.method == "POST"
        assert request.headers["Idempotency-Key"] == f"kundali/{delivery_id}"
        assert request.headers["Authorization"].startswith("Bearer ")
        assert json.loads(request.content) == {
            "from": message.sender,
            "to": [message.recipient],
            "subject": message.subject,
            "text": message.text,
            "html": message.html,
            "reply_to": message.reply_to,
        }
        return response

    adapter = ResendMailer(
        api_key="re_fixture", timeout_seconds=0.5, transport=httpx.MockTransport(handler)
    )
    try:
        result = adapter.send(message, delivery_id)
    finally:
        adapter.close()
    assert calls == 1 and result.state == state and result.retry_after_seconds == retry
    assert "private fixture" not in repr(result)


def test_resend_timeout_is_ambiguous_without_leaking_details(
    test_settings: Settings, caplog: pytest.LogCaptureFixture
) -> None:
    account = test_settings.model_copy(update={"MAIL_FROM": "sender@example.com"})
    message = account_email(account, recipient="synthetic@example.com", language="en")

    def timeout(request: httpx.Request) -> httpx.Response:
        raise httpx.ReadTimeout("private fixture", request=request)

    adapter = ResendMailer(
        api_key="re_fixture", timeout_seconds=0.5, transport=httpx.MockTransport(timeout)
    )
    try:
        assert adapter.send(message, uuid4()).state == DeliveryState.RETRY
    finally:
        adapter.close()
    assert "private fixture" not in caplog.text


@pytest.mark.parametrize(("locale", "minutes"), [("en", "37"), ("ne", "३७")])
def test_bilingual_html_text_and_safe_development_sink(
    locale: str,
    minutes: str,
    test_settings: Settings,
    caplog: pytest.LogCaptureFixture,
) -> None:
    account = test_settings.model_copy(update={"RESET_TOKEN_EXPIRE_MINUTES": 37})
    fake_marker = "preview-disabled"
    recovery = account_email(
        account, recipient="synthetic@example.com", language=locale, reset_token=fake_marker
    )
    security = account_email(account, recipient="synthetic@example.com", language=locale)
    for message in (recovery, security):
        assert f'<html lang="{locale}">' in message.html
        assert message.subject in message.text
        assert "<img" not in message.html and "<script" not in message.html
    assert minutes in recovery.text and minutes in recovery.html
    assert "/auth/reset-password#token=preview-disabled" in recovery.html
    assert "/auth/reset-password#token=preview-disabled" in recovery.text
    assert "#token=" not in security.html
    with caplog.at_level("INFO", logger="app.core.mailer"):
        assert ConsoleMailer().send(recovery, uuid4()).state == DeliveryState.ACCEPTED
    assert "development_email_simulated" in caplog.text
    assert fake_marker not in caplog.text and recovery.recipient not in caplog.text
    assert fake_marker not in repr(recovery)


@pytest.mark.parametrize(
    "origin",
    [
        "http://localhost:3000",
        "http://127.0.0.1:3210",
        "https://localhost:bad",
        "https://user@example.com",
        "https://example.com/path",
        "https://example.com?",
        "https://example.com#x",
        "https://example.com\\@evil.invalid",
        "https://example.com\n",
        "https://example.com:",
        "https://example.com:0",
        "https://example.com%2f",
        "https://a..example.com",
    ],
)
def test_invalid_production_mail_origin(origin: str, test_settings: Settings) -> None:
    with pytest.raises(ValidationError):
        Settings(
            ENVIRONMENT="prod",
            JWT_SECRET=test_settings.JWT_SECRET,
            DATABASE_URL=test_settings.DATABASE_URL,
            ENCRYPTION_KEY=test_settings.ENCRYPTION_KEY,
            KUNDALI_FRONTEND_ORIGIN=origin,
        )


def test_explicit_resend_configuration_and_secret_redaction(test_settings: Settings) -> None:
    fields = {
        "ENVIRONMENT": "prod",
        "JWT_SECRET": test_settings.JWT_SECRET,
        "DATABASE_URL": test_settings.DATABASE_URL,
        "ENCRYPTION_KEY": test_settings.ENCRYPTION_KEY,
        "KUNDALI_FRONTEND_ORIGIN": "https://App.Example.com/",
        "MAIL_PROVIDER": "resend",
        "MAIL_OUTBOX_KEY": test_settings.MAIL_OUTBOX_KEY,
        "MAIL_FROM": "sender@example.com",
        "RESEND_API_KEY": "re_synthetic",
    }
    settings = Settings.model_validate(fields)
    assert settings.KUNDALI_FRONTEND_ORIGIN == "https://app.example.com"
    assert "re_synthetic" not in repr(settings) and "RESEND_API_KEY" not in settings.model_dump()
    assert "MAIL_OUTBOX_KEY" not in settings.model_dump()
    for name in ("KUNDALI_FRONTEND_ORIGIN", "MAIL_OUTBOX_KEY", "MAIL_FROM"):
        with pytest.raises(ValidationError):
            Settings.model_validate({k: v for k, v in fields.items() if k != name})
    with pytest.raises(ValidationError):
        Settings.model_validate({**fields, "MAIL_OUTBOX_KEY": test_settings.ENCRYPTION_KEY})
    with pytest.raises(ValidationError):
        Settings.model_validate({**fields, "MAIL_PROVIDER": "console"})
    worker_values = {
        **{
            k: v
            for k, v in fields.items()
            if k not in {"DATABASE_URL", "JWT_SECRET", "ENCRYPTION_KEY"}
        },
        "KUNDALI_MAIL_DATABASE_URL": test_settings.DATABASE_URL,
    }
    worker = EmailWorkerSettings.model_validate(worker_values)
    assert "re_synthetic" not in repr(worker) and "RESEND_API_KEY" not in worker.model_dump()
    for name in ("KUNDALI_MAIL_DATABASE_URL", "RESEND_API_KEY"):
        with pytest.raises(ValidationError):
            EmailWorkerSettings.model_validate(
                {k: v for k, v in worker_values.items() if k != name}
            )
