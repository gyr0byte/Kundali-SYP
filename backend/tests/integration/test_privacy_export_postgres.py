"""Exercise the export snapshot using two real disposable PostgreSQL sessions."""

import json
import os
from collections.abc import Iterator
from pathlib import Path
from uuid import uuid4

import pytest
from sqlalchemy import Engine, select, text
from sqlalchemy.orm import Session

from app.api.schemas.profile import BirthProfileCreate
from app.core.clock import FrozenClock
from app.core.config import Settings
from app.core.permissions import UserRole
from app.core.security import encrypt_text
from app.db.base import Base
from app.db.connection import postgres_engine
from app.db.models import (
    AlertNotification,
    AlertSubscription,
    AstrologerProfile,
    AuditLog,
    BirthProfile,
    ChartSnapshot,
    Conversation,
    ConversationTurn,
    ReviewDecision,
    ReviewItem,
    TransitEvent,
    User,
)
from app.db.models.contribution import KnowledgeContribution, KnowledgeContributionRevision
from app.db.models.moderation import ModerationEvidence, ModerationReport
from app.db.models.review import ReviewEvidenceScope, ReviewStatus, ReviewSubmissionReason
from app.services import privacy_export
from app.services.profile_service import create_profile
from app.services.review_service import withdraw_review_consent
from tests.integration.test_postgresql import disposable_url


@pytest.fixture(scope="module")
def privacy_engines() -> Iterator[tuple[Engine, Engine]]:
    target = os.environ.get("KUNDALI_PRIVACY_TEST_TARGET")
    if not target:
        pytest.skip("An isolated local PostgreSQL target is required")
    ca = os.environ["KUNDALI_PRIVACY_TEST_CA"]
    owner = disposable_url(os.environ["KUNDALI_PRIVACY_TEST_OWNER"], ca, target)
    runtime = disposable_url(os.environ["KUNDALI_PRIVACY_TEST_RUNTIME"], ca, target)
    assert owner.host == runtime.host == "127.0.0.1"
    assert owner.database == runtime.database == "kundali_test_privacy_171"
    assert owner.username == "privacy_171_test_owner"
    assert runtime.username == "privacy_171_test_runtime"
    directory = Path(os.environ["KUNDALI_PRIVACY_TEST_DIRECTORY"]).resolve(strict=True)
    assert directory.drive.upper() == "D:"
    administrative, restricted = postgres_engine(owner), postgres_engine(runtime)
    tables = [
        model.__table__
        for model in (
            User,
            AstrologerProfile,
            BirthProfile,
            ChartSnapshot,
            Conversation,
            ConversationTurn,
            ReviewItem,
            ReviewDecision,
            AlertSubscription,
            AlertNotification,
            TransitEvent,
            KnowledgeContribution,
            KnowledgeContributionRevision,
            ModerationReport,
            ModerationEvidence,
            AuditLog,
        )
    ]
    # Include foreign-key dependencies of moderation evidence, without
    # granting the export role read access to unrelated knowledge tables.
    schema_tables = set(tables)
    for table in reversed(Base.metadata.sorted_tables):
        if table in schema_tables:
            schema_tables.update(fk.column.table for fk in table.foreign_keys)
    try:
        with administrative.begin() as conn:
            assert (
                Path(conn.exec_driver_sql("SHOW data_directory").scalar_one()).resolve()
                == directory
            )
            assert conn.exec_driver_sql("SELECT to_regclass('public.users') IS NULL").scalar_one()
            Base.metadata.create_all(conn, tables=list(schema_tables))
            for table in tables:
                conn.exec_driver_sql(
                    f"GRANT SELECT ON TABLE {table.name} TO privacy_171_test_runtime"
                )
        with restricted.connect() as conn:
            assert conn.exec_driver_sql("SELECT current_user").scalar_one() == runtime.username
            assert not conn.exec_driver_sql(
                "SELECT has_table_privilege('users', 'UPDATE')"
            ).scalar_one()
            assert conn.connection.driver_connection.pgconn.ssl_in_use
        yield administrative, restricted
    finally:
        administrative.dispose()
        restricted.dispose()


