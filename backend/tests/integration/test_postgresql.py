"""Opt-in integration checks. Use a fresh, independently selected disposable database."""

from __future__ import annotations

import os
import re
import uuid
from collections.abc import Callable, Generator, Iterator
from concurrent.futures import ThreadPoolExecutor
from dataclasses import dataclass
from datetime import UTC, datetime, timedelta
from math import hypot
from pathlib import Path
from queue import Queue
from threading import Event
from time import monotonic
from typing import Any

import pytest
from alembic import command
from alembic.autogenerate import compare_metadata
from alembic.config import Config
from alembic.migration import MigrationContext
from cryptography.fernet import Fernet
from fastapi.testclient import TestClient
from psycopg.errors import (
    CheckViolation,
    ForeignKeyViolation,
    InsufficientPrivilege,
    UniqueViolation,
)
from sqlalchemy import event, insert, inspect, select, text, update
from sqlalchemy.engine import URL, Connection, Engine, Row
from sqlalchemy.exc import DBAPIError, IntegrityError, ProgrammingError
from sqlalchemy.orm import Session

from app.ai import retrieval as semantic_retrieval
from app.ai.embeddings import DIMENSION, EmbeddingQuery, SyntheticEmbeddingProvider
from app.ai.retrieval import order_by_cosine, vector_candidates
from app.ai.schemas import GeneralExplanation, PlacementClaim
from app.ai.vector_store import BuildCompatibilityError, embed_chunk, load_build, register_build
from app.api.schemas.alert import AlertInboxQuery, AlertSubscriptionCreate, AlertSubscriptionUpdate
from app.api.schemas.chart import ChartCalculationResponse, ChartSnapshotResponse
from app.api.schemas.profile import BirthProfileCreate, BirthProfileUpdate
from app.calc.ephemeris import CelestialBody
from app.calc.facts import ChartFactPlacement, ChartSettings
from app.core.clock import FrozenClock
from app.core.config import Settings
from app.core.dependencies import (
    get_clock,
    get_db,
    get_editorial_db,
    get_rate_limiter,
    get_settings,
)
from app.core.permissions import UserRole
from app.core.rate_limit import InMemoryRateLimiter
from app.core.security import hash_token
from app.db.base import Base
from app.db.connection import (
    DatabaseConfigurationError,
    DatabaseConnectionError,
    postgres_engine,
    postgres_url,
)
from app.db.models import (
    AlertNotification,
    AlertSubscription,
    AstrologerProfile,
    AstrologerStatus,
    AuditLog,
    BirthProfile,
    ChartSnapshot,
    InputCalendar,
    KnowledgeChunk,
    KnowledgeChunkVector,
    KnowledgeDisplayApproval,
    KnowledgeSource,
    RefreshToken,
    ReviewDecision,
    ReviewDecisionType,
    ReviewItem,
    ReviewReasonCode,
    ReviewStatus,
    ReviewSubmissionReason,
    TimeCertainty,
    TransitEvent,
    TransitSchedulerProgress,
    User,
)
from app.jobs import scheduler
from app.knowledge.chunking import PlanetGeneral, PlanetInHouse
from app.knowledge.ingestion import ManifestConflict, citation_id, import_manifest, parse_manifest
from app.knowledge.provenance import canonical_bytes, sha256
from app.knowledge.retrieval import (
    PlacementEvidence,
    Search,
    approved_current_matches,
    resolve_citation,
    retrieve,
)
from app.main import create_app
from app.services import astrologer_service, auth_service, user_service
from app.services.account_locks import (
    lock_administration,
    lock_knowledge_exclusive,
    lock_knowledge_shared,
    lock_user,
)
from app.services.alert_service import (
    create_subscription,
    delete_subscription,
    list_notifications,
    record_transit_notification,
    set_notification_read,
    update_subscription,
)
from app.services.astrologer_service import approve_astrologer
from app.services.audit_service import log_action
from app.services.chart_service import (
    ChartProfileConflictError,
    calculate_profile_chart,
    get_chart_snapshot,
    persist_chart_snapshot,
)
from app.services.chat_service import get_chat_passage_approvals
from app.services.knowledge_publication_service import (
    KnowledgeAuthorizationError,
    KnowledgeNoUsablePassagesError,
    KnowledgeStateConflictError,
    approve_chunk_editorial,
    approve_passage_display,
    clear_source_rights,
    ingest_draft_manifest,
    publish_source_release,
    revoke_passage_display,
    withdraw_source_release,
)
from app.services.profile_service import create_profile, delete_profile, update_profile
from app.services.review_service import (
    ReviewAuthorizationError,
    ReviewDecisionInput,
    ReviewInvalidEvidenceError,
    ReviewResourceNotFoundError,
    ReviewStateConflictError,
    ReviewSubmissionRequest,
    cancel_review,
    claim_review,
    get_review_for_reviewer,
    record_review_decision,
    submit_review,
    withdraw_review_consent,
)
from tests.integration.test_alerts_api import sample_ingress
from tests.knowledge_fixtures import payload
from tests.session_fixture import session_access
from tests.unit.test_transit_scheduler import sample_station

BACKEND = Path(__file__).resolve().parents[2]


def disposable_url(value: str, ca_file: str | None, expected: str | None) -> URL:
    if any(ord(ch) < 32 or ord(ch) == 127 for ch in value):
        raise DatabaseConfigurationError(
            "Disposable PostgreSQL URL contains disallowed control characters "
            "(check clipboard/paste)."
        )
    url = postgres_url(value, ca_file)
    if (
        not expected
        or expected != f"{url.host}:{url.port}/{url.database}"
        or not (url.database or "").startswith("kundali_test_")
    ):
        raise DatabaseConfigurationError("Disposable PostgreSQL test target did not match.")
    return url


def _validate_disposable_env_url(env_var: str, ca_file: str | None, expected: str | None) -> URL:
    __tracebackhide__ = True
    try:
        return disposable_url(os.environ.get(env_var, ""), ca_file, expected)
    except DatabaseConfigurationError as exc:
        raise DatabaseConfigurationError(f"{env_var}: {exc}") from None


def _preflight_restricted_roles(
    owner_connection: Connection,
    *,
    owner_db: str,
    owner_role: str,
    ca_file: str | None,
    expected_target: str | None,
) -> RestrictedRoleEngines | None:
    """Validate and probe restricted test roles BEFORE running migrations, with zero secret echo."""
    __tracebackhide__ = True
    has_editorial = bool(os.environ.get("KUNDALI_TEST_EDITORIAL_DATABASE_URL"))
    has_runtime = bool(os.environ.get("KUNDALI_TEST_RUNTIME_DATABASE_URL"))
    if not has_editorial and not has_runtime:
        return None
    if has_editorial != has_runtime:
        raise DatabaseConfigurationError(
            "Both KUNDALI_TEST_EDITORIAL_DATABASE_URL and KUNDALI_TEST_RUNTIME_DATABASE_URL "
            "must be set together."
        )

    editorial_url = _validate_disposable_env_url(
        "KUNDALI_TEST_EDITORIAL_DATABASE_URL", ca_file, expected_target
    )
    runtime_url = _validate_disposable_env_url(
        "KUNDALI_TEST_RUNTIME_DATABASE_URL", ca_file, expected_target
    )

    editorial_engine: Engine | None = None
    runtime_engine: Engine | None = None
    try:
        editorial_engine = postgres_engine(editorial_url)
        runtime_engine = postgres_engine(runtime_url)
        try:
            with editorial_engine.connect() as ed_conn:
                ed_db, ed_role = ed_conn.execute(
                    text("SELECT current_database(), current_user")
                ).one()
        except Exception:
            raise DatabaseConnectionError(
                "Restricted-role preflight failed for KUNDALI_TEST_EDITORIAL_DATABASE_URL. "
                "Check credentials, TLS, and database CONNECT privileges privately."
            ) from None

        try:
            with runtime_engine.connect() as rt_conn:
                rt_db, rt_role = rt_conn.execute(
                    text("SELECT current_database(), current_user")
                ).one()
        except Exception:
            raise DatabaseConnectionError(
                "Restricted-role preflight failed for KUNDALI_TEST_RUNTIME_DATABASE_URL. "
                "Check credentials, TLS, and database CONNECT privileges privately."
            ) from None

        if ed_db != owner_db or rt_db != owner_db:
            raise DatabaseConfigurationError(
                "Restricted-role preflight failed: database targets do not match the owner target."
            )
        if len({owner_role, ed_role, rt_role}) != 3:
            raise DatabaseConfigurationError(
                "Restricted-role preflight failed: owner, editorial, and runtime roles must be "
                "three distinct PostgreSQL roles."
            )

        for role_name in (ed_role, rt_role):
            rolsuper, rolbypassrls, inherits_owner = owner_connection.execute(
                text(
                    "SELECT r.rolsuper, r.rolbypassrls, "
                    "pg_has_role(:role_name, :owner_role, 'MEMBER') "
                    "FROM pg_roles r WHERE r.rolname = :role_name"
                ),
                {"role_name": role_name, "owner_role": owner_role},
            ).one()
            if rolsuper or rolbypassrls or inherits_owner:
                raise DatabaseConfigurationError(
                    f"Restricted-role preflight failed: role {role_name!r} must not be superuser, "
                    "bypass RLS, or inherit the migration-owner role."
                )

        return RestrictedRoleEngines(
            editorial_engine=editorial_engine,
            editorial_role=str(ed_role),
            runtime_engine=runtime_engine,
            runtime_role=str(rt_role),
        )
    except Exception:
        if editorial_engine is not None:
            editorial_engine.dispose()
        if runtime_engine is not None:
            runtime_engine.dispose()
        raise


@pytest.mark.parametrize(
    ("name", "expected_name"),
    [("kundali_dev", "kundali_dev"), ("kundali_test_other", "kundali_test_probe")],
)
def test_disposable_guard_rejects_wrong_target(
    monkeypatch: pytest.MonkeyPatch, name: str, expected_name: str
) -> None:
    monkeypatch.delenv("PGSERVICE", raising=False)
    monkeypatch.delenv("PGHOSTADDR", raising=False)
    with pytest.raises(DatabaseConfigurationError, match="test target did not match"):
        disposable_url(
            f"postgresql://fixture:fixture@db.example/{name}",
            __file__,
            f"db.example:5432/{expected_name}",
        )


