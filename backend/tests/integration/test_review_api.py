"""Focused HTTP integration tests for the astrologer review API endpoints."""

from __future__ import annotations

import json
import uuid
from typing import Any

from fastapi.testclient import TestClient

from app.core.permissions import UserRole
from app.db.models import AstrologerStatus
from app.services.chat_service import get_chat_passage_approvals


def _auth_headers(client: TestClient, email: str) -> dict[str, str]:
    resp = client.post(
        "/api/v1/auth/login",
        json={"email": email, "password": "TestPassword2026!"},
    )
    assert resp.status_code == 200
    return {"Authorization": f"Bearer {resp.json()['access_token']}"}


def _create_profile_and_snapshot(
    client: TestClient,
    headers: dict[str, str],
) -> tuple[str, str, dict[str, Any]]:
    prof_resp = client.post(
        "/api/v1/profiles",
        headers=headers,
        json={
            "label": "Synthetic API Review Subject",
            "input_calendar": "AD",
            "entered_date": "2001-03-21",
            "time_certainty": "exact",
            "time_local": "09:30:00",
            "place_name": "Synthetic API Station",
            "latitude": 27.7,
            "longitude": 85.3,
            "timezone": "Asia/Kathmandu",
        },
    )
    assert prof_resp.status_code == 201
    profile_id = prof_resp.json()["id"]

    chart_resp = client.post(
        f"/api/v1/profiles/{profile_id}/chart",
        headers=headers,
        json={},
    )
    assert chart_resp.status_code == 200
    location = chart_resp.headers["location"]
    snapshot_id = location.rstrip("/").split("/")[-1]
    facts = chart_resp.json()["chart"]["facts"]
    moon = next(f for f in facts if f["id"] == "f_moon")
    claim = {
        "kind": "chart_fact",
        "fact_id": "f_moon",
        "target": {
            "topic": "planet_in_house",
            "planet": "Moon",
            "house": moon["house"],
        },
        "certainty": "exact",
    }
    return profile_id, snapshot_id, claim