@pytest.mark.parametrize("change", ["profile", "consent", "deactivation", "snapshot"])
def test_restricted_export_snapshot_and_final_recheck(
    privacy_engines: tuple[Engine, Engine],
    test_settings: Settings,
    test_clock: FrozenClock,
    monkeypatch: pytest.MonkeyPatch,
    change: str,
) -> None:
    owner_engine, restricted_engine = privacy_engines
    now = test_clock.now()
    user_id = uuid4()
    with Session(owner_engine) as db:
        db.add(
            User(
                id=user_id,
                email=f"{user_id}@example.com",
                password_hash="fixture",
                role=UserRole.USER,
            )
        )
        db.commit()
        profile = create_profile(
            db,
            owner_id=user_id,
            clock=test_clock,
            settings=test_settings,
            payload=BirthProfileCreate(
                label="Initial",
                input_calendar="AD",
                entered_date="2000-01-10",
                time_certainty="exact",
                time_local="12:00",
                latitude=27.7,
                longitude=85.3,
                place_name="Synthetic place",
                timezone="Asia/Kathmandu",
            ),
        )
        review = ReviewItem(
            submitter_id=user_id,
            submission_reason=ReviewSubmissionReason.USER_REQUESTED,
            language="en",
            status=ReviewStatus.SUBMITTED,
            evidence_scope=ReviewEvidenceScope.GENERAL,
            evidence_schema_version=1,
            evidence_sha256="a" * 64,
            evidence_payload={"fixture": True},
            consent_granted_at=now,
        )
        db.add(review)
        db.flush()
        review_id = review.id
        db.commit()

    original = privacy_export._read_export

    def interleave(
        db: Session, account: privacy_export.ExportAccount, settings: Settings, generation: object
    ) -> privacy_export.AccountExportV1:
        first_pid = db.scalar(text("SELECT pg_backend_pid()"))
        assert db.scalar(text("SHOW transaction_isolation")) == "repeatable read"
        assert db.scalar(text("SHOW transaction_read_only")) == "on"
        with Session(owner_engine) as writer:
            assert writer.scalar(text("SELECT pg_backend_pid()")) != first_pid
            if change == "profile":
                existing = writer.get_one(BirthProfile, profile.id)
                existing.revision += 1
                existing.label_enc = encrypt_text("Revised", settings.ENCRYPTION_KEY)
            elif change == "consent":
                withdraw_review_consent(
                    writer, review_id=review_id, submitter_id=user_id, clock=test_clock
                )
            elif change == "deactivation":
                writer.get_one(User, user_id).is_active = False
            else:
                writer.add(AuditLog(actor_id=user_id, action="profile:update"))
            writer.commit()
        result = original(db, account, settings, now)
        assert result.birth_profiles[0].label == "Initial"
        assert result.submitted_reviews[0].consent_withdrawn_at is None
        assert len(result.activity) == 1
        return result

    monkeypatch.setattr(privacy_export, "_read_export", interleave)
    with Session(restricted_engine) as db:
        if change == "snapshot":
            result = json.loads(
                privacy_export.export_account(db, user_id, UserRole.USER, test_settings, now)
            )
            assert len(result["activity"]) == 1
        else:
            expected = (
                privacy_export.ExportAccountUnavailable
                if change == "deactivation"
                else privacy_export.ExportChanged
            )
            with pytest.raises(expected):
                privacy_export.export_account(db, user_id, UserRole.USER, test_settings, now)
    if change == "snapshot":
        with Session(owner_engine) as db:
            assert (
                len(db.scalars(select(AuditLog.id).where(AuditLog.actor_id == user_id)).all()) == 2
            )
