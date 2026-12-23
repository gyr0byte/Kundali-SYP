"""Offline integration tests for authenticated editorial knowledge APIs and session isolation."""

from __future__ import annotations

import json
import uuid
from collections.abc import Generator
from typing import Any

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import create_engine, event, select
from sqlalchemy.orm import Session, sessionmaker
from sqlalchemy.pool import NullPool
from starlette.testclient import httpx

from app.api.schemas.chat import ChatRequest
from app.api.schemas.knowledge import MAX_MANIFEST_UPLOAD_BYTES, MAX_MANIFEST_UPLOAD_CHUNKS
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
from app.db.base import Base
from app.db.models import (
    AstrologerStatus,
    AuditLog,
    KnowledgeDisplayApproval,
    KnowledgeSource,
    ReviewItem,
    ReviewStatus,
    User,
)
from app.db.models.review import ReviewSubmissionReason
from app.main import create_app
from app.services.chat_service import respond_to_chat
from app.services.knowledge_publication_service import withdraw_source_release
from app.services.review_contracts import ReviewSubmissionRequest
from app.services.review_service import submit_review
from tests.conftest import TEST_ENCRYPTION_KEY
from tests.knowledge_fixtures import payload
from tests.session_fixture import session_access


def _auth_header(user: User, settings: Settings) -> dict[str, str]:
    token = session_access(user, settings)
    return {"Authorization": f"Bearer {token}"}


def _enable_fk(dbapi_connection: Any, _record: Any) -> None:
    cursor = dbapi_connection.cursor()
    cursor.execute("PRAGMA foreign_keys=ON")
    cursor.close()


def _manifest_json(
    source_id: str = "ed-api-source",
    *,
    collection: str = "production",
    version: int = 1,
    text: str = "Synthetic Moon attention in the fifth house.",
) -> str:
    return json.dumps(
        payload(source_id=source_id, collection=collection, version=version, text=text)
    )


def test_existing_display_approval_explanation_review_api(
    client: Any,
    db_session: Session,
    test_clock: FrozenClock,
    test_settings: Settings,
    user_factory: Any,
) -> None:
    admin = user_factory(email="explanation-admin@example.test", role=UserRole.ADMIN)
    reader = user_factory(email="explanation-reader@example.test")
    admin_headers = _auth_header(admin, test_settings)
    client.app.dependency_overrides[get_editorial_db] = lambda: db_session
    release = "/api/v1/admin/knowledge/sources/ed-api-source/1"
    path = f"{release}/chunks/moon-general"
    manifest_json = _manifest_json()
    root = "/api/v1/admin/knowledge/manifests"

    def post(url: str, body: object, *, headers: dict[str, str] = admin_headers) -> httpx.Response:
        response = client.post(url, json=body, headers=headers)
        assert isinstance(response, httpx.Response)
        assert response.headers["cache-control"] == "no-store"
        return response

    preview = post(f"{root}/validate", {"manifest_json": manifest_json}).json()
    manifest_binding = {"expected_manifest_sha256": preview["manifest_sha256"]}
    assert post(f"{root}/import", {"manifest_json": manifest_json, **manifest_binding}).is_success
    assert post(
        f"{release}/rights/clear", {"review_reference": "RIGHTS", **manifest_binding}
    ).is_success
    chunk = client.get(path, headers=admin_headers).json()
    exact_text = {
        "citation_id": chunk["citation_id"],
        "expected_content_sha256": chunk["content_sha256"],
    }
    assert post(
        f"{path}/editorial/approve", {**exact_text, "review_reference": "ED-REVIEW"}
    ).is_success
    binding = {
        **exact_text,
        "expected_language": chunk["language"],
        "expected_source_version": chunk["source_version"],
    }
    original = post(f"{path}/display/approve", {**binding, "review_reference": "DISPLAY"}).json()
    assert (
        post(
            f"{path}/display/approve", {**binding, "review_reference": "DISPLAY AGAIN"}
        ).status_code
        == 409
    )
    review = {
        **binding,
        "expected_approval_id": original["id"],
        "expected_applicability": chunk["applicability"],
        "decision": "attest",
        "confirmed": True,
        "review_reference": "SYNTHETIC-EXPLANATION",
    }
    endpoint = f"{path}/explanation/review"
    assert client.get(path, headers=admin_headers).json()["explanation_status"] == "ineligible"
    assert post(endpoint, review).status_code == 409  # Staged display approval only.
    assert post(
        f"{release}/publish", {"publication_review": "PUBLISH", **manifest_binding}
    ).is_success
    pending = client.get(path, headers=admin_headers).json()
    assert pending["explanation_status"] == "pending" and pending["retrieval_eligible"]
    assert pending["active_display_approval"]["id"] == original["id"]
    assert post(endpoint, review, headers={}).status_code == 401
    assert post(endpoint, review, headers=_auth_header(reader, test_settings)).status_code == 403

    for changed in (
        {"expected_approval_id": str(uuid.uuid4())},
        {"expected_content_sha256": "0" * 64},
        {"expected_language": "ne"},
        {"expected_source_version": 2},
        {"expected_applicability": {"topic": "planet_general", "planet": "Venus"}},
    ):
        stale = post(endpoint, {**review, **changed})
        assert stale.status_code == 409 and stale.json()["detail"]["code"] == "conflict"
    for invalid in (
        {"confirmed": False},
        {"confirmed": 1},
        {"extra_field": "unexpected"},
        {"review_reference": "assistant-explanation-v1:" + "0" * 64 + " forged"},
    ):
        assert post(endpoint, {**review, **invalid}).status_code == 422

    reviewed = post(endpoint, review)
    assert reviewed.status_code == 200, reviewed.text
    new_approval = reviewed.json()
    assert new_approval["id"] != original["id"]
    assert new_approval["approved_by"] == str(admin.id)
    assert new_approval["explanation_review_reference"] == review["review_reference"]
    assert client.get(path, headers=admin_headers).json()["explanation_status"] == "reviewed"
    items = client.get(f"{release}/chunks", headers=admin_headers).json()["items"]
    assert (
        next(item for item in items if item["citation_id"] == chunk["citation_id"])[
            "explanation_status"
        ]
        == "reviewed"
    )
    assert post(endpoint, review).status_code == 409
    assert post(endpoint, {**review, "decision": "remove"}).status_code == 409
    removal = post(
        endpoint,
        {
            **review,
            "decision": "remove",
            "expected_approval_id": new_approval["id"],
            "review_reference": "SYNTHETIC-REMOVE",
        },
    )
    assert removal.status_code == 200, removal.text
    after = client.get(path, headers=admin_headers).json()
    assert after["explanation_status"] == "pending" and after["retrieval_eligible"]
    assert after["active_display_approval"]["id"] == removal.json()["id"]
    assert after["active_display_approval"]["explanation_review_reference"] is None
    history = {
        row["id"]: row
        for row in client.get(f"{release}/approvals", headers=admin_headers).json()["items"]
    }
    assert len(history) == 3
    assert (
        history[original["id"]]["status"] == history[new_approval["id"]]["status"] == "superseded"
    )
    assert history[original["id"]]["review_reference"] == "DISPLAY"
    assert history[new_approval["id"]]["explanation_review_reference"] == review["review_reference"]

    logs = {
        row.action: row
        for row in db_session.scalars(
            select(AuditLog).where(
                AuditLog.action.in_(
                    ("knowledge:explanation_attest", "knowledge:explanation_remove")
                )
            )
        )
    }
    for action, prev, current in (
        ("knowledge:explanation_attest", original, new_approval),
        ("knowledge:explanation_remove", new_approval, removal.json()),
    ):
        assert logs[action].actor_id == admin.id
        assert logs[action].target_id == current["id"]
        assert logs[action].event_metadata["previous_approval_id"] == prev["id"]
        assert "review_reference" not in logs[action].event_metadata

    withdraw_source_release(
        db_session,
        source_id="ed-api-source",
        version=1,
        actor_id=admin.id,
        reason="Synthetic withdrawal",
        clock=test_clock,
    )
    assert (
        post(endpoint, {**review, "expected_approval_id": removal.json()["id"]}).status_code == 409
    )
    assert client.get(path, headers=admin_headers).json()["explanation_status"] == "ineligible"