def test_disposable_guard_rejects_control_characters_without_echoing_secret(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    monkeypatch.delenv("PGSERVICE", raising=False)
    monkeypatch.delenv("PGHOSTADDR", raising=False)
    secret = "super-secret-\x16-token"
    with pytest.raises(DatabaseConfigurationError, match="disallowed control characters") as exc:
        disposable_url(
            f"postgresql://fixture:{secret}@db.example/kundali_test_retry",
            __file__,
            "db.example:5432/kundali_test_retry",
        )
    assert "super-secret" not in str(exc.value)
    assert "\x16" not in str(exc.value)


def test_restricted_role_preflight_requires_both_urls(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setenv(
        "KUNDALI_TEST_EDITORIAL_DATABASE_URL",
        "postgresql://ed:secret@db.example/kundali_test_retry",
    )
    monkeypatch.delenv("KUNDALI_TEST_RUNTIME_DATABASE_URL", raising=False)
    with pytest.raises(DatabaseConfigurationError, match="must be set together") as exc:
        _preflight_restricted_roles(
            owner_connection=None,  # type: ignore[arg-type]
            owner_db="kundali_test_retry",
            owner_role="owner_role",
            ca_file=__file__,
            expected_target="db.example:5432/kundali_test_retry",
        )
    assert "secret" not in str(exc.value)


def test_restricted_role_preflight_sanitises_connection_errors(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    monkeypatch.delenv("PGSERVICE", raising=False)
    monkeypatch.delenv("PGHOSTADDR", raising=False)
    ed_secret = "editorial-secret-pw"
    rt_secret = "runtime-secret-pw"
    monkeypatch.setenv(
        "KUNDALI_TEST_EDITORIAL_DATABASE_URL",
        f"postgresql://ed_role:{ed_secret}@db.example/kundali_test_retry",
    )
    monkeypatch.setenv(
        "KUNDALI_TEST_RUNTIME_DATABASE_URL",
        f"postgresql://rt_role:{rt_secret}@db.example/kundali_test_retry",
    )

    class _FailingEngine:
        def __init__(self) -> None:
            self.disposed = False

        def connect(self) -> Any:
            raise DatabaseConnectionError(f"raw leak {ed_secret}")

        def dispose(self) -> None:
            self.disposed = True

    created: list[_FailingEngine] = []

    def _fake_engine(_url: URL) -> Any:
        eng = _FailingEngine()
        created.append(eng)
        return eng

    monkeypatch.setattr("tests.integration.test_postgresql.postgres_engine", _fake_engine)
    with pytest.raises(
        DatabaseConnectionError,
        match="KUNDALI_TEST_EDITORIAL_DATABASE_URL",
    ) as exc:
        _preflight_restricted_roles(
            owner_connection=None,  # type: ignore[arg-type]
            owner_db="kundali_test_retry",
            owner_role="owner_role",
            ca_file=__file__,
            expected_target="db.example:5432/kundali_test_retry",
        )
    assert ed_secret not in str(exc.value)
    assert rt_secret not in str(exc.value)
    assert len(created) == 2 and all(eng.disposed for eng in created)


@pytest.fixture(scope="module")
def migrated_database() -> Iterator[MigratedDatabase]:
    if os.environ.get("KUNDALI_RUN_POSTGRES_TESTS") != "1":
        pytest.skip("Disposable PostgreSQL integration is opt-in.")

    engine: Engine | None = None
    restricted_roles: RestrictedRoleEngines | None = None
    try:
        ca_file = os.environ.get("KUNDALI_DB_CA_FILE")
        expected_target = os.environ.get("KUNDALI_TEST_DATABASE_TARGET")
        url = _validate_disposable_env_url("KUNDALI_TEST_DATABASE_URL", ca_file, expected_target)
        engine = postgres_engine(url)
        with engine.begin() as connection:
            correct_target = connection.scalar(
                text(
                    "SELECT current_database() = :db AND current_user = :role "
                    "AND current_schema() = 'public'"
                ),
                {"db": url.database, "role": url.username},
            )
            existing = connection.scalar(
                text("""
                SELECT EXISTS (
                    SELECT 1 FROM pg_class c JOIN pg_namespace n ON n.oid = c.relnamespace
                    WHERE left(n.nspname, 3) <> 'pg_' AND n.nspname <> 'information_schema'
                      AND c.relkind IN ('r', 'p', 'v', 'm', 'f', 'S')
                )
            """)
            )
            if not correct_target or existing:
                pytest.fail(
                    "Expected an empty disposable database and the intended role.", pytrace=False
                )

            # Fail fast on restricted-role credentials/connectivity BEFORE mutating the empty DB.
            restricted_roles = _preflight_restricted_roles(
                connection,
                owner_db=str(url.database),
                owner_role=str(url.username),
                ca_file=ca_file,
                expected_target=expected_target,
            )

            cfg = Config(str(BACKEND / "alembic.ini"))
            cfg.set_main_option("script_location", str(BACKEND / "migrations"))
            cfg.attributes["connection"] = connection
            command.upgrade(cfg, "0004_chart_snapshots")
            legacy = _seed_legacy_profiles(connection)
            command.upgrade(cfg, "0006_knowledge_corpus")
            _seed_legacy_knowledge(connection)
            knowledge_before = _legacy_knowledge(connection)
            command.upgrade(cfg, "0008_astrologer_reviews")
            legacy_enabled_before = _seed_legacy_0008_enabled_knowledge(connection)
            command.upgrade(cfg, "head")
        yield MigratedDatabase(
            engine, legacy, knowledge_before, legacy_enabled_before, restricted_roles
        )
    except (DatabaseConfigurationError, DatabaseConnectionError) as exc:
        pytest.fail(str(exc), pytrace=False)
    except Exception:
        pytest.fail(
            "Disposable PostgreSQL setup failed. Check the target and permissions privately.",
            pytrace=False,
        )
    finally:
        if restricted_roles is not None:
            restricted_roles.editorial_engine.dispose()
            restricted_roles.runtime_engine.dispose()
        if engine is not None:
            engine.dispose()


@dataclass(frozen=True)
class RestrictedRoleEngines:
    editorial_engine: Engine
    editorial_role: str
    runtime_engine: Engine
    runtime_role: str


@dataclass(frozen=True)
class LegacyProfiles:
    ad_id: uuid.UUID
    bs_id: uuid.UUID
    profiles: list[Row[Any]]
    snapshot: Row[Any]
    normalized_bs_date: bytes


@dataclass(frozen=True)
class MigratedDatabase:
    engine: Engine
    legacy: LegacyProfiles
    knowledge_before: tuple[list[Row[Any]], list[Row[Any]]]
    legacy_enabled_before: tuple[list[Row[Any]], list[Row[Any]]]
    restricted_roles: RestrictedRoleEngines | None = None


def _insert_legacy_manifest_0006_schema(
    connection: Connection,
    *,
    source_id: str,
    collection: str,
    enabled: bool = False,
    publication_review: str | None = None,
    chunk_statuses: dict[str, tuple[str, str | None]] | None = None,
) -> None:
    import json

    manifest = parse_manifest(canonical_bytes(payload(source_id, collection)))
    serialized = manifest.model_dump(mode="json")
    serialized["source"]["rights"]["permitted_uses"].sort()
    digest = sha256(canonical_bytes(serialized))
    source = manifest.source
    bibliography = source.model_dump(mode="json", exclude={"rights"})
    rights = source.rights.model_dump(mode="json")
    rights["permitted_uses"].sort()
    connection.execute(
        text(
            "INSERT INTO knowledge_sources "
            "(source_id, version, supersedes_version, tier, collection, rights_status, "
            "bibliography, rights, artifact_sha256, content_sha256, manifest_sha256, "
            "enabled, publication_review) "
            "VALUES (:source_id, :version, :supersedes_version, :tier, :collection, "
            ":rights_status, CAST(:bibliography AS jsonb), CAST(:rights AS jsonb), "
            ":artifact_sha256, :content_sha256, :manifest_sha256, :enabled, :publication_review)"
        ),
        {
            "source_id": source.source_id,
            "version": source.version,
            "supersedes_version": source.supersedes_version,
            "tier": source.tier,
            "collection": source.collection,
            "rights_status": source.rights.status,
            "bibliography": json.dumps(bibliography),
            "rights": json.dumps(rights),
            "artifact_sha256": source.artifact_sha256,
            "content_sha256": source.content_sha256,
            "manifest_sha256": digest,
            "enabled": enabled,
            "publication_review": publication_review,
        },
    )
    status_map = chunk_statuses or {}
    for chunk in manifest.chunks:
        ed_status, ed_review = status_map.get(chunk.key, ("pending", None))
        connection.execute(
            text(
                "INSERT INTO knowledge_chunks "
                "(citation_id, source_id, source_version, chunk_key, revision, language, topic, "
                "tradition, locator, applicability, content, content_sha256, "
                "editorial_status, editorial_review) "
                "VALUES (:citation_id, :source_id, :source_version, :chunk_key, :revision, "
                ":language, :topic, :tradition, CAST(:locator AS jsonb), "
                "CAST(:applicability AS jsonb), :content, :content_sha256, "
                ":editorial_status, :editorial_review)"
            ),
            {
                "citation_id": citation_id(source, chunk),
                "source_id": source.source_id,
                "source_version": source.version,
                "chunk_key": chunk.key,
                "revision": chunk.revision,
                "language": chunk.language,
                "topic": chunk.applicability.topic,
                "tradition": source.tradition,
                "locator": json.dumps(chunk.locator.model_dump(mode="json", exclude_none=True)),
                "applicability": json.dumps(
                    chunk.applicability.model_dump(mode="json", exclude_none=True)
                ),
                "content": chunk.text,
                "content_sha256": chunk.content_sha256,
                "editorial_status": ed_status,
                "editorial_review": ed_review,
            },
        )


def _seed_legacy_knowledge(connection: Connection) -> None:
    _insert_legacy_manifest_0006_schema(
        connection,
        source_id="test-legacy-knowledge",
        collection="test",
    )


def _seed_legacy_0008_enabled_knowledge(
    connection: Connection,
) -> tuple[list[Row[Any]], list[Row[Any]]]:
    source_id = "legacy-enabled-0008"
    _insert_legacy_manifest_0006_schema(
        connection,
        source_id=source_id,
        collection="production",
        enabled=True,
        publication_review="legacy 0008 review",
        chunk_statuses={
            "moon-general": ("approved", "legacy approved note"),
            "moon-fifth": ("pending", None),
            "venus-period": ("rejected", None),
        },
    )
    return _legacy_knowledge(connection, source_id=source_id)


def _legacy_knowledge(
    connection: Connection,
    *,
    source_id: str = "test-legacy-knowledge",
) -> tuple[list[Row[Any]], list[Row[Any]]]:
    return (
        list(
            connection.execute(
                select(
                    KnowledgeSource.source_id,
                    KnowledgeSource.version,
                    KnowledgeSource.supersedes_version,
                    KnowledgeSource.tier,
                    KnowledgeSource.collection,
                    KnowledgeSource.rights_status,
                    KnowledgeSource.bibliography,
                    KnowledgeSource.rights,
                    KnowledgeSource.artifact_sha256,
                    KnowledgeSource.content_sha256,
                    KnowledgeSource.manifest_sha256,
                    KnowledgeSource.enabled,
                    KnowledgeSource.publication_review,
                ).where(KnowledgeSource.source_id == source_id)
            )
        ),
        list(
            connection.execute(
                select(
                    KnowledgeChunk.citation_id,
                    KnowledgeChunk.source_id,
                    KnowledgeChunk.source_version,
                    KnowledgeChunk.chunk_key,
                    KnowledgeChunk.revision,
                    KnowledgeChunk.language,
                    KnowledgeChunk.topic,
                    KnowledgeChunk.tradition,
                    KnowledgeChunk.locator,
                    KnowledgeChunk.applicability,
                    KnowledgeChunk.content,
                    KnowledgeChunk.content_sha256,
                    KnowledgeChunk.editorial_status,
                    KnowledgeChunk.editorial_review,
                )
                .where(KnowledgeChunk.source_id == source_id)
                .order_by(KnowledgeChunk.citation_id)
            )
        ),
    )


def _migration_profile_rows(
    connection: Connection, ad_id: uuid.UUID, bs_id: uuid.UUID
) -> list[Row[Any]]:
    return list(
        connection.execute(
            select(BirthProfile.__table__)
            .where(BirthProfile.id.in_((ad_id, bs_id)))
            .order_by(BirthProfile.id)
        )
    )


def _seed_legacy_profiles(connection: Connection) -> LegacyProfiles:
    owner_id, ad_id, bs_id = (uuid.uuid4() for _ in range(3))
    key = Fernet.generate_key()
    cipher = Fernet(key)
    connection.execute(
        insert(User).values(
            id=owner_id,
            email="migration-0005@example.com",
            password_hash="disabled-test-login",
            is_active=False,
        )
    )
    fields = {
        "owner_id": owner_id,
        "label_enc": cipher.encrypt(b"Synthetic migration profile"),
        "time_certainty": "exact",
        "time_local_enc": cipher.encrypt(b"12:00"),
        "place_name_enc": cipher.encrypt(b"Synthetic place"),
        "latitude_enc": cipher.encrypt(b"27.7"),
        "longitude_enc": cipher.encrypt(b"85.3"),
        "timezone_enc": cipher.encrypt(b"Asia/Kathmandu"),
    }
    connection.execute(
        insert(BirthProfile).values(
            **fields,
            id=ad_id,
            revision=3,
            input_calendar="AD",
            entered_date_enc=cipher.encrypt(b"2000-01-01"),
            date_ad_enc=cipher.encrypt(b"2000-01-01"),
        )
    )
    connection.execute(
        insert(BirthProfile).values(
            **fields,
            id=bs_id,
            revision=7,
            input_calendar="BS",
            entered_date_enc=cipher.encrypt(b"2072-01-12"),
            date_ad_enc=None,
        )
    )
    settings = Settings.model_construct(ENCRYPTION_KEY=key.decode("ascii"))
    with Session(connection, join_transaction_mode="create_savepoint") as session:
        profile = session.get(BirthProfile, ad_id)
        assert profile is not None
        result = calculate_profile_chart(
            profile, owner_id=owner_id, calc_settings=ChartSettings(), app_settings=settings
        )
        snapshot_id = persist_chart_snapshot(
            session,
            result,
            profile_revision=profile.revision,
            owner_id=owner_id,
            app_settings=settings,
        )
    snapshot = connection.execute(
        select(ChartSnapshot.__table__).where(ChartSnapshot.id == snapshot_id)
    ).one()
    return LegacyProfiles(
        ad_id,
        bs_id,
        _migration_profile_rows(connection, ad_id, bs_id),
        snapshot,
        cipher.encrypt(b"2015-04-25"),
    )


@pytest.fixture(scope="module")
def migrated_engine(migrated_database: MigratedDatabase) -> Engine:
    return migrated_database.engine


@pytest.fixture
def db_session(migrated_engine: Engine) -> Iterator[Session]:
    # App services commit. Use the one-use migrated database instead of a rollback-only fixture.
    with Session(migrated_engine, expire_on_commit=False) as session:
        yield session


def test_migration_0005_preserves_legacy_profiles_and_snapshot(
    migrated_database: MigratedDatabase,
) -> None:
    legacy = migrated_database.legacy
    with migrated_database.engine.connect() as connection:
        assert _migration_profile_rows(connection, legacy.ad_id, legacy.bs_id) == legacy.profiles
        assert (
            connection.execute(
                select(ChartSnapshot.__table__).where(ChartSnapshot.id == legacy.snapshot.id)
            ).one()
            == legacy.snapshot
        )
        # The connection rolls these probes back so the module's data remains unchanged.
        assert (
            connection.scalar(
                update(BirthProfile)
                .where(BirthProfile.id == legacy.bs_id)
                .values(date_ad_enc=legacy.normalized_bs_date)
                .returning(BirthProfile.date_ad_enc)
            )
            == legacy.normalized_bs_date
        )
        for values, constraint in (
            ({"date_ad_enc": None}, "check_birth_profile_calendar_date_ad"),
            ({"input_calendar": "XX"}, "check_birth_profile_input_calendar"),
        ):
            with pytest.raises(IntegrityError) as error, connection.begin_nested():
                connection.execute(
                    update(BirthProfile).where(BirthProfile.id == legacy.ad_id).values(**values)
                )
            assert isinstance(error.value.orig, CheckViolation)
            assert error.value.orig.diag.constraint_name == constraint


def test_migrations_match_models_and_install_vector(migrated_engine: Engine) -> None:
    with migrated_engine.connect() as connection:
        assert (
            connection.scalar(text("SELECT version_num FROM public.alembic_version"))
            == "0020_quality_observations"
        )
        assert connection.scalar(
            text("SELECT EXISTS (SELECT 1 FROM pg_extension WHERE extname = 'vector')")
        )
        assert set(Base.metadata.tables) <= set(
            inspect(connection).get_table_names(schema="public")
        )
        migration = MigrationContext.configure(connection, opts={"compare_server_default": True})
        differences = compare_metadata(migration, Base.metadata)
        assert not differences, differences


def test_postgres_pgvector_migration_preserves_corpus(migrated_database: MigratedDatabase) -> None:
    sources, chunks = migrated_database.knowledge_before
    assert len(sources) == 1 and len(chunks) == 3
    with migrated_database.engine.connect() as connection:
        assert _legacy_knowledge(connection) == migrated_database.knowledge_before
        assert (
            connection.scalar(
                text("""
            SELECT format_type(atttypid, atttypmod)
            FROM pg_attribute
            WHERE attrelid = 'public.knowledge_chunk_vectors'::regclass AND attname = 'embedding'
        """)
            )
            == "vector(384)"
        )


def test_postgres_pgvector_exact_ranking_in_isolated_test_build(db_session: Session) -> None:
    class KnownVectors(SyntheticEmbeddingProvider):
        def embed_document(self, text: str) -> tuple[float, ...]:
            return (
                (1.0, 0.0, *(0.0,) * (DIMENSION - 2))
                if "fifth" in text
                else (0.0, 1.0, *(0.0,) * (DIMENSION - 2))
            )

    provider = KnownVectors()
    build = register_build(db_session, provider.config, purpose="test", generation=701)
    other = register_build(db_session, provider.config, purpose="test", generation=702)
    import_manifest(
        db_session,
        parse_manifest(canonical_bytes(payload("test-pgvector-ranking", "test"))),
        allow_test=True,
    )
    prefix = "test-pgvector-ranking@1/"
    for key in ("moon-general", "moon-fifth", "venus-period"):
        assert embed_chunk(db_session, build, provider, prefix + key + "@1", purpose="test")
    assert not embed_chunk(db_session, build, provider, prefix + "moon-fifth@1", purpose="test")
    assert embed_chunk(db_session, other, provider, prefix + "moon-general@1", purpose="test")
    with pytest.raises(IntegrityError) as failure, db_session.begin():
        db_session.add(
            KnowledgeChunkVector(
                build_id=other,
                citation_id=prefix + "moon-fifth@1",
                content_sha256="0" * 64,
                embedding=[1.0] + [0.0] * (DIMENSION - 1),
            )
        )
    assert isinstance(failure.value.orig, ForeignKeyViolation)
    tie_source = "test-pgvector-ranking-tie"
    import_manifest(
        db_session,
        parse_manifest(canonical_bytes(payload(tie_source, "test"))),
        allow_test=True,
    )
    tie_id = tie_source + "@1/moon-fifth@1"
    assert embed_chunk(db_session, build, provider, tie_id, purpose="test")
    candidates = (
        select(KnowledgeChunk, KnowledgeSource)
        .join(KnowledgeSource)
        .where(
            KnowledgeSource.collection == "test",
            KnowledgeChunk.topic.in_(("planet_general", "planet_in_house")),
        )
    )
    query = (3.0, 1.0) + (0.0,) * (DIMENSION - 2)
    distance = KnowledgeChunkVector.embedding.cosine_distance(list(query))
    ranked = order_by_cosine(vector_candidates(candidates, build), query).add_columns(distance)
    actual = [(chunk.citation_id, value) for chunk, _, value in db_session.execute(ranked)]
    expected = {
        prefix + "moon-fifth@1": 1 - 3 / hypot(3, 1),
        tie_id: 1 - 3 / hypot(3, 1),
        prefix + "moon-general@1": 1 - 1 / hypot(3, 1),
    }
    assert [citation for citation, _ in actual] == sorted(
        expected, key=lambda citation: (expected[citation], citation)
    )
    assert [value for _, value in actual] == pytest.approx(
        [expected[citation] for citation, _ in actual],
        abs=1e-6,
    )


def test_encrypted_profile_crud_and_ownership(
    client: TestClient, db_session: Session, user_factory: Any
) -> None:
    def headers(email: str) -> dict[str, str]:
        user_factory(email=email, password="IntegrationTest2026!")
        login = client.post(
            "/api/v1/auth/login", json={"email": email, "password": "IntegrationTest2026!"}
        )
        assert login.status_code == 200
        return {"Authorization": f"Bearer {login.json()['access_token']}"}

    owner = headers("owner@example.com")
    stranger = headers("stranger@example.com")
    created = client.post(
        "/api/v1/profiles",
        headers=owner,
        json={
            "label": "Synthetic sample",
            "input_calendar": "AD",
            "entered_date": "2000-01-01",
            "time_certainty": "exact",
            "time_local": "12:00",
            "place_name": "Synthetic place",
            "latitude": 27.7,
            "longitude": 85.3,
            "timezone": "Asia/Kathmandu",
        },
    )
    assert created.status_code == 201
    profile_id = created.json()["id"]
    row = db_session.execute(
        text(
            "SELECT label_enc, entered_date_enc, time_local_enc, "
            "latitude_enc, longitude_enc, date_ad_enc, place_name_enc, timezone_enc "
            "FROM birth_profiles WHERE id = :id"
        ),
        {"id": uuid.UUID(profile_id)},
    ).one()
    assert all(isinstance(value, bytes) and value.startswith(b"gAAAAA") for value in row)

    path = f"/api/v1/profiles/{profile_id}"
    assert client.get(path, headers=owner).json()["label"] == "Synthetic sample"
    assert client.get(path, headers=stranger).status_code == 404
    assert client.patch(path, headers=stranger, json={"label": "Wrong owner"}).status_code == 404
    assert client.delete(path, headers=stranger).status_code == 404
    updated = client.patch(path, headers=owner, json={"label": "Updated sample"})
    assert updated.status_code == 200
    assert updated.json()["label"] == "Updated sample"
    assert client.delete(path, headers=owner).status_code == 204
    assert client.get(path, headers=owner).status_code == 404


def _run_blocked_race[T](
    engine: Engine,
    hold_lock: Callable[[Session], object],
    first: Callable[[Session], T],
    second: Callable[[Session], None],
) -> T:
    """Require PostgreSQL to report real blocking before committing the first transaction."""
    pids: Queue[int] = Queue()

    def run_second() -> None:
        with Session(engine) as db:
            db.execute(text("SET LOCAL lock_timeout = '20s'"))
            pid = db.scalar(text("SELECT pg_backend_pid()"))
            assert isinstance(pid, int)
            pids.put(pid)
            second(db)

    with ThreadPoolExecutor(max_workers=1) as workers:
        with Session(engine) as db, engine.connect() as observer:
            db.execute(text("SET LOCAL lock_timeout = '20s'"))
            first_pid = db.scalar(text("SELECT pg_backend_pid()"))
            hold_lock(db)
            pending = workers.submit(run_second)
            second_pid = pids.get(timeout=10)
            assert first_pid != second_pid

            deadline = monotonic() + 10
            poll = Event()
            while not observer.scalar(
                text("SELECT :holder = ANY(pg_blocking_pids(:waiter))"),
                {"holder": first_pid, "waiter": second_pid},
            ):
                assert not pending.done(), "Second operation completed without taking the lock"
                assert monotonic() < deadline, "PostgreSQL never reported the expected wait"
                poll.wait(0.02)
            result = first(db)
        pending.result(timeout=25)
    return result


def test_postgres_pgvector_duplicate_write_is_idempotent(migrated_engine: Engine) -> None:
    provider = SyntheticEmbeddingProvider()
    citation_id = "test-vector-race@1/moon-fifth@1"
    with Session(migrated_engine) as session:
        build_id = register_build(session, provider.config, purpose="test", generation=703)
        manifest = parse_manifest(canonical_bytes(payload("test-vector-race", "test")))
        import_manifest(session, manifest, allow_test=True)

    rolled_back_id = "test-vector-race@1/moon-general@1"
    with migrated_engine.connect() as connection, connection.begin() as transaction:
        with Session(bind=connection) as writer:
            assert embed_chunk(writer, build_id, provider, rolled_back_id, purpose="test")
        transaction.rollback()
    with Session(migrated_engine) as session:
        assert session.get(KnowledgeChunkVector, (build_id, rolled_back_id)) is None

    def write(session: Session, *, expected: bool) -> None:
        # The service owns its inner transaction. The harness controls the outer commit.
        with Session(bind=session.connection()) as writer:
            assert embed_chunk(writer, build_id, provider, citation_id, purpose="test") == expected

    _run_blocked_race(
        migrated_engine,
        lambda session: write(session, expected=True),
        lambda session: session.commit(),
        lambda session: write(session, expected=False),
    )
    with Session(migrated_engine) as session:
        rows = list(
            session.scalars(
                select(KnowledgeChunkVector).where(
                    KnowledgeChunkVector.build_id == build_id,
                    KnowledgeChunkVector.citation_id == citation_id,
                )
            )
        )
        assert len(rows) == 1
        assert len(rows[0].embedding) == DIMENSION


def test_postgres_pgvector_semantic_filters_and_conditionality(
    migrated_engine: Engine,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    class FixedQuery(SyntheticEmbeddingProvider):
        def embed_query(self, query: EmbeddingQuery) -> tuple[float, ...]:
            return (1.0,) + (0.0,) * (DIMENSION - 1)

    provider = FixedQuery()
    intent = EmbeddingQuery.model_validate(
        {
            "targets": [{"topic": "planet_in_house", "planet": "Moon", "house": 5}],
        }
    )
    search = Search(
        query="opaque unrelated wording",
        topics=("planet_in_house",),
        languages=("en",),
        limit=1,
        placements=(
            PlacementEvidence(planet="Moon", house=5, certainty="approximate"),
            PlacementEvidence(planet="Venus", house=4, certainty="exact"),
        ),
    )
    # Serving-shaped stand-ins and vectors are all rolled back. No production build is created.
    with migrated_engine.connect() as connection, connection.begin() as transaction:
        with Session(bind=connection) as session:
            build_id = register_build(session, provider.config, purpose="test", generation=704)
            for state in ("eligible", "disabled", "withdrawn", "pending", "hard-negative"):
                source_id = f"fixture-vector-{state}"
                data = payload(source_id)
                data["source"]["rights"]["permitted_uses"].append("third_party_processing")
                if state == "hard-negative":
                    data["chunks"][1]["applicability"]["planet"] = "Venus"
                import_manifest(session, parse_manifest(canonical_bytes(data)))
            now = datetime(2026, 11, 28, tzinfo=UTC)
            for state in ("eligible", "disabled", "withdrawn", "pending", "hard-negative"):
                source_id = f"fixture-vector-{state}"
                source = session.get(KnowledgeSource, (source_id, 1))
                assert source is not None
                if state in {"eligible", "disabled", "pending", "hard-negative"}:
                    source.rights_clearance_status = "cleared"
                    source.rights_cleared_at = now
                    source.rights_clearance_reference = "rolled-back test only"
                source.enabled = state not in {"disabled", "withdrawn"}
                source.publication_review = "rolled-back test only"
                if source.enabled:
                    source.published_at = now
                if state == "withdrawn":
                    source.rights_clearance_status = "withdrawn"
                    source.rights_cleared_at = now
                    source.rights_clearance_reference = "rolled-back test only"
                    source.rights_status = "excluded"
                    source.withdrawn_at = now
                    source.withdrawal_reason = "rolled-back test only"
                chunk = session.get(KnowledgeChunk, f"{source_id}@1/moon-fifth@1")
                assert chunk is not None
                if state != "pending":
                    chunk.editorial_status = "approved"
                    chunk.editorial_review = "rolled-back test only"
                    chunk.editorial_reviewed_at = now
                # Ineligible entries have closer vectors and must never win this top-1 lookup.
                pair = [0.0, 1.0] if state == "eligible" else [1.0, 0.0]
                session.add(
                    KnowledgeChunkVector(
                        build_id=build_id,
                        citation_id=chunk.citation_id,
                        content_sha256=chunk.content_sha256,
                        embedding=pair + [0.0] * (DIMENSION - 2),
                    )
                )
            session.flush()
            assert retrieve(session, search) == ()
            with pytest.raises(BuildCompatibilityError):
                semantic_retrieval.retrieve_semantic(
                    session,
                    search,
                    intent,
                    build_id=build_id,
                    provider=provider,
                )
            # Bypass only the test-build gate, after checking it. Exercise actual serving SQL.
            monkeypatch.setattr(
                semantic_retrieval,
                "load_build",
                lambda db, identity, config, *, purpose: load_build(
                    db,
                    identity,
                    config,
                    purpose="test",
                ),
            )
            result = semantic_retrieval.retrieve_semantic(
                session,
                search,
                intent,
                build_id=build_id,
                provider=provider,
            )
            assert result.mode == "semantic"
            (match,) = result.matches
            assert match.citation_id == "fixture-vector-eligible@1/moon-fifth@1"
            assert match.conditional
            transaction.rollback()


def test_postgres_knowledge_ingestion_atomicity_and_revision_conflicts(db_session: Session) -> None:
    source_id = "fixture-knowledge-import"
    manifest = parse_manifest(canonical_bytes(payload(source_id)))

    def reject_chunk(session: Session, *args: object) -> None:
        for row in session.new:
            if isinstance(row, KnowledgeChunk):
                row.editorial_status = "invalid"

    event.listen(db_session, "before_flush", reject_chunk)
    try:
        with pytest.raises(IntegrityError) as failure:
            import_manifest(db_session, manifest)
        assert isinstance(failure.value.orig, CheckViolation)
        assert failure.value.orig.diag.constraint_name == "ck_knowledge_chunk_review"
    finally:
        event.remove(db_session, "before_flush", reject_chunk)
    assert db_session.get(KnowledgeSource, (source_id, 1)) is None
    assert (
        db_session.scalar(select(KnowledgeChunk).where(KnowledgeChunk.source_id == source_id))
        is None
    )
    db_session.rollback()
    assert import_manifest(db_session, manifest).inserted
    assert not import_manifest(db_session, manifest).inserted
    for version in (1, 2):
        changed = parse_manifest(
            canonical_bytes(payload(source_id, version=version, text="Changed."))
        )
        with pytest.raises(ManifestConflict):
            import_manifest(db_session, changed)
    assert db_session.get(KnowledgeSource, (source_id, 2)) is None
    chunks = list(
        db_session.scalars(select(KnowledgeChunk).where(KnowledgeChunk.source_id == source_id))
    )
    assert len(chunks) == len(manifest.chunks)
    assert all(chunk.editorial_status == "pending" for chunk in chunks)


def test_postgres_knowledge_competing_publications(migrated_engine: Engine) -> None:
    source_id = "fixture-knowledge-race"
    with Session(migrated_engine) as session:
        for version in (1, 2):
            import_manifest(
                session, parse_manifest(canonical_bytes(payload(source_id, version=version)))
            )

    now = datetime(2026, 11, 28, tzinfo=UTC)

    def enable(session: Session, version: int) -> None:
        session.execute(
            update(KnowledgeSource)
            .where(
                KnowledgeSource.source_id == source_id,
                KnowledgeSource.version == version,
            )
            .values(
                rights_clearance_status="cleared",
                rights_cleared_at=now,
                rights_clearance_reference="disposable synthetic race",
                enabled=True,
                publication_review="disposable synthetic race",
                published_at=now,
            )
        )

    def compete(session: Session) -> None:
        with pytest.raises(IntegrityError) as failure:
            enable(session, 2)
        assert isinstance(failure.value.orig, UniqueViolation)
        assert failure.value.orig.diag.constraint_name == "uq_knowledge_enabled_source"
        session.rollback()

    _run_blocked_race(migrated_engine, lambda db: enable(db, 1), lambda db: db.commit(), compete)
    with Session(migrated_engine) as session:
        assert list(
            session.scalars(
                select(KnowledgeSource.version).where(
                    KnowledgeSource.source_id == source_id,
                    KnowledgeSource.enabled,
                )
            )
        ) == [1]


def test_postgres_knowledge_retrieval_and_citation_gates(db_session: Session) -> None:
    source_id = "fixture-knowledge-serving"
    test_id = "test-knowledge-serving"
    uncleared = payload("fixture-knowledge-uncleared")
    uncleared["source"]["rights"].update(status="unresolved", permitted_uses=[])
    for data in (payload(source_id), payload(test_id, "test"), uncleared):
        import_manifest(db_session, parse_manifest(canonical_bytes(data)), allow_test=True)
    query = Search(
        query="Moon fifth attention",
        topics=("planet_in_house",),
        languages=("en",),
        placements=(PlacementEvidence(planet="Moon", house=5, certainty="approximate"),),
    )
    assert retrieve(db_session, query) == ()
    db_session.rollback()

    now = datetime(2026, 11, 28, tzinfo=UTC)

    def approve(source: str) -> None:
        db_session.execute(
            update(KnowledgeChunk)
            .where(
                KnowledgeChunk.source_id == source,
            )
            .values(
                editorial_status="approved",
                editorial_review="disposable synthetic approval",
                editorial_reviewed_at=now,
            )
        )

    with db_session.begin():
        for excluded in (test_id, "fixture-knowledge-uncleared"):
            approve(excluded)
            with pytest.raises(IntegrityError) as failure, db_session.begin_nested():
                db_session.execute(
                    update(KnowledgeSource)
                    .where(
                        KnowledgeSource.source_id == excluded,
                    )
                    .values(
                        rights_clearance_status="cleared",
                        rights_cleared_at=now,
                        rights_clearance_reference="disposable synthetic approval",
                        enabled=False,
                        publication_review="disposable synthetic approval",
                        published_at=now,
                    )
                )
            assert isinstance(failure.value.orig, CheckViolation)
            # Isolate rights clearance from the additional enabled-publication constraint.
            assert failure.value.orig.diag.constraint_name == "ck_knowledge_source_rights_clearance"
        db_session.execute(
            update(KnowledgeSource)
            .where(
                KnowledgeSource.source_id == source_id,
            )
            .values(
                rights_clearance_status="cleared",
                rights_cleared_at=now,
                rights_clearance_reference="disposable synthetic approval",
                enabled=True,
                publication_review="disposable synthetic approval",
                published_at=now,
            )
        )
    assert retrieve(db_session, query) == ()  # Source enabled, chunks still pending.
    db_session.rollback()
    with db_session.begin():
        approve(source_id)
    (match,) = retrieve(db_session, query)
    assert match.source_id == source_id and match.conditional
    for facts in (
        (PlacementEvidence(planet="Moon", certainty="exact"),),
        (PlacementEvidence(planet="Moon", house=5, certainty="uncertain"),),
        (
            PlacementEvidence(planet="Moon", house=4, certainty="exact"),
            PlacementEvidence(planet="Venus", house=5, certainty="exact"),
        ),
    ):
        assert retrieve(db_session, query.model_copy(update={"placements": facts})) == ()
    db_session.rollback()
    with db_session.begin():
        db_session.execute(
            update(KnowledgeSource)
            .where(
                KnowledgeSource.source_id == source_id,
            )
            .values(enabled=False)
        )
    assert retrieve(db_session, query) == ()
    assert resolve_citation(db_session, match.citation_id) is not None
    db_session.rollback()
    with db_session.begin():
        db_session.execute(
            update(KnowledgeSource)
            .where(
                KnowledgeSource.source_id == source_id,
            )
            .values(rights_status="excluded", rights_clearance_status="withdrawn")
        )
    assert resolve_citation(db_session, match.citation_id) is None


@pytest.mark.parametrize("operation", ["duplicate", "edit", "delete"])
def test_postgres_snapshot_write_serializes_with_profile_mutation(
    migrated_engine: Engine,
    db_session: Session,
    test_clock: FrozenClock,
    test_settings: Settings,
    user_factory: Any,
    operation: str,
) -> None:
    owner_id = user_factory(email=f"snapshot-{operation}@example.com").id
    created = create_profile(
        db_session,
        owner_id=owner_id,
        payload=BirthProfileCreate(
            label="Snapshot test",
            input_calendar=InputCalendar.AD,
            entered_date="2000-01-01",
            time_certainty=TimeCertainty.EXACT,
            time_local="12:00",
            place_name="Synthetic place",
            latitude=27.7,
            longitude=85.3,
            timezone="Asia/Kathmandu",
        ),
        clock=test_clock,
        settings=test_settings,
    )
    profile_id = created.id
    profile = db_session.get(BirthProfile, profile_id)
    assert profile is not None
    revision = profile.revision
    db_session.expunge(profile)
    db_session.rollback()
    result = calculate_profile_chart(
        profile, owner_id=owner_id, calc_settings=ChartSettings(), app_settings=test_settings
    )
    duplicates: list[uuid.UUID] = []

    def hold_profile(db: Session) -> None:
        db.execute(select(BirthProfile.id).where(BirthProfile.id == profile_id).with_for_update())

    def persist(db: Session) -> uuid.UUID:
        return persist_chart_snapshot(
            db, result, profile_revision=revision, owner_id=owner_id, app_settings=test_settings
        )

    def first(db: Session) -> uuid.UUID | None:
        if operation == "duplicate":
            return persist(db)
        target = db.get(BirthProfile, profile_id)
        assert target is not None
        if operation == "edit":
            update_profile(
                db,
                profile=target,
                owner_id=owner_id,
                payload=BirthProfileUpdate(label="Edited"),
                clock=test_clock,
                settings=test_settings,
            )
        else:
            delete_profile(db, profile=target, owner_id=owner_id)
        return None

    def second(db: Session) -> None:
        if operation == "duplicate":
            duplicates.append(persist(db))
        else:
            with pytest.raises(ChartProfileConflictError) as error:
                persist(db)
            assert error.value.code == "PROFILE_CHANGED"

    snapshot_id = _run_blocked_race(migrated_engine, hold_profile, first, second)
    with Session(migrated_engine) as db:
        rows = db.scalars(select(ChartSnapshot).where(ChartSnapshot.profile_id == profile_id)).all()
        if operation != "duplicate":
            assert rows == []
            return
        assert snapshot_id is not None and duplicates == [snapshot_id]
        assert len(rows) == 1
        saved = get_chart_snapshot(db, snapshot_id, owner_id=owner_id, app_settings=test_settings)
        assert isinstance(saved, ChartSnapshotResponse)
        assert isinstance(result, ChartCalculationResponse)
        assert saved.chart == result.chart
        row = rows[0]
        db.add(
            ChartSnapshot(
                id=uuid.uuid4(),
                profile_id=profile_id,
                profile_revision=revision,
                schema_version=row.schema_version,
                fingerprint_key=row.fingerprint_key,
                payload_enc=row.payload_enc,
            )
        )
        with pytest.raises(IntegrityError):
            db.flush()
        db.rollback()

        target = db.get(BirthProfile, profile_id)
        assert target is not None
        delete_profile(db, profile=target, owner_id=owner_id)
        assert db.get(ChartSnapshot, snapshot_id) is None


def test_concurrent_refresh_has_one_successor_and_replay_revokes_its_family(
    migrated_engine: Engine, db_session: Session, test_clock: FrozenClock, test_settings: Settings
) -> None:
    user = User(email="rotation@example.com", password_hash="unused-fixture")
    db_session.add(user)
    db_session.commit()
    user_id = user.id
    _, original = auth_service.create_token_pair(db_session, user, test_clock, test_settings)
    _, independent = auth_service.create_token_pair(db_session, user, test_clock, test_settings)

    def replay(db: Session) -> None:
        with pytest.raises(ValueError, match="Invalid or expired refresh token"):
            auth_service.refresh_tokens(db, original, test_clock, test_settings)

    _, replacement = _run_blocked_race(
        migrated_engine,
        lambda db: lock_user(db, user_id),
        lambda db: auth_service.refresh_tokens(db, original, test_clock, test_settings),
        replay,
    )
    with Session(migrated_engine) as db:
        tokens = db.scalars(select(RefreshToken).where(RefreshToken.user_id == user_id)).all()
        by_hash = {token.token_hash: token for token in tokens}
        old = by_hash[hash_token(original)]
        new = by_hash[hash_token(replacement)]
        assert len(tokens) == 3
        assert new.replaced_by_id == old.id and new.family_id == old.family_id
        assert old.revoked_at is not None and new.revoked_at is not None
        assert by_hash[hash_token(independent)].revoked_at is None
        assert db.scalars(select(AuditLog.action).where(AuditLog.actor_id == user_id)).all() == [
            "auth:token_reuse_detected"
        ]


@pytest.mark.parametrize("operation", ["logout", "reset"])
def test_waiting_session_revocation_includes_concurrent_refresh_replacement(
    migrated_engine: Engine,
    db_session: Session,
    test_clock: FrozenClock,
    test_settings: Settings,
    user_factory: Any,
    operation: str,
) -> None:
    user = user_factory(email=f"rotation-{operation}@example.com")
    user_id = user.id
    _, original = auth_service.create_token_pair(db_session, user, test_clock, test_settings)
    reset = auth_service.request_password_reset(db_session, user.email, test_clock, test_settings)
    assert reset is not None

    def revoke(db: Session) -> None:
        if operation == "logout":
            assert auth_service.revoke_token(db, original, test_clock)
        else:
            auth_service.reset_password(db, reset, "NewFixturePassword2026!", test_clock, True)

    _, replacement = _run_blocked_race(
        migrated_engine,
        lambda db: lock_user(db, user_id),
        lambda db: auth_service.refresh_tokens(db, original, test_clock, test_settings),
        revoke,
    )
    with Session(migrated_engine) as db:
        token = db.scalar(
            select(RefreshToken).where(RefreshToken.token_hash == hash_token(replacement))
        )
        assert token is not None and token.revoked_at is not None


def test_admin_deactivation_and_approval_cannot_remove_last_admin(
    migrated_engine: Engine, db_session: Session, test_clock: FrozenClock, user_factory: Any
) -> None:
    first_id = user_factory(
        email="first-admin@example.com",
        role=UserRole.ADMIN,
        astrologer_status=AstrologerStatus.PENDING,
    ).id
    second_id = user_factory(email="second-admin@example.com", role=UserRole.ADMIN).id

    def other_deactivation(db: Session) -> None:
        with pytest.raises(ValueError, match="Cannot deactivate the last admin"):
            user_service.deactivate_user(db, first_id, second_id, test_clock)

    _run_blocked_race(
        migrated_engine,
        lock_administration,
        lambda db: user_service.deactivate_user(db, second_id, first_id, test_clock),
        other_deactivation,
    )
    with Session(migrated_engine) as db:
        assert db.scalars(
            select(User.id).where(User.role == UserRole.ADMIN, User.is_active)
        ).all() == [first_id]
        assert db.scalars(
            select(AuditLog.action).where(AuditLog.target_id == str(second_id))
        ).all() == ["user:deactivate"]

    def legacy_approval(db: Session) -> None:
        with pytest.raises(ValueError, match="Cannot approve an administrator"):
            approve_astrologer(db, first_id, first_id, test_clock)

    _run_blocked_race(
        migrated_engine,
        lock_administration,
        lambda db: user_service.reactivate_user(db, second_id, first_id),
        legacy_approval,
    )

    def deactivate_after_approval(db: Session) -> None:
        user_service.deactivate_user(db, applicant_id, first_id, test_clock)

    applicant_id = user_factory(
        email="racing-applicant@example.com", astrologer_status=AstrologerStatus.PENDING
    ).id
    _run_blocked_race(
        migrated_engine,
        lock_administration,
        lambda db: approve_astrologer(db, applicant_id, first_id, test_clock),
        deactivate_after_approval,
    )
    with Session(migrated_engine) as db:
        first, second, applicant = (
            db.get(User, key) for key in (first_id, second_id, applicant_id)
        )
        assert first is not None and first.is_active and first.role == UserRole.ADMIN
        assert second is not None and second.is_active and second.role == UserRole.ADMIN
        assert (
            applicant is not None
            and not applicant.is_active
            and applicant.role == UserRole.ASTROLOGER
        )
        profile = db.get(AstrologerProfile, first_id)
        assert profile is not None and profile.status == AstrologerStatus.PENDING
        assert (
            db.scalars(select(AuditLog.action).where(AuditLog.target_id == str(first_id))).all()
            == []
        )


def test_postgres_audit_failure_rolls_back_deactivation_and_token_revocation(
    migrated_engine: Engine,
    db_session: Session,
    test_clock: FrozenClock,
    test_settings: Settings,
    user_factory: Any,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    admin_id = user_factory(email="audit-admin@example.com", role=UserRole.ADMIN).id
    account = user_factory(email="audit-target@example.com")
    account_id = account.id
    _, raw = auth_service.create_token_pair(db_session, account, test_clock, test_settings)

    def fail_after_audit(*args: Any, **kwargs: Any) -> None:
        log_action(*args, **kwargs)
        raise RuntimeError("Audit failure")

    monkeypatch.setattr(user_service, "log_action", fail_after_audit)
    with pytest.raises(RuntimeError, match="Audit failure"), Session(migrated_engine) as db:
        user_service.deactivate_user(db, account_id, admin_id, test_clock)

    with Session(migrated_engine) as db:
        user = db.get(User, account_id)
        assert user is not None and user.is_active
        token = db.scalar(select(RefreshToken).where(RefreshToken.token_hash == hash_token(raw)))
        assert token is not None and token.revoked_at is None
        assert db.scalar(select(AuditLog.id).where(AuditLog.target_id == str(account_id))) is None


def _seed_synthetic_review_snapshot(
    db: Session,
    *,
    owner_id: uuid.UUID,
    clock: FrozenClock,
    settings: Settings,
) -> tuple[uuid.UUID, uuid.UUID, PlacementClaim]:
    created = create_profile(
        db,
        owner_id=owner_id,
        payload=BirthProfileCreate(
            label="Synthetic PG Review Profile",
            input_calendar=InputCalendar.AD,
            entered_date="2001-03-21",
            time_certainty=TimeCertainty.EXACT,
            time_local="09:30:00",
            place_name="Synthetic PG Station",
            latitude=27.7,
            longitude=85.3,
            timezone="Asia/Kathmandu",
        ),
        clock=clock,
        settings=settings,
    )
    profile = db.get(BirthProfile, created.id)
    assert profile is not None
    result = calculate_profile_chart(
        profile, owner_id=owner_id, calc_settings=ChartSettings(), app_settings=settings
    )
    assert isinstance(result, ChartCalculationResponse)
    snapshot_id = persist_chart_snapshot(
        db,
        result,
        profile_revision=profile.revision,
        owner_id=owner_id,
        app_settings=settings,
    )
    moon = next(
        f for f in result.chart.facts if isinstance(f, ChartFactPlacement) and f.id == "f_moon"
    )
    claim = PlacementClaim(
        kind="chart_fact",
        fact_id="f_moon",
        target=PlanetInHouse(topic="planet_in_house", planet="Moon", house=moon.house),
        certainty="exact",
    )
    return created.id, snapshot_id, claim


def test_postgres_review_migration_roundtrip_and_schema(
    migrated_database: MigratedDatabase,
) -> None:
    legacy = migrated_database.legacy
    cfg = Config(str(BACKEND / "alembic.ini"))
    cfg.set_main_option("script_location", str(BACKEND / "migrations"))

    with migrated_database.engine.connect() as connection:
        assert (
            connection.scalar(
                text(
                    "SELECT format_type(atttypid, atttypmod) "
                    "FROM pg_attribute "
                    "WHERE attrelid = 'public.review_items'::regclass "
                    "AND attname = 'evidence_payload'"
                )
            )
            == "jsonb"
        )
        partial_idx = connection.scalar(
            text(
                "SELECT pg_get_indexdef(indexrelid) "
                "FROM pg_index "
                "WHERE indrelid = 'public.review_items'::regclass "
                "AND indexrelid = 'public.ix_review_items_active_assignee'::regclass"
            )
        )
        partial_pred = connection.scalar(
            text(
                "SELECT pg_get_expr(indpred, indrelid) "
                "FROM pg_index "
                "WHERE indrelid = 'public.review_items'::regclass "
                "AND indexrelid = 'public.ix_review_items_active_assignee'::regclass"
            )
        )
        assert partial_idx is not None and "ix_review_items_active_assignee" in partial_idx
        assert partial_pred is not None
        assert re.fullmatch(
            r"\(*status\)*(?:::text)?\s*=\s*'assigned'(?:::text)?\)*",
            " ".join(partial_pred.split()),
        )

        cfg.attributes["connection"] = connection
        command.downgrade(cfg, "0007_knowledge_embeddings")
        assert (
            connection.scalar(text("SELECT version_num FROM public.alembic_version"))
            == "0007_knowledge_embeddings"
        )
        remaining = set(inspect(connection).get_table_names(schema="public"))
        assert "review_items" not in remaining and "review_decisions" not in remaining

        command.upgrade(cfg, "0008_astrologer_reviews")
        assert (
            connection.scalar(text("SELECT version_num FROM public.alembic_version"))
            == "0008_astrologer_reviews"
        )
        assert {"review_items", "review_decisions"} <= set(inspect(connection).get_table_names())
        assert _migration_profile_rows(connection, legacy.ad_id, legacy.bs_id) == legacy.profiles
        assert _legacy_knowledge(connection) == migrated_database.knowledge_before


def test_postgres_review_constraints(
    db_session: Session,
    test_clock: FrozenClock,
    test_settings: Settings,
    user_factory: Any,
) -> None:
    owner = user_factory(email="pg-review-constraint-owner@example.com")
    astro = user_factory(
        email="pg-review-constraint-astro@example.com",
        role=UserRole.ASTROLOGER,
        astrologer_status=AstrologerStatus.APPROVED,
    )
    _, snap_id, claim = _seed_synthetic_review_snapshot(
        db_session, owner_id=owner.id, clock=test_clock, settings=test_settings
    )
    submitted = submit_review(
        db_session,
        submitter_id=owner.id,
        request=ReviewSubmissionRequest(
            consent_granted=True,
            submission_reason=ReviewSubmissionReason.USER_REQUESTED,
            snapshot_id=snap_id,
            claim=claim,
        ),
        settings=test_settings,
        clock=test_clock,
    )

    for values, constraint in (
        (
            {
                "status": ReviewStatus.ASSIGNED,
                "assigned_astrologer_id": owner.id,
                "assigned_at": test_clock.now(),
            },
            "ck_review_items_no_self_assignment",
        ),
        (
            {"status": ReviewStatus.ASSIGNED, "assigned_at": test_clock.now()},
            "ck_review_items_state_invariants",
        ),
        (
            {"evidence_payload": None},
            "ck_review_items_evidence_purge_pair",
        ),
        (
            {"consent_withdrawn_at": test_clock.now()},
            "ck_review_items_consent_withdrawal",
        ),
    ):
        with pytest.raises(IntegrityError) as error, db_session.begin_nested():
            db_session.execute(
                update(ReviewItem).where(ReviewItem.id == submitted.review_id).values(**values)
            )
        assert isinstance(error.value.orig, CheckViolation)
        assert error.value.orig.diag.constraint_name == constraint

    claimed = claim_review(
        db_session, review_id=submitted.review_id, astrologer_id=astro.id, clock=test_clock
    )
    record_review_decision(
        db_session,
        review_id=submitted.review_id,
        astrologer_id=astro.id,
        decision_input=ReviewDecisionInput(
            decision=ReviewDecisionType.VERIFIED,
            expected_evidence_sha256=claimed.evidence_sha256,
            reason_code=ReviewReasonCode.ACCURATE_TRADITIONAL,
        ),
        clock=test_clock,
    )

    with pytest.raises(IntegrityError) as dup_error, db_session.begin_nested():
        db_session.add(
            ReviewDecision(
                review_item_id=submitted.review_id,
                reviewer_id=astro.id,
                decision=ReviewDecisionType.REJECTED,
                reason_code=ReviewReasonCode.WRONG_RULE,
                reviewer_note="Duplicate conflict",
                evidence_schema_version=1,
                evidence_sha256=claimed.evidence_sha256,
                decided_at=test_clock.now(),
            )
        )
        db_session.flush()
    assert isinstance(dup_error.value.orig, UniqueViolation)
    assert dup_error.value.orig.diag.constraint_name == "uq_review_decisions_item"

    with pytest.raises(IntegrityError) as redact_error, db_session.begin_nested():
        db_session.execute(
            update(ReviewDecision)
            .where(ReviewDecision.review_item_id == submitted.review_id)
            .values(notes_redacted_at=test_clock.now(), reviewer_note="Should be null")
        )
    assert isinstance(redact_error.value.orig, CheckViolation)
    assert redact_error.value.orig.diag.constraint_name == (
        "ck_review_decisions_rationale_and_redaction"
    )


def test_postgres_concurrent_review_claims_and_decisions(
    migrated_engine: Engine,
    db_session: Session,
    test_clock: FrozenClock,
    test_settings: Settings,
    user_factory: Any,
) -> None:
    owner = user_factory(email="pg-race-owner@example.com")
    astro_one = user_factory(
        email="pg-race-astro1@example.com",
        role=UserRole.ASTROLOGER,
        astrologer_status=AstrologerStatus.APPROVED,
    )
    astro_two = user_factory(
        email="pg-race-astro2@example.com",
        role=UserRole.ASTROLOGER,
        astrologer_status=AstrologerStatus.APPROVED,
    )
    _, snap_id, claim = _seed_synthetic_review_snapshot(
        db_session, owner_id=owner.id, clock=test_clock, settings=test_settings
    )
    submitted = submit_review(
        db_session,
        submitter_id=owner.id,
        request=ReviewSubmissionRequest(
            consent_granted=True,
            submission_reason=ReviewSubmissionReason.USER_FLAGGED,
            snapshot_id=snap_id,
            claim=claim,
        ),
        settings=test_settings,
        clock=test_clock,
    )
    review_id = submitted.review_id

    def hold_claim_one(db: Session) -> None:
        lock_user(db, astro_one.id)
        db.execute(select(ReviewItem.id).where(ReviewItem.id == review_id).with_for_update())

    def loser_claim(db: Session) -> None:
        with pytest.raises(ReviewStateConflictError):
            claim_review(db, review_id=review_id, astrologer_id=astro_two.id, clock=test_clock)

    claimed = _run_blocked_race(
        migrated_engine,
        hold_claim_one,
        lambda db: claim_review(
            db, review_id=review_id, astrologer_id=astro_one.id, clock=test_clock
        ),
        loser_claim,
    )
    assert claimed.status == ReviewStatus.ASSIGNED

    decision_payload = ReviewDecisionInput(
        decision=ReviewDecisionType.VERIFIED,
        expected_evidence_sha256=claimed.evidence_sha256,
        reason_code=ReviewReasonCode.ACCURATE_TRADITIONAL,
    )

    def loser_decision(db: Session) -> None:
        with pytest.raises(ReviewStateConflictError):
            record_review_decision(
                db,
                review_id=review_id,
                astrologer_id=astro_one.id,
                decision_input=decision_payload,
                clock=test_clock,
            )

    decided = _run_blocked_race(
        migrated_engine,
        lambda db: lock_user(db, astro_one.id),
        lambda db: record_review_decision(
            db,
            review_id=review_id,
            astrologer_id=astro_one.id,
            decision_input=decision_payload,
            clock=test_clock,
        ),
        loser_decision,
    )
    assert decided.status == ReviewStatus.VERIFIED

    with Session(migrated_engine) as db:
        decisions = db.scalars(
            select(ReviewDecision).where(ReviewDecision.review_item_id == review_id)
        ).all()
        assert len(decisions) == 1
        assert decisions[0].reviewer_id == astro_one.id
        assert get_chat_passage_approvals(db) == frozenset()


def test_postgres_suspension_and_deactivation_race_with_review_operations(
    migrated_engine: Engine,
    db_session: Session,
    test_clock: FrozenClock,
    test_settings: Settings,
    user_factory: Any,
) -> None:
    admin_id = user_factory(email="pg-rev-admin@example.com", role=UserRole.ADMIN).id
    owner_id = user_factory(email="pg-rev-owner@example.com").id
    astro_one_id = user_factory(
        email="pg-rev-astro1@example.com",
        role=UserRole.ASTROLOGER,
        astrologer_status=AstrologerStatus.APPROVED,
    ).id
    astro_two_id = user_factory(
        email="pg-rev-astro2@example.com",
        role=UserRole.ASTROLOGER,
        astrologer_status=AstrologerStatus.APPROVED,
    ).id

    _, snap_id, claim = _seed_synthetic_review_snapshot(
        db_session, owner_id=owner_id, clock=test_clock, settings=test_settings
    )
    review_one = submit_review(
        db_session,
        submitter_id=owner_id,
        request=ReviewSubmissionRequest(
            consent_granted=True,
            submission_reason=ReviewSubmissionReason.USER_REQUESTED,
            snapshot_id=snap_id,
            claim=claim,
        ),
        settings=test_settings,
        clock=test_clock,
    )

    # Match the service lock order before competing with a shared knowledge reader.
    def hold_administration(db: Session) -> None:
        lock_administration(db)
        lock_knowledge_exclusive(db)

    # 1. Suspension blocks a competing claim.
    def blocked_claim(db: Session) -> None:
        with pytest.raises(ReviewAuthorizationError, match="approval status"):
            claim_review(
                db, review_id=review_one.review_id, astrologer_id=astro_one_id, clock=test_clock
            )

    _run_blocked_race(
        migrated_engine,
        hold_administration,
        lambda db: astrologer_service.suspend_astrologer(
            db, user_id=astro_one_id, admin_id=admin_id, clock=test_clock
        ),
        blocked_claim,
    )

    # 2. Deactivation releases active assignment and blocks competing decision.
    claimed_two = claim_review(
        db_session,
        review_id=review_one.review_id,
        astrologer_id=astro_two_id,
        clock=test_clock,
    )

    def blocked_decision(db: Session) -> None:
        with pytest.raises(ReviewAuthorizationError, match="Active user account required"):
            record_review_decision(
                db,
                review_id=review_one.review_id,
                astrologer_id=astro_two_id,
                decision_input=ReviewDecisionInput(
                    decision=ReviewDecisionType.VERIFIED,
                    expected_evidence_sha256=claimed_two.evidence_sha256,
                ),
                clock=test_clock,
            )

    _run_blocked_race(
        migrated_engine,
        hold_administration,
        lambda db: user_service.deactivate_user(
            db, target_user_id=astro_two_id, actor_user_id=admin_id, clock=test_clock
        ),
        blocked_decision,
    )
    with Session(migrated_engine) as db:
        item = db.get(ReviewItem, review_one.review_id)
        assert item is not None
        assert item.status == ReviewStatus.SUBMITTED
        assert item.assigned_astrologer_id is None


def test_postgres_review_cancellation_profile_deletion_and_consent_redaction(
    migrated_engine: Engine,
    db_session: Session,
    test_clock: FrozenClock,
    test_settings: Settings,
    user_factory: Any,
) -> None:
    owner_id = user_factory(email="pg-cancel-owner@example.com").id
    astro_id = user_factory(
        email="pg-cancel-astro@example.com",
        role=UserRole.ASTROLOGER,
        astrologer_status=AstrologerStatus.APPROVED,
    ).id
    profile_a, snap_a, claim_a = _seed_synthetic_review_snapshot(
        db_session, owner_id=owner_id, clock=test_clock, settings=test_settings
    )
    profile_b, snap_b, claim_b = _seed_synthetic_review_snapshot(
        db_session, owner_id=owner_id, clock=test_clock, settings=test_settings
    )

    # 1. User cancel_review wins against astrologer record_review_decision.
    r_cancel = submit_review(
        db_session,
        submitter_id=owner_id,
        request=ReviewSubmissionRequest(
            consent_granted=True,
            submission_reason=ReviewSubmissionReason.USER_FLAGGED,
            snapshot_id=snap_a,
            claim=claim_a,
        ),
        settings=test_settings,
        clock=test_clock,
    )
    c_cancel = claim_review(
        db_session, review_id=r_cancel.review_id, astrologer_id=astro_id, clock=test_clock
    )

    def blocked_decide(db: Session) -> None:
        with pytest.raises(ReviewResourceNotFoundError):
            record_review_decision(
                db,
                review_id=r_cancel.review_id,
                astrologer_id=astro_id,
                decision_input=ReviewDecisionInput(
                    decision=ReviewDecisionType.VERIFIED,
                    expected_evidence_sha256=c_cancel.evidence_sha256,
                ),
                clock=test_clock,
            )

    def hold_cancel(db: Session) -> None:
        lock_user(db, owner_id)
        db.execute(
            select(ReviewItem.id).where(ReviewItem.id == r_cancel.review_id).with_for_update()
        )

    _run_blocked_race(
        migrated_engine,
        hold_cancel,
        lambda db: cancel_review(
            db, review_id=r_cancel.review_id, submitter_id=owner_id, clock=test_clock
        ),
        blocked_decide,
    )
    with Session(migrated_engine) as db:
        assert (
            db.scalar(
                text("SELECT evidence_payload IS NULL FROM review_items WHERE id = :rid"),
                {"rid": r_cancel.review_id},
            )
            is True
        )

    # 2. Consent withdrawal after decision purges evidence and redacts decision free-text,
    #    while leaving KnowledgeSource/KnowledgeChunk publication state untouched.
    pending_source = "pg-review-pub-isolation"
    with Session(migrated_engine) as import_session:
        import_manifest(
            import_session,
            parse_manifest(canonical_bytes(payload(pending_source))),
        )
    r_decided = submit_review(
        db_session,
        submitter_id=owner_id,
        request=ReviewSubmissionRequest(
            consent_granted=True,
            submission_reason=ReviewSubmissionReason.USER_REQUESTED,
            snapshot_id=snap_a,
            claim=claim_a,
        ),
        settings=test_settings,
        clock=test_clock,
    )
    c_decided = claim_review(
        db_session, review_id=r_decided.review_id, astrologer_id=astro_id, clock=test_clock
    )
    record_review_decision(
        db_session,
        review_id=r_decided.review_id,
        astrologer_id=astro_id,
        decision_input=ReviewDecisionInput(
            decision=ReviewDecisionType.CORRECTION_REQUESTED,
            expected_evidence_sha256=c_decided.evidence_sha256,
            reason_code=ReviewReasonCode.CONDITIONAL_FRAMING_NEEDED,
            reviewer_note="Add traditional framing note.",
            proposed_text="In traditional Jyotish commentary, this placement invites reflection.",
        ),
        clock=test_clock,
    )
    withdrawn = withdraw_review_consent(
        db_session, review_id=r_decided.review_id, submitter_id=owner_id, clock=test_clock
    )
    assert withdrawn.evidence_purged_at is not None
    assert withdrawn.decision is not None and withdrawn.decision.notes_redacted_at is not None
    assert (
        db_session.scalar(
            text("SELECT evidence_payload IS NULL FROM review_items WHERE id = :rid"),
            {"rid": r_decided.review_id},
        )
        is True
    )
    src_row = db_session.get(KnowledgeSource, (pending_source, 1))
    assert src_row is not None and src_row.enabled is False

    # 3. delete_profile races cleanly against claim_review and purges review evidence.
    r_prof = submit_review(
        db_session,
        submitter_id=owner_id,
        request=ReviewSubmissionRequest(
            consent_granted=True,
            submission_reason=ReviewSubmissionReason.USER_REQUESTED,
            snapshot_id=snap_b,
            claim=claim_b,
        ),
        settings=test_settings,
        clock=test_clock,
    )

    def blocked_claim_after_delete(db: Session) -> None:
        with pytest.raises((ReviewStateConflictError, ReviewResourceNotFoundError)):
            claim_review(db, review_id=r_prof.review_id, astrologer_id=astro_id, clock=test_clock)

    def delete_b(db: Session) -> None:
        target = db.get(BirthProfile, profile_b)
        assert target is not None
        delete_profile(db, profile=target, owner_id=owner_id, clock=test_clock)

    def hold_profile_and_review(db: Session) -> None:
        db.execute(select(BirthProfile.id).where(BirthProfile.id == profile_b).with_for_update())
        db.execute(select(ReviewItem.id).where(ReviewItem.id == r_prof.review_id).with_for_update())

    _run_blocked_race(
        migrated_engine,
        hold_profile_and_review,
        delete_b,
        blocked_claim_after_delete,
    )
    with Session(migrated_engine) as db:
        row = db.get(ReviewItem, r_prof.review_id)
        assert row is not None and row.status == ReviewStatus.CANCELLED
        assert row.evidence_payload is None and row.evidence_purged_at is not None

    # 4. Raw SQL snapshot deletion check: ON DELETE SET NULL blocks access,
    #    though evidence_payload stays until explicit purge.
    r_raw = submit_review(
        db_session,
        submitter_id=owner_id,
        request=ReviewSubmissionRequest(
            consent_granted=True,
            submission_reason=ReviewSubmissionReason.USER_REQUESTED,
            snapshot_id=snap_a,
            claim=claim_a,
        ),
        settings=test_settings,
        clock=test_clock,
    )
    c_raw = claim_review(
        db_session, review_id=r_raw.review_id, astrologer_id=astro_id, clock=test_clock
    )
    db_session.execute(text("DELETE FROM chart_snapshots WHERE id = :sid"), {"sid": snap_a})
    db_session.commit()
    stale = get_review_for_reviewer(db_session, review_id=r_raw.review_id, viewer_id=astro_id)
    assert stale.evidence_available is False and stale.evidence is None
    with pytest.raises(ReviewStateConflictError, match="snapshot was deleted"):
        record_review_decision(
            db_session,
            review_id=r_raw.review_id,
            astrologer_id=astro_id,
            decision_input=ReviewDecisionInput(
                decision=ReviewDecisionType.VERIFIED,
                expected_evidence_sha256=c_raw.evidence_sha256,
            ),
            clock=test_clock,
        )
    # Clean up profile_a
    p_a = db_session.get(BirthProfile, profile_a)
    if p_a is not None:
        delete_profile(db_session, profile=p_a, owner_id=owner_id, clock=test_clock)


def test_postgres_review_submit_serializes_with_profile_deletion_without_snapshot_lock(
    migrated_engine: Engine,
    db_session: Session,
    test_clock: FrozenClock,
    test_settings: Settings,
    user_factory: Any,
) -> None:
    owner_id = user_factory(email="pg-submit-del-owner@example.com").id
    profile_id, snap_id, claim = _seed_synthetic_review_snapshot(
        db_session, owner_id=owner_id, clock=test_clock, settings=test_settings
    )

    def delete_owned_profile(db: Session) -> None:
        target = db.get(BirthProfile, profile_id)
        assert target is not None
        delete_profile(db, profile=target, owner_id=owner_id, clock=test_clock)

    def blocked_submit(db: Session) -> None:
        with pytest.raises(ReviewResourceNotFoundError, match="Chart snapshot not found"):
            submit_review(
                db,
                submitter_id=owner_id,
                request=ReviewSubmissionRequest(
                    consent_granted=True,
                    submission_reason=ReviewSubmissionReason.USER_REQUESTED,
                    snapshot_id=snap_id,
                    claim=claim,
                ),
                settings=test_settings,
                clock=test_clock,
            )

    _run_blocked_race(
        migrated_engine,
        lambda db: db.execute(
            select(BirthProfile.id).where(BirthProfile.id == profile_id).with_for_update()
        ),
        delete_owned_profile,
        blocked_submit,
    )
    with Session(migrated_engine) as db:
        assert db.scalar(select(ReviewItem.id).where(ReviewItem.submitter_id == owner_id)) is None


def test_postgres_knowledge_publication_constraints_and_display_approvals(
    migrated_engine: Engine,
    db_session: Session,
    test_clock: FrozenClock,
    user_factory: Any,
) -> None:
    admin = user_factory(email="pg-kpub-admin@example.com", role=UserRole.ADMIN)
    astro = user_factory(
        email="pg-kpub-astro@example.com",
        role=UserRole.ASTROLOGER,
        astrologer_status=AstrologerStatus.APPROVED,
    )
    source_id = "pg-publication-constraints"
    manifest = parse_manifest(canonical_bytes(payload(source_id)))
    with Session(migrated_engine) as import_db:
        import_manifest(import_db, manifest)

    # Enabling without human rights clearance violates DB check constraint.
    with Session(migrated_engine) as probe_db:
        with pytest.raises(IntegrityError) as failure, probe_db.begin():
            probe_db.execute(
                update(KnowledgeSource)
                .where(KnowledgeSource.source_id == source_id, KnowledgeSource.version == 1)
                .values(
                    enabled=True,
                    publication_review="bypass clearance attempt",
                    published_at=test_clock.now(),
                )
            )
        assert isinstance(failure.value.orig, CheckViolation)
        assert failure.value.orig.diag.constraint_name == "ck_knowledge_source_publication"

    with pytest.raises(KnowledgeAuthorizationError):
        clear_source_rights(
            db_session,
            source_id=source_id,
            version=1,
            actor_id=astro.id,
            review_reference="non-admin clearance attempt",
            clock=test_clock,
        )

    clear_source_rights(
        db_session,
        source_id=source_id,
        version=1,
        actor_id=admin.id,
        review_reference="pg clearance verified",
        clock=test_clock,
    )
    citation = f"{source_id}@1/moon-fifth@1"
    chunk = db_session.get(KnowledgeChunk, citation)
    assert chunk is not None
    chunk_sha256 = chunk.content_sha256
    chunk_language = chunk.language
    approve_chunk_editorial(
        db_session,
        citation_id=citation,
        actor_id=admin.id,
        review_reference="pg editorial verified",
        clock=test_clock,
    )
    approval = approve_passage_display(
        db_session,
        citation_id=citation,
        expected_content_sha256=chunk_sha256,
        expected_language=chunk_language,
        expected_source_version=1,
        actor_id=admin.id,
        review_reference="pg display verified",
        clock=test_clock,
    )

    # Partial unique index prevents a second active display approval for the same citation.
    with Session(migrated_engine) as probe_db:
        with pytest.raises(IntegrityError) as dup_failure, probe_db.begin():
            probe_db.add(
                KnowledgeDisplayApproval(
                    citation_id=citation,
                    source_id=source_id,
                    source_version=1,
                    content_sha256=chunk_sha256,
                    language=chunk_language,
                    status="active",
                    approved_by=admin.id,
                    approved_at=test_clock.now(),
                    review_reference="duplicate active approval",
                )
            )
            probe_db.flush()
        assert isinstance(dup_failure.value.orig, UniqueViolation)
        assert dup_failure.value.orig.diag.constraint_name == "uq_knowledge_active_display_approval"

    # Composite FK rejects mismatched content_sha256 binding.
    with Session(migrated_engine) as probe_db:
        with pytest.raises(IntegrityError) as fk_failure, probe_db.begin():
            probe_db.add(
                KnowledgeDisplayApproval(
                    citation_id=f"{source_id}@1/moon-general@1",
                    source_id=source_id,
                    source_version=1,
                    content_sha256="f" * 64,
                    language="en",
                    status="active",
                    approved_by=admin.id,
                    approved_at=test_clock.now(),
                    review_reference="mismatched digest",
                )
            )
            probe_db.flush()
        assert isinstance(fk_failure.value.orig, ForeignKeyViolation)
        assert fk_failure.value.orig.diag.constraint_name == "fk_knowledge_display_approvals_chunk"

    publish_source_release(
        db_session,
        source_id=source_id,
        version=1,
        actor_id=admin.id,
        publication_review="pg release published",
        clock=test_clock,
    )
    active = get_chat_passage_approvals(db_session, citation_ids=(citation,))
    assert len(active) == 1 and next(iter(active)).citation_id == approval.citation_id

    withdrawal = withdraw_source_release(
        db_session,
        source_id=source_id,
        version=1,
        actor_id=admin.id,
        reason="pg withdrawal check",
        clock=test_clock,
        rights_withdrawn=True,
    )
    assert withdrawal.revoked_approval_count == 1
    assert get_chat_passage_approvals(db_session, citation_ids=(citation,)) == frozenset()


def test_postgres_knowledge_publication_concurrency_and_rollback(
    migrated_engine: Engine,
    test_clock: FrozenClock,
    user_factory: Any,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    admin = user_factory(email="pg-kpub-race-admin@example.com", role=UserRole.ADMIN)
    source_id = "pg-publication-race"
    for ver in (1, 2):
        with Session(migrated_engine) as import_db:
            import_manifest(
                import_db, parse_manifest(canonical_bytes(payload(source_id, version=ver)))
            )
        with Session(migrated_engine) as setup_db:
            clear_source_rights(
                setup_db,
                source_id=source_id,
                version=ver,
                actor_id=admin.id,
                review_reference=f"pg race clearance v{ver}",
                clock=test_clock,
            )
            approve_chunk_editorial(
                setup_db,
                citation_id=f"{source_id}@{ver}/moon-fifth@1",
                actor_id=admin.id,
                review_reference=f"pg race editorial v{ver}",
                clock=test_clock,
            )

    def second_publish(db: Session) -> None:
        with pytest.raises(KnowledgeStateConflictError, match="already enabled"):
            publish_source_release(
                db,
                source_id=source_id,
                version=1,
                actor_id=admin.id,
                publication_review="competing publish",
                clock=test_clock,
            )

    _run_blocked_race(
        migrated_engine,
        lock_administration,
        lambda db: publish_source_release(
            db,
            source_id=source_id,
            version=1,
            actor_id=admin.id,
            publication_review="winning publish",
            clock=test_clock,
        ),
        second_publish,
    )

    from app.services import knowledge_publication_service

    def fail_audit(*args: Any, **kwargs: Any) -> None:
        raise RuntimeError("forced knowledge audit failure")

    monkeypatch.setattr(knowledge_publication_service, "log_knowledge_action", fail_audit)
    with (
        pytest.raises(RuntimeError, match="forced knowledge audit failure"),
        Session(migrated_engine) as db,
    ):
        publish_source_release(
            db,
            source_id=source_id,
            version=2,
            actor_id=admin.id,
            publication_review="should roll back",
            clock=test_clock,
        )

    with Session(migrated_engine) as db:
        v1 = db.get(KnowledgeSource, (source_id, 1))
        v2 = db.get(KnowledgeSource, (source_id, 2))
        assert v1 is not None and v1.enabled is True
        assert v2 is not None and v2.enabled is False and v2.published_at is None


def test_postgres_migration_0008_to_0009_preserves_populated_legacy_corpus(
    migrated_database: MigratedDatabase,
) -> None:
    before_sources, before_chunks = migrated_database.legacy_enabled_before
    assert len(before_sources) == 1 and len(before_chunks) == 3
    with migrated_database.engine.connect() as connection:
        after_sources, after_chunks = _legacy_knowledge(connection, source_id="legacy-enabled-0008")
        assert len(after_sources) == 1 and len(after_chunks) == 3

        # Immutable source identity, provenance, and digests preserved; enabled fail-closed False.
        b_src, a_src = before_sources[0], after_sources[0]
        assert b_src[:11] == a_src[:11]
        assert b_src.enabled is True and a_src.enabled is False
        assert a_src.publication_review == "legacy 0008 review"

        # Immutable chunk identity, content, and digests preserved; legacy approved reset pending.
        by_key = {row.chunk_key: row for row in after_chunks}
        for b_chk in before_chunks:
            a_chk = by_key[b_chk.chunk_key]
            assert b_chk[:12] == a_chk[:12]
        assert by_key["moon-general"].editorial_status == "pending"
        assert by_key["moon-fifth"].editorial_status == "pending"
        assert by_key["venus-period"].editorial_status == "rejected"

        with Session(bind=connection) as session:
            src = session.get(KnowledgeSource, ("legacy-enabled-0008", 1))
            assert src is not None
            assert src.rights_clearance_status == "pending"
            assert src.rights_cleared_at is None
            assert src.published_at is None
            assert (
                session.scalar(
                    select(KnowledgeDisplayApproval.id).where(
                        KnowledgeDisplayApproval.source_id == "legacy-enabled-0008"
                    )
                )
                is None
            )
            query = Search(query="Moon", topics=("planet_general",), languages=("en",))
            assert all(m.source_id != "legacy-enabled-0008" for m in retrieve(session, query))
            assert all(
                m.source_id != "legacy-enabled-0008"
                for m in approved_current_matches(session, query)
            )

        # Verify expected constraints, foreign keys, and indexes on PostgreSQL.
        inspector = inspect(connection)
        source_checks = {c["name"] for c in inspector.get_check_constraints("knowledge_sources")}
        assert {
            "ck_knowledge_source_rights_clearance",
            "ck_knowledge_source_withdrawal",
            "ck_knowledge_source_publication",
        } <= source_checks
        chunk_indexes = {idx["name"] for idx in inspector.get_indexes("knowledge_chunks")}
        assert "uq_knowledge_chunk_approval_binding" in chunk_indexes
        approval_fks = {
            fk["name"] for fk in inspector.get_foreign_keys("knowledge_display_approvals")
        }
        assert {
            "fk_knowledge_display_approvals_chunk",
            "fk_knowledge_display_approvals_source",
        } <= approval_fks
        approval_indexes = {
            idx["name"] for idx in inspector.get_indexes("knowledge_display_approvals")
        }
        assert {
            "uq_knowledge_active_display_approval",
            "ix_knowledge_display_approvals_source_status",
        } <= approval_indexes


def test_postgres_concurrent_rights_withdrawal_vs_review_submit_and_decide(
    migrated_engine: Engine,
    db_session: Session,
    test_clock: FrozenClock,
    test_settings: Settings,
    user_factory: Any,
) -> None:
    admin = user_factory(email="pg-withdraw-race-admin@example.com", role=UserRole.ADMIN)
    submitter = user_factory(email="pg-withdraw-race-user@example.com")
    astro = user_factory(
        email="pg-withdraw-race-astro@example.com",
        role=UserRole.ASTROLOGER,
        astrologer_status=AstrologerStatus.APPROVED,
    )

    def _publish_source(src_id: str) -> str:
        ingest_draft_manifest(
            db_session,
            manifest=parse_manifest(canonical_bytes(payload(src_id))),
            actor_id=admin.id,
        )
        clear_source_rights(
            db_session,
            source_id=src_id,
            version=1,
            actor_id=admin.id,
            review_reference=f"clearance-{src_id}",
            clock=test_clock,
        )
        cid = f"{src_id}@1/moon-general@1"
        chunk = db_session.get(KnowledgeChunk, cid)
        assert chunk is not None
        approve_chunk_editorial(
            db_session,
            citation_id=cid,
            actor_id=admin.id,
            review_reference=f"editorial-{src_id}",
            clock=test_clock,
        )
        approve_passage_display(
            db_session,
            citation_id=cid,
            expected_content_sha256=chunk.content_sha256,
            expected_language=chunk.language,
            expected_source_version=1,
            actor_id=admin.id,
            review_reference=f"display-{src_id}",
            clock=test_clock,
        )
        publish_source_release(
            db_session,
            source_id=src_id,
            version=1,
            actor_id=admin.id,
            publication_review=f"publish-{src_id}",
            clock=test_clock,
        )
        return cid

    def _general_request(cid: str) -> ReviewSubmissionRequest:
        return ReviewSubmissionRequest(
            consent_granted=True,
            submission_reason=ReviewSubmissionReason.USER_REQUESTED,
            language="en",
            snapshot_id=None,
            claim=GeneralExplanation(
                kind="general_explanation",
                target=PlanetGeneral(topic="planet_general", planet="Moon"),
                citation_id=cid,
            ),
        )

    # Race A: submit_review holds shared knowledge advisory lock (L2) first; withdrawal blocks
    # on exclusive knowledge advisory lock until submit_review commits, then purges the item.
    src_a = "pg-withdraw-race-a"
    cid_a = _publish_source(src_a)
    withdrawal_a: list[tuple[int, bool]] = []

    def withdraw_a(db: Session) -> None:
        res = withdraw_source_release(
            db,
            source_id=src_a,
            version=1,
            actor_id=admin.id,
            reason="race A rights withdrawn",
            clock=test_clock,
            rights_withdrawn=True,
        )
        withdrawal_a.append((res.purged_review_count, res.review_evidence_erased))

    submitted_a = _run_blocked_race(
        migrated_engine,
        lock_knowledge_shared,
        lambda db: submit_review(
            db,
            submitter_id=submitter.id,
            request=_general_request(cid_a),
            settings=test_settings,
            clock=test_clock,
            approvals=None,
        ),
        withdraw_a,
    )
    assert withdrawal_a == [(1, True)]
    with Session(migrated_engine) as db:
        item_a = db.get(ReviewItem, submitted_a.review_id)
        assert item_a is not None
        assert item_a.status == ReviewStatus.CANCELLED
        assert item_a.evidence_payload is None and item_a.evidence_purged_at is not None

    # Race B: withdraw_source_release holds exclusive knowledge advisory lock (L2) first;
    # submit_review blocks on shared knowledge advisory lock and fails closed after commit.
    src_b = "pg-withdraw-race-b"
    cid_b = _publish_source(src_b)

    def blocked_submit_b(db: Session) -> None:
        with pytest.raises(ReviewInvalidEvidenceError, match="not approved for display"):
            submit_review(
                db,
                submitter_id=submitter.id,
                request=_general_request(cid_b),
                settings=test_settings,
                clock=test_clock,
                approvals=None,
            )

    _run_blocked_race(
        migrated_engine,
        lock_knowledge_exclusive,
        lambda db: withdraw_source_release(
            db,
            source_id=src_b,
            version=1,
            actor_id=admin.id,
            reason="race B rights withdrawn",
            clock=test_clock,
            rights_withdrawn=True,
        ),
        blocked_submit_b,
    )
    with Session(migrated_engine) as db:
        remaining_b = [
            row
            for row in db.scalars(
                select(ReviewItem).where(ReviewItem.submitter_id == submitter.id)
            ).all()
            if row.id != submitted_a.review_id
        ]
        assert remaining_b == []

    # Race C: record_review_decision holds shared knowledge advisory lock (L2) while withdrawal
    # blocks on exclusive knowledge advisory lock; once decision commits, withdrawal purges
    # ReviewItem evidence AND redacts ReviewDecision notes atomically with zero deadlock.
    src_c = "pg-withdraw-race-c"
    cid_c = _publish_source(src_c)
    sub_c = submit_review(
        db_session,
        submitter_id=submitter.id,
        request=_general_request(cid_c),
        settings=test_settings,
        clock=test_clock,
        approvals=None,
    )
    claimed_c = claim_review(
        db_session, review_id=sub_c.review_id, astrologer_id=astro.id, clock=test_clock
    )
    withdrawal_c: list[tuple[int, bool]] = []

    def withdraw_c(db: Session) -> None:
        res = withdraw_source_release(
            db,
            source_id=src_c,
            version=1,
            actor_id=admin.id,
            reason="race C rights withdrawn",
            clock=test_clock,
            rights_withdrawn=True,
        )
        withdrawal_c.append((res.purged_review_count, res.review_evidence_erased))

    _run_blocked_race(
        migrated_engine,
        lock_knowledge_shared,
        lambda db: record_review_decision(
            db,
            review_id=sub_c.review_id,
            astrologer_id=astro.id,
            decision_input=ReviewDecisionInput(
                decision=ReviewDecisionType.CORRECTION_REQUESTED,
                expected_evidence_sha256=claimed_c.evidence_sha256,
                reason_code=ReviewReasonCode.WRONG_RULE,
                reviewer_note="Competing practitioner note must be redacted.",
                proposed_text="Competing proposed rewrite must be redacted.",
            ),
            clock=test_clock,
        ),
        withdraw_c,
    )
    assert withdrawal_c == [(1, True)]
    with Session(migrated_engine) as db:
        item_c = db.get(ReviewItem, sub_c.review_id)
        dec_c = db.scalar(
            select(ReviewDecision).where(ReviewDecision.review_item_id == sub_c.review_id)
        )
        assert item_c is not None and item_c.evidence_payload is None
        assert item_c.evidence_purged_at is not None
        assert dec_c is not None
        assert dec_c.reviewer_note is None and dec_c.proposed_text is None
        assert dec_c.notes_redacted_at is not None


def _run_cross_engine_blocked_race[T](
    observer_engine: Engine,
    holder_engine: Engine,
    waiter_engine: Engine,
    hold_lock: Callable[[Session], Any],
    first: Callable[[Session], T],
    second: Callable[[Session], None],
) -> T:
    """Verify real pg_blocking_pids contention between two distinct restricted-role engines."""
    pids: Queue[int] = Queue()

    def run_second() -> None:
        with Session(waiter_engine) as db:
            db.execute(text("SET LOCAL lock_timeout = '20s'"))
            pid = db.scalar(text("SELECT pg_backend_pid()"))
            assert isinstance(pid, int)
            pids.put(pid)
            second(db)

    with ThreadPoolExecutor(max_workers=1) as workers:
        with Session(holder_engine) as db, observer_engine.connect() as observer:
            db.execute(text("SET LOCAL lock_timeout = '20s'"))
            first_pid = db.scalar(text("SELECT pg_backend_pid()"))
            hold_lock(db)
            pending = workers.submit(run_second)
            second_pid = pids.get(timeout=10)
            assert first_pid != second_pid

            deadline = monotonic() + 10
            poll = Event()
            while not observer.scalar(
                text("SELECT :holder = ANY(pg_blocking_pids(:waiter))"),
                {"holder": first_pid, "waiter": second_pid},
            ):
                assert not pending.done(), "Second restricted-role operation did not block"
                assert monotonic() < deadline, "PostgreSQL never reported cross-role lock wait"
                poll.wait(0.02)
            result = first(db)
        pending.result(timeout=25)
    return result


def _quote_pg_role(name: str) -> str:
    if not re.fullmatch(r"[a-z][a-z0-9_]{0,62}", name):
        raise AssertionError(f"Unexpected PostgreSQL test role identifier: {name!r}")
    return f'"{name}"'


def _grant_restricted_test_roles(
    owner_engine: Engine, *, editorial_role: str, runtime_role: str
) -> None:
    """Apply explicit post-migration grants from the table owner in a single test lifecycle."""
    ed = _quote_pg_role(editorial_role)
    rt = _quote_pg_role(runtime_role)
    statements = (
        f"GRANT SELECT, INSERT, UPDATE ON TABLE public.knowledge_sources TO {ed}",
        f"GRANT SELECT, INSERT, UPDATE ON TABLE public.knowledge_chunks TO {ed}",
        f"GRANT SELECT, INSERT, UPDATE ON TABLE public.knowledge_display_approvals TO {ed}",
        f"GRANT SELECT, INSERT ON TABLE public.audit_logs TO {ed}",
        f"GRANT SELECT ON TABLE public.users TO {ed}",
        f"GRANT SELECT, UPDATE ON TABLE public.review_items TO {ed}",
        f"GRANT SELECT ON TABLE public.review_decisions TO {ed}",
        "GRANT UPDATE (reviewer_note, proposed_text, notes_redacted_at) "
        f"ON TABLE public.review_decisions TO {ed}",
        "GRANT SELECT, INSERT, UPDATE, DELETE ON TABLE public.users, public.refresh_tokens, "
        f"public.password_reset_tokens, public.astrologer_profiles, public.birth_profiles TO {rt}",
        f"GRANT SELECT, INSERT ON TABLE public.chart_snapshots TO {rt}",
        f"GRANT SELECT, INSERT ON TABLE public.audit_logs TO {rt}",
        f"GRANT SELECT, INSERT, UPDATE ON TABLE public.review_items TO {rt}",
        f"GRANT SELECT, INSERT ON TABLE public.review_decisions TO {rt}",
        "GRANT UPDATE (reviewer_note, proposed_text, notes_redacted_at) "
        f"ON TABLE public.review_decisions TO {rt}",
        "GRANT SELECT ON TABLE public.alembic_version, public.knowledge_sources, "
        "public.knowledge_chunks, public.knowledge_display_approvals, public.embedding_builds, "
        f"public.knowledge_chunk_vectors TO {rt}",
    )
    with owner_engine.begin() as conn:
        for stmt in statements:
            conn.execute(text(stmt))
        if conn.scalar(text("SELECT to_regclass('public.moderation_reports') IS NOT NULL")):
            conn.execute(text(f"GRANT SELECT, INSERT, DELETE ON public.moderation_reports TO {rt}"))
            conn.execute(
                text(
                    f"GRANT SELECT (approval_id), DELETE "
                    f"ON public.moderation_report_evidence TO {ed}"
                )
            )
        if conn.scalar(text("SELECT to_regclass('public.email_outbox') IS NOT NULL")):
            conn.execute(text(f"GRANT INSERT, DELETE ON public.email_outbox TO {rt}"))
            conn.execute(
                text(
                    "GRANT SELECT (id, user_id, priority, expires_at) "
                    f"ON public.email_outbox TO {rt}"
                )
            )


def test_postgres_transit_alert_migration_roundtrip(migrated_database: MigratedDatabase) -> None:
    cfg = Config(str(BACKEND / "alembic.ini"))
    cfg.set_main_option("script_location", str(BACKEND / "migrations"))
    names = {"alert_subscriptions", "transit_events", "alert_notifications"}

    with migrated_database.engine.connect() as connection:
        # PostgreSQL DDL rolls back at close so the shared fixture retains its data and grants.
        cfg.attributes["connection"] = connection
        connection.begin()  # Keep every Alembic step inside the rollback boundary.
        command.downgrade(cfg, "0010_transit_alerts")
        prior_tables = set(inspect(connection).get_table_names()) - names
        legacy = migrated_database.legacy
        corpus = _legacy_knowledge(connection)
        command.downgrade(cfg, "0009_knowledge_publication")
        assert set(inspect(connection).get_table_names()) == prior_tables
        assert connection.scalar(text("SELECT version_num FROM alembic_version")) == (
            "0009_knowledge_publication"
        )
        assert _migration_profile_rows(connection, legacy.ad_id, legacy.bs_id) == legacy.profiles
        assert _legacy_knowledge(connection) == corpus
        command.upgrade(cfg, "0010_transit_alerts")
        assert set(inspect(connection).get_table_names()) == prior_tables | names
        assert connection.scalar(text("SELECT version_num FROM alembic_version")) == (
            "0010_transit_alerts"
        )


@pytest.mark.parametrize(
    ("operation", "writer_first"),
    [
        ("duplicate", False),
        ("withdraw", False),
        ("disable", False),
        ("edit", False),
        ("delete_profile", False),
        ("deactivate", False),
        ("delete_profile", True),
        ("deactivate", True),
    ],
)
def test_postgres_transit_alert_lifecycle_serializes_with_generation(
    migrated_engine: Engine,
    user_factory: Any,
    test_clock: FrozenClock,
    test_settings: Settings,
    operation: str,
    writer_first: bool,
) -> None:
    phase = f"{operation}-{writer_first}".lower()
    owner_id = user_factory(email=f"alert-race-{phase}@example.com").id
    admin_id = user_factory(email=f"alert-admin-{phase}@example.com", role=UserRole.ADMIN).id
    with Session(migrated_engine) as db:
        profile_id, snapshot_id, _ = _seed_synthetic_review_snapshot(
            db, owner_id=owner_id, clock=test_clock, settings=test_settings
        )
        sub_id = create_subscription(
            db,
            owner_id,
            AlertSubscriptionCreate(
                opt_in=True, bodies=[CelestialBody.SATURN], snapshot_id=snapshot_id
            ),
            test_clock.now(),
            test_settings,
        ).id

    event = sample_ingress(test_clock.now() + timedelta(days=3))

    def write(db: Session) -> uuid.UUID | None:
        return record_transit_notification(
            db,
            owner_id=owner_id,
            subscription_id=sub_id,
            event=event,
            now=test_clock.now(),
            settings=test_settings,
        )

    def mutate(db: Session) -> uuid.UUID | None:
        if operation == "duplicate":
            notification_id = write(db)
            db.commit()
            return notification_id
        if operation == "deactivate":
            user_service.deactivate_user(db, owner_id, admin_id, test_clock)
        elif operation == "withdraw":
            delete_subscription(db, owner_id, sub_id)
        elif operation == "disable":
            update_subscription(
                db,
                owner_id,
                sub_id,
                AlertSubscriptionUpdate(enabled=False),
                test_clock.now(),
                test_settings,
            )
        else:
            profile = db.get(BirthProfile, profile_id, with_for_update={"key_share": True})
            assert profile is not None
            if operation == "delete_profile":
                delete_profile(db, profile=profile, owner_id=owner_id, clock=test_clock)
            else:
                update_profile(
                    db,
                    profile=profile,
                    owner_id=owner_id,
                    payload=BirthProfileUpdate(label="Edited"),
                    clock=test_clock,
                    settings=test_settings,
                )
        return None

    def hold(db: Session) -> None:
        if operation in {"edit", "delete_profile"}:
            assert db.get(BirthProfile, profile_id, with_for_update={"key_share": True}) is not None
        else:
            assert lock_user(db, owner_id) is not None

    def blocked_write(db: Session) -> None:
        assert write(db) is None
        db.commit()

    def commit(db: Session) -> None:
        db.commit()

    if writer_first:

        def pending_write(db: Session) -> None:
            assert write(db) is not None

        def blocked_mutation(db: Session) -> None:
            assert mutate(db) is None

        _run_blocked_race(migrated_engine, pending_write, commit, blocked_mutation)
    else:
        result = _run_blocked_race(migrated_engine, hold, mutate, blocked_write)
        assert (result is not None) == (operation == "duplicate")

    with Session(migrated_engine) as db:
        rows = db.scalars(
            select(AlertNotification).where(AlertNotification.subscription_id == sub_id)
        ).all()
        assert len(rows) == int(operation == "duplicate")
        subscription = db.get(AlertSubscription, sub_id)
        if operation in {"edit", "delete_profile", "withdraw"}:
            assert subscription is None
        elif operation in {"deactivate", "disable"}:
            assert subscription is not None and not subscription.enabled


def test_postgres_transit_alert_concurrent_global_event_upsert(
    migrated_engine: Engine,
    user_factory: Any,
    test_clock: FrozenClock,
    test_settings: Settings,
) -> None:
    owners = [user_factory(email=f"alert-global-{i}@example.com").id for i in range(2)]
    clock = test_clock.now()
    event = sample_ingress(clock + timedelta(days=4))
    with Session(migrated_engine) as db:
        subscriptions = [
            create_subscription(
                db,
                owner,
                AlertSubscriptionCreate(opt_in=True, bodies=[CelestialBody.SATURN]),
                clock,
                test_settings,
            ).id
            for owner in owners
        ]

    def write(db: Session, index: int) -> None:
        assert (
            record_transit_notification(
                db,
                owner_id=owners[index],
                subscription_id=subscriptions[index],
                event=event,
                now=clock,
                settings=test_settings,
            )
            is not None
        )

    def write_second(db: Session) -> None:
        write(db, 1)
        db.commit()

    _run_blocked_race(migrated_engine, lambda db: write(db, 0), Session.commit, write_second)
    with Session(migrated_engine) as db:
        assert db.get(TransitEvent, event.event_id) is not None
        assert set(
            db.scalars(
                select(AlertNotification.subscription_id).where(
                    AlertNotification.event_id == event.event_id
                )
            )
        ) == set(subscriptions)


def test_postgres_transit_alert_restricted_grants_and_constraints(
    migrated_database: MigratedDatabase,
    user_factory: Any,
    test_clock: FrozenClock,
    test_settings: Settings,
) -> None:
    restricted = migrated_database.restricted_roles
    if restricted is None:
        pytest.skip(
            "Transit alert privilege checks require the disposable runtime and editorial URLs."
        )
    _grant_restricted_test_roles(
        migrated_database.engine,
        editorial_role=restricted.editorial_role,
        runtime_role=restricted.runtime_role,
    )
    sql = (BACKEND.parent / "scripts" / "grant-transit-alerts.sql").read_text(encoding="utf-8")
    role_names = {
        "kundali_dev_app": _quote_pg_role(restricted.runtime_role),
        "kundali_dev_editorial": _quote_pg_role(restricted.editorial_role),
    }
    sql = re.sub(r"\b(kundali_dev_app|kundali_dev_editorial)\b", lambda m: role_names[m[0]], sql)
    with migrated_database.engine.begin() as connection:
        for statement in sql.split(";"):
            if statement.strip():
                connection.execute(text(statement))

    owner_id = user_factory(email="alerts-runtime-owner@example.com").id
    clock = test_clock.now()
    event = sample_ingress(clock + timedelta(days=2))
    with Session(restricted.runtime_engine) as db:
        profile_id, snapshot_id, _ = _seed_synthetic_review_snapshot(
            db, owner_id=owner_id, clock=test_clock, settings=test_settings
        )
        payload = AlertSubscriptionCreate(
            opt_in=True, bodies=[CelestialBody.SATURN], snapshot_id=snapshot_id
        )
        sub_id = create_subscription(db, owner_id, payload, clock, test_settings).id
        notification_id = record_transit_notification(
            db,
            owner_id=owner_id,
            subscription_id=sub_id,
            event=event,
            now=clock,
            settings=test_settings,
        )
        assert notification_id is not None
        db.commit()
        assert set_notification_read(db, owner_id, notification_id, True, clock).read_at == clock

        checks = (
            (
                insert(AlertNotification).values(
                    subscription_id=sub_id, event_id=event.event_id, created_at=clock
                ),
                UniqueViolation,
                "uq_alert_notification_delivery",
            ),
            (
                insert(AlertNotification).values(
                    subscription_id=sub_id, event_id=event.event_id, moon_house=13, created_at=clock
                ),
                CheckViolation,
                "ck_alert_notification_moon",
            ),
            (
                insert(AlertSubscription).values(
                    owner_id=owner_id,
                    snapshot_id=snapshot_id,
                    body_mask=64,
                    event_type="ingress",
                    enabled=True,
                    created_at=clock,
                    effective_at=clock,
                ),
                UniqueViolation,
                "uq_alert_subscription_snapshot",
            ),
            (
                insert(AlertSubscription).values(
                    owner_id=owner_id,
                    body_mask=512,
                    event_type="ingress",
                    enabled=True,
                    created_at=clock,
                    effective_at=clock,
                ),
                CheckViolation,
                "ck_alert_subscription_bodies",
            ),
            (
                insert(TransitEvent).values(
                    id="alternate-id",
                    event_type="ingress",
                    body=event.body,
                    ayanamsha=event.ayanamsha,
                    node_type=event.node_type,
                    at_utc=event.at_utc,
                    ephemeris_source=event.ephemeris_source,
                    direction=event.direction,
                    from_sign_index=event.from_sign_index,
                    to_sign_index=event.to_sign_index,
                ),
                UniqueViolation,
                "uq_transit_event_crossing",
            ),
        )
        for invalid_insert, error_type, constraint in checks:
            with pytest.raises(IntegrityError) as error, db.begin_nested():
                db.execute(invalid_insert)
            assert isinstance(error.value.orig, error_type)
            assert error.value.orig.diag.constraint_name == constraint

        for statement in (
            "UPDATE public.alert_subscriptions SET owner_id = owner_id WHERE false",
            "UPDATE public.transit_events SET direction = direction WHERE false",
            "DELETE FROM public.transit_events WHERE false",
            "UPDATE public.alert_notifications SET lagna_house = NULL WHERE false",
            "TRUNCATE public.alert_notifications",
        ):
            with pytest.raises(ProgrammingError) as privilege_error, db.begin_nested():
                db.execute(text(statement))
            assert isinstance(privilege_error.value.orig, InsufficientPrivilege)

        update_subscription(
            db, owner_id, sub_id, AlertSubscriptionUpdate(enabled=False), clock, test_settings
        )
        assert list_notifications(db, owner_id, AlertInboxQuery()).total == 0
        profile = db.get(BirthProfile, profile_id, with_for_update={"key_share": True})
        assert profile is not None
        delete_profile(db, profile=profile, owner_id=owner_id, clock=test_clock)
        assert db.get(AlertSubscription, sub_id) is None

    with restricted.editorial_engine.connect() as connection:
        for table in (AlertSubscription, TransitEvent, AlertNotification):
            with pytest.raises(ProgrammingError) as privilege_error, connection.begin_nested():
                connection.execute(select(table.id))
            assert isinstance(privilege_error.value.orig, InsufficientPrivilege)


def test_postgres_scheduler_migration_and_station_constraints(migrated_engine: Engine) -> None:
    cfg = Config(str(BACKEND / "alembic.ini"))
    cfg.set_main_option("script_location", str(BACKEND / "migrations"))
    with migrated_engine.connect() as conn, conn.begin():
        cfg.attributes["connection"] = conn
        owner = conn.scalar(select(User.id).limit(1))
        assert owner is not None
        now = datetime.now(UTC)
        existing = conn.scalar(
            insert(AlertSubscription)
            .values(
                owner_id=owner,
                body_mask=64,
                event_type="ingress",
                enabled=True,
                effective_at=now,
                created_at=now,
            )
            .returning(AlertSubscription.id)
        )
        command.downgrade(cfg, "0010_transit_alerts")
        assert "transit_scheduler_progress" not in inspect(conn).get_table_names()
        command.upgrade(cfg, "0011_transit_scheduler")
        assert conn.scalar(select(TransitSchedulerProgress.id)) == 1
        assert (
            conn.scalar(select(AlertSubscription.id).where(AlertSubscription.id == existing))
            == existing
        )
        station = sample_station(now.replace(microsecond=0))
        with pytest.raises(IntegrityError) as error, conn.begin_nested():
            conn.execute(
                insert(TransitEvent).values(
                    id="invalid-station",
                    event_type=station.event_type,
                    body=station.body,
                    at_utc=station.at_utc,
                    from_sign_index=0,
                    to_sign_index=1,
                    direction=station.direction,
                    ayanamsha=station.ayanamsha,
                    node_type=station.node_type,
                    ephemeris_source=station.ephemeris_source,
                )
            )
        assert isinstance(error.value.orig, CheckViolation)
        assert error.value.orig.diag.constraint_name == "ck_transit_event_crossing"
        conn.execute(
            insert(AlertSubscription).values(
                owner_id=owner,
                body_mask=64,
                event_type="station_retro",
                enabled=True,
                effective_at=now,
                created_at=now,
            )
        )
        with (
            pytest.raises(DBAPIError, match="Station subscriptions and events prevent downgrade"),
            conn.begin_nested(),
        ):
            command.downgrade(cfg, "0010_transit_alerts")
        conn.rollback()  # Isolate this round trip from the shared native fixture.


def test_postgres_scheduler_coordinates_runtime_workers_and_rechecks_withdrawal(
    migrated_database: MigratedDatabase,
    test_clock: FrozenClock,
    test_settings: Settings,
    user_factory: Any,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    roles = migrated_database.restricted_roles
    if roles is None:
        pytest.skip("Disposable runtime and editorial URLs are required")
    _grant_restricted_test_roles(
        migrated_database.engine,
        editorial_role=roles.editorial_role,
        runtime_role=roles.runtime_role,
    )
    replacements = {
        "kundali_dev_app": _quote_pg_role(roles.runtime_role),
        "kundali_dev_editorial": _quote_pg_role(roles.editorial_role),
    }
    with migrated_database.engine.begin() as conn:
        for filename in ("grant-transit-alerts.sql", "grant-transit-scheduler.sql"):
            sql = (BACKEND.parent / "scripts" / filename).read_text(encoding="utf-8")
            sql = re.sub(
                r"\b(kundali_dev_app|kundali_dev_editorial)\b", lambda m: replacements[m[0]], sql
            )
            for statement in sql.split(";"):
                if statement.strip():
                    conn.execute(text(statement))
        # 0014 extends the 0010 grants for deactivation of email subscriptions.
        conn.execute(
            text(
                "GRANT UPDATE (email_effective_at) ON public.alert_subscriptions "
                f"TO {_quote_pg_role(roles.runtime_role)}"
            )
        )
    with roles.editorial_engine.connect() as conn, pytest.raises(ProgrammingError) as error:
        conn.execute(select(TransitSchedulerProgress.id))
    assert isinstance(error.value.orig, InsufficientPrivilege)
    owner = user_factory(email="worker-coordination@example.com").id
    other = user_factory(email="worker-retained@example.com").id
    inactive = user_factory(email="worker-deactivate@example.com").id
    personalised = user_factory(email="worker-profile@example.com").id
    admin = user_factory(email="worker-admin@example.com", role=UserRole.ADMIN).id
    event = sample_station(test_clock.now())
    with Session(roles.runtime_engine) as db:
        profile_id, snapshot_id, _ = _seed_synthetic_review_snapshot(
            db, owner_id=personalised, clock=test_clock, settings=test_settings
        )
        sub_ids = [
            create_subscription(
                db,
                account,
                AlertSubscriptionCreate(
                    opt_in=True,
                    bodies=[CelestialBody.SATURN],
                    event_type=event.event_type,
                    snapshot_id=snapshot,
                ),
                test_clock.now(),
                test_settings,
            ).id
            for account, snapshot in (
                (owner, None),
                (other, None),
                (inactive, None),
                (personalised, snapshot_id),
            )
        ]
        with pytest.raises(ProgrammingError) as error, db.begin_nested():
            db.execute(text("UPDATE public.transit_scheduler_progress SET id = id"))
        assert isinstance(error.value.orig, InsufficientPrivilege)
    test_clock.advance(timedelta(minutes=1))
    entered, proceed = Event(), Event()

    def find(*_: object, **_settings: object) -> tuple[Any, ...]:
        entered.set()
        assert proceed.wait(20)
        return (event,)

    monkeypatch.setattr(scheduler, "find_stations", find)
    engine = roles.runtime_engine
    with ThreadPoolExecutor(max_workers=1) as worker:
        pending = worker.submit(
            scheduler.generate_due_notifications, engine, test_settings, test_clock
        )
        try:
            assert entered.wait(10)
            assert not scheduler.generate_due_notifications(engine, test_settings, test_clock)
            with Session(engine) as db:
                delete_subscription(db, owner, sub_ids[0])
                user_service.deactivate_user(db, inactive, admin, test_clock)
                profile = db.get(BirthProfile, profile_id, with_for_update={"key_share": True})
                assert profile is not None
                delete_profile(db, profile=profile, owner_id=personalised, clock=test_clock)
        finally:
            proceed.set()
        assert pending.result(timeout=25)
    test_clock.advance(timedelta(minutes=1))
    assert scheduler.generate_due_notifications(engine, test_settings, test_clock)
    with Session(engine) as db:
        rows = db.scalars(
            select(AlertNotification).where(AlertNotification.event_id == event.event_id)
        ).all()
        assert len(rows) == 1 and rows[0].subscription_id == sub_ids[1]
        stored = db.get(TransitEvent, event.event_id)
        assert (
            stored is not None
            and stored.from_sign_index == stored.to_sign_index == event.sign_index
        )


def test_postgres_restricted_roles_publication_and_runtime_boundaries(
    migrated_database: MigratedDatabase,
    test_clock: FrozenClock,
    test_settings: Settings,
    user_factory: Any,
) -> None:
    """Verify real least-privilege editorial and runtime roles in a single migrated lifecycle."""
    restricted = migrated_database.restricted_roles
    if restricted is None:
        pytest.skip(
            "Restricted-role PostgreSQL check requires KUNDALI_TEST_EDITORIAL_DATABASE_URL "
            "and KUNDALI_TEST_RUNTIME_DATABASE_URL."
        )

    migrated_engine = migrated_database.engine
    editorial_engine = restricted.editorial_engine
    runtime_engine = restricted.runtime_engine
    ed_role = restricted.editorial_role
    rt_role = restricted.runtime_role

    admin = user_factory(email="pg-role-admin@example.com", role=UserRole.ADMIN)
    submitter = user_factory(email="pg-role-user@example.com")
    astro = user_factory(
        email="pg-role-astro@example.com",
        role=UserRole.ASTROLOGER,
        astrologer_status=AstrologerStatus.APPROVED,
    )

    # Apply exact explicit post-migration grants from the table owner (no default privileges).
    _grant_restricted_test_roles(migrated_engine, editorial_role=ed_role, runtime_role=rt_role)

    with editorial_engine.connect() as ed_conn:
        for tbl in ("knowledge_sources", "knowledge_chunks", "knowledge_display_approvals"):
            for priv, expected in (
                ("SELECT", True),
                ("INSERT", True),
                ("UPDATE", True),
                ("DELETE", False),
                ("TRUNCATE", False),
            ):
                assert (
                    ed_conn.scalar(
                        text("SELECT has_table_privilege(current_user, :tbl, :priv)"),
                        {"tbl": f"public.{tbl}", "priv": priv},
                    )
                    is expected
                ), f"{ed_role} {priv} on {tbl}"
        assert (
            ed_conn.scalar(
                text("SELECT has_table_privilege(current_user, 'public.users', 'SELECT')")
            )
            is True
        )
        assert (
            ed_conn.scalar(
                text("SELECT has_table_privilege(current_user, 'public.users', 'UPDATE')")
            )
            is False
        )
        for forbidden_tbl in (
            "public.birth_profiles",
            "public.chart_snapshots",
            "public.refresh_tokens",
            "public.password_reset_tokens",
            "public.astrologer_profiles",
        ):
            assert (
                ed_conn.scalar(
                    text("SELECT has_table_privilege(current_user, :tbl, 'SELECT')"),
                    {"tbl": forbidden_tbl},
                )
                is False
            )
        for col, expected in (
            ("reviewer_note", True),
            ("proposed_text", True),
            ("notes_redacted_at", True),
            ("decision", False),
            ("reason_code", False),
            ("evidence_sha256", False),
        ):
            assert (
                ed_conn.scalar(
                    text(
                        "SELECT has_column_privilege("
                        "current_user, 'public.review_decisions', :col, 'UPDATE')"
                    ),
                    {"col": col},
                )
                is expected
            )

    with runtime_engine.connect() as rt_conn:
        for tbl in (
            "knowledge_sources",
            "knowledge_chunks",
            "knowledge_display_approvals",
            "embedding_builds",
            "knowledge_chunk_vectors",
        ):
            assert (
                rt_conn.scalar(
                    text("SELECT has_table_privilege(current_user, :tbl, 'SELECT')"),
                    {"tbl": f"public.{tbl}"},
                )
                is True
            )
            for priv in ("INSERT", "UPDATE", "DELETE", "TRUNCATE"):
                assert (
                    rt_conn.scalar(
                        text("SELECT has_table_privilege(current_user, :tbl, :priv)"),
                        {"tbl": f"public.{tbl}", "priv": priv},
                    )
                    is False
                )

    def _publish_as_editorial(src_id: str) -> str:
        cid = f"{src_id}@1/moon-general@1"
        with Session(editorial_engine) as ed_db:
            ingest_draft_manifest(
                ed_db,
                manifest=parse_manifest(canonical_bytes(payload(src_id))),
                actor_id=admin.id,
            )
            clear_source_rights(
                ed_db,
                source_id=src_id,
                version=1,
                actor_id=admin.id,
                review_reference=f"restricted role clearance {src_id}",
                clock=test_clock,
            )
            chunk = ed_db.get(KnowledgeChunk, cid)
            assert chunk is not None
            chunk_sha256 = chunk.content_sha256
            chunk_language = chunk.language
            approve_chunk_editorial(
                ed_db,
                citation_id=cid,
                actor_id=admin.id,
                review_reference=f"restricted role editorial {src_id}",
                clock=test_clock,
            )
            with pytest.raises(KnowledgeNoUsablePassagesError):
                publish_source_release(
                    ed_db,
                    source_id=src_id,
                    version=1,
                    actor_id=admin.id,
                    publication_review=f"restricted role blocked empty {src_id}",
                    clock=test_clock,
                    require_display_approval=True,
                )
            approve_passage_display(
                ed_db,
                citation_id=cid,
                expected_content_sha256=chunk_sha256,
                expected_language=chunk_language,
                expected_source_version=1,
                actor_id=admin.id,
                review_reference=f"restricted role display {src_id}",
                clock=test_clock,
            )
            publish_source_release(
                ed_db,
                source_id=src_id,
                version=1,
                actor_id=admin.id,
                publication_review=f"restricted role publish {src_id}",
                clock=test_clock,
                require_display_approval=True,
            )
        return cid

    def _review_req(cid: str) -> ReviewSubmissionRequest:
        return ReviewSubmissionRequest(
            consent_granted=True,
            submission_reason=ReviewSubmissionReason.USER_REQUESTED,
            language="en",
            snapshot_id=None,
            claim=GeneralExplanation(
                kind="general_explanation",
                target=PlanetGeneral(topic="planet_general", planet="Moon"),
                citation_id=cid,
            ),
        )

    # 1. End-to-end editorial publish + runtime review/decision + editorial withdrawal.
    src_one = "pg-restricted-role-source"
    cid_one = _publish_as_editorial(src_one)
    with Session(runtime_engine) as rt_db:
        assert len(get_chat_passage_approvals(rt_db, citation_ids=(cid_one,))) == 1
        sub = submit_review(
            rt_db,
            submitter_id=submitter.id,
            request=_review_req(cid_one),
            settings=test_settings,
            clock=test_clock,
            approvals=None,
        )
        claimed = claim_review(
            rt_db, review_id=sub.review_id, astrologer_id=astro.id, clock=test_clock
        )
        record_review_decision(
            rt_db,
            review_id=sub.review_id,
            astrologer_id=astro.id,
            decision_input=ReviewDecisionInput(
                decision=ReviewDecisionType.CORRECTION_REQUESTED,
                expected_evidence_sha256=claimed.evidence_sha256,
                reason_code=ReviewReasonCode.CITATION_MISMATCH,
                reviewer_note="Restricted role note to be redacted on rights withdrawal.",
                proposed_text="Restricted role proposal to be redacted.",
            ),
            clock=test_clock,
        )
    with Session(editorial_engine) as ed_db:
        withdrawn = withdraw_source_release(
            ed_db,
            source_id=src_one,
            version=1,
            actor_id=admin.id,
            reason="restricted role rights withdrawal",
            clock=test_clock,
            rights_withdrawn=True,
        )
        assert withdrawn.revoked_approval_count == 1
        assert withdrawn.purged_review_count == 1
        assert withdrawn.review_evidence_erased is True

    # 2. Cross-role shared/exclusive advisory lock contention (runtime vs editorial).
    src_race_a = "pg-restricted-race-a"
    cid_race_a = _publish_as_editorial(src_race_a)
    race_a_purged: list[int] = []

    def ed_withdraw_race_a(ed_db: Session) -> None:
        res = withdraw_source_release(
            ed_db,
            source_id=src_race_a,
            version=1,
            actor_id=admin.id,
            reason="cross-role race A",
            clock=test_clock,
            rights_withdrawn=True,
        )
        race_a_purged.append(res.purged_review_count)

    sub_race_a = _run_cross_engine_blocked_race(
        migrated_engine,
        runtime_engine,
        editorial_engine,
        lock_knowledge_shared,
        lambda rt_db: submit_review(
            rt_db,
            submitter_id=submitter.id,
            request=_review_req(cid_race_a),
            settings=test_settings,
            clock=test_clock,
            approvals=None,
        ),
        ed_withdraw_race_a,
    )
    assert race_a_purged == [1]
    with Session(migrated_engine) as verify_db:
        row_a = verify_db.get(ReviewItem, sub_race_a.review_id)
        assert row_a is not None and row_a.evidence_payload is None
        assert row_a.status == ReviewStatus.CANCELLED

    src_race_b = "pg-restricted-race-b"
    cid_race_b = _publish_as_editorial(src_race_b)

    def rt_submit_blocked_race_b(rt_db: Session) -> None:
        with pytest.raises(ReviewInvalidEvidenceError, match="not approved for display"):
            submit_review(
                rt_db,
                submitter_id=submitter.id,
                request=_review_req(cid_race_b),
                settings=test_settings,
                clock=test_clock,
                approvals=None,
            )

    _run_cross_engine_blocked_race(
        migrated_engine,
        editorial_engine,
        runtime_engine,
        lock_knowledge_exclusive,
        lambda ed_db: withdraw_source_release(
            ed_db,
            source_id=src_race_b,
            version=1,
            actor_id=admin.id,
            reason="cross-role race B",
            clock=test_clock,
            rights_withdrawn=True,
        ),
        rt_submit_blocked_race_b,
    )

    # 3. Negative privilege assertions (including explicit row locks requiring UPDATE).
    with Session(editorial_engine) as ed_db:
        for sql_stmt in (
            "SELECT id FROM public.birth_profiles LIMIT 1",
            "SELECT id FROM public.chart_snapshots LIMIT 1",
            "SELECT id FROM public.refresh_tokens LIMIT 1",
            "SELECT id FROM public.password_reset_tokens LIMIT 1",
            "SELECT user_id FROM public.astrologer_profiles LIMIT 1",
            "UPDATE public.users SET is_active = is_active WHERE false",
            "SELECT id FROM public.users LIMIT 1 FOR KEY SHARE",
            "UPDATE public.review_decisions SET decision = 'verified' WHERE false",
            "DELETE FROM public.knowledge_display_approvals WHERE false",
        ):
            with pytest.raises(ProgrammingError) as exc_info:
                ed_db.execute(text(sql_stmt))
            assert isinstance(exc_info.value.orig, InsufficientPrivilege), sql_stmt
            ed_db.rollback()

    with Session(runtime_engine) as rt_db:
        assert get_chat_passage_approvals(rt_db, citation_ids=(cid_one,)) == frozenset()
        for sql_stmt in (
            "UPDATE public.knowledge_sources SET enabled = false WHERE false",
            "SELECT source_id FROM public.knowledge_sources LIMIT 1 FOR SHARE",
            "UPDATE public.knowledge_chunks SET editorial_status = 'pending' WHERE false",
            "UPDATE public.knowledge_display_approvals SET status = 'revoked' WHERE false",
        ):
            with pytest.raises(ProgrammingError) as exc_info:
                rt_db.execute(text(sql_stmt))
            assert isinstance(exc_info.value.orig, InsufficientPrivilege), sql_stmt
            rt_db.rollback()


def test_postgres_knowledge_guarded_publication_and_concurrency(
    migrated_engine: Engine,
    test_clock: FrozenClock,
    test_settings: Settings,
    user_factory: Any,
) -> None:
    """Verify atomic guarded publication, invalid/revoked preconditions, and advisory races."""
    admin = user_factory(email="pg-guarded-pub-admin@example.com", role=UserRole.ADMIN)
    source_id = "pg-guarded-pub"
    cid_v1 = f"{source_id}@1/moon-fifth@1"
    cid_v2_fifth = f"{source_id}@2/moon-fifth@1"
    cid_v2_general = f"{source_id}@2/moon-general@1"
    cid_v3_fifth = f"{source_id}@3/moon-fifth@1"

    def _seed_release(ver: int) -> tuple[str, str]:
        raw = payload(source_id, version=ver)
        manifest = parse_manifest(canonical_bytes(raw))
        with Session(migrated_engine) as import_db:
            import_manifest(import_db, manifest)
        with Session(migrated_engine) as setup_db:
            clear_source_rights(
                setup_db,
                source_id=source_id,
                version=ver,
                actor_id=admin.id,
                review_reference=f"pg guarded clearance v{ver}",
                clock=test_clock,
            )
            src = setup_db.get(KnowledgeSource, (source_id, ver))
            assert src is not None
            fifth = setup_db.get(KnowledgeChunk, f"{source_id}@{ver}/moon-fifth@1")
            assert fifth is not None
            approve_chunk_editorial(
                setup_db,
                citation_id=fifth.citation_id,
                actor_id=admin.id,
                review_reference=f"pg guarded editorial fifth v{ver}",
                clock=test_clock,
            )
            return src.manifest_sha256, fifth.content_sha256

    # 1. Publish v1 as an active predecessor with a genuine exact-text display approval.
    _v1_digest, v1_fifth_sha = _seed_release(1)
    with Session(migrated_engine) as setup_db:
        v1_app = approve_passage_display(
            setup_db,
            citation_id=cid_v1,
            expected_content_sha256=v1_fifth_sha,
            expected_language="en",
            expected_source_version=1,
            actor_id=admin.id,
            review_reference="DISP-PG-V1",
            clock=test_clock,
        )
        v1_app_id = v1_app.id
        publish_source_release(
            setup_db,
            source_id=source_id,
            version=1,
            actor_id=admin.id,
            publication_review="PUB-PG-V1",
            clock=test_clock,
            require_display_approval=True,
        )

    # 2. Seed v2 (rights cleared, 2 editorially approved chunks, 0 display approvals).
    v2_digest, v2_fifth_sha = _seed_release(2)
    with Session(migrated_engine) as setup_db:
        gen_v2 = setup_db.get(KnowledgeChunk, cid_v2_general)
        assert gen_v2 is not None
        v2_gen_sha = gen_v2.content_sha256
        approve_chunk_editorial(
            setup_db,
            citation_id=cid_v2_general,
            actor_id=admin.id,
            review_reference="pg guarded editorial general v2",
            clock=test_clock,
        )

    def _audit_actions_for(actions: tuple[str, ...]) -> list[tuple[str, str | None]]:
        with Session(migrated_engine) as audit_db:
            rows = audit_db.execute(
                select(AuditLog.action, AuditLog.target_id).where(
                    AuditLog.action.in_(actions),
                    AuditLog.target_id.like(f"{source_id}@%"),
                )
            ).all()
            return [(row[0], row[1]) for row in rows]

    def _assert_v1_preserved_and_v2_unpublished() -> None:
        with Session(migrated_engine) as check_db:
            v1 = check_db.get(KnowledgeSource, (source_id, 1))
            v2 = check_db.get(KnowledgeSource, (source_id, 2))
            app1 = check_db.get(KnowledgeDisplayApproval, v1_app_id)
            assert v1 is not None and v1.enabled is True
            assert v2 is not None and v2.enabled is False and v2.published_at is None
            assert app1 is not None and app1.status == "active"
        pub_events = _audit_actions_for(("knowledge:source_publish", "knowledge:source_supersede"))
        assert pub_events == [("knowledge:source_publish", f"{source_id}@1")]

    # Mount the real FastAPI editorial API backed by independent PostgreSQL sessions.
    app = create_app(settings=test_settings)
    limiter = InMemoryRateLimiter(clock=test_clock)

    def _pg_db() -> Generator[Session, None, None]:
        with Session(migrated_engine) as session:
            yield session

    def _pg_editorial_db() -> Generator[Session, None, None]:
        session = Session(migrated_engine)
        try:
            yield session
        except Exception:
            session.rollback()
            raise
        finally:
            session.close()

    app.dependency_overrides[get_db] = _pg_db
    app.dependency_overrides[get_editorial_db] = _pg_editorial_db
    app.dependency_overrides[get_clock] = lambda: test_clock
    app.dependency_overrides[get_settings] = lambda: test_settings
    app.dependency_overrides[get_rate_limiter] = lambda: limiter
    with Session(migrated_engine) as auth_db:
        admin_token = session_access(auth_db.get_one(User, admin.id), test_settings)
    admin_hdr = {"Authorization": f"Bearer {admin_token}"}

    with TestClient(app, base_url="http://localhost:3000") as tc:
        # Case A: Zero approvals -> HTTP 409 no_usable_passages; bypass flag rejected with 422.
        res_empty = tc.post(
            f"/api/v1/admin/knowledge/sources/{source_id}/2/publish",
            headers=admin_hdr,
            json={"publication_review": "PUB-PG-V2-EMPTY", "expected_manifest_sha256": v2_digest},
        )
        assert res_empty.status_code == 409
        assert res_empty.json()["detail"]["code"] == "no_usable_passages"

        res_bypass = tc.post(
            f"/api/v1/admin/knowledge/sources/{source_id}/2/publish",
            headers=admin_hdr,
            json={
                "publication_review": "PUB-PG-V2-BYPASS",
                "expected_manifest_sha256": v2_digest,
                "allow_empty_display_approvals": True,
            },
        )
        assert res_bypass.status_code == 422

        with Session(migrated_engine) as svc_db, pytest.raises(KnowledgeNoUsablePassagesError):
            publish_source_release(
                svc_db,
                source_id=source_id,
                version=2,
                actor_id=admin.id,
                publication_review="PUB-PG-V2-SVC-EMPTY",
                clock=test_clock,
                require_display_approval=True,
            )
        _assert_v1_preserved_and_v2_unpublished()

        # Case B: Revoked approval and invalid (whitespace review_reference) approval fail closed.
        with Session(migrated_engine) as svc_db:
            approve_passage_display(
                svc_db,
                citation_id=cid_v2_fifth,
                expected_content_sha256=v2_fifth_sha,
                expected_language="en",
                expected_source_version=2,
                actor_id=admin.id,
                review_reference="DISP-PG-V2-REVOKED",
                clock=test_clock,
            )
            revoke_passage_display(
                svc_db,
                citation_id=cid_v2_fifth,
                actor_id=admin.id,
                reason="Revoked prior to guarded publish",
                clock=test_clock,
            )
        with Session(migrated_engine) as svc_db, pytest.raises(KnowledgeNoUsablePassagesError):
            publish_source_release(
                svc_db,
                source_id=source_id,
                version=2,
                actor_id=admin.id,
                publication_review="PUB-PG-V2-AFTER-REVOKE",
                clock=test_clock,
                require_display_approval=True,
            )

        with Session(migrated_engine) as svc_db:
            bad_app = approve_passage_display(
                svc_db,
                citation_id=cid_v2_general,
                expected_content_sha256=v2_gen_sha,
                expected_language="en",
                expected_source_version=2,
                actor_id=admin.id,
                review_reference="DISP-PG-V2-TO-CORRUPT",
                clock=test_clock,
            )
            bad_app_id = bad_app.id
        with Session(migrated_engine) as sql_db, sql_db.begin():
            sql_db.execute(
                update(KnowledgeDisplayApproval)
                .where(KnowledgeDisplayApproval.id == bad_app_id)
                .values(review_reference="   ")
            )
        res_invalid = tc.post(
            f"/api/v1/admin/knowledge/sources/{source_id}/2/publish",
            headers=admin_hdr,
            json={"publication_review": "PUB-PG-V2-INVALID", "expected_manifest_sha256": v2_digest},
        )
        assert res_invalid.status_code == 409
        assert res_invalid.json()["detail"]["code"] == "no_usable_passages"
        _assert_v1_preserved_and_v2_unpublished()
        with Session(migrated_engine) as svc_db:
            revoke_passage_display(
                svc_db,
                citation_id=cid_v2_general,
                actor_id=admin.id,
                reason="Clean up invalid approval test row",
                clock=test_clock,
            )

        # Case C (Race 1): Revocation holds L1/L2 first; blocked guarded publish fails closed.
        with Session(migrated_engine) as svc_db:
            race1_app = approve_passage_display(
                svc_db,
                citation_id=cid_v2_fifth,
                expected_content_sha256=v2_fifth_sha,
                expected_language="en",
                expected_source_version=2,
                actor_id=admin.id,
                review_reference="DISP-PG-RACE-1",
                clock=test_clock,
            )
            race1_app_id = race1_app.id

        def blocked_guarded_publish_v2(db: Session) -> None:
            with pytest.raises(KnowledgeNoUsablePassagesError):
                publish_source_release(
                    db,
                    source_id=source_id,
                    version=2,
                    actor_id=admin.id,
                    publication_review="PUB-PG-RACE-1-LOSER",
                    clock=test_clock,
                    require_display_approval=True,
                )

        _run_blocked_race(
            migrated_engine,
            lock_administration,
            lambda db: revoke_passage_display(
                db,
                citation_id=cid_v2_fifth,
                actor_id=admin.id,
                reason="Concurrent revocation before guarded publish",
                clock=test_clock,
            ),
            blocked_guarded_publish_v2,
        )
        with Session(migrated_engine) as check_db:
            r1 = check_db.get(KnowledgeDisplayApproval, race1_app_id)
            assert r1 is not None and r1.status == "revoked"
        _assert_v1_preserved_and_v2_unpublished()

        # Case D: Genuine active display approval -> guarded API publish succeeds & supersedes v1.
        with Session(migrated_engine) as svc_db:
            v2_live_app = approve_passage_display(
                svc_db,
                citation_id=cid_v2_fifth,
                expected_content_sha256=v2_fifth_sha,
                expected_language="en",
                expected_source_version=2,
                actor_id=admin.id,
                review_reference="DISP-PG-V2-LIVE",
                clock=test_clock,
            )
            v2_live_app_id = v2_live_app.id

        res_ok = tc.post(
            f"/api/v1/admin/knowledge/sources/{source_id}/2/publish",
            headers=admin_hdr,
            json={"publication_review": "PUB-PG-V2-LIVE", "expected_manifest_sha256": v2_digest},
        )
        assert res_ok.status_code == 200
        assert res_ok.json()["enabled"] is True
        assert res_ok.json()["readiness"]["retrieval_eligible_count"] == 1

        with Session(migrated_engine) as check_db:
            v1_after = check_db.get(KnowledgeSource, (source_id, 1))
            v2_after = check_db.get(KnowledgeSource, (source_id, 2))
            app1_after = check_db.get(KnowledgeDisplayApproval, v1_app_id)
            assert v1_after is not None and v1_after.enabled is False
            assert v2_after is not None and v2_after.enabled is True
            assert app1_after is not None and app1_after.status == "superseded"
            live_cids = {
                a.citation_id
                for a in get_chat_passage_approvals(check_db, citation_ids=(cid_v1, cid_v2_fifth))
            }
            assert live_cids == {cid_v2_fifth}

        pub_events_after_v2 = _audit_actions_for(
            ("knowledge:source_publish", "knowledge:source_supersede")
        )
        assert ("knowledge:source_supersede", f"{source_id}@1") in pub_events_after_v2
        assert ("knowledge:source_publish", f"{source_id}@2") in pub_events_after_v2

        # Case E (Race 2): Guarded publish v3 holds L1/L2 first; concurrent revocation blocks
        # until publish commits, then revokes v3's approval cleanly with consistent state.
        _v3_digest, v3_fifth_sha = _seed_release(3)
        with Session(migrated_engine) as svc_db:
            race2_app = approve_passage_display(
                svc_db,
                citation_id=cid_v3_fifth,
                expected_content_sha256=v3_fifth_sha,
                expected_language="en",
                expected_source_version=3,
                actor_id=admin.id,
                review_reference="DISP-PG-RACE-2",
                clock=test_clock,
            )
            race2_app_id = race2_app.id

        def revoke_v3_fifth(db: Session) -> None:
            revoke_passage_display(
                db,
                citation_id=cid_v3_fifth,
                actor_id=admin.id,
                reason="Serialized post-publish revocation",
                clock=test_clock,
            )

        _run_blocked_race(
            migrated_engine,
            lock_administration,
            lambda db: publish_source_release(
                db,
                source_id=source_id,
                version=3,
                actor_id=admin.id,
                publication_review="PUB-PG-V3-WINNER",
                clock=test_clock,
                require_display_approval=True,
            ),
            revoke_v3_fifth,
        )
        with Session(migrated_engine) as check_db:
            v2_sup = check_db.get(KnowledgeSource, (source_id, 2))
            v3_pub = check_db.get(KnowledgeSource, (source_id, 3))
            app2_sup = check_db.get(KnowledgeDisplayApproval, v2_live_app_id)
            app3_rev = check_db.get(KnowledgeDisplayApproval, race2_app_id)
            assert v2_sup is not None and v2_sup.enabled is False
            assert v3_pub is not None and v3_pub.enabled is True
            assert app2_sup is not None and app2_sup.status == "superseded"
            assert app3_rev is not None and app3_rev.status == "revoked"
            assert (
                get_chat_passage_approvals(check_db, citation_ids=(cid_v2_fifth, cid_v3_fifth))
                == frozenset()
            )
