"""Synthetic HTTP qualification shared with the isolated PostgreSQL driver."""

from typing import Any

from fastapi.testclient import TestClient

from app.api.v1.review_agreement import router
from app.core.permissions import UserRole
from app.db.models import AstrologerStatus
from tests.integration.test_review_api import _auth_headers, _create_profile_and_snapshot

API = "/api/v1"
SECOND = API + "/review/independent"
ADMIN = API + "/admin/reviews/independent"


def checked(response: Any, status: int) -> Any:
    assert response.status_code == status, (response.request.url.path, response.status_code, status)
    return response.json() if response.content else None


def reviewed(client: TestClient, auth: dict[str, dict[str, str]], language: str, *, allow=True):
    _, snapshot, claim = _create_profile_and_snapshot(client, auth["owner"])
    item = checked(
        client.post(
            API + "/reviews",
            headers=auth["owner"],
            json={
                "consent_granted": True,
                "submission_reason": "user_flagged",
                "language": language,
                "snapshot_id": snapshot,
                "claim": claim,
            },
        ),
        201,
    )
    review_id = item["review_id"]
    if allow:
        checked(
            client.post(
                f"{API}/reviews/{review_id}/independent-consent",
                headers=auth["owner"],
                json={"confirm": True},
            ),
            204,
        )
    for action, data in (
        ("claim", None),
        (
            "decide",
            {
                "decision": "verified",
                "expected_evidence_sha256": item["evidence_sha256"],
                "reviewer_note": "Synthetic first judgment",
            },
        ),
    ):
        checked(
            client.post(f"{API}/review/{review_id}/{action}", headers=auth["first"], json=data), 200
        )
    return review_id, item["evidence_sha256"]


def exercise(client: TestClient, auth: dict[str, dict[str, str]]) -> None:
    def request(method, path, actor, status=200, payload=None):
        return checked(client.request(method, path, headers=auth[actor], json=payload), status)

    single, _ = reviewed(client, auth, "en", allow=False)
    assert request("GET", SECOND + "/queue", "second") == []
    request("POST", f"{API}/reviews/{single}/independent-consent", "second", 404, {"confirm": True})
    request("POST", f"{API}/reviews/{single}/independent-consent", "owner", 422, {"confirm": 1})
    assert request("GET", ADMIN + "/metrics", "admin")[0]["agreement_rate"] is None
    request("GET", ADMIN + "/metrics", "second", 403)

    for language, decision in (("en", "verified"), ("ne", "rejected")):
        review, digest = reviewed(client, auth, language)
        assert request("GET", SECOND + "/queue", "first") == []
        (entry,) = request("GET", SECOND + "/queue", "second")
        assert set(entry) == {"id", "language", "assigned"} and entry["id"] != review
        path = f"{SECOND}/{entry['id']}"
        request("GET", f"{API}/review/{review}", "second", 404)
        request("POST", path + "/claim", "owner", 403)
        request("POST", path + "/claim", "first", 404)
        packet = request("POST", path + "/claim", "second")
        assert (
            set(packet) == {"evidence", "evidence_sha256"} and packet["evidence_sha256"] == digest
        )
        assert "Synthetic first judgment" not in str(packet)
        payload = {
            "decision": decision,
            "reason_code": "wrong_rule" if decision == "rejected" else None,
            "expected_evidence_sha256": digest,
        }
        request(
            "POST",
            path + "/decide",
            "second",
            422,
            {**payload, "expected_evidence_sha256": "0" * 64},
        )
        request("POST", path + "/decide", "second", 204, payload)
        request("POST", path + "/decide", "second", 409, payload)
        assert (
            request("GET", f"{API}/review/{review}", "first")["decision"]["decision"] == "verified"
        )
        if language == "ne":
            (issue,) = request("GET", ADMIN + "/disagreements", "admin")
            assert (issue["first"], issue["second"]) == ("verified", "rejected")
            assert request("GET", ADMIN + "/metrics", "admin")[1]["unresolved"] == 1
            request(
                "POST", f"{ADMIN}/{entry['id']}/resolve", "admin", 204, {"outcome": "inconclusive"}
            )
            request("POST", f"{ADMIN}/{entry['id']}/resolve", "admin", 409, {"outcome": "first"})

    en, ne = request("GET", ADMIN + "/metrics", "admin")
    assert (en["reviewed"], en["paired"], en["agreements"], en["agreement_rate"]) == (2, 1, 1, 1.0)
    assert (ne["reviewed"], ne["paired"], ne["disagreements"], ne["inconclusive"]) == (1, 1, 1, 1)
    assert request("GET", ADMIN + "/disagreements", "admin") == []

    withdrawn, digest = reviewed(client, auth, "en")
    (pending,) = request("GET", SECOND + "/queue", "second")
    path = f"{SECOND}/{pending['id']}"
    request("POST", path + "/claim", "second")
    request("POST", f"{API}/reviews/{withdrawn}/withdraw-consent", "owner")
    request("POST", path + "/claim", "second", 404)
    request(
        "POST",
        path + "/decide",
        "second",
        404,
        {"decision": "verified", "expected_evidence_sha256": digest},
    )
    assert request("GET", SECOND + "/queue", "second") == []


def test_paired_review_and_privacy(client: TestClient, user_factory: Any) -> None:
    for name, role in (
        ("owner", UserRole.USER),
        ("first", UserRole.ASTROLOGER),
        ("second", UserRole.ASTROLOGER),
        ("admin", UserRole.ADMIN),
    ):
        user_factory(
            email=f"paired-{name}@example.com",
            role=role,
            astrologer_status=AstrologerStatus.APPROVED if role == UserRole.ASTROLOGER else None,
        )
    auth = {
        name: _auth_headers(client, f"paired-{name}@example.com")
        for name in ("owner", "first", "second", "admin")
    }
    assert client.get(SECOND + "/queue", headers=auth["second"]).status_code == 404
    client.app.include_router(router, prefix=API)  # type: ignore[attr-defined]
    exercise(client, auth)