def test_missing_and_invalid_editorial_config_return_503_while_ordinary_routes_work(
    db_session: Session,
    test_clock: FrozenClock,
    user_factory: Any,
) -> None:
    admin = user_factory(email="ed-503-admin@example.com", role=UserRole.ADMIN)
    user = user_factory(email="ed-503-user@example.com", role=UserRole.USER)

    unconfigured_settings = Settings(
        ENVIRONMENT="test",
        JWT_SECRET="test-secret-key-that-is-at-least-32-chars-long",
        DATABASE_URL="sqlite:///:memory:",
        KUNDALI_EDITORIAL_DATABASE_URL=None,
        ENCRYPTION_KEY=TEST_ENCRYPTION_KEY,
        CORS_ALLOWED_ORIGINS=["http://localhost:3000"],
    )
    app = create_app(settings=unconfigured_settings)
    limiter = InMemoryRateLimiter(clock=test_clock)
    app.dependency_overrides[get_db] = lambda: db_session
    app.dependency_overrides[get_clock] = lambda: test_clock
    app.dependency_overrides[get_settings] = lambda: unconfigured_settings
    app.dependency_overrides[get_rate_limiter] = lambda: limiter

    with TestClient(app, base_url="http://localhost:3000") as test_client:
        # Ordinary endpoints keep working without editorial configuration.
        assert test_client.get("/health").status_code == 200
        adm_hdr = _auth_header(admin, unconfigured_settings)
        usr_hdr = _auth_header(user, unconfigured_settings)
        assert test_client.get("/api/v1/admin/users", headers=adm_hdr).status_code == 200
        assert test_client.get("/api/v1/profiles", headers=usr_hdr).status_code == 200

        # Unconfigured editorial endpoint returns 503 with sanitised body and no-store header.
        res = test_client.get(
            "/api/v1/admin/knowledge/sources",
            headers=_auth_header(admin, unconfigured_settings),
        )
        assert res.status_code == 503
        assert res.headers.get("cache-control") == "no-store"
        body = res.json()
        assert body["detail"]["code"] == "editorial_unavailable"
        assert "sqlite" not in res.text.lower()
        assert "database_url" not in res.text.lower()

        # Non-admin receives 403 before ever attempting editorial DB connection.
        non_admin_res = test_client.get(
            "/api/v1/admin/knowledge/sources",
            headers=_auth_header(user, unconfigured_settings),
        )
        assert non_admin_res.status_code == 403


