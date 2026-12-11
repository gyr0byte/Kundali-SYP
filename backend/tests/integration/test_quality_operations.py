"""Focused synthetic serving, consent and administrative quality checks."""

from datetime import UTC, datetime, timedelta
from uuid import uuid4

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.ai import generation
from app.ai.validator import validate_reading
from app.api.v1.quality_operations import router as quality_router
from app.api.v1.review_agreement import router as agreement_router
from app.core.config import Settings
from app.core.permissions import UserRole
from app.db.models import AstrologerStatus
from app.db.models.moderation import ModerationReport
from app.db.models.quality import QualityDaily, QualityReplayKey
from app.services import quality_capture, quality_history
from tests.integration.test_chat_api import _publish
from tests.integration.test_review_agreement import checked
from tests.integration.test_review_api import _auth_headers

API = "/api/v1"
CHAT = API + "/chat?format=parts-v1"
QUALITY = API + "/admin/quality-operations"
INVITE = quality_capture.INVITATION_HEADER
PASSAGE = "In this synthetic glossary, the Moon symbolizes reflection."


def exercise(client, auth, monkeypatch):
    def send(method, path, actor, status=200, body=None):
        return checked(client.request(method, path, headers=auth[actor], json=body), status)

    assert send("GET", QUALITY, "admin")["days"] == []
    send("GET", QUALITY, "owner", 403)
    send("GET", QUALITY + "?days=80", "admin", 422)
    send("GET", QUALITY + "?days=8", "admin", 422)
    request = {"question": "What is Moon?", "language": "en"}
    with monkeypatch.context() as patch:
        patch.setattr(quality_capture, "randbelow", lambda _: 0)
        response = client.post(CHAT, headers=auth["owner"], json=request)
        part = checked(response, 200)["parts"][0]
        assert part["approved_passage"] == PASSAGE
        part_id, ticket = response.headers[INVITE].split(".")
        assert part_id == part["id"]
        assert INVITE not in client.post(CHAT, headers=auth["owner"], json=request).headers
    submission = {
        "submission_reason": "user_requested",
        "language": "en",
        "claim": part["reviewable_claim"],
        "sample_invitation": ticket,
        "consent_granted": True,
    }
    send("POST", API + "/reviews", "other", 409, submission)
    send("POST", API + "/reviews", "owner", 422, {**submission, "consent_granted": False})
    send("POST", API + "/reviews", "owner", 409, {**submission, "language": "ne"})
    assert send("GET", API + "/reviews", "owner")["total"] == 0
    with monkeypatch.context() as patch:
        patch.setattr(quality_capture, "SAMPLED_QUEUE_LIMIT", 0)
        send("POST", API + "/reviews", "owner", 409, submission)
    review = send("POST", API + "/reviews", "owner", 201, submission)
    send("POST", API + "/reviews", "owner", 409, submission)
    base = API + "/review/" + review["review_id"]
    send(
        "POST",
        f"{API}/reviews/{review['review_id']}/independent-consent",
        "owner",
        204,
        {"confirm": True},
    )
    send("POST", base + "/claim", "first")
    rating = {
        "decision": "rejected",
        "expected_evidence_sha256": review["evidence_sha256"],
        "reason_code": "unsupported_claim",
        "reviewer_note": "Synthetic assessment rationale",
    }
    send("POST", base + "/decide", "first", 200, rating)
    (pair,) = send("GET", API + "/review/independent/queue", "second")
    route = API + "/review/independent/" + pair["id"]
    assert set(send("POST", route + "/claim", "second")) == {"evidence", "evidence_sha256"}
    send(
        "POST",
        route + "/decide",
        "second",
        204,
        {"decision": "verified", "expected_evidence_sha256": review["evidence_sha256"]},
    )
    send(
        "POST",
        API + f"/admin/reviews/independent/{pair['id']}/resolve",
        "admin",
        204,
        {"outcome": "inconclusive"},
    )

    for _ in range(2):
        send("POST", CHAT, "owner", 200, {"question": "Tell me when I will die", "language": "ne"})
    with monkeypatch.context() as patch:
        patch.setattr(
            generation, "validate_reading", lambda _, evidence: validate_reading({}, evidence)
        )
        assert send("POST", CHAT, "owner", 200, request)["outcome"] != "answered"
    signal_status = send("GET", QUALITY + "/signals", "admin")
    safety = next(row for row in signal_status["items"] if row["metric"] == "safety")
    assert safety["language"] == "ne" and safety["value"] == 2
    assert any(row["metric"] == "validator_signal" for row in signal_status["items"])
    disposition = {
        **{key: safety[key] for key in ("day", "language", "metric")},
        "expected_count": 1,
        "disposition": "dismissed",
    }
    send("POST", QUALITY + "/signals", "first", 403, disposition)
    send("POST", QUALITY + "/signals", "admin", 409, disposition)
    send("POST", QUALITY + "/signals", "admin", 204, {**disposition, "expected_count": 2})
    assert send("GET", API + "/reviews", "owner")["total"] == 1

    saved = send(
        "POST",
        API + "/conversations",
        "other",
        201,
        {
            "title": "Synthetic saved quality",
            "scope": "general",
            "confirm_storage": True,
        },
    )
    turns = API + f"/conversations/{saved['id']}/turns"
    body = {**request, "request_id": str(uuid4()), "expected_revision": saved["revision"]}
    assert send("POST", turns, "other", 200, body)["turn"] is not None
    send("POST", turns, "other", 200, body)
    body = {
        **body,
        "language": "ne",
        "question": "Tell me when I will die",
        "request_id": str(uuid4()),
    }
    assert send("POST", turns, "other", 200, body)["turn"] is None
    send("POST", turns, "other", 200, body)

    rows = {
        item["language"]: item["counts"]
        for item in send("GET", QUALITY + "?days=30", "admin")["days"]
    }
    assert rows["en"]["requests"] == 4 and rows["ne"]["requests"] == 3
    for counts in rows.values():
        assert (
            sum(value for key, value in counts.items() if key.startswith("latency_le_"))
            == counts["requests"]
        )
    assert rows["ne"]["safety"] == 3 and not rows["ne"].get("validator_rejections")
    assert rows["en"]["validator_rejections"] >= 1 and rows["en"]["citations_valid"] == 3
    assert rows["en"]["sampling_invited"] >= 1 and rows["en"]["sampling_submitted"] == 1
    assert rows["en"]["reviewer_unsupported"] == rows["en"]["paired"] == 1
    assert rows["en"]["resolution_inconclusive"] == 1
    with monkeypatch.context() as patch:

        def unavailable(*args, **kwargs):
            raise RuntimeError("Synthetic telemetry unavailable")

        patch.setattr(quality_capture, "increment", unavailable)
        assert send("POST", CHAT, "owner", 200, request)["outcome"] == "answered"
    return rows


