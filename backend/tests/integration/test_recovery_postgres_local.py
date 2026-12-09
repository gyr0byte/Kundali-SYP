"""Native concurrency tests. The target must be a fresh loopback email test cluster."""

import os
from collections.abc import Iterator
from concurrent.futures import ThreadPoolExecutor
from datetime import timedelta
from importlib import import_module
from pathlib import Path
from threading import Barrier
from uuid import UUID, uuid4

import pytest
from alembic.migration import MigrationContext
from alembic.operations import Operations
from sqlalchemy import create_engine, inspect, select, text
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session, sessionmaker

from app.core.clock import FrozenClock
from app.core.config import Settings
from app.core.mailer import DeliveryResult, DeliveryState, EmailMessage
from app.core.security import hash_token
from app.db.models import EmailOutbox, PasswordResetToken
from app.services.auth_service import (
    change_password,
    register_user,
    request_password_reset,
    reset_password,
)
from app.services.email_outbox import deliver_next


@pytest.fixture
def pg_factory(test_clock: FrozenClock) -> Iterator[sessionmaker[Session]]:
    port = os.getenv("KUNDALI_EMAIL_TEST_POSTGRES_PORT")
    if port is None:
        pytest.skip("Explicit disposable loopback PostgreSQL target required")
    expected_directory = os.environ["KUNDALI_EMAIL_TEST_POSTGRES_DIRECTORY"]
    assert port.isdecimal() and 1024 < int(port) <= 65535
    directory = Path(expected_directory).resolve()
    assert directory.drive.lower() == "d:" and directory.name.startswith("kundali_email_")
    engine = create_engine(
        f"postgresql+psycopg://kundali_email_test@127.0.0.1:{port}/kundali_email_test"
        "?sslmode=disable&connect_timeout=3",
        hide_parameters=True,
        connect_args={"options": "-c statement_timeout=5000"},
    )
    initial = import_module("migrations.versions.0001_initial_auth_tables")
    email = import_module("migrations.versions.0013_transactional_email")
    transit_email = import_module("migrations.versions.0014_transit_email")
    with engine.begin() as connection:
        assert Path(str(connection.scalar(text("SHOW data_directory")))).resolve() == directory
        assert connection.scalar(text("SELECT host(inet_server_addr())")) == "127.0.0.1"
        assert inspect(connection).get_table_names() == []
        with Operations.context(MigrationContext.configure(connection)):
            initial.upgrade()
    factory = sessionmaker(engine, expire_on_commit=False)
    with factory() as db:
        owner = register_user(
            db, "legacy-recovery@example.com", "FixturePassword2026!", test_clock, True
        )
        now = test_clock.now()
        db.add_all(
            [
                PasswordResetToken(
                    user_id=owner.id,
                    token_hash=hash_token(uuid4().hex),
                    created_at=now,
                    expires_at=now + timedelta(minutes=30),
                )
                for _ in range(2)
            ]
        )
        db.commit()
    with engine.begin() as connection, Operations.context(MigrationContext.configure(connection)):
        email.upgrade()
        assert (
            connection.scalar(
                text("SELECT count(*) FROM password_reset_tokens WHERE used_at IS NULL")
            )
            == 0
        )
        email.downgrade()
        assert "email_outbox" not in inspect(connection).get_table_names()
        email.upgrade()
        for revision in (
            "0002_birth_profiles_table",
            "0004_chart_snapshots",
            "0010_transit_alerts",
            "0011_transit_scheduler",
        ):
            import_module(f"migrations.versions.{revision}").upgrade()
        transit_email.upgrade()
    try:
        yield factory
    finally:
        engine.dispose()