def test_misconfigured_postgres_editorial_url_never_leaks_credentials_and_falls_back(
    db_session: Session,
    test_clock: FrozenClock,
    user_factory: Any,
) -> None:
    admin = user_factory(email="ed-badurl-admin@example.com", role=UserRole.ADMIN)
    secret_pw = "ed-super-secret-pw-9988"
    bad_settings = Settings(
        ENVIRONMENT="prod",
        JWT_SECRET="test-secret-key-that-is-at-least-32-chars-long",
        DATABASE_URL="sqlite:///:memory:",
        KUNDALI_EDITORIAL_DATABASE_URL=(
            f"postgresql://kundali_dev_editorial:{secret_pw}@bad-host.invalid/kundali_dev"
        ),
        ENCRYPTION_KEY=TEST_ENCRYPTION_KEY,
    )
    app = create_app(settings=bad_settings)
    app.dependency_overrides[get_db] = lambda: db_session
    app.dependency_overrides[get_clock] = lambda: test_clock
    app.dependency_overrides[get_settings] = lambda: bad_settings

    with TestClient(app, base_url="http://localhost:3000") as test_client:
        res = test_client.get(
            "/api/v1/admin/knowledge/sources",
            headers=_auth_header(admin, bad_settings),
        )
        assert res.status_code == 503
        assert secret_pw not in res.text
        assert "bad-host" not in res.text


