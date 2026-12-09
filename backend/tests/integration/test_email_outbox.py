"""Delivery transitions with a frozen clock and isolated fake transports."""

from datetime import timedelta
from functools import partial
from typing import Any
from uuid import UUID

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import select
from sqlalchemy.exc import SQLAlchemyError
from sqlalchemy.orm import Session, sessionmaker

from app.core.clock import FrozenClock
from app.core.config import Settings
from app.core.mailer import DeliveryResult, DeliveryState, EmailMessage
from app.core.permissions import UserRole
from app.db.models import EmailOutbox, EmailPriority, PasswordResetToken
from app.services import auth_service, user_service
from app.services.email_outbox import deliver_next

_EMAIL = "fixture-recovery@example.com"


class Capture:
    def __init__(self, *outcomes: DeliveryResult) -> None:
        self.outcomes = iter(outcomes)
        self.ids: list[UUID] = []
        self.messages: list[EmailMessage] = []

    def send(self, message: EmailMessage, delivery_id: UUID) -> DeliveryResult:
        self.ids.append(delivery_id)
        self.messages.append(message)
        return next(self.outcomes)


@pytest.fixture
def outbox_factory(db_session: Session) -> sessionmaker[Session]:
    return sessionmaker(bind=db_session.get_bind())


def test_timeout_throttle_restart_and_bounded_attempts(
    db_session: Session,
    outbox_factory: sessionmaker[Session],
    test_settings: Settings,
    test_clock: FrozenClock,
    user_factory: Any,
) -> None:
    user_factory(email=_EMAIL)
    raw = auth_service.request_password_reset(db_session, _EMAIL, test_clock, test_settings)
    assert raw is not None
    with outbox_factory() as db:
        queued = db.scalars(select(EmailOutbox)).one()
        if raw.encode() in queued.payload_enc or _EMAIL.encode() in queued.payload_enc:
            raise AssertionError("Queued recovery content must be encrypted")
    fake = Capture(
        DeliveryResult(DeliveryState.RETRY),
        DeliveryResult(DeliveryState.THROTTLED, 110),
        DeliveryResult(DeliveryState.RETRY),
    )
    deliver = partial(
        deliver_next, outbox_factory, settings=test_settings, clock=test_clock, mailer=fake
    )
    assert deliver() == DeliveryState.RETRY
    assert deliver() is None
    test_clock.advance(timedelta(seconds=test_settings.MAIL_RETRY_BASE_SECONDS))
    assert deliver() == DeliveryState.THROTTLED
    test_clock.advance(timedelta(seconds=109))
    assert deliver() is None
    test_clock.advance(timedelta(seconds=1))
    assert deliver() == DeliveryState.RETRY
    assert deliver() is None
    assert len(fake.ids) == 3 and len(set(fake.ids)) == 1
    assert all(message == fake.messages[0] for message in fake.messages)
    with outbox_factory() as db:
        assert db.scalar(select(EmailOutbox.id)) is None


def test_suspended_delivery_never_resends_superseded_or_expired_links(
    db_session: Session,
    outbox_factory: sessionmaker[Session],
    test_settings: Settings,
    test_clock: FrozenClock,
    user_factory: Any,
) -> None:
    user = user_factory(email=_EMAIL)
    first = auth_service.request_password_reset(db_session, user.email, test_clock, test_settings)
    assert first is not None
    fake = Capture(DeliveryResult(DeliveryState.RETRY, 660))
    assert (
        deliver_next(outbox_factory, settings=test_settings, clock=test_clock, mailer=fake)
        == DeliveryState.RETRY
    )
    test_clock.advance(timedelta(seconds=test_settings.RESET_REQUEST_ACCOUNT_COOLDOWN_SECONDS))
    second = auth_service.request_password_reset(db_session, user.email, test_clock, test_settings)
    if not second or first == second:
        raise AssertionError("Expected a new recovery link after cooldown")
    with pytest.raises(ValueError, match="Invalid or expired"):
        auth_service.reset_password(db_session, first, "NewFixturePassword2026!", test_clock, True)
    db_session.rollback()
    with outbox_factory() as db:
        assert db.scalar(select(EmailOutbox.id)) not in fake.ids
        assert len(db.scalars(select(PasswordResetToken)).all()) == 1
    test_clock.advance(timedelta(minutes=test_settings.RESET_TOKEN_EXPIRE_MINUTES))
    assert (
        deliver_next(outbox_factory, settings=test_settings, clock=test_clock, mailer=fake) is None
    )
    assert len(fake.ids) == 1
    with outbox_factory() as db:
        assert db.scalar(select(EmailOutbox.id)) is None