def test_native_migration_and_concurrent_issuance_and_consumption(
    pg_factory: sessionmaker[Session],
    test_settings: Settings,
    test_clock: FrozenClock,
) -> None:
    mailbox = "native-recovery@example.com"
    with pg_factory() as db:
        account = register_user(db, mailbox, "FixturePassword2026!", test_clock, True)
    issue_barrier = Barrier(4)

    def issue(_slot: int) -> str | None:
        with pg_factory() as db:
            issue_barrier.wait(timeout=5)
            return request_password_reset(db, mailbox, test_clock, test_settings)

    with ThreadPoolExecutor(max_workers=4) as pool:
        issued = [result for result in pool.map(issue, range(4)) if result is not None]
    if len(issued) != 1:
        raise AssertionError("Concurrent requests must issue exactly one credential")
    with pg_factory() as db:
        assert len(db.scalars(select(EmailOutbox.id)).all()) == 1
        assert (
            len(
                db.scalars(
                    select(PasswordResetToken.id).where(
                        PasswordResetToken.user_id == account.id,
                        PasswordResetToken.used_at.is_(None),
                    )
                ).all()
            )
            == 1
        )
        now = test_clock.now()
        db.add(
            PasswordResetToken(
                user_id=account.id,
                token_hash=hash_token(uuid4().hex),
                created_at=now,
                expires_at=now + timedelta(minutes=30),
            )
        )
        with pytest.raises(IntegrityError):
            db.commit()
        db.rollback()

    test_clock.advance(timedelta(seconds=test_settings.RESET_REQUEST_ACCOUNT_COOLDOWN_SECONDS))
    with pg_factory() as db:
        current = request_password_reset(db, mailbox, test_clock, test_settings)
        assert current is not None
        with pytest.raises(ValueError, match="Invalid or expired"):
            reset_password(db, issued[0], "FixtureReplacement2026!", test_clock, True)
    reset_barrier = Barrier(2)

    def consume(_slot: int) -> bool:
        with pg_factory() as db:
            reset_barrier.wait(timeout=5)
            try:
                reset_password(db, current, "FixtureReplacement2026!", test_clock, True)
                return True
            except ValueError:
                return False

    with ThreadPoolExecutor(max_workers=2) as pool:
        assert sorted(pool.map(consume, range(2))) == [False, True]
    with pg_factory() as db:
        assert db.scalar(select(EmailOutbox.id)) is None

    with pg_factory() as db:
        assert request_password_reset(db, mailbox, test_clock, test_settings) is None
    test_clock.advance(timedelta(seconds=test_settings.RESET_REQUEST_ACCOUNT_COOLDOWN_SECONDS))
    with pg_factory() as db:
        assert request_password_reset(db, mailbox, test_clock, test_settings) is not None

    with pg_factory.begin() as db:
        db.execute(text("CREATE ROLE email_fixture_app NOLOGIN"))
        db.execute(text("CREATE ROLE email_fixture_worker NOLOGIN"))
        grant_script = Path(__file__).resolve().parents[3] / "scripts" / "grant-email-outbox.sql"
        body = (
            "\n".join(
                line
                for line in grant_script.read_text(encoding="utf-8").splitlines()
                if not line.startswith("--") and line not in {"BEGIN;", "COMMIT;"}
            )
            .replace(':"app_role"', "email_fixture_app")
            .replace(':"mail_role"', "email_fixture_worker")
        )
        for statement in body.split(";"):
            if statement.strip():
                db.execute(text(statement))
        assert (
            db.scalar(
                text(
                    "SELECT has_column_privilege("
                    "'email_fixture_app', 'email_outbox', 'payload_enc', 'SELECT')"
                )
            )
            is False
        )
        assert (
            db.scalar(
                text(
                    "SELECT has_column_privilege("
                    "'email_fixture_worker', 'users', 'password_hash', 'SELECT')"
                )
            )
            is False
        )

    class ChangeDuringTransport:
        def send(self, message: EmailMessage, delivery_id: UUID) -> DeliveryResult:
            # Runs while the transport is in flight. This would block if it kept
            # an account lock or the outbox row lock until provider completion.
            with pg_factory() as db:
                change_password(
                    db,
                    account,
                    "FixtureReplacement2026!",
                    "ThirdFixturePassword2026!",
                    test_clock,
                    True,
                )
            return DeliveryResult(DeliveryState.ACCEPTED)

    worker_engine = pg_factory.kw["bind"]
    with worker_engine.connect() as connection:
        connection.execute(text("SET ROLE email_fixture_worker"))
        connection.commit()
        try:
            result = deliver_next(
                sessionmaker(connection),
                settings=test_settings,
                clock=test_clock,
                mailer=ChangeDuringTransport(),
            )
            assert result == DeliveryState.ACCEPTED
        finally:
            connection.execute(text("RESET ROLE"))
            connection.commit()
    with pg_factory() as db:
        assert db.scalar(select(EmailOutbox.id)) is None
