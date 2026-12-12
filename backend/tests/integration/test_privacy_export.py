"""Owner portability, redaction and limit behavior through FastAPI."""

from typing import Any
from uuid import UUID

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.calc.ephemeris import CelestialBody
from app.calc.transits import TransitEventType
from app.core.clock import FrozenClock
from app.core.config import Settings
from app.db.models import (
    AlertNotification,
    AlertSubscription,
    AuditLog,
    BirthProfile,
    TransitEvent,
    User,
)
from app.db.models.review import (
    ReviewDecision,
    ReviewDecisionType,
    ReviewEvidenceScope,
    ReviewItem,
    ReviewStatus,
    ReviewSubmissionReason,
)
from app.services import privacy_export
from tests.session_fixture import session_access

EXPORT = "/api/v1/me/export"


def headers(user: User, settings: Settings) -> dict[str, str]:
    return {"Authorization": "Bearer " + session_access(user, settings)}


def profile(client: TestClient, auth: dict[str, str], label: str) -> str:
    response = client.post(
        "/api/v1/profiles",
        headers=auth,
        json={
            "label": label,
            "input_calendar": "AD",
            "entered_date": "2000-01-10",
            "time_certainty": "exact",
            "time_local": "12:00",
            "latitude": 27.7,
            "longitude": 85.3,
            "place_name": "Synthetic place",
            "timezone": "Asia/Kathmandu",
        },
    )
    assert response.status_code == 201
    return str(response.json()["id"])


def test_empty_export_and_authentication(
    client: TestClient, user_factory: Any, test_settings: Settings, db_session: Session
) -> None:
    unauthenticated = client.get(EXPORT)
    assert unauthenticated.status_code == 401
    assert unauthenticated.headers["Cache-Control"] == "no-store"
    for path in (EXPORT + "/",):
        assert client.get(path, follow_redirects=False).headers["Cache-Control"] == "no-store"
    inactive = user_factory(email="inactive-export@example.com", is_active=False)
    inactive.is_active = True
    inactive_headers = headers(inactive, test_settings)
    inactive.is_active = False
    db_session.commit()
    assert client.get(EXPORT, headers=inactive_headers).status_code == 401
    user = user_factory()
    response = client.get(EXPORT, headers=headers(user, test_settings))
    assert response.status_code == 200
    assert response.headers["Cache-Control"] == "no-store"
    assert response.headers["Content-Type"] == "application/json"
    assert (
        response.headers["Content-Disposition"]
        == 'attachment; filename="kundali-account-export.json"'
    )
    data = response.json()
    assert data["account"]["id"] == str(user.id) and data["schema_version"] == 1
    assert data["generated_at"] == "2026-01-01T12:00:00Z"
    assert data["astrologer_application"] is None
    assert set(data) == {
        "schema_version",
        "generated_at",
        "account",
        "astrologer_application",
        "birth_profiles",
        "chart_snapshots",
        "submitted_reviews",
        "authored_review_decisions",
        "transit_subscriptions",
        "transit_notifications",
        "conversations",
        "moderation_reports",
        "knowledge_contributions",
        "knowledge_contribution_revisions",
        "activity",
    }
    assert all(
        value == []
        for key, value in data.items()
        if key not in {"schema_version", "generated_at", "account", "astrologer_application"}
    )


