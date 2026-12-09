"""Exercise the transit email contract with synthetic recipients and a fake transport."""

import os
from concurrent.futures import ThreadPoolExecutor
from datetime import UTC, datetime, timedelta
from uuid import UUID

import pytest
from pydantic import SecretStr
from sqlalchemy import func, select, text
from sqlalchemy.orm import sessionmaker

from app.api.schemas.alert import AlertInboxQuery, AlertSubscriptionCreate, AlertSubscriptionUpdate
from app.calc.ephemeris import CelestialBody
from app.calc.transits import TransitEventType, find_ingresses
from app.core.clock import FrozenClock
from app.core.mailer import DeliveryResult, DeliveryState, EmailMessage
from app.core.permissions import UserRole
from app.db.connection import postgres_engine, postgres_url
from app.db.models import AlertNotification, EmailOutbox, EmailPriority, TransitEmailDelivery
from app.jobs import email_worker, scheduler
from app.services import alert_service, auth_service
from app.services.account_erasure import erase_account
from app.services.email_outbox import deliver_next, enqueue_account_email
from app.services.email_templates import transit_email
from tests.integration.test_alerts_api import _saved_snapshot, sample_ingress
from tests.integration.test_charts_api import _auth_headers


def test_preferences_default_owner_scope_and_transport_gate(client, user_factory, test_settings):
    owner = user_factory(email="prefs@example.com")
    other = user_factory(email="other@example.com")
    headers = _auth_headers(client, owner.email)
    root = "/api/v1/alerts"
    reply = client.post(
        f"{root}/subscribe", headers=headers, json={"bodies": ["sun"], "opt_in": True}
    )
    assert reply.status_code == 201
    row = reply.json()
    assert row["enabled"] and not row["email_enabled"]
    endpoint = f"{root}/subscriptions/{row['id']}"
    assert (
        client.patch(
            endpoint, headers=_auth_headers(client, other.email), json={"email_enabled": True}
        ).status_code
        == 404
    )
    assert (
        client.patch(endpoint, headers=headers, json={"email_enabled": "true"}).status_code == 422
    )
    assert (
        client.patch(
            endpoint, headers=headers, json={"email_enabled": True, "email": "other@example.com"}
        ).status_code
        == 422
    )
    saved = client.patch(endpoint, headers=headers, json={"email_enabled": True}).json()
    assert saved["email_enabled"] and saved["enabled"]
    assert saved["email_availability"] == "unavailable"
    saved = client.patch(endpoint, headers=headers, json={"enabled": False}).json()
    assert saved["email_enabled"] and not saved["enabled"]
    test_settings.TRANSIT_EMAIL_ENABLED = True
    rows = client.get(f"{root}/subscriptions", headers=headers).json()["items"]
    assert rows[0]["email_availability"] == "simulation"
    assert not test_settings.model_copy(update={"MAIL_PROVIDER": "resend"}).transit_email_simulation


class Sink:
    def __init__(self) -> None:
        self.messages: list[tuple[UUID, EmailMessage]] = []
        self.result = DeliveryResult(DeliveryState.ACCEPTED)

    def send(self, message: EmailMessage, delivery_id: UUID) -> DeliveryResult:
        self.messages.append((delivery_id, message))
        return self.result


def test_native_scheduler_one_shot_priority_and_durable_cancellation(test_settings, monkeypatch):
    raw_app = os.environ.get("KUNDALI_TRANSIT_EMAIL_TEST_APP")
    if not raw_app:
        pytest.skip("Requires the disposable 0014 TLS fixture")
    raw_worker = os.environ["KUNDALI_TRANSIT_EMAIL_TEST_WORKER"]
    ca = os.environ["KUNDALI_TRANSIT_EMAIL_TEST_CA"]
    nonce = os.environ["KUNDALI_TRANSIT_EMAIL_TEST_NONCE"]
    app_url, worker_url = postgres_url(raw_app, ca), postgres_url(raw_worker, ca)
    for url in (app_url, worker_url):
        assert (url.host, url.port, url.database) == ("localhost", 55425, "kundali_test_202b3")
    assert app_url.username != worker_url.username
    app_engine, worker_engine = (
        postgres_engine(app_url, pooled=True),
        postgres_engine(worker_url, pooled=True),
    )
    try:
        for engine in (app_engine, worker_engine):
            with engine.connect() as connection:
                identity = connection.execute(
                    text("""
                    SELECT host(inet_server_addr()), inet_server_port(),
                           shobj_description(oid, 'pg_database')
                    FROM pg_database WHERE datname = current_database()
                """)
                ).one()
                assert tuple(identity) == ("127.0.0.1", 55425, nonce)
        with worker_engine.connect() as connection:
            assert not connection.scalar(
                text("SELECT has_column_privilege('public.users', 'password_hash', 'SELECT')")
            )
            assert not connection.scalar(
                text("SELECT has_table_privilege('public.birth_profiles', 'SELECT')")
            )
        _native_flow(
            app_engine, worker_engine, SecretStr(raw_worker), ca, test_settings, monkeypatch
        )
    finally:
        worker_engine.dispose()
        app_engine.dispose()


