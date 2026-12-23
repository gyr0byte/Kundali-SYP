"""Destructive tests restricted to the opt-in disposable PostgreSQL fixture."""

import re
from collections.abc import Iterator
from concurrent.futures import ThreadPoolExecutor
from datetime import datetime, timedelta
from threading import Event
from uuid import UUID, uuid4

import pytest
from alembic import command
from alembic.config import Config
from fastapi.testclient import TestClient
from sqlalchemy import Engine, text
from sqlalchemy.orm import Session
from starlette.testclient import httpx

from app.api.schemas.privacy import AccountExportV1, ExportAccount
from app.api.schemas.profile import BirthProfileCreate
from app.calc.ephemeris import CelestialBody
from app.calc.facts import ChartSettings
from app.calc.transits import find_ingresses
from app.core.clock import FrozenClock
from app.core.config import Settings
from app.core.dependencies import get_clock, get_db, get_rate_limiter, get_settings
from app.core.permissions import UserRole
from app.core.rate_limit import InMemoryRateLimiter
from app.core.security import hash_password, hash_token
from app.db.models import AuditLog, ReviewDecision, ReviewItem, User
from app.db.models.profile import InputCalendar, TimeCertainty
from app.db.models.review import (
    ReviewDecisionType,
    ReviewEvidenceScope,
    ReviewStatus,
    ReviewSubmissionReason,
)
from app.main import create_app
from app.services import account_erasure, privacy_export
from app.services.account_locks import lock_user
from app.services.alert_service import record_transit_notification
from app.services.chart_service import (
    ChartProfileConflictError,
    calculate_profile_chart,
    persist_chart_snapshot,
)
from app.services.profile_service import ProfileOwnerUnavailable, create_profile
from app.services.review_contracts import ReviewAuthorizationError
from app.services.review_service import withdraw_review_consent
from tests.integration.test_postgresql import (
    BACKEND,
    MigratedDatabase,
    _grant_restricted_test_roles,
    _quote_pg_role,
)
from tests.integration.test_postgresql import migrated_database as migrated_database
from tests.session_fixture import session_access

_PASSWORD = "Synthetic-17.2-password!"


@pytest.fixture(scope="module")
def runtime(migrated_database: MigratedDatabase) -> Engine:
    roles = migrated_database.restricted_roles
    if roles is None:
        pytest.skip("Both disposable restricted roles are required")
    _grant_restricted_test_roles(
        migrated_database.engine,
        runtime_role=roles.runtime_role,
        editorial_role=roles.editorial_role,
    )
    with migrated_database.engine.begin() as conn:
        for suffix in ("alerts", "scheduler"):
            script = (BACKEND.parent / "scripts" / f"grant-transit-{suffix}.sql").read_text()
            mapping = {
                "kundali_dev_app": _quote_pg_role(roles.runtime_role),
                "kundali_dev_editorial": _quote_pg_role(roles.editorial_role),
            }
            for query in re.sub(
                r"\b(kundali_dev_app|kundali_dev_editorial)\b", lambda m: mapping[m[0]], script
            ).split(";"):
                if query.strip():
                    conn.exec_driver_sql(query)
        # Export reads all private workflow tables at the current revision.
        runtime_role = _quote_pg_role(roles.runtime_role)
        conn.exec_driver_sql(
            "GRANT SELECT ON public.assistant_conversations, public.assistant_conversation_turns, "
            "public.moderation_report_evidence, public.knowledge_contributions, "
            f"public.knowledge_contribution_revisions TO {runtime_role}"
        )
        erasure_script = (BACKEND.parent / "scripts" / "grant-account-erasure.sql").read_text()
        names = {
            "kundali_dev_app": roles.runtime_role,
            "kundali_dev_editorial": roles.editorial_role,
        }
        resolved = re.sub(
            r"\b(kundali_dev_app|kundali_dev_editorial)\b", lambda m: names[m[0]], erasure_script
        )
        conn.exec_driver_sql(resolved)
    return roles.runtime_engine


def make_user(db: Session, role: UserRole = UserRole.USER, *, active: bool = True) -> UUID:
    owner = User(
        id=uuid4(),
        email=f"erasure-{uuid4()}@example.com",
        role=role,
        password_hash=hash_password(_PASSWORD, for_testing=True),
        is_active=active,
    )
    db.add(owner)
    db.flush()
    return owner.id