def test_review_api_end_to_end_lifecycle_and_privacy(
    client: TestClient,
    user_factory: Any,
    db_session: Any,
) -> None:
    owner = user_factory(email="api-owner@example.com")
    astro_one = user_factory(
        email="api-astro1@example.com",
        role=UserRole.ASTROLOGER,
        astrologer_status=AstrologerStatus.APPROVED,
    )
    astro_two = user_factory(
        email="api-astro2@example.com",
        role=UserRole.ASTROLOGER,
        astrologer_status=AstrologerStatus.APPROVED,
    )
    user_factory(email="api-admin@example.com", role=UserRole.ADMIN)

    owner_headers = _auth_headers(client, "api-owner@example.com")
    astro1_headers = _auth_headers(client, "api-astro1@example.com")
    astro2_headers = _auth_headers(client, "api-astro2@example.com")
    admin_headers = _auth_headers(client, "api-admin@example.com")

    profile_id, snapshot_id, claim = _create_profile_and_snapshot(client, owner_headers)

    # 1. User submits review with explicit consent.
    sub_resp = client.post(
        "/api/v1/reviews",
        headers=owner_headers,
        json={
            "consent_granted": True,
            "submission_reason": "user_requested",
            "language": "en",
            "snapshot_id": snapshot_id,
            "claim": claim,
        },
    )
    assert sub_resp.status_code == 201
    assert sub_resp.headers.get("cache-control") == "no-store"
    created = sub_resp.json()
    review_id = created["review_id"]
    assert sub_resp.headers.get("location") == f"/api/v1/reviews/{review_id}"
    assert created["status"] == "submitted"

    # Submitter lists and retrieves own review.
    list_resp = client.get("/api/v1/reviews", headers=owner_headers)
    assert list_resp.status_code == 200
    assert list_resp.headers.get("cache-control") == "no-store"
    assert list_resp.json()["total"] == 1

    get_resp = client.get(f"/api/v1/reviews/{review_id}", headers=owner_headers)
    assert get_resp.status_code == 200
    assert get_resp.headers.get("cache-control") == "no-store"
    assert get_resp.json()["review_id"] == review_id

    # 2. Approved astrologer views queue summary (no evidence, no account/snapshot UUIDs).
    q_resp = client.get("/api/v1/review/queue", headers=astro1_headers)
    assert q_resp.status_code == 200
    assert q_resp.headers.get("cache-control") == "no-store"
    assert q_resp.json()["total"] == 1
    q_text = json.dumps(q_resp.json())
    for forbidden in (
        str(owner.id),
        str(astro_one.id),
        profile_id,
        snapshot_id,
        "api-owner@example.com",
        "Synthetic API Review Subject",
        "2001-03-21",
        "09:30",
        "Synthetic API Station",
    ):
        assert forbidden not in q_text

    # Unassigned astrologer receives uniform 404 prior to claiming.
    unassigned_detail = client.get(f"/api/v1/review/{review_id}", headers=astro1_headers)
    assert unassigned_detail.status_code == 404
    assert unassigned_detail.json() == {"detail": "Item not found"}
    assert unassigned_detail.headers.get("cache-control") == "no-store"

    # 3. Claim -> release -> re-claim -> admin inspect & release -> second astrologer decides.
    claim1 = client.post(f"/api/v1/review/{review_id}/claim", headers=astro1_headers)
    assert claim1.status_code == 200
    assert claim1.headers.get("cache-control") == "no-store"
    detail1 = claim1.json()
    assert detail1["status"] == "assigned"
    assert detail1["evidence_available"] is True
    detail_text = json.dumps(detail1)
    for forbidden in (
        str(owner.id),
        str(astro_one.id),
        profile_id,
        snapshot_id,
        "api-owner@example.com",
        "Synthetic API Review Subject",
        "2001-03-21",
        "julian_day",
        "datetime_utc",
        "longitude",
        "degree",
        "speed",
    ):
        assert forbidden not in detail_text

    rel1 = client.post(f"/api/v1/review/{review_id}/release", headers=astro1_headers)
    assert rel1.status_code == 200
    assert rel1.json()["status"] == "submitted"

    reclaim = client.post(f"/api/v1/review/{review_id}/claim", headers=astro1_headers)
    assert reclaim.status_code == 200
    admin_list = client.get("/api/v1/admin/reviews", headers=admin_headers)
    assert admin_list.status_code == 200 and admin_list.json()["total"] == 1
    admin_detail = client.get(f"/api/v1/admin/reviews/{review_id}", headers=admin_headers)
    assert admin_detail.status_code == 200
    assert admin_detail.headers.get("cache-control") == "no-store"

    admin_rel = client.post(
        f"/api/v1/admin/reviews/{review_id}/release",
        headers=admin_headers,
    )
    assert admin_rel.status_code == 200 and admin_rel.json()["status"] == "submitted"

    claim2 = client.post(f"/api/v1/review/{review_id}/claim", headers=astro2_headers)
    assert claim2.status_code == 200
    digest = claim2.json()["evidence_sha256"]

    decide = client.post(
        f"/api/v1/review/{review_id}/decide",
        headers=astro2_headers,
        json={
            "decision": "correction_requested",
            "expected_evidence_sha256": digest,
            "reason_code": "conditional_framing_needed",
            "reviewer_note": "Clarify traditional whole-sign context.",
            "proposed_text": "In traditional Jyotish, this placement invites calm reflection.",
        },
    )
    assert decide.status_code == 200
    assert decide.headers.get("cache-control") == "no-store"
    assert decide.json()["status"] == "correction_requested"
    assert decide.json()["decision"]["decided_by_viewer"] is True

    # Conflicting second decision by the historical decider returns 409 Conflict;
    # another approved astrologer probing claim/release/decide on a foreign decided item gets 404.
    dup_decide = client.post(
        f"/api/v1/review/{review_id}/decide",
        headers=astro2_headers,
        json={
            "decision": "verified",
            "expected_evidence_sha256": digest,
        },
    )
    assert dup_decide.status_code == 409
    for foreign_path, body in (
        (f"/api/v1/review/{review_id}/claim", None),
        (f"/api/v1/review/{review_id}/release", None),
        (
            f"/api/v1/review/{review_id}/decide",
            {"decision": "verified", "expected_evidence_sha256": digest},
        ),
    ):
        probe = client.post(foreign_path, headers=astro1_headers, json=body)
        assert probe.status_code == 404
        assert probe.json() == {"detail": "Item not found"}

    # Submitter sees decision summary without reviewer account UUID; publication stays isolated.
    owner_after = client.get(f"/api/v1/reviews/{review_id}", headers=owner_headers).json()
    assert owner_after["decision"]["decision"] == "correction_requested"
    assert str(astro_two.id) not in json.dumps(owner_after)
    assert get_chat_passage_approvals(db_session) == frozenset()


