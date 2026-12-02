"""Integration tests for admin management endpoints."""

import uuid
from datetime import timedelta
from typing import Any

from fastapi.testclient import TestClient
from sqlalchemy.orm import Session

from app.api.schemas.audit import AuditLogResponse
from app.core.config import Settings
from app.core.permissions import UserRole
from app.core.security import create_access_token
from app.db.models import AstrologerStatus
from app.services.audit_service import log_action, log_profile_action, log_review_action


def test_pre_promotion_access_token_cannot_gain_admin_access(
    client: TestClient, db_session: Session, test_settings: Settings, user_factory: Any
) -> None:
    user = user_factory()
    access = create_access_token(
        str(user.id), UserRole.USER, test_settings.JWT_SECRET, timedelta(minutes=5)
    )
    user.role = UserRole.ADMIN
    db_session.commit()
    response = client.get("/api/v1/admin/users", headers={"Authorization": f"Bearer {access}"})
    assert response.status_code == 401


def test_admin_user_management(client: TestClient, user_factory: Any) -> None:
    """Admin lists users, deactivates a user, and reactivates a user."""
    user_factory(email="admin@example.com", role=UserRole.ADMIN)
    user = user_factory(email="asha@example.com", role=UserRole.USER)

    # Login as admin
    login_resp = client.post(
        "/api/v1/auth/login",
        json={"email": "admin@example.com", "password": "TestPassword2026!"},
    )
    admin_token = login_resp.json()["access_token"]
    headers = {"Authorization": f"Bearer {admin_token}"}

    # List users
    list_resp = client.get("/api/v1/admin/users", headers=headers)
    assert list_resp.status_code == 200
    assert list_resp.json()["total"] >= 2

    # Deactivate user
    deact_resp = client.post(f"/api/v1/admin/users/{user.id}/deactivate", headers=headers)
    assert deact_resp.status_code == 204

    # Reactivate user
    react_resp = client.post(f"/api/v1/admin/users/{user.id}/reactivate", headers=headers)
    assert react_resp.status_code == 204


def test_admin_astrologer_credentialing(client: TestClient, user_factory: Any) -> None:
    """Admin lists astrologers, approves application, and suspends astrologer."""
    user_factory(email="admin@example.com", role=UserRole.ADMIN)
    astro = user_factory(
        email="astro@example.com",
        role=UserRole.USER,
        astrologer_status=AstrologerStatus.PENDING,
    )

    login_resp = client.post(
        "/api/v1/auth/login",
        json={"email": "admin@example.com", "password": "TestPassword2026!"},
    )
    admin_token = login_resp.json()["access_token"]
    headers = {"Authorization": f"Bearer {admin_token}"}

    # List pending astrologers
    list_resp = client.get("/api/v1/admin/astrologers?status=pending", headers=headers)
    assert list_resp.status_code == 200
    assert list_resp.json()["total"] == 1

    # Approve astrologer
    appr_resp = client.post(f"/api/v1/admin/astrologers/{astro.id}/approve", headers=headers)
    assert appr_resp.status_code == 204

    # Suspend astrologer
    susp_resp = client.post(f"/api/v1/admin/astrologers/{astro.id}/suspend", headers=headers)
    assert susp_resp.status_code == 204


def test_admin_audit_logs(
    client: TestClient, db_session: Session, user_factory: Any
) -> None:
    """Admin fetches paginated persisted audit logs with empty and populated metadata."""
    admin = user_factory(email="admin@example.com", role=UserRole.ADMIN)
    profile_id = uuid.uuid4()
    review_id = uuid.uuid4()

    empty_log = log_action(
        db_session,
        action="admin:check",
        actor_id=admin.id,
        target_type="user",
        target_id=str(admin.id),
        metadata={},
    )
    profile_log = log_profile_action(
        db_session,
        action="profile:update",
        actor_id=admin.id,
        profile_id=profile_id,
        metadata={
            "input_calendar": "AD",
            "changed_fields": ["label"],
            "birth_date": "1990-01-01",
            "email": "private@example.com",
        },
    )
    review_log = log_review_action(
        db_session,
        action="review:submit",
        actor_id=admin.id,
        review_id=review_id,
        metadata={
            "submission_reason": "user_requested",
            "evidence_scope": "chart",
            "language": "en",
            "evidence_payload": "SECRET-PAYLOAD",
            "reviewer_note": "PRIVATE-NOTE",
        },
    )
    db_session.commit()

    # Validate ORM instances directly so SQLAlchemy Base.metadata is never read.
    for orm_log, expected_meta in (
        (empty_log, {}),
        (profile_log, {"input_calendar": "AD", "changed_fields": ["label"]}),
        (
            review_log,
            {
                "submission_reason": "user_requested",
                "evidence_scope": "chart",
                "language": "en",
            },
        ),
    ):
        validated = AuditLogResponse.model_validate(orm_log)
        assert validated.event_metadata == expected_meta
        dumped = validated.model_dump(by_alias=True)
        assert dumped["metadata"] == expected_meta
        assert "event_metadata" not in dumped

    login_resp = client.post(
        "/api/v1/auth/login",
        json={"email": "admin@example.com", "password": "TestPassword2026!"},
    )
    admin_token = login_resp.json()["access_token"]
    headers = {"Authorization": f"Bearer {admin_token}"}

    audit_resp = client.get("/api/v1/admin/audit?limit=10&offset=0", headers=headers)
    assert audit_resp.status_code == 200
    data = audit_resp.json()
    assert data["total"] == 3
    assert len(data["items"]) == 3

    by_action = {item["action"]: item for item in data["items"]}
    assert by_action["admin:check"]["metadata"] == {}
    assert by_action["profile:update"]["metadata"] == {
        "input_calendar": "AD",
        "changed_fields": ["label"],
    }
    assert by_action["review:submit"]["metadata"] == {
        "submission_reason": "user_requested",
        "evidence_scope": "chart",
        "language": "en",
    }
    for item in data["items"]:
        assert "metadata" in item
        assert "event_metadata" not in item

    serialized = audit_resp.text
    for forbidden in (
        "birth_date",
        "1990-01-01",
        "private@example.com",
        "evidence_payload",
        "SECRET-PAYLOAD",
        "reviewer_note",
        "PRIVATE-NOTE",
    ):
        assert forbidden not in serialized


def test_admin_audit_logs_denies_unauthorised_callers(
    client: TestClient, db_session: Session, user_factory: Any
) -> None:
    """Unauthenticated, standard user, and approved astrologer callers are denied."""
    user = user_factory(email="member@example.com", role=UserRole.USER)
    astro = user_factory(
        email="approved-astro@example.com",
        role=UserRole.ASTROLOGER,
        astrologer_status=AstrologerStatus.APPROVED,
    )
    log_action(
        db_session,
        action="admin:check",
        actor_id=user.id,
        target_type="user",
        target_id=str(user.id),
        metadata={"note": "visible-only-to-admin"},
    )
    db_session.commit()

    assert client.get("/api/v1/admin/audit").status_code == 401

    for account in (user, astro):
        login_resp = client.post(
            "/api/v1/auth/login",
            json={"email": account.email, "password": "TestPassword2026!"},
        )
        token = login_resp.json()["access_token"]
        resp = client.get(
            "/api/v1/admin/audit",
            headers={"Authorization": f"Bearer {token}"},
        )
        assert resp.status_code == 403
        assert "visible-only-to-admin" not in resp.text