def test_owner_data_and_shared_review_policy(
    client: TestClient,
    db_session: Session,
    user_factory: Any,
    test_settings: Settings,
    test_clock: FrozenClock,
) -> None:
    owner = user_factory(email="owner-export@example.com")
    peer = user_factory(email="private-peer-export@example.com")
    auth, peer_auth = headers(owner, test_settings), headers(peer, test_settings)
    own_id = profile(client, auth, "Owned test label")
    peer_profile = profile(client, peer_auth, "Private peer label")
    chart = client.post(f"/api/v1/profiles/{own_id}/chart", headers=auth, json={})
    assert chart.status_code == 200
    snapshot = chart.headers["Location"].rsplit("/", 1)[-1]
    subscriptions = []
    for credentials in (auth, peer_auth):
        res = client.post(
            "/api/v1/alerts/subscribe",
            headers=credentials,
            json={"opt_in": True, "event_type": "ingress", "bodies": ["moon"]},
        )
        assert res.status_code == 201
        subscriptions.append(UUID(res.json()["id"]))
    now = test_clock.now()
    event = TransitEvent(
        id="portable-event",
        event_type=TransitEventType.INGRESS,
        body=CelestialBody.MOON,
        at_utc=now,
        from_sign_index=0,
        to_sign_index=1,
        direction="direct",
        ayanamsha="lahiri",
        node_type="mean",
        ephemeris_source="swieph",
    )
    db_session.add(event)
    db_session.flush()
    db_session.add_all(
        [
            AlertNotification(
                subscription_id=s,
                event_id=event.id,
                created_at=now,
                read_at=now if index == 0 else None,
            )
            for index, s in enumerate(subscriptions)
        ]
    )

    reviews = []
    for index, submitter in enumerate((owner, owner, peer)):
        withdrawn = index == 1
        reviewer = peer if submitter is owner else owner
        item = ReviewItem(
            submitter_id=submitter.id,
            assigned_astrologer_id=reviewer.id,
            assigned_at=now,
            completed_at=now,
            consent_granted_at=now,
            language="en",
            evidence_scope=ReviewEvidenceScope.GENERAL,
            submission_reason=ReviewSubmissionReason.USER_REQUESTED,
            status=ReviewStatus.VERIFIED,
            evidence_schema_version=1,
            evidence_sha256="a" * 64,
            evidence_payload=None if withdrawn else {"private": "Internal evidence sentinel"},
            consent_withdrawn_at=now if withdrawn else None,
            evidence_purged_at=now if withdrawn else None,
        )
        db_session.add(item)
        db_session.flush()
        db_session.add(
            ReviewDecision(
                review_item_id=item.id,
                reviewer_id=reviewer.id,
                decision=ReviewDecisionType.VERIFIED,
                reviewer_note=("Visible note", "Withdrawn note", "Peer note")[index],
                evidence_schema_version=1,
                evidence_sha256="a" * 64,
                decided_at=now,
            )
        )
        reviews.append(str(item.id))
    db_session.add(
        AuditLog(
            actor_id=owner.id,
            action="profile:update",
            target_id=str(peer.id),
            ip="127.0.0.1",
            event_metadata={"secret": "audit metadata sentinel"},
        )
    )
    db_session.commit()

    response = client.get(EXPORT, headers=auth, params={"owner_id": str(peer.id)})
    assert response.status_code == 200, response.json()
    data = response.json()
    assert (
        len(data["birth_profiles"]) == 1
        and data["birth_profiles"][0]["label"] == "Owned test label"
    )
    assert data["birth_profiles"][0]["time_local"] == "12:00"
    assert data["chart_snapshots"][0]["snapshot_id"] == snapshot
    assert len(data["chart_snapshots"]) == 1
    assert [row["id"] for row in data["transit_subscriptions"]] == [str(subscriptions[0])]
    assert [row["subscription_id"] for row in data["transit_notifications"]] == [
        str(subscriptions[0])
    ]
    assert data["transit_notifications"][0]["read_at"] is not None
    submitted = {row["review_id"]: row for row in data["submitted_reviews"]}
    assert set(submitted) == set(reviews[:2])
    assert submitted[reviews[0]]["decision"]["reviewer_note"] == "Visible note"
    assert submitted[reviews[1]]["decision"]["reviewer_note"] is None
    assert len(data["authored_review_decisions"]) == 1
    assert all(set(row) == {"action", "created_at"} for row in data["activity"])
    for forbidden in (
        str(peer.id),
        peer.email,
        "Private peer label",
        "Peer note",
        "Withdrawn note",
        "Internal evidence sentinel",
        "audit metadata sentinel",
        "password_hash",
        "token_hash",
        "evidence_sha256",
        "fingerprint_key",
        test_settings.ENCRYPTION_KEY,
        test_settings.JWT_SECRET,
    ):
        assert forbidden not in response.text

    peer_chart = client.post(f"/api/v1/profiles/{peer_profile}/chart", headers=peer_auth, json={})
    assert peer_chart.status_code == 200
    foreign = UUID(peer_chart.headers["Location"].rsplit("/", 1)[-1])
    db_session.get_one(AlertSubscription, subscriptions[0]).snapshot_id = foreign
    db_session.commit()
    response = client.get(EXPORT, headers=auth)
    assert response.status_code == 500
    assert str(foreign) not in response.text


def test_export_limits_and_rate_control(
    client: TestClient, user_factory: Any, test_settings: Settings, monkeypatch: pytest.MonkeyPatch
) -> None:
    auth = headers(user_factory(), test_settings)
    profile(client, auth, "One profile")
    monkeypatch.setattr(privacy_export._Budget, "rows", 0)
    assert client.get(EXPORT, headers=auth).status_code == 413
    monkeypatch.setattr(privacy_export._Budget, "rows", 1000)
    monkeypatch.setattr(privacy_export, "MAX_EXPORT_BYTES", 1)
    assert client.get(EXPORT, headers=auth).status_code == 413
    result = client.get(EXPORT, headers=auth)
    assert result.status_code == 429 and int(result.headers["Retry-After"]) > 0
    assert result.headers["Cache-Control"] == "no-store"


def test_corrupt_profile_returns_generic_error(
    client: TestClient, user_factory: Any, test_settings: Settings, db_session: Session
) -> None:
    auth = headers(user_factory(), test_settings)
    profile(client, auth, "Private label")
    row = db_session.scalars(select(BirthProfile)).one()
    row.label_enc = b"private invalid ciphertext"
    db_session.commit()
    response = client.get(EXPORT, headers=auth)
    assert response.status_code == 500 and response.headers["Cache-Control"] == "no-store"
    assert response.json() == {"detail": "Unable to prepare account export"}