def test_separate_runtime_and_editorial_sessions_and_lifecycle_workflow(
    test_clock: FrozenClock,
    test_settings: Settings,
) -> None:
    """Exercise independent runtime vs editorial engines cleanly end-to-end."""
    # Separate engines sharing one temporary SQLite file-backed URL to verify distinct
    # Session/Engine instances while operating on persistent schema state.
    import tempfile
    from pathlib import Path

    with tempfile.TemporaryDirectory() as tmpdir:
        db_file = Path(tmpdir) / "shared_editorial.sqlite3"
        rt_engine = create_engine(
            f"sqlite:///{db_file.as_posix()}",
            connect_args={"check_same_thread": False, "timeout": 15},
            poolclass=NullPool,
        )
        ed_engine = create_engine(
            f"sqlite:///{db_file.as_posix()}",
            connect_args={"check_same_thread": False, "timeout": 15},
            poolclass=NullPool,
        )
        try:
            event.listen(rt_engine, "connect", _enable_fk)
            event.listen(ed_engine, "connect", _enable_fk)
            Base.metadata.create_all(bind=rt_engine)
            rt_factory = sessionmaker(bind=rt_engine, expire_on_commit=False)
            ed_factory = sessionmaker(bind=ed_engine, expire_on_commit=False)

            with rt_factory() as seed_db:
                from app.core.security import hash_password

                now = test_clock.now()
                admin = User(
                    email="ed-flow-admin@example.com",
                    password_hash=hash_password("TestPassword2026!", for_testing=True),
                    role=UserRole.ADMIN,
                    language="en",
                    is_active=True,
                    created_at=now,
                    updated_at=now,
                )
                submitter = User(
                    email="ed-flow-user@example.com",
                    password_hash=hash_password("TestPassword2026!", for_testing=True),
                    role=UserRole.USER,
                    language="en",
                    is_active=True,
                    created_at=now,
                    updated_at=now,
                )
                astro = User(
                    email="ed-flow-astro@example.com",
                    password_hash=hash_password("TestPassword2026!", for_testing=True),
                    role=UserRole.ASTROLOGER,
                    language="en",
                    is_active=True,
                    created_at=now,
                    updated_at=now,
                )
                seed_db.add_all([admin, submitter, astro])
                seed_db.flush()
                from app.db.models import AstrologerProfile

                seed_db.add(
                    AstrologerProfile(
                        user_id=astro.id,
                        display_name="Astro Reviewer",
                        credentials="10y",
                        tradition="Parashari",
                        status=AstrologerStatus.APPROVED,
                        approved_at=now,
                    )
                )
                seed_db.commit()
                admin_id = admin.id
                submitter_id = submitter.id
                astro_hdr = _auth_header(astro, test_settings)
                user_hdr = _auth_header(submitter, test_settings)
                admin_hdr = _auth_header(admin, test_settings)

            app = create_app(settings=test_settings)
            limiter = InMemoryRateLimiter(clock=test_clock)

            def _rt_db() -> Generator[Session, None, None]:
                s = rt_factory()
                try:
                    yield s
                finally:
                    s.close()

            def _ed_db() -> Generator[Session, None, None]:
                s = ed_factory()
                try:
                    yield s
                except Exception:
                    s.rollback()
                    raise
                finally:
                    s.close()

            app.dependency_overrides[get_db] = _rt_db
            app.dependency_overrides[get_editorial_db] = _ed_db
            app.dependency_overrides[get_clock] = lambda: test_clock
            app.dependency_overrides[get_settings] = lambda: test_settings
            app.dependency_overrides[get_rate_limiter] = lambda: limiter

            with TestClient(app, base_url="http://localhost:3000") as tc:
                # 1. RBAC checks (anonymous, user, astrologer denied).
                assert tc.get("/api/v1/admin/knowledge/sources").status_code == 401
                assert (
                    tc.get("/api/v1/admin/knowledge/sources", headers=user_hdr).status_code == 403
                )
                assert (
                    tc.get("/api/v1/admin/knowledge/sources", headers=astro_hdr).status_code == 403
                )

                # 2. Validation boundaries: test collection, duplicate JSON key, >2MB, >200 chunks.
                bad_test = tc.post(
                    "/api/v1/admin/knowledge/manifests/validate",
                    headers=admin_hdr,
                    json={"manifest_json": _manifest_json("test-blocked", collection="test")},
                )
                assert bad_test.status_code == 422
                assert bad_test.json()["detail"]["code"] == "test_collection_forbidden"

                dup_raw = '{"manifest_schema_version": 1, "manifest_schema_version": 1}'
                dup_keys = tc.post(
                    "/api/v1/admin/knowledge/manifests/validate",
                    headers=admin_hdr,
                    json={"manifest_json": dup_raw},
                )
                assert dup_keys.status_code == 422

                oversize = tc.post(
                    "/api/v1/admin/knowledge/manifests/validate",
                    headers=admin_hdr,
                    json={"manifest_json": "x" * (MAX_MANIFEST_UPLOAD_BYTES + 500_000)},
                )
                assert oversize.status_code == 413
                assert oversize.headers.get("cache-control") == "no-store"

                too_many = tc.post(
                    "/api/v1/admin/knowledge/manifests/validate",
                    headers=admin_hdr,
                    json={
                        "manifest_json": json.dumps(
                            {
                                "manifest_schema_version": 1,
                                "source": payload("too-many-chunks")["source"],
                                "chunks": [
                                    {"key": f"k-{i}"} for i in range(MAX_MANIFEST_UPLOAD_CHUNKS + 1)
                                ],
                            }
                        )
                    },
                )
                assert too_many.status_code == 422
                assert too_many.json()["detail"]["code"] == "too_many_chunks"

                # 3. Validate & import v1 draft.
                v1_json = _manifest_json("ed-api-src", version=1)
                val_v1 = tc.post(
                    "/api/v1/admin/knowledge/manifests/validate",
                    headers=admin_hdr,
                    json={"manifest_json": v1_json},
                )
                assert val_v1.status_code == 200
                assert val_v1.headers.get("cache-control") == "no-store"
                digest_v1 = val_v1.json()["manifest_sha256"]

                # Mismatched expected manifest digest fails with 422 digest_mismatch.
                bad_import = tc.post(
                    "/api/v1/admin/knowledge/manifests/import",
                    headers=admin_hdr,
                    json={"manifest_json": v1_json, "expected_manifest_sha256": "0" * 64},
                )
                assert bad_import.status_code == 422
                assert bad_import.json()["detail"]["code"] == "digest_mismatch"

                imp_v1 = tc.post(
                    "/api/v1/admin/knowledge/manifests/import",
                    headers=admin_hdr,
                    json={"manifest_json": v1_json, "expected_manifest_sha256": digest_v1},
                )
                assert imp_v1.status_code == 201
                expected_loc = "/api/v1/admin/knowledge/sources/ed-api-src/1"
                assert imp_v1.headers.get("location") == expected_loc
                assert imp_v1.json()["inserted"] is True
                assert imp_v1.json()["source"]["enabled"] is False
                assert imp_v1.json()["source"]["rights_clearance_status"] == "pending"

                # Idempotent duplicate returns 200 inserted=False; mutated duplicate returns 409.
                dup_imp = tc.post(
                    "/api/v1/admin/knowledge/manifests/import",
                    headers=admin_hdr,
                    json={"manifest_json": v1_json, "expected_manifest_sha256": digest_v1},
                )
                assert dup_imp.status_code == 200
                assert dup_imp.json()["inserted"] is False

                mutated_v1 = _manifest_json("ed-api-src", version=1, text="Different Moon meaning.")
                val_mut = tc.post(
                    "/api/v1/admin/knowledge/manifests/validate",
                    headers=admin_hdr,
                    json={"manifest_json": mutated_v1},
                )
                assert val_mut.status_code == 200
                assert val_mut.json()["conflict_reason"] is not None
                mutated_digest = val_mut.json()["manifest_sha256"]
                conflict_imp = tc.post(
                    "/api/v1/admin/knowledge/manifests/import",
                    headers=admin_hdr,
                    json={"manifest_json": mutated_v1, "expected_manifest_sha256": mutated_digest},
                )
                assert conflict_imp.status_code == 409

                # 4. Enforce prerequisites & stale digest checks step-by-step.
                chunk_res = tc.get(
                    "/api/v1/admin/knowledge/sources/ed-api-src/1/chunks/moon-general",
                    headers=admin_hdr,
                )
                assert chunk_res.status_code == 200
                chunk_detail = chunk_res.json()
                cid = chunk_detail["citation_id"]
                c_sha = chunk_detail["content_sha256"]

                # Cannot display-approve without human rights clearance + editorial approval.
                premature_disp = tc.post(
                    "/api/v1/admin/knowledge/sources/ed-api-src/1/chunks/moon-general/display/approve",
                    headers=admin_hdr,
                    json={
                        "citation_id": cid,
                        "expected_content_sha256": c_sha,
                        "expected_language": "en",
                        "expected_source_version": 1,
                        "review_reference": "PUB-DISP-1",
                    },
                )
                assert premature_disp.status_code == 409

                # Clear human rights (stale digest rejected first).
                stale_clear = tc.post(
                    "/api/v1/admin/knowledge/sources/ed-api-src/1/rights/clear",
                    headers=admin_hdr,
                    json={"review_reference": "RIGHTS-1", "expected_manifest_sha256": "a" * 64},
                )
                assert stale_clear.status_code == 422
                assert stale_clear.json()["detail"]["code"] == "digest_mismatch"

                cleared = tc.post(
                    "/api/v1/admin/knowledge/sources/ed-api-src/1/rights/clear",
                    headers=admin_hdr,
                    json={"review_reference": "RIGHTS-1", "expected_manifest_sha256": digest_v1},
                )
                assert cleared.status_code == 200
                assert cleared.json()["readiness"]["rights_cleared"] is True

                # Editorial approval on moon-general (stale sha256 rejected first).
                stale_ed = tc.post(
                    "/api/v1/admin/knowledge/sources/ed-api-src/1/chunks/moon-general/editorial/approve",
                    headers=admin_hdr,
                    json={
                        "citation_id": cid,
                        "expected_content_sha256": "b" * 64,
                        "review_reference": "ED-1",
                    },
                )
                assert stale_ed.status_code == 422

                ed_ok = tc.post(
                    "/api/v1/admin/knowledge/sources/ed-api-src/1/chunks/moon-general/editorial/approve",
                    headers=admin_hdr,
                    json={
                        "citation_id": cid,
                        "expected_content_sha256": c_sha,
                        "review_reference": "ED-1",
                    },
                )
                assert ed_ok.status_code == 200
                assert ed_ok.json()["editorial_status"] == "approved"

                # Console publish guard: approved > 0 but display == 0 -> 409 no_usable_passages.
                blocked_pub = tc.post(
                    "/api/v1/admin/knowledge/sources/ed-api-src/1/publish",
                    headers=admin_hdr,
                    json={
                        "publication_review": "PUB-1",
                        "expected_manifest_sha256": digest_v1,
                    },
                )
                assert blocked_pub.status_code == 409
                assert blocked_pub.json()["detail"]["code"] == "no_usable_passages"

                # Bypass attempt via allow_empty_display_approvals is rejected by strict schema.
                bypass_pub = tc.post(
                    "/api/v1/admin/knowledge/sources/ed-api-src/1/publish",
                    headers=admin_hdr,
                    json={
                        "publication_review": "PUB-BYPASS",
                        "expected_manifest_sha256": digest_v1,
                        "allow_empty_display_approvals": True,
                    },
                )
                assert bypass_pub.status_code == 422

                # Approve display text, verify readiness, then publish.
                disp_path = (
                    "/api/v1/admin/knowledge/sources/ed-api-src/1/"
                    "chunks/moon-general/display/approve"
                )
                disp_ok = tc.post(
                    disp_path,
                    headers=admin_hdr,
                    json={
                        "citation_id": cid,
                        "expected_content_sha256": c_sha,
                        "expected_language": "en",
                        "expected_source_version": 1,
                        "review_reference": "DISP-1",
                        "explanation_for": {"topic": "planet_general", "planet": "Moon"},
                    },
                )
                assert disp_ok.status_code == 201
                assert disp_ok.json()["status"] == "active"

                # Unpublished: ready_on_publish_count=1 while retrieval_eligible_count=0.
                pre_pub_res = tc.get(
                    "/api/v1/admin/knowledge/sources/ed-api-src/1", headers=admin_hdr
                )
                pre_pub_src = pre_pub_res.json()
                assert pre_pub_src["enabled"] is False
                assert pre_pub_src["readiness"]["ready_on_publish_count"] == 1
                assert pre_pub_src["readiness"]["retrieval_eligible_count"] == 0

                # Publish v1!
                pub_v1 = tc.post(
                    "/api/v1/admin/knowledge/sources/ed-api-src/1/publish",
                    headers=admin_hdr,
                    json={
                        "publication_review": "PUB-V1",
                        "expected_manifest_sha256": digest_v1,
                    },
                )
                assert pub_v1.status_code == 200
                assert pub_v1.json()["enabled"] is True
                assert pub_v1.json()["readiness"]["retrieval_eligible_count"] == 1

                # Grounded chat now returns cited passage over runtime DB session!
                with rt_factory() as chat_db:
                    chat_res = respond_to_chat(
                        chat_db,
                        ChatRequest(question="What is Moon?", language="en"),
                        owner_id=submitter_id,
                        settings=test_settings,
                        clock=test_clock,
                    )
                    assert chat_res is not None
                    assert any(c.citation_id == cid for c in chat_res.citations)

                    # Submit a review citing this live passage.
                    from app.ai.schemas import GeneralExplanation
                    from app.knowledge.chunking import PlanetGeneral

                    submitted = submit_review(
                        chat_db,
                        submitter_id=submitter_id,
                        request=ReviewSubmissionRequest(
                            consent_granted=True,
                            submission_reason=ReviewSubmissionReason.USER_REQUESTED,
                            language="en",
                            snapshot_id=None,
                            claim=GeneralExplanation(
                                kind="general_explanation",
                                target=PlanetGeneral(topic="planet_general", planet="Moon"),
                                citation_id=cid,
                            ),
                        ),
                        settings=test_settings,
                        clock=test_clock,
                        approvals=None,
                    )
                    review_id = submitted.review_id

                # 5. Revoke display approval -> enabled=True, retrieval_eligible_count=0.
                rev_path = (
                    "/api/v1/admin/knowledge/sources/ed-api-src/1/"
                    "chunks/moon-general/display/revoke"
                )
                rev_ok = tc.post(
                    rev_path,
                    headers=admin_hdr,
                    json={"citation_id": cid, "reason": "Revoke check"},
                )
                assert rev_ok.status_code == 200
                assert rev_ok.json()["status"] == "revoked"

                enabled_empty = tc.get(
                    "/api/v1/admin/knowledge/sources/ed-api-src/1", headers=admin_hdr
                ).json()
                assert enabled_empty["enabled"] is True
                assert enabled_empty["readiness"]["retrieval_eligible_count"] == 0

                filtered_empty = tc.get(
                    "/api/v1/admin/knowledge/sources?serving_state=enabled_empty",
                    headers=admin_hdr,
                )
                assert filtered_empty.status_code == 200
                assert len(filtered_empty.json()["items"]) == 1

                # 6. Rights withdrawal clears active/stored review evidence via mandatory cleanup.
                wd = tc.post(
                    "/api/v1/admin/knowledge/sources/ed-api-src/1/withdraw",
                    headers=admin_hdr,
                    json={
                        "reason": "Rights revoked",
                        "rights_withdrawn": True,
                        "expected_manifest_sha256": digest_v1,
                    },
                )
                assert wd.status_code == 200
                assert wd.json()["rights_withdrawn"] is True
                assert wd.json()["purged_review_count"] == 1
                assert wd.json()["review_evidence_erased"] is True
                assert wd.json()["source"]["enabled"] is False
                assert wd.json()["source"]["rights_clearance_status"] == "withdrawn"

                with rt_factory() as verify_db:
                    purged = verify_db.get(ReviewItem, review_id)
                    assert purged is not None
                    assert purged.evidence_payload is None
                    assert purged.status == ReviewStatus.CANCELLED

                # 7. Approval history and audit logs preserve full record.
                history = tc.get(
                    "/api/v1/admin/knowledge/sources/ed-api-src/1/approvals",
                    headers=admin_hdr,
                )
                assert history.status_code == 200
                assert history.json()["total"] == 1
                assert history.json()["items"][0]["status"] == "revoked"

                with rt_factory() as audit_db:
                    actions = set(audit_db.scalars(select(AuditLog.action)).all())
                    assert {
                        "knowledge:ingest_draft",
                        "knowledge:rights_clear",
                        "knowledge:chunk_approve",
                        "knowledge:display_approve",
                        "knowledge:display_revoke",
                        "knowledge:source_publish",
                        "knowledge:source_withdraw",
                    }.issubset(actions)

                # 8. Active-admin recheck on deactivated admin denies further editorial calls.
                with ed_factory() as deact_db:
                    ed_admin = deact_db.get(User, admin_id)
                    assert ed_admin is not None
                    ed_admin.is_active = False
                    deact_db.commit()

                denied = tc.get("/api/v1/admin/knowledge/sources", headers=admin_hdr)
                assert denied.status_code in (401, 403)
        finally:
            rt_engine.dispose()
            ed_engine.dispose()