def test_review_api_authorization_foreign_ownership_suspension_and_conflicts(
    client: TestClient,
    user_factory: Any,
) -> None:
    user_factory(email="auth-owner@example.com")
    user_factory(email="auth-other@example.com")
    user_factory(
        email="auth-pending@example.com",
        role=UserRole.USER,
        astrologer_status=AstrologerStatus.PENDING,
    )
    user_factory(
        email="auth-suspended@example.com",
        role=UserRole.ASTROLOGER,
        astrologer_status=AstrologerStatus.SUSPENDED,
    )
    astro1 = user_factory(
        email="auth-astro1@example.com",
        role=UserRole.ASTROLOGER,
        astrologer_status=AstrologerStatus.APPROVED,
    )
    user_factory(
        email="auth-astro2@example.com",
        role=UserRole.ASTROLOGER,
        astrologer_status=AstrologerStatus.APPROVED,
    )
    user_factory(email="auth-admin@example.com", role=UserRole.ADMIN)

    owner_h = _auth_headers(client, "auth-owner@example.com")
    other_h = _auth_headers(client, "auth-other@example.com")
    pending_h = _auth_headers(client, "auth-pending@example.com")
    suspended_h = _auth_headers(client, "auth-suspended@example.com")
    astro1_h = _auth_headers(client, "auth-astro1@example.com")
    astro2_h = _auth_headers(client, "auth-astro2@example.com")
    admin_h = _auth_headers(client, "auth-admin@example.com")

    _, snapshot_id, claim = _create_profile_and_snapshot(client, owner_h)

    # Unauthenticated -> 401.
    assert client.get("/api/v1/reviews").status_code == 401
    assert client.get("/api/v1/review/queue").status_code == 401

    # Foreign snapshot submission -> 404 (indistinguishable from nonexistent snapshot).
    foreign_sub = client.post(
        "/api/v1/reviews",
        headers=other_h,
        json={
            "consent_granted": True,
            "submission_reason": "user_requested",
            "snapshot_id": snapshot_id,
            "claim": claim,
        },
    )
    assert foreign_sub.status_code == 404
    assert foreign_sub.json() == {"detail": "Item not found"}

    # Missing consent -> 422; unapproved citation -> 422.
    no_consent = client.post(
        "/api/v1/reviews",
        headers=owner_h,
        json={
            "consent_granted": False,
            "submission_reason": "user_requested",
            "snapshot_id": snapshot_id,
            "claim": claim,
        },
    )
    assert no_consent.status_code == 422
    unapproved_interp = client.post(
        "/api/v1/reviews",
        headers=owner_h,
        json={
            "consent_granted": True,
            "submission_reason": "user_requested",
            "snapshot_id": snapshot_id,
            "claim": {
                "kind": "interpretation",
                "basis": claim,
                "citation_id": "fake-source@1/fake-chunk@1",
            },
        },
    )
    assert unapproved_interp.status_code == 422

    # Oversized body -> 413 with no-store.
    huge_payload = '{"padding":"' + ("a" * 9000) + '"}'
    too_large = client.post(
        "/api/v1/reviews",
        headers={**owner_h, "Content-Type": "application/json"},
        content=huge_payload,
    )
    assert too_large.status_code == 413
    assert too_large.headers.get("cache-control") == "no-store"

    # Pagination bounds -> 422.
    assert client.get("/api/v1/reviews?limit=101", headers=owner_h).status_code == 422
    assert client.get("/api/v1/review/queue?limit=0", headers=astro1_h).status_code == 422

    # Valid submission.
    review_id = client.post(
        "/api/v1/reviews",
        headers=owner_h,
        json={
            "consent_granted": True,
            "submission_reason": "user_requested",
            "snapshot_id": snapshot_id,
            "claim": claim,
        },
    ).json()["review_id"]

    # Foreign user cannot read, cancel, or withdraw consent -> consistent 404.
    for method, path in (
        ("GET", f"/api/v1/reviews/{review_id}"),
        ("POST", f"/api/v1/reviews/{review_id}/cancel"),
        ("POST", f"/api/v1/reviews/{review_id}/withdraw-consent"),
    ):
        resp = client.request(method, path, headers=other_h)
        assert resp.status_code == 404
        assert resp.json() == {"detail": "Item not found"}

    # Missing, unassigned, self-submitted, foreign-assigned, and cancelled reviews all return
    # identical 404 responses on GET /api/v1/review/{review_id} for an approved astrologer.
    missing = uuid.uuid4()
    assert client.get(f"/api/v1/reviews/{missing}", headers=owner_h).status_code == 404
    assert client.get(f"/api/v1/admin/reviews/{missing}", headers=admin_h).status_code == 404

    for hidden_id in (missing, review_id):
        hidden_resp = client.get(f"/api/v1/review/{hidden_id}", headers=astro2_h)
        assert hidden_resp.status_code == 404
        assert hidden_resp.json() == {"detail": "Item not found"}
        assert hidden_resp.headers.get("cache-control") == "no-store"

    # Regular, pending, and suspended accounts still receive 403 for caller-level failures.
    for bad_h in (other_h, pending_h, suspended_h):
        assert client.get("/api/v1/review/queue", headers=bad_h).status_code == 403
        assert client.get(f"/api/v1/review/{review_id}", headers=bad_h).status_code == 403
        assert client.post(f"/api/v1/review/{review_id}/claim", headers=bad_h).status_code == 403
        assert client.get("/api/v1/admin/reviews", headers=bad_h).status_code == 403

    # Admin cannot claim or decide without astrologer credentials -> 403.
    assert client.post(f"/api/v1/review/{review_id}/claim", headers=admin_h).status_code == 403

    # Self-review: detail, claim, release, and decide all return uniform 404.
    _, self_snap, self_claim = _create_profile_and_snapshot(client, astro1_h)
    self_review_id = client.post(
        "/api/v1/reviews",
        headers=astro1_h,
        json={
            "consent_granted": True,
            "submission_reason": "user_requested",
            "snapshot_id": self_snap,
            "claim": self_claim,
        },
    ).json()["review_id"]
    for method, path, body in (
        ("GET", f"/api/v1/review/{self_review_id}", None),
        ("POST", f"/api/v1/review/{self_review_id}/claim", None),
        ("POST", f"/api/v1/review/{self_review_id}/release", None),
        (
            "POST",
            f"/api/v1/review/{self_review_id}/decide",
            {"decision": "verified", "expected_evidence_sha256": "0" * 64},
        ),
    ):
        resp = client.request(method, path, headers=astro1_h, json=body)
        assert resp.status_code == 404
        assert resp.json() == {"detail": "Item not found"}

    # astro1 claims review_id; astro2 gets 409 on duplicate claim (legitimate queue race)
    # and uniform 404 on detail, release, and decide (not authorised to access foreign assignment).
    claimed = client.post(f"/api/v1/review/{review_id}/claim", headers=astro1_h)
    assert claimed.status_code == 200
    digest = claimed.json()["evidence_sha256"]
    assert client.post(f"/api/v1/review/{review_id}/claim", headers=astro2_h).status_code == 409
    for method, path, body in (
        ("GET", f"/api/v1/review/{review_id}", None),
        ("POST", f"/api/v1/review/{review_id}/release", None),
        (
            "POST",
            f"/api/v1/review/{review_id}/decide",
            {"decision": "verified", "expected_evidence_sha256": digest},
        ),
    ):
        foreign_resp = client.request(method, path, headers=astro2_h, json=body)
        assert foreign_resp.status_code == 404
        assert foreign_resp.json() == {"detail": "Item not found"}

    # Suspension revokes the session and also denies review access after a fresh login.
    suspend_resp = client.post(
        f"/api/v1/admin/astrologers/{astro1.id}/suspend",
        headers=admin_h,
    )
    assert suspend_resp.status_code == 204
    stale_decide = client.post(
        f"/api/v1/review/{review_id}/decide",
        headers=astro1_h,
        json={"decision": "verified", "expected_evidence_sha256": digest},
    )
    assert stale_decide.status_code == 401
    suspended = _auth_headers(client, "auth-astro1@example.com")
    assert client.get("/api/v1/review/queue", headers=suspended).status_code == 403
    assert (
        client.post(
            f"/api/v1/review/{review_id}/decide",
            headers=suspended,
            json={"decision": "verified", "expected_evidence_sha256": digest},
        ).status_code
        == 403
    )
    after_suspend = client.get(f"/api/v1/reviews/{review_id}", headers=owner_h)
    assert after_suspend.json()["status"] == "submitted"