def auth(runtime: Engine, user_id: UUID, settings: Settings) -> dict[str, str]:
    with Session(runtime) as db:
        token = session_access(db.get_one(User, user_id), settings)
    return {"Authorization": f"Bearer {token}"}


@pytest.fixture
def live_client(
    runtime: Engine, test_settings: Settings, test_clock: FrozenClock
) -> Iterator[TestClient]:
    app = create_app(settings=test_settings)

    def session() -> Iterator[Session]:
        with Session(runtime) as db:
            yield db

    limiter = InMemoryRateLimiter(clock=test_clock)
    app.dependency_overrides.update(
        {
            get_db: session,
            get_clock: lambda: test_clock,
            get_settings: lambda: test_settings,
            get_rate_limiter: lambda: limiter,
        }
    )
    with TestClient(app) as client:
        yield client


def remove(client: TestClient, headers: dict[str, str], **changes: object) -> httpx.Response:
    response = client.request(
        "DELETE",
        "/api/v1/me",
        headers=headers,
        json={"password": _PASSWORD, "confirm": True, **changes},
    )
    assert isinstance(response, httpx.Response)
    return response


def test_http_validation_last_admin_and_repeat(
    live_client: TestClient, runtime: Engine, test_settings: Settings
) -> None:
    with Session(runtime) as db:
        owner = make_user(db, UserRole.ADMIN)
        inactive = make_user(db)
        db.commit()
    credentials = auth(runtime, owner, test_settings)
    assert remove(live_client, {}).status_code == 401
    inactive_auth = auth(runtime, inactive, test_settings)
    with Session(runtime) as db, db.begin():
        db.get_one(User, inactive).is_active = False
    assert remove(live_client, inactive_auth).status_code == 401
    assert remove(live_client, credentials, confirm="true").status_code == 422
    spoof = remove(live_client, credentials, owner_id=str(inactive))
    assert spoof.status_code == 422 and _PASSWORD not in spoof.text
    assert (
        live_client.request(
            "DELETE", "/api/v1/me", headers=credentials, content=b"x" * 2049
        ).status_code
        == 413
    )
    assert remove(live_client, credentials, password="mistaken password").status_code == 401
    with Session(runtime) as db:
        assert db.get_one(User, owner).failed_login_attempts == 1
    assert remove(live_client, credentials).status_code == 409
    with Session(runtime) as db:
        other_admin = make_user(db, UserRole.ADMIN)
        db.commit()
    result = remove(live_client, credentials)
    assert result.status_code == 204 and result.content == b""
    assert result.headers["Cache-Control"] == "no-store"
    assert remove(live_client, credentials).status_code == 401
    with Session(runtime) as db:
        assert db.get(User, owner) is None and db.get(User, other_admin) is not None