def test_supersession_via_editorial_api(
    db_session: Session,
    test_clock: FrozenClock,
    test_settings: Settings,
    user_factory: Any,
) -> None:
    admin = user_factory(email="ed-sup-admin@example.com", role=UserRole.ADMIN)
    app = create_app(settings=test_settings)
    limiter = InMemoryRateLimiter(clock=test_clock)
    app.dependency_overrides[get_db] = lambda: db_session
    app.dependency_overrides[get_editorial_db] = lambda: db_session
    app.dependency_overrides[get_clock] = lambda: test_clock
    app.dependency_overrides[get_settings] = lambda: test_settings
    app.dependency_overrides[get_rate_limiter] = lambda: limiter
    hdr = _auth_header(admin, test_settings)

    with TestClient(app, base_url="http://localhost:3000") as tc:
        for ver in (1, 2):
            m_json = _manifest_json("sup-src", version=ver)
            val = tc.post(
                "/api/v1/admin/knowledge/manifests/validate",
                headers=hdr,
                json={"manifest_json": m_json},
            )
            d = val.json()["manifest_sha256"]
            assert tc.post(
                "/api/v1/admin/knowledge/manifests/import",
                headers=hdr,
                json={"manifest_json": m_json, "expected_manifest_sha256": d},
            ).status_code in (200, 201)
            assert (
                tc.post(
                    f"/api/v1/admin/knowledge/sources/sup-src/{ver}/rights/clear",
                    headers=hdr,
                    json={"review_reference": f"CLR-{ver}", "expected_manifest_sha256": d},
                ).status_code
                == 200
            )
            c_res = tc.get(
                f"/api/v1/admin/knowledge/sources/sup-src/{ver}/chunks/moon-general",
                headers=hdr,
            ).json()
            assert (
                tc.post(
                    f"/api/v1/admin/knowledge/sources/sup-src/{ver}/chunks/moon-general/editorial/approve",
                    headers=hdr,
                    json={
                        "citation_id": c_res["citation_id"],
                        "expected_content_sha256": c_res["content_sha256"],
                        "review_reference": f"ED-{ver}",
                    },
                ).status_code
                == 200
            )
            assert (
                tc.post(
                    f"/api/v1/admin/knowledge/sources/sup-src/{ver}/chunks/moon-general/display/approve",
                    headers=hdr,
                    json={
                        "citation_id": c_res["citation_id"],
                        "expected_content_sha256": c_res["content_sha256"],
                        "expected_language": "en",
                        "expected_source_version": ver,
                        "review_reference": f"DISP-{ver}",
                    },
                ).status_code
                == 201
            )
            if ver == 1:
                assert (
                    tc.post(
                        "/api/v1/admin/knowledge/sources/sup-src/1/publish",
                        headers=hdr,
                        json={"publication_review": "PUB-1", "expected_manifest_sha256": d},
                    ).status_code
                    == 200
                )

        # v2 readiness warns about active predecessor v1 and its 1 active display approval.
        v2_detail = tc.get("/api/v1/admin/knowledge/sources/sup-src/2", headers=hdr).json()
        assert v2_detail["readiness"]["active_predecessor_version"] == 1
        assert v2_detail["readiness"]["active_predecessor_approval_count"] == 1
        d2 = v2_detail["manifest_sha256"]

        pub2 = tc.post(
            "/api/v1/admin/knowledge/sources/sup-src/2/publish",
            headers=hdr,
            json={"publication_review": "PUB-2", "expected_manifest_sha256": d2},
        )
        assert pub2.status_code == 200
        assert pub2.json()["enabled"] is True

        v1_after = db_session.get(KnowledgeSource, ("sup-src", 1))
        assert v1_after is not None and v1_after.enabled is False
        sup_app = db_session.scalar(
            select(KnowledgeDisplayApproval).where(
                KnowledgeDisplayApproval.source_id == "sup-src",
                KnowledgeDisplayApproval.source_version == 1,
            )
        )
        assert sup_app is not None and sup_app.status == "superseded"