def test_interrupted_send_is_recovered_using_same_id(
    db_session: Session,
    outbox_factory: sessionmaker[Session],
    test_settings: Settings,
    test_clock: FrozenClock,
    user_factory: Any,
) -> None:
    user_factory(email=_EMAIL)
    assert auth_service.request_password_reset(db_session, _EMAIL, test_clock, test_settings)
    first: list[UUID] = []

    class Interrupted:
        def send(self, message: EmailMessage, delivery_id: UUID) -> DeliveryResult:
            first.append(delivery_id)
            raise RuntimeError("fixture process interruption")

    with pytest.raises(RuntimeError, match="fixture process interruption"):
        deliver_next(outbox_factory, settings=test_settings, clock=test_clock, mailer=Interrupted())
    replacement = Capture(DeliveryResult(DeliveryState.ACCEPTED))
    deliver = partial(
        deliver_next, outbox_factory, settings=test_settings, clock=test_clock, mailer=replacement
    )
    assert deliver() is None
    test_clock.advance(timedelta(minutes=2))
    assert deliver() == DeliveryState.ACCEPTED
    assert replacement.ids == first


def test_password_change_cancels_recovery_and_recovery_has_priority(
    db_session: Session,
    outbox_factory: sessionmaker[Session],
    test_settings: Settings,
    test_clock: FrozenClock,
    user_factory: Any,
) -> None:
    user = user_factory(email=_EMAIL)
    original = auth_service.request_password_reset(
        db_session, user.email, test_clock, test_settings
    )
    assert original is not None
    auth_service.change_password(
        db_session,
        user,
        "TestPassword2026!",
        "NewFixturePassword2026!",
        test_clock,
        True,
        test_settings,
    )
    with pytest.raises(ValueError, match="Invalid or expired"):
        auth_service.reset_password(db_session, original, "SomethingElse2026!", test_clock, True)
    db_session.rollback()
    assert db_session.scalars(select(EmailOutbox.priority)).all() == [
        EmailPriority.PASSWORD_CHANGED
    ]
    db_session.rollback()
    test_clock.advance(timedelta(seconds=test_settings.RESET_REQUEST_ACCOUNT_COOLDOWN_SECONDS))
    assert auth_service.request_password_reset(db_session, user.email, test_clock, test_settings)
    fake = Capture(DeliveryResult(DeliveryState.ACCEPTED), DeliveryResult(DeliveryState.ACCEPTED))
    for _ in range(2):
        assert (
            deliver_next(outbox_factory, settings=test_settings, clock=test_clock, mailer=fake)
            == DeliveryState.ACCEPTED
        )
    assert "#token=" in fake.messages[0].text
    assert "#token=" not in fake.messages[1].text


def test_deactivation_and_erasure_remove_pending_email(
    db_session: Session,
    test_settings: Settings,
    test_clock: FrozenClock,
    user_factory: Any,
) -> None:
    admin = user_factory(email="fixture-admin@example.com", role=UserRole.ADMIN)
    account = user_factory(email=_EMAIL)
    raw = auth_service.request_password_reset(db_session, account.email, test_clock, test_settings)
    assert raw is not None
    user_service.deactivate_user(db_session, account.id, admin.id, test_clock)
    assert db_session.scalar(select(EmailOutbox.id)) is None
    assert db_session.scalars(select(PasswordResetToken)).one().used_at is not None
    db_session.rollback()
    other = user_factory(email="fixture-erasure@example.com")
    assert auth_service.request_password_reset(db_session, other.email, test_clock, test_settings)
    db_session.delete(other)
    db_session.commit()
    assert db_session.scalar(select(EmailOutbox.id)) is None


def test_admission_and_enqueue_failures_keep_uniform_response(
    client: TestClient,
    test_settings: Settings,
    user_factory: Any,
    db_session: Session,
    monkeypatch: pytest.MonkeyPatch,
    caplog: pytest.LogCaptureFixture,
) -> None:
    user_factory(email=_EMAIL)
    test_settings.RESET_REQUEST_PEER_PER_MINUTE = 1
    test_settings.RESET_REQUEST_PROCESS_PER_MINUTE = 2

    def failing_queue(*args: object, **kwargs: object) -> None:
        raise SQLAlchemyError("private fixture")

    monkeypatch.setattr(auth_service, "enqueue_account_email", failing_queue)
    for email in (_EMAIL, "unregistered@example.com", _EMAIL):
        response = client.post("/api/v1/auth/forgot-password", json={"email": email})
        assert response.status_code == 202 and response.content == b""
        assert "Retry-After" not in response.headers
    assert db_session.scalar(select(PasswordResetToken.id)) is None
    assert db_session.scalar(select(EmailOutbox.id)) is None
    assert "recovery_enqueue_unavailable" in caplog.text and "private fixture" not in caplog.text