def test_erases_owned_records_preserves_shared_outcomes_and_scopes_audit(
    migrated_database: MigratedDatabase,
    runtime: Engine,
    live_client: TestClient,
    test_settings: Settings,
    test_clock: FrozenClock,
) -> None:
    before = {}
    now = test_clock.now()
    refresh_token, reset_token = uuid4().hex, uuid4().hex
    with Session(runtime) as db:
        owner, peer = make_user(db), make_user(db)
        email = db.get_one(User, owner).email
        ids = {
            key: uuid4()
            for key in (
                "birth",
                "chart",
                "old",
                "application",
                "refresh",
                "family",
                "reset",
                "event",
                "sub",
                "notification",
            )
        }

        def write(sql: str, **params: object) -> None:
            db.execute(text(sql), {"owner": owner, "now": now, **ids, **params})

        write(
            "INSERT INTO astrologer_profiles(user_id,display_name,credentials,"
            "tradition,status) VALUES "
            "(:owner,'Test practitioner','Test credential','Test','approved')"
        )
        write(
            "INSERT INTO refresh_tokens(id,user_id,token_hash,family_id,expires_at,created_at) "
            "VALUES (:refresh,:owner,:hash,:family,:expires,:now)",
            hash=hash_token(refresh_token),
            expires=now + timedelta(hours=1),
        )
        write(
            "INSERT INTO password_reset_tokens(id,user_id,token_hash,expires_at,created_at) "
            "VALUES (:reset,:owner,:hash,:expires,:now)",
            hash=hash_token(reset_token),
            expires=now + timedelta(hours=1),
        )
        p = create_profile(
            db,
            owner_id=owner,
            settings=test_settings,
            clock=test_clock,
            payload=BirthProfileCreate(
                label="Fixture",
                input_calendar=InputCalendar.AD,
                entered_date="2000-01-10",
                time_certainty=TimeCertainty.EXACT,
                time_local="12:00",
                latitude=27.7,
                longitude=85.3,
                place_name="Synthetic",
                timezone="Asia/Kathmandu",
            ),
        )
        ids["birth"] = p.id
        for key, revision in (("chart", 2), ("old", 1)):
            write(
                "INSERT INTO chart_snapshots(id,profile_id,profile_revision,"
                "schema_version,fingerprint_key,payload_enc,created_at) VALUES (:sid,:birth,:rev,"
                "1,:fp,:contents,:now)",
                sid=ids[key],
                rev=revision,
                fp="a" * 64,
                contents=b"synthetic",
            )
        write(
            "INSERT INTO transit_events(id,event_type,body,at_utc,from_sign_index,"
            "to_sign_index,direction,ayanamsha,node_type,ephemeris_source) VALUES "
            "(:event_id,'ingress','moon',:now,0,1,'direct','lahiri','mean','swieph')",
            event_id=str(ids["event"]),
        )
        write(
            "INSERT INTO alert_subscriptions(id, owner_id,snapshot_id,event_type,"
            "body_mask,enabled,created_at,effective_at) VALUES (:sub,:owner,:chart,"
            "'ingress',2,true,:now,:now)"
        )
        write(
            "INSERT INTO alert_notifications(id,subscription_id,event_id,created_at) "
            "VALUES (:notification,:sub,:event_id,:now)",
            event_id=str(ids["event"]),
        )
        reviews = []
        for submitter, practitioner, state in (
            (owner, peer, ReviewStatus.VERIFIED),
            (peer, owner, ReviewStatus.VERIFIED),
            (peer, owner, ReviewStatus.ASSIGNED),
        ):
            item = ReviewItem(
                submitter_id=submitter,
                assigned_astrologer_id=practitioner,
                assigned_at=now,
                completed_at=now if state == ReviewStatus.VERIFIED else None,
                consent_granted_at=now,
                language="en",
                evidence_scope=ReviewEvidenceScope.CHART
                if submitter == owner
                else ReviewEvidenceScope.GENERAL,
                snapshot_id=ids["old"] if submitter == owner else None,
                submission_reason=ReviewSubmissionReason.USER_REQUESTED,
                status=state,
                evidence_schema_version=1,
                evidence_sha256="a" * 64,
                evidence_payload={"synthetic": True},
            )
            db.add(item)
            db.flush()
            reviews.append(item.id)
            if state == ReviewStatus.VERIFIED:
                db.add(
                    ReviewDecision(
                        review_item_id=item.id,
                        reviewer_id=practitioner,
                        decision=ReviewDecisionType.VERIFIED,
                        reviewer_note="Synthetic private prose",
                        evidence_schema_version=1,
                        evidence_sha256="a" * 64,
                        decided_at=now,
                    )
                )
        scoped = AuditLog(
            actor_id=peer,
            action="admin:fixture",
            target_id=str(ids["family"]),
            ip="127.0.0.1",
            event_metadata={"snapshot": str(ids["old"])},
        )
        unrelated = AuditLog(
            actor_id=peer,
            action="admin:other",
            target_id=str(peer),
            event_metadata={"retained": True},
        )
        db.add_all([scoped, unrelated])
        db.flush()
        scoped_id, unrelated_id = scoped.id, unrelated.id
        db.commit()
    with migrated_database.engine.connect() as conn:
        for table in ("knowledge_sources", "knowledge_chunks", "knowledge_display_approvals"):
            before[table] = (
                conn.exec_driver_sql(
                    f"SELECT row_to_json(t)::text FROM public.{table} t ORDER BY 1"
                )
                .scalars()
                .all()
            )
    credentials = auth(runtime, owner, test_settings)
    assert remove(live_client, credentials).status_code == 204
    assert live_client.get("/api/v1/me/export", headers=credentials).status_code == 401
    assert (
        live_client.post(
            "/api/v1/auth/login", json={"email": email, "password": _PASSWORD}
        ).status_code
        == 401
    )
    assert (
        live_client.post("/api/v1/auth/refresh", json={"refresh_token": refresh_token}).status_code
        == 401
    )
    assert (
        live_client.post(
            "/api/v1/auth/reset-password",
            json={"token": reset_token, "new_password": "Another-synthetic-password!"},
        ).status_code
        == 400
    )
    with Session(runtime) as db:
        for table in (
            "users",
            "astrologer_profiles",
            "birth_profiles",
            "chart_snapshots",
            "refresh_tokens",
            "password_reset_tokens",
            "alert_subscriptions",
            "alert_notifications",
        ):
            column = "user_id" if table == "astrologer_profiles" else "id"
            targets = (
                [owner]
                if table in {"users", "astrologer_profiles"}
                else [
                    ids[key]
                    for key in {
                        "birth_profiles": ("birth",),
                        "chart_snapshots": ("chart", "old"),
                        "refresh_tokens": ("refresh",),
                        "password_reset_tokens": ("reset",),
                        "alert_subscriptions": ("sub",),
                        "alert_notifications": ("notification",),
                    }[table]
                ]
            )
            assert (
                db.scalar(
                    text(f"SELECT count(*) FROM {table} WHERE {column}=ANY(:ids)"), {"ids": targets}
                )
                == 0
            )
        assert (
            db.scalar(
                text("SELECT count(*) FROM transit_events WHERE id=:id"), {"id": str(ids["event"])}
            )
            == 1
        )
        own, shared, open_review = [db.get_one(ReviewItem, key) for key in reviews]
        assert own.submitter_id is None and own.snapshot_id is None and own.evidence_payload is None
        assert own.decision is not None and shared.decision is not None
        assert own.evidence_sha256 == "0" * 64 and own.decision.evidence_sha256 == "0" * 64
        assert own.decision.reviewer_note is None
        assert (
            shared.submitter_id == peer
            and shared.decision.reviewer_id is None
            and shared.decision.reviewer_note is None
        )
        assert (
            shared.decision.decision == ReviewDecisionType.VERIFIED
            and shared.evidence_sha256 == "a" * 64
        )
        assert open_review.status == ReviewStatus.SUBMITTED and open_review.submitter_id == peer
        audit = db.get_one(AuditLog, scoped_id)
        assert (
            audit.actor_id == peer
            and audit.target_id is audit.ip is None
            and audit.event_metadata == {}
        )
        assert db.get_one(AuditLog, unrelated_id).event_metadata == {"retained": True}
    with migrated_database.engine.connect() as conn:
        for table, rows in before.items():
            assert (
                conn.exec_driver_sql(
                    f"SELECT row_to_json(t)::text FROM public.{table} t ORDER BY 1"
                )
                .scalars()
                .all()
                == rows
            )