def test_malformed_editorial_url_does_not_block_runtime_startup(
    db_session: Session,
    test_clock: FrozenClock,
    test_settings: Settings,
    user_factory: Any,
) -> None:
    admin = user_factory(email="ed-malformed-admin@example.com", role=UserRole.ADMIN)
    bad_settings = Settings(
        ENVIRONMENT=test_settings.ENVIRONMENT,
        JWT_SECRET=test_settings.JWT_SECRET,
        DATABASE_URL=test_settings.DATABASE_URL,
        KUNDALI_EDITORIAL_DATABASE_URL="postgresql://ed:sec\x16ret@secret.neon.invalid/neondb",
        ENCRYPTION_KEY=test_settings.ENCRYPTION_KEY,
        CORS_ALLOWED_ORIGINS=test_settings.CORS_ALLOWED_ORIGINS,
    )
    app = create_app(settings=bad_settings)
    limiter = InMemoryRateLimiter(clock=test_clock)
    app.dependency_overrides[get_db] = lambda: db_session
    app.dependency_overrides[get_clock] = lambda: test_clock
    app.dependency_overrides[get_settings] = lambda: bad_settings
    app.dependency_overrides[get_rate_limiter] = lambda: limiter

    with TestClient(app, base_url="http://localhost:3000") as tc:
        assert tc.get("/health").status_code == 200
        hdr = _auth_header(admin, bad_settings)
        assert tc.get("/api/v1/me", headers=hdr).status_code == 200
        ed = tc.get("/api/v1/admin/knowledge/sources", headers=hdr)
        assert ed.status_code == 503
        assert ed.json()["detail"]["code"] == "editorial_unavailable"
        assert "sec\x16ret" not in ed.text
        assert "secret.neon.invalid" not in ed.text