def test_review_api_cancellation_and_consent_withdrawal(
    client: TestClient,
    user_factory: Any,
) -> None:
    user_factory(email="cw-owner@example.com")
    user_factory(
        email="cw-astro@example.com",
        role=UserRole.ASTROLOGER,
        astrologer_status=AstrologerStatus.APPROVED,
    )
    user_factory(email="cw-admin@example.com", role=UserRole.ADMIN)

    owner_h = _auth_headers(client, "cw-owner@example.com")
    astro_h = _auth_headers(client, "cw-astro@example.com")
    admin_h = _auth_headers(client, "cw-admin@example.com")

    _, snapshot_id, claim = _create_profile_and_snapshot(client, owner_h)

    # 1. Cancel open assigned review -> 200, purged evidence, subsequent decide -> 409.
    r1 = client.post(
        "/api/v1/reviews",
        headers=owner_h,
        json={
            "consent_granted": True,
            "submission_reason": "user_flagged",
            "snapshot_id": snapshot_id,
            "claim": claim,
        },
    ).json()["review_id"]
    c1 = client.post(f"/api/v1/review/{r1}/claim", headers=astro_h).json()
    cancel_resp = client.post(f"/api/v1/reviews/{r1}/cancel", headers=owner_h)
    assert cancel_resp.status_code == 200
    assert cancel_resp.headers.get("cache-control") == "no-store"
    assert cancel_resp.json()["status"] == "cancelled"
    assert cancel_resp.json()["evidence_purged_at"] is not None
    assert cancel_resp.json()["snapshot_id"] is None

    # Cancelled reviews return uniform 404 across GET, claim, release, and decide
    # so cancelled review IDs never disclose existence or status to practitioners.
    for method, path, body in (
        ("GET", f"/api/v1/review/{r1}", None),
        ("POST", f"/api/v1/review/{r1}/claim", None),
        ("POST", f"/api/v1/review/{r1}/release", None),
        (
            "POST",
            f"/api/v1/review/{r1}/decide",
            {"decision": "verified", "expected_evidence_sha256": c1["evidence_sha256"]},
        ),
    ):
        cancelled_resp = client.request(method, path, headers=astro_h, json=body)
        assert cancelled_resp.status_code == 404
        assert cancelled_resp.json() == {"detail": "Item not found"}
        assert cancelled_resp.headers.get("cache-control") == "no-store"

    # A review cancelled before any astrologer claimed it (e.g. via owner cancel or profile delete)
    # also returns uniform 404 on claim instead of leaking 409.
    r_pre_cancel = client.post(
        "/api/v1/reviews",
        headers=owner_h,
        json={
            "consent_granted": True,
            "submission_reason": "user_requested",
            "snapshot_id": snapshot_id,
            "claim": claim,
        },
    ).json()["review_id"]
    assert client.post(f"/api/v1/reviews/{r_pre_cancel}/cancel", headers=owner_h).status_code == 200
    pre_cancel_claim = client.post(f"/api/v1/review/{r_pre_cancel}/claim", headers=astro_h)
    assert pre_cancel_claim.status_code == 404
    assert pre_cancel_claim.json() == {"detail": "Item not found"}
    assert pre_cancel_claim.headers.get("cache-control") == "no-store"

    # 2. Withdraw consent after decision -> preserves status, purges evidence, redacts notes.
    r2 = client.post(
        "/api/v1/reviews",
        headers=owner_h,
        json={
            "consent_granted": True,
            "submission_reason": "user_requested",
            "snapshot_id": snapshot_id,
            "claim": claim,
        },
    ).json()["review_id"]
    c2 = client.post(f"/api/v1/review/{r2}/claim", headers=astro_h).json()
    assert (
        client.post(
            f"/api/v1/review/{r2}/decide",
            headers=astro_h,
            json={
                "decision": "rejected",
                "expected_evidence_sha256": c2["evidence_sha256"],
                "reason_code": "wrong_rule",
                "reviewer_note": "Traditional rule mismatch.",
            },
        ).status_code
        == 200
    )

    withdraw = client.post(f"/api/v1/reviews/{r2}/withdraw-consent", headers=owner_h)
    assert withdraw.status_code == 200
    assert withdraw.headers.get("cache-control") == "no-store"
    w_body = withdraw.json()
    assert w_body["status"] == "rejected"
    assert w_body["consent_withdrawn_at"] is not None
    assert w_body["evidence_purged_at"] is not None
    assert w_body["decision"]["reviewer_note"] is None
    assert w_body["decision"]["notes_redacted_at"] is not None

    # Second withdrawal -> 409; historical decider and admin can inspect redacted summary.
    assert client.post(f"/api/v1/reviews/{r2}/withdraw-consent", headers=owner_h).status_code == 409
    hist_detail = client.get(f"/api/v1/review/{r2}", headers=astro_h)
    assert hist_detail.status_code == 200
    assert hist_detail.json()["decision"]["decided_by_viewer"] is True
    assert hist_detail.json()["evidence_available"] is False
    admin_check = client.get(f"/api/v1/admin/reviews/{r2}", headers=admin_h).json()
    assert admin_check["evidence_available"] is False
    assert admin_check["evidence"] is None