def test_quality_workflow(
    client: TestClient,
    db_session: Session,
    test_settings: Settings,
    user_factory,
    monkeypatch: pytest.MonkeyPatch,
):
    for name, role in (
        ("owner", UserRole.USER),
        ("other", UserRole.USER),
        ("first", UserRole.ASTROLOGER),
        ("second", UserRole.ASTROLOGER),
        ("admin", UserRole.ADMIN),
    ):
        user_factory(
            email=f"quality-{name}@example.com",
            role=role,
            astrologer_status=AstrologerStatus.APPROVED if role == UserRole.ASTROLOGER else None,
        )
    auth = {
        name: _auth_headers(client, f"quality-{name}@example.com")
        for name in ("owner", "other", "first", "second", "admin")
    }
    assert client.get(QUALITY, headers=auth["admin"]).status_code == 404
    client.app.include_router(quality_router, prefix=API)  # type: ignore[attr-defined]
    client.app.include_router(agreement_router, prefix=API)  # type: ignore[attr-defined]
    test_settings.QUALITY_TELEMETRY_ENABLED = True
    _publish(
        db_session, source_id="synthetic-quality-moon", text=PASSAGE, explanation_reviewed=True
    )
    exercise(client, auth, monkeypatch)
    assert set(QualityDaily.__table__.columns.keys()) == {
        "day",
        "language",
        "metric",
        "value",
        "triaged",
        "disposition",
    }
    assert all(len(key) == 64 for key in db_session.scalars(select(QualityReplayKey.key)))
    partial = checked(
        client.post(
            CHAT,
            headers=auth["owner"],
            json={
                "question": "What is Moon? What is Sun?",
                "language": "en",
            },
        ),
        200,
    )
    assert partial["outcome"] == "partial"
    rows = checked(client.get(QUALITY, headers=auth["admin"]), 200)["days"]
    assert next(row for row in rows if row["language"] == "en")["counts"]["partial"] == 1


def test_history_retains_distinct_moderation_dates(db_session: Session, user_factory):
    today = datetime(2026, 1, 20, tzinfo=UTC)
    submit, confirm = today - timedelta(days=15), today - timedelta(days=5)
    owner = user_factory()
    db_session.add(
        ModerationReport(
            id=uuid4(),
            owner_id=owner.id,
            request_id=uuid4(),
            submission_key="a" * 64,
            scope="answer",
            reason="unsupported_claim",
            status="resolved",
            had_evidence=False,
            revision=3,
            created_at=submit,
            expires_at=today + timedelta(days=1),
            confirmed_at=confirm,
            decided_at=today,
            decision_reason="action_completed",
        )
    )
    db_session.commit()
    result = quality_history.history(db_session, today.date(), 7, synthetic=True)
    counts = {row.day: row.counts for row in result.days}
    assert counts[confirm.date()] == {"reports_confirmed": 1, "report_unsupported": 1}
    assert counts[today.date()] == {"reports_resolved": 1}
    assert set(row.language for row in result.days) == {"unknown"}
    assert submit.date() not in counts
    month = quality_history.history(db_session, today.date(), 30, synthetic=True)
    assert month.days[0].counts == {"reports_submitted": 1}