def test_editorial_session_rolls_back_and_closes_even_when_rollback_raises(
    db_session: Session,
    test_clock: FrozenClock,
    test_settings: Settings,
    user_factory: Any,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    from sqlalchemy.exc import OperationalError

    import app.core.dependencies as deps_mod

    admin = user_factory(email="ed-rollback-admin@example.com", role=UserRole.ADMIN)
    events: list[str] = []

    class BrokenSession:
        def scalar(self, *_args: Any, **_kwargs: Any) -> Any:
            raise OperationalError("SELECT 1", {}, RuntimeError("secret-host-dropped"))

        def rollback(self) -> None:
            events.append("rollback")
            raise OperationalError("ROLLBACK", {}, RuntimeError("rollback-failed"))

        def close(self) -> None:
            events.append("close")

    monkeypatch.setattr(
        deps_mod,
        "get_editorial_session_factory",
        lambda _settings=None: BrokenSession,
    )
    app = create_app(settings=test_settings)
    limiter = InMemoryRateLimiter(clock=test_clock)
    app.dependency_overrides[get_db] = lambda: db_session
    app.dependency_overrides[get_clock] = lambda: test_clock
    app.dependency_overrides[get_settings] = lambda: test_settings
    app.dependency_overrides[get_rate_limiter] = lambda: limiter

    with TestClient(app, base_url="http://localhost:3000") as tc:
        hdr = _auth_header(admin, test_settings)
        res = tc.get("/api/v1/admin/knowledge/sources", headers=hdr)
        assert res.status_code == 503
        assert res.json()["detail"]["code"] == "editorial_unavailable"
        assert "secret-host-dropped" not in res.text
        assert "rollback-failed" not in res.text
    assert events == ["rollback", "close"]


def test_publish_requires_display_approval_atomically_inside_service(
    db_session: Session,
    test_clock: FrozenClock,
    user_factory: Any,
) -> None:
    from app.knowledge.ingestion import parse_manifest
    from app.services.knowledge_publication_service import (
        KnowledgeNoUsablePassagesError,
        approve_chunk_editorial,
        clear_source_rights,
        ingest_draft_manifest,
        publish_source_release,
    )

    admin = user_factory(email="ed-atomic-admin@example.com", role=UserRole.ADMIN)
    manifest = parse_manifest(_manifest_json("atomic-pub-src", version=1).encode("utf-8"))
    ingest_draft_manifest(db_session, manifest=manifest, actor_id=admin.id, allow_test=False)
    clear_source_rights(
        db_session,
        source_id="atomic-pub-src",
        version=1,
        actor_id=admin.id,
        review_reference="CLR-ATOMIC",
        clock=test_clock,
    )
    approve_chunk_editorial(
        db_session,
        citation_id="atomic-pub-src@1/moon-general@1",
        actor_id=admin.id,
        review_reference="ED-ATOMIC",
        clock=test_clock,
    )

    with pytest.raises(KnowledgeNoUsablePassagesError):
        publish_source_release(
            db_session,
            source_id="atomic-pub-src",
            version=1,
            actor_id=admin.id,
            publication_review="PUB-ATOMIC",
            clock=test_clock,
            require_display_approval=True,
        )
    row = db_session.get(KnowledgeSource, ("atomic-pub-src", 1))
    assert row is not None and row.enabled is False


def test_editorial_withdrawal_locks_version_and_allows_rights_escalation(
    db_session: Session,
    test_clock: FrozenClock,
    test_settings: Settings,
    user_factory: Any,
) -> None:
    admin = user_factory(email="ed-wd-admin@example.com", role=UserRole.ADMIN)
    app = create_app(settings=test_settings)
    limiter = InMemoryRateLimiter(clock=test_clock)
    app.dependency_overrides[get_db] = lambda: db_session
    app.dependency_overrides[get_editorial_db] = lambda: db_session
    app.dependency_overrides[get_clock] = lambda: test_clock
    app.dependency_overrides[get_settings] = lambda: test_settings
    app.dependency_overrides[get_rate_limiter] = lambda: limiter
    hdr = _auth_header(admin, test_settings)

    with TestClient(app, base_url="http://localhost:3000") as tc:
        m_json = _manifest_json("ed-wd-src", version=1)
        val = tc.post(
            "/api/v1/admin/knowledge/manifests/validate",
            headers=hdr,
            json={"manifest_json": m_json},
        )
        d = val.json()["manifest_sha256"]
        assert (
            tc.post(
                "/api/v1/admin/knowledge/manifests/import",
                headers=hdr,
                json={"manifest_json": m_json, "expected_manifest_sha256": d},
            ).status_code
            == 201
        )
        assert (
            tc.post(
                "/api/v1/admin/knowledge/sources/ed-wd-src/1/rights/clear",
                headers=hdr,
                json={"review_reference": "CLR-WD-1", "expected_manifest_sha256": d},
            ).status_code
            == 200
        )
        chunk = tc.get(
            "/api/v1/admin/knowledge/sources/ed-wd-src/1/chunks/moon-general", headers=hdr
        ).json()
        assert (
            tc.post(
                "/api/v1/admin/knowledge/sources/ed-wd-src/1/chunks/moon-general/editorial/approve",
                headers=hdr,
                json={
                    "citation_id": chunk["citation_id"],
                    "expected_content_sha256": chunk["content_sha256"],
                    "review_reference": "ED-WD-1",
                },
            ).status_code
            == 200
        )
        assert (
            tc.post(
                "/api/v1/admin/knowledge/sources/ed-wd-src/1/chunks/moon-general/display/approve",
                headers=hdr,
                json={
                    "citation_id": chunk["citation_id"],
                    "expected_content_sha256": chunk["content_sha256"],
                    "expected_language": "en",
                    "expected_source_version": 1,
                    "review_reference": "DISP-WD-1",
                },
            ).status_code
            == 201
        )
        assert (
            tc.post(
                "/api/v1/admin/knowledge/sources/ed-wd-src/1/publish",
                headers=hdr,
                json={"publication_review": "PUB-WD-1", "expected_manifest_sha256": d},
            ).status_code
            == 200
        )

        # Ordinary editorial withdrawal disables version and locks it against re-approval/republish.
        ed_wd = tc.post(
            "/api/v1/admin/knowledge/sources/ed-wd-src/1/withdraw",
            headers=hdr,
            json={
                "reason": "Editorial revision required",
                "rights_withdrawn": False,
                "expected_manifest_sha256": d,
            },
        )
        assert ed_wd.status_code == 200
        assert ed_wd.json()["rights_withdrawn"] is False
        assert ed_wd.json()["source"]["rights_clearance_status"] == "cleared"
        assert ed_wd.json()["source"]["withdrawn_at"] is not None
        assert ed_wd.json()["source"]["readiness"]["can_publish_lifecycle"] is False
        assert ed_wd.json()["source"]["readiness"]["active_predecessor_version"] is None

        # Cannot re-clear, re-approve editorial, re-approve display, or republish withdrawn v1.
        assert (
            tc.post(
                "/api/v1/admin/knowledge/sources/ed-wd-src/1/rights/clear",
                headers=hdr,
                json={"review_reference": "CLR-AGAIN", "expected_manifest_sha256": d},
            ).status_code
            == 409
        )
        assert (
            tc.post(
                "/api/v1/admin/knowledge/sources/ed-wd-src/1/chunks/moon-general/editorial/approve",
                headers=hdr,
                json={
                    "citation_id": chunk["citation_id"],
                    "expected_content_sha256": chunk["content_sha256"],
                    "review_reference": "ED-AGAIN",
                },
            ).status_code
            == 409
        )
        assert (
            tc.post(
                "/api/v1/admin/knowledge/sources/ed-wd-src/1/chunks/moon-general/display/approve",
                headers=hdr,
                json={
                    "citation_id": chunk["citation_id"],
                    "expected_content_sha256": chunk["content_sha256"],
                    "expected_language": "en",
                    "expected_source_version": 1,
                    "review_reference": "DISP-AGAIN",
                },
            ).status_code
            == 409
        )
        assert (
            tc.post(
                "/api/v1/admin/knowledge/sources/ed-wd-src/1/publish",
                headers=hdr,
                json={"publication_review": "PUB-AGAIN", "expected_manifest_sha256": d},
            ).status_code
            == 409
        )

        # Escalating from ordinary editorial withdrawal to permanent rights withdrawal succeeds.
        rights_wd = tc.post(
            "/api/v1/admin/knowledge/sources/ed-wd-src/1/withdraw",
            headers=hdr,
            json={
                "reason": "Escalated after rights claim",
                "rights_withdrawn": True,
                "expected_manifest_sha256": d,
            },
        )
        assert rights_wd.status_code == 200
        assert rights_wd.json()["rights_withdrawn"] is True
        assert rights_wd.json()["source"]["rights_clearance_status"] == "withdrawn"
        assert rights_wd.json()["source"]["rights_status"] == "excluded"