def test_migration_roundtrip_and_privileges(
    migrated_database: MigratedDatabase, runtime: Engine, test_clock: FrozenClock
) -> None:
    cfg = Config(str(BACKEND / "alembic.ini"))
    cfg.set_main_option("script_location", str(BACKEND / "migrations"))
    with migrated_database.engine.connect() as conn:
        cfg.attributes["connection"] = conn
        conn.begin()
        command.downgrade(cfg, "0011_transit_scheduler")
        assert (
            conn.scalar(text("SELECT to_regprocedure('public.minimise_deleted_account()')")) is None
        )
        conn.exec_driver_sql(f"SET LOCAL ROLE {_quote_pg_role(str(runtime.url.username))}")
        with Session(conn) as downgraded, pytest.raises(account_erasure.ErasureUnavailable):
            account_erasure.erase_account(downgraded, uuid4(), UserRole.USER, _PASSWORD, test_clock)
        conn.exec_driver_sql("RESET ROLE")
        command.upgrade(cfg, "0012_account_erasure")
        assert (
            conn.scalar(text("SELECT version_num FROM alembic_version")) == "0012_account_erasure"
        )
        conn.rollback()
    with runtime.connect() as conn:
        assert conn.scalar(text("SELECT NOT has_table_privilege('audit_logs', 'UPDATE,DELETE')"))
        assert conn.scalar(
            text("SELECT NOT has_column_privilege('review_decisions','evidence_sha256','UPDATE')")
        )
        assert conn.scalar(
            text(
                "SELECT NOT has_function_privilege('public.minimise_deleted_account()', 'EXECUTE')"
            )
        )