def _native_flow(app_engine, worker_engine, raw_worker, ca, settings, monkeypatch):
    settings.TRANSIT_EMAIL_ENABLED = True
    app = sessionmaker(app_engine, expire_on_commit=False)
    worker = sessionmaker(worker_engine)
    days = [datetime(2026, month, day, tzinfo=UTC) for month, day in [(2, 26), (3, 20), (4, 14)]]
    events = [
        TransitEventType.STATION_RETRO,
        TransitEventType.STATION_DIRECT,
        TransitEventType.INGRESS,
    ]
    clock = FrozenClock(days[0] - timedelta(hours=1))
    owner_email = "transit-native-fixture@example.com"
    with app() as db:
        owner = auth_service.register_user(db, owner_email, "FixturePassword2026!", clock, True)
        owner.language = "ne"
        db.commit()
        rows = [
            alert_service.create_subscription(
                db,
                owner.id,
                AlertSubscriptionCreate(
                    bodies=[
                        CelestialBody.SUN
                        if event == TransitEventType.INGRESS
                        else CelestialBody.MERCURY
                    ],
                    event_type=event,
                    opt_in=True,
                ),
                clock.now(),
                settings,
            )
            for event in events
        ]
        for row in rows:
            alert_service.update_subscription(
                db,
                owner.id,
                row.id,
                AlertSubscriptionUpdate(email_enabled=True),
                clock.now(),
                settings,
            )
        alert_service.update_subscription(
            db, owner.id, rows[0].id, AlertSubscriptionUpdate(enabled=False), clock.now(), settings
        )
    sink = Sink()
    monkeypatch.setattr(email_worker, "ConsoleMailer", lambda: sink)
    monkeypatch.setattr(email_worker, "SystemClock", lambda: clock)
    monkeypatch.setattr(email_worker, "postgres_engine", lambda _: worker_engine)
    for key, value in {
        "ENVIRONMENT": "test",
        "MAIL_PROVIDER": "console",
        "TRANSIT_EMAIL_ENABLED": "true",
        "MAIL_OUTBOX_KEY": settings.MAIL_OUTBOX_KEY,
        "KUNDALI_FRONTEND_ORIGIN": settings.KUNDALI_FRONTEND_ORIGIN,
        "KUNDALI_MAIL_DATABASE_URL": raw_worker.get_secret_value(),
        "KUNDALI_DB_CA_FILE": ca,
        "MAIL_SEND_INTERVAL_SECONDS": "0.1",
        "MAIL_DRAIN_LIMIT": "5",
    }.items():
        monkeypatch.setenv(key, value)
    for index, day in enumerate(days):
        clock.set_time(day + timedelta(hours=(7, 20, 5)[index]))
        with ThreadPoolExecutor(max_workers=2) as pool:
            assert any(
                pool.map(
                    lambda _: scheduler.generate_due_notifications(app_engine, settings, clock),
                    range(2),
                )
            )
        assert scheduler.generate_due_notifications(app_engine, settings, clock)
        with app() as db:
            assert db.scalar(select(func.count()).select_from(TransitEmailDelivery)) == index + 1
            inbox = alert_service.list_notifications(db, owner.id, AlertInboxQuery())
            assert inbox.total == index
            if index == 0:
                assert auth_service.request_password_reset(db, owner.email, clock, settings)
                enqueue_account_email(db, user=owner, now=clock.now(), settings=settings)
                db.commit()
            if index == 2:
                alert_service.update_subscription(
                    db,
                    owner.id,
                    rows[index].id,
                    AlertSubscriptionUpdate(email_enabled=False),
                    clock.now(),
                    settings,
                )
                alert_service.update_subscription(
                    db,
                    owner.id,
                    rows[index].id,
                    AlertSubscriptionUpdate(email_enabled=True),
                    clock.now(),
                    settings,
                )
                assert not db.scalar(
                    select(EmailOutbox.id).where(EmailOutbox.priority == EmailPriority.TRANSIT)
                )
        if index == 1:
            sink.result = DeliveryResult(DeliveryState.THROTTLED, 60)
            assert (
                deliver_next(worker, settings=settings, clock=clock, mailer=sink)
                == DeliveryState.THROTTLED
            )
            first_attempt = sink.messages[-1][0]
            assert deliver_next(worker, settings=settings, clock=clock, mailer=sink) is None
            clock.advance(timedelta(seconds=60))
            sink.result = DeliveryResult(DeliveryState.ACCEPTED)
        assert email_worker.main() == 0
        if index == 0:
            assert ["#token=" in message.text for _, message in sink.messages] == [
                True,
                False,
                False,
            ]
            assert "पासवर्ड" in sink.messages[1][1].subject
            assert "वक्री स्थिर" in sink.messages[-1][1].subject
        if index == 1:
            assert sink.messages[-1][0] == first_attempt
            assert "मार्गी स्थिर" in sink.messages[-1][1].subject
    assert len(sink.messages) == 5
    with app() as db:
        erase_account(db, owner.id, UserRole.USER, "FixturePassword2026!", clock)
        assert db.scalar(select(func.count()).select_from(TransitEmailDelivery)) == 0
        assert db.scalar(select(func.count()).select_from(AlertNotification)) == 0