def test_review_queue_hides_cancelled_and_other_astrologers_decisions(
    client: TestClient,
    user_factory: Any,
) -> None:
    """Historical queue filtering discloses only caller decisions; admins see full history."""
    user_factory(email="hq-owner@example.com")
    user_factory(
        email="hq-astro1@example.com",
        role=UserRole.ASTROLOGER,
        astrologer_status=AstrologerStatus.APPROVED,
    )
    user_factory(
        email="hq-astro2@example.com",
        role=UserRole.ASTROLOGER,
        astrologer_status=AstrologerStatus.APPROVED,
    )
    user_factory(email="hq-admin@example.com", role=UserRole.ADMIN)

    owner_h = _auth_headers(client, "hq-owner@example.com")
    astro1_h = _auth_headers(client, "hq-astro1@example.com")
    astro2_h = _auth_headers(client, "hq-astro2@example.com")
    admin_h = _auth_headers(client, "hq-admin@example.com")

    _, snapshot_id, claim = _create_profile_and_snapshot(client, owner_h)

    def _submit() -> str:
        res = client.post(
            "/api/v1/reviews",
            headers=owner_h,
            json={
                "consent_granted": True,
                "submission_reason": "user_requested",
                "snapshot_id": snapshot_id,
                "claim": claim,
            },
        )
        assert res.status_code == 201
        return str(res.json()["review_id"])

    r_astro1 = _submit()
    r_astro2 = _submit()
    r_cancelled = _submit()

    c1 = client.post(f"/api/v1/review/{r_astro1}/claim", headers=astro1_h).json()
    assert (
        client.post(
            f"/api/v1/review/{r_astro1}/decide",
            headers=astro1_h,
            json={"decision": "verified", "expected_evidence_sha256": c1["evidence_sha256"]},
        ).status_code
        == 200
    )

    c2 = client.post(f"/api/v1/review/{r_astro2}/claim", headers=astro2_h).json()
    assert (
        client.post(
            f"/api/v1/review/{r_astro2}/decide",
            headers=astro2_h,
            json={
                "decision": "correction_requested",
                "expected_evidence_sha256": c2["evidence_sha256"],
                "reason_code": "conditional_framing_needed",
                "reviewer_note": "Add conditional framing.",
            },
        ).status_code
        == 200
    )

    assert client.post(f"/api/v1/reviews/{r_cancelled}/cancel", headers=owner_h).status_code == 200

    params = (
        ("status", "verified"),
        ("status", "correction_requested"),
        ("status", "rejected"),
        ("status", "cancelled"),
    )
    astro1_hist = client.get("/api/v1/review/queue", params=params, headers=astro1_h)
    assert astro1_hist.status_code == 200
    assert astro1_hist.json()["total"] == 1
    assert [row["review_id"] for row in astro1_hist.json()["items"]] == [r_astro1]

    admin_hist = client.get("/api/v1/admin/reviews", params=params, headers=admin_h)
    assert admin_hist.status_code == 200
    assert admin_hist.json()["total"] == 3
    assert {row["review_id"] for row in admin_hist.json()["items"]} == {
        r_astro1,
        r_astro2,
        r_cancelled,
    }