def test_atomic_rollback_and_parallel_profile_write(
    runtime: Engine,
    live_client: TestClient,
    test_settings: Settings,
    test_clock: FrozenClock,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    with Session(runtime) as db:
        owner = make_user(db)
        db.commit()

    def fail_commit(session: Session) -> None:
        raise RuntimeError("injected before transaction commit")

    credentials = auth(runtime, owner, test_settings)
    with monkeypatch.context() as patch:
        patch.setattr(Session, "commit", fail_commit)
        assert remove(live_client, credentials).status_code == 500
    ready, proceed, writer_started = Event(), Event(), Event()
    delegate = lock_user

    def gate(db: Session, user_id: UUID) -> User | None:
        target = delegate(db, user_id)
        ready.set()
        assert proceed.wait(10)
        return target

    monkeypatch.setattr(account_erasure, "lock_user", gate)

    def writer() -> None:
        with Session(runtime) as db:
            writer_started.set()
            with pytest.raises(ProfileOwnerUnavailable):
                create_profile(
                    db,
                    owner_id=owner,
                    clock=test_clock,
                    settings=test_settings,
                    payload=BirthProfileCreate(
                        label="Synthetic",
                        input_calendar=InputCalendar.AD,
                        entered_date="2000-01-10",
                        time_certainty=TimeCertainty.EXACT,
                        time_local="12:00",
                        latitude=27.7,
                        longitude=85.3,
                        place_name="Fixture",
                        timezone="Asia/Kathmandu",
                    ),
                )

    with ThreadPoolExecutor(max_workers=2) as pool:
        delete = pool.submit(remove, live_client, auth(runtime, owner, test_settings))
        try:
            assert ready.wait(10)
            pending = pool.submit(writer)
            assert writer_started.wait(10)
        finally:
            proceed.set()
        assert delete.result(timeout=15).status_code == 204
        pending.result(timeout=10)


def test_inflight_export_cannot_survive_erasure(
    runtime: Engine,
    test_settings: Settings,
    test_clock: FrozenClock,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    with Session(runtime) as db:
        owner = make_user(db)
        db.commit()
    original = privacy_export._read_export

    def read(
        db: Session, account: ExportAccount, settings: Settings, now: datetime
    ) -> AccountExportV1:
        snapshot = original(db, account, settings, now)
        with Session(runtime) as deletion:
            account_erasure.erase_account(deletion, owner, UserRole.USER, _PASSWORD, test_clock)
        assert db.get(User, owner) is not None
        return snapshot

    monkeypatch.setattr(privacy_export, "_read_export", read)
    with Session(runtime) as db, pytest.raises(privacy_export.ExportAccountUnavailable):
        privacy_export.export_account(db, owner, UserRole.USER, test_settings, test_clock.now())


def test_concurrent_review_and_scheduler_do_not_resurrect_account(
    runtime: Engine,
    test_settings: Settings,
    test_clock: FrozenClock,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    now = test_clock.now()
    with Session(runtime) as db:
        owner, subscription = make_user(db), uuid4()
        item = ReviewItem(
            submitter_id=owner,
            submission_reason=ReviewSubmissionReason.USER_REQUESTED,
            status=ReviewStatus.SUBMITTED,
            language="en",
            evidence_scope=ReviewEvidenceScope.GENERAL,
            evidence_schema_version=1,
            evidence_sha256="1" * 64,
            evidence_payload={"synthetic": True},
            consent_granted_at=now,
        )
        db.add(item)
        db.flush()
        review = item.id
        db.execute(
            text(
                "INSERT INTO alert_subscriptions(id,owner_id,event_type,body_mask,"
                "enabled,created_at,effective_at) VALUES (:id,:owner,'ingress',2,true,:now,:now)"
            ),
            {"id": subscription, "owner": owner, "now": now},
        )
        db.commit()
    event = find_ingresses(CelestialBody.MOON, now, now + timedelta(days=4))[0]
    acquired, proceed, review_started, scheduler_started = Event(), Event(), Event(), Event()
    original = lock_user

    def gate(db: Session, owner_id: UUID) -> User | None:
        row = original(db, owner_id)
        acquired.set()
        assert proceed.wait(10)
        return row

    monkeypatch.setattr(account_erasure, "lock_user", gate)

    def erase() -> None:
        with Session(runtime) as db:
            account_erasure.erase_account(db, owner, UserRole.USER, _PASSWORD, test_clock)

    def withdraw() -> None:
        with Session(runtime) as db, pytest.raises(ReviewAuthorizationError):
            review_started.set()
            withdraw_review_consent(db, review_id=review, submitter_id=owner, clock=test_clock)

    def deliver() -> None:
        with Session(runtime) as db, db.begin():
            scheduler_started.set()
            assert (
                record_transit_notification(
                    db,
                    owner_id=owner,
                    subscription_id=subscription,
                    event=event,
                    now=event.at_utc + timedelta(seconds=1),
                    settings=test_settings,
                )
                is None
            )

    with ThreadPoolExecutor(max_workers=3) as pool:
        erasing = pool.submit(erase)
        try:
            assert acquired.wait(10)
            withdrawing, delivering = pool.submit(withdraw), pool.submit(deliver)
            assert review_started.wait(10) and scheduler_started.wait(10)
        finally:
            proceed.set()
        for future in (erasing, withdrawing, delivering):
            future.result(timeout=15)
    with Session(runtime) as db:
        redacted = db.get_one(ReviewItem, review)
        assert redacted.submitter_id is None and redacted.evidence_payload is None
        assert (
            db.scalar(
                text("SELECT count(*) FROM alert_notifications WHERE subscription_id=:id"),
                {"id": subscription},
            )
            == 0
        )


def test_two_administrators_cannot_both_erase_themselves(
    runtime: Engine,
    test_clock: FrozenClock,
) -> None:
    with Session(runtime) as db:
        # Only synthetic administrators created earlier by this module use this prefix.
        db.execute(
            text("UPDATE users SET role='user' WHERE role='admin' AND email LIKE 'erasure-%'")
        )
        left, right = make_user(db, UserRole.ADMIN), make_user(db, UserRole.ADMIN)
        db.commit()

    def erase(user_id: UUID) -> str:
        with Session(runtime) as db:
            try:
                account_erasure.erase_account(db, user_id, UserRole.ADMIN, _PASSWORD, test_clock)
            except account_erasure.ErasureLastAdmin:
                return "preserved"
            return "deleted"

    with ThreadPoolExecutor(max_workers=2) as pool:
        assert sorted(pool.map(erase, (left, right))) == ["deleted", "preserved"]


def test_inflight_chart_cannot_persist_after_erasure(
    runtime: Engine,
    test_clock: FrozenClock,
    test_settings: Settings,
) -> None:
    with Session(runtime) as db:
        owner = make_user(db)
        db.commit()
        profile = create_profile(
            db,
            owner_id=owner,
            clock=test_clock,
            settings=test_settings,
            payload=BirthProfileCreate(
                label="Synthetic",
                input_calendar=InputCalendar.AD,
                entered_date="2000-01-10",
                time_certainty=TimeCertainty.EXACT,
                time_local="12:00",
                latitude=27.7,
                longitude=85.3,
                place_name="Fixture",
                timezone="Asia/Kathmandu",
            ),
        )
        from app.db.models import BirthProfile

        saved = db.get_one(BirthProfile, profile.id)
        revision = saved.revision
        db.expunge(saved)
        db.rollback()
        chart = calculate_profile_chart(
            saved, owner_id=owner, calc_settings=ChartSettings(), app_settings=test_settings
        )
        with Session(runtime) as deleting:
            account_erasure.erase_account(deleting, owner, UserRole.USER, _PASSWORD, test_clock)
        with pytest.raises(ChartProfileConflictError):
            persist_chart_snapshot(
                db, chart, owner_id=owner, profile_revision=revision, app_settings=test_settings
            )


def test_publication_attribution_nulls_without_changing_release(
    migrated_database: MigratedDatabase,
    runtime: Engine,
    test_clock: FrozenClock,
) -> None:
    with Session(runtime) as db:
        user_id = make_user(db)
        db.commit()
    with migrated_database.engine.begin() as conn:
        before = conn.execute(
            text("""
            SELECT source_id, version, to_jsonb(s) AS data FROM public.knowledge_sources s
             WHERE published_by IS NULL AND rights_cleared_by IS NULL ORDER BY source_id, version
             LIMIT 1
        """)
        ).one()
        params = {"source": before.source_id, "version": before.version, "actor": user_id}
        conn.execute(
            text("""
            UPDATE public.knowledge_sources SET published_by=:actor, rights_cleared_by=:actor
             WHERE source_id=:source AND version=:version
        """),
            params,
        )
    with Session(runtime) as db:
        account_erasure.erase_account(db, user_id, UserRole.USER, _PASSWORD, test_clock)
        actual = db.scalar(
            text("""
            SELECT to_jsonb(s) FROM public.knowledge_sources s
             WHERE source_id=:source AND version=:version
        """),
            params,
        )
        assert actual == before.data