def test_transit_template_uses_utc_and_public_facts(test_settings):
    day = datetime(2026, 4, 14, tzinfo=UTC)
    (event,) = find_ingresses(CelestialBody.SUN, day, day + timedelta(days=1))
    for language, sign, action in (
        ("en", "Pisces to Aries", "open Notifications"),
        ("ne", "मीन बाट मेष", "सूचनाहरू खोल्नुहोस्"),
    ):
        message = transit_email(
            test_settings, recipient="template@example.com", language=language, event=event
        )
        assert sign in message.text and action in message.text
        assert " UTC" in message.text and 'lang="' + language + '"' in message.html
        assert "<img" not in message.html and "<a " not in message.html
        assert message.recipient not in message.html + message.text


def test_late_opt_in_and_overlapping_subscription_after_settlement(
    client, db_session, test_clock, test_settings, user_factory
):
    test_settings.TRANSIT_EMAIL_ENABLED = True
    owner = user_factory(email="transit-overlap@example.com")
    _, snapshot_id = _saved_snapshot(client, _auth_headers(client, owner.email))
    general, personal = [
        alert_service.create_subscription(
            db_session,
            owner.id,
            AlertSubscriptionCreate(
                bodies=[CelestialBody.SATURN], opt_in=True, snapshot_id=snapshot
            ),
            test_clock.now(),
            test_settings,
        ).id
        for snapshot in (None, snapshot_id)
    ]
    historic = sample_ingress(test_clock.now())
    test_clock.advance(timedelta(seconds=1))
    for sub in (general, personal):
        alert_service.update_subscription(
            db_session,
            owner.id,
            sub,
            AlertSubscriptionUpdate(email_enabled=True),
            test_clock.now(),
            test_settings,
        )

    def record(sub, event):
        notification = alert_service.record_transit_notification(
            db_session,
            owner_id=owner.id,
            subscription_id=sub,
            event=event,
            now=test_clock.now(),
            settings=test_settings,
        )
        db_session.commit()
        return notification

    assert record(general, historic) is not None
    assert db_session.scalar(select(func.count()).select_from(EmailOutbox)) == 0
    test_clock.advance(timedelta(seconds=1))
    event = sample_ingress(test_clock.now())
    assert record(general, event) is not None
    db_session.rollback()
    capture = Sink()
    assert (
        deliver_next(
            sessionmaker(db_session.get_bind()),
            settings=test_settings,
            clock=test_clock,
            mailer=capture,
        )
        == DeliveryState.ACCEPTED
    )
    assert record(personal, event) is not None
    assert db_session.scalar(select(func.count()).select_from(EmailOutbox)) == 0
    assert db_session.scalar(select(func.count()).select_from(TransitEmailDelivery)) == 1
    assert len(capture.messages) == 1
