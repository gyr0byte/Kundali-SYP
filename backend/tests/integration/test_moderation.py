"""Real API paths with fixture-only users, chats and an in-memory store."""

from datetime import timedelta
from uuid import UUID, uuid4

import pytest
from sqlalchemy import delete, func, select

from app.core.permissions import UserRole
from app.db.models import (
    AuditLog,
    Conversation,
    KnowledgeDisplayApproval,
    ModerationEvidence,
    ModerationReport,
    User,
)
from app.knowledge.chunking import PlanetGeneral
from app.services.knowledge_publication_service import (
    review_passage_explanation,
    revoke_passage_display,
)
from app.services.moderation_service import purge_expired_reports
from app.services.user_service import deactivate_user
from tests.integration.test_chat_api import _ask_parts, _chart, _publish
from tests.integration.test_conversations import create, send
from tests.integration.test_privacy_export import headers

OWNER = "/api/v1/reports"
ADMIN = "/api/v1/admin/moderation"
PASSAGE = "The Moon symbolizes reflection in this synthetic glossary."


@pytest.fixture(autouse=True)
def no_external_transport(monkeypatch):
    import httpx

    from app.ai import generation

    def unexpected(*_args, **_kwargs):
        pytest.fail("Offline moderation attempted an external request")

    monkeypatch.setattr(generation, "_ask", unexpected)
    monkeypatch.setattr(httpx.HTTPTransport, "handle_request", unexpected)
    monkeypatch.setattr(httpx.AsyncHTTPTransport, "handle_async_request", unexpected)


@pytest.fixture
def accounts(user_factory, test_settings, db_session):
    result = {}
    for key, role in (
        ("owner", UserRole.USER),
        ("peer", UserRole.USER),
        ("astrologer", UserRole.ASTROLOGER),
        ("admin", UserRole.ADMIN),
    ):
        account = user_factory(email=f"moderation-{key}@example.test", role=role)
        result[key] = account.id, headers(account, test_settings)
    db_session.rollback()
    return result


def selection(part):
    return {
        "kind": "unsaved",
        "language": "en",
        "snapshot_id": part["snapshot"]["snapshot_id"] if part["snapshot"] else None,
        "claim": part["reviewable_claim"],
    }


def draft(pick=None, *, scope="answer", reason="other", include=True):
    return {"scope": scope, "reason": reason, "selection": pick, "include_evidence": include}


def preview(client, auth, body):
    response = client.post(f"{OWNER}/preview", headers=auth, json=body)
    assert response.status_code == 200, response.text
    assert response.headers["cache-control"] == "no-store"
    return response.json()


def consent(body, view, request_id=None):
    return {
        **body,
        "request_id": request_id or str(uuid4()),
        "consent_granted": True,
        "preview_binding": view["binding"],
    }


def submit(client, auth, body):
    response = client.post(OWNER, headers=auth, json=consent(body, preview(client, auth, body)))
    assert response.status_code == 201, response.text
    return response.json()


def decision(view, state="confirmed", reason="finding_recorded"):
    return {
        "expected_revision": view["revision"],
        "expected_evidence_id": view["evidence_id"],
        "decision": state,
        "reason": reason,
    }


def test_unsaved_consent_minimization_privacy_and_decisions(client, accounts, db_session):
    _, auth = accounts["owner"]
    _, admin = accounts["admin"]
    _publish(db_session, text=PASSAGE, explanation_reviewed=True)
    reply = _ask_parts(client, auth, "What is Moon? What is Sun?").json()
    body = draft(selection(reply["parts"][0]), scope="citation", reason="irrelevant_citation")
    shown = preview(client, auth, body)
    assert shown["evidence_state"] == "reconstructed"
    assert shown["evidence"]["answer"] is None
    assert shown["evidence"]["citation"]["passage"] == PASSAGE
    request = consent(body, shown)
    for invalid in (False, 1, "true"):
        rejected = client.post(OWNER, headers=auth, json={**request, "consent_granted": invalid})
        assert rejected.status_code == 422
        assert PASSAGE not in rejected.text
    assert db_session.scalar(select(func.count()).select_from(ModerationReport)) == 0
    stale = client.post(OWNER, headers=auth, json={**request, "reason": "other"})
    assert stale.status_code == 409
    created = client.post(OWNER, headers=auth, json=request)
    assert created.status_code == 201, created.text
    summary = created.json()
    assert client.post(OWNER, headers=auth, json=request).json() == summary
    duplicate = client.post(OWNER, headers=auth, json={**request, "request_id": str(uuid4())})
    assert duplicate.status_code == 409 and duplicate.json()["detail"] == "report_duplicate"
    assert db_session.scalar(select(func.count()).select_from(Conversation)) == 0
    stored = db_session.get(ModerationEvidence, UUID(summary["report_id"]))
    assert stored and PASSAGE.encode() not in stored.payload_enc
    assert stored.turn_id is stored.snapshot_id is None
    db_session.rollback()

    item = summary["report_id"]
    for role in ("owner", "peer", "astrologer"):
        assert client.get(ADMIN, headers=accounts[role][1]).status_code == 403
    assert client.get(ADMIN).status_code == 401
    omitted = client.get(f"{OWNER}/{uuid4()}", headers=accounts["peer"][1])
    foreign = client.get(f"{OWNER}/{item}", headers=accounts["peer"][1])
    assert foreign.status_code == omitted.status_code == 404
    assert foreign.json() == omitted.json()
    assert client.get(f"{ADMIN}?status=confirmed", headers=admin).json()["items"] == []
    queue = client.get(f"{ADMIN}?reason=irrelevant_citation", headers=admin)
    assert queue.json()["items"] == [summary] and PASSAGE not in queue.text
    assert queue.headers["cache-control"] == "no-store"
    detail = client.get(f"{ADMIN}/{item}", headers=admin)
    assert detail.json()["evidence"] == shown["evidence"]
    for private in (
        "What is Moon",
        "What is Sun",
        "owner_id",
        "snapshot_id",
        "account",
        "request_id",
    ):
        assert private not in detail.text
    assert client.get(f"/api/v1/conversations/{uuid4()}", headers=admin).status_code == 404

    payload = decision(detail.json())
    result = client.post(f"{ADMIN}/{item}/decisions", headers=admin, json=payload)
    assert result.status_code == 200 and result.json()["status"] == "confirmed"
    stale = client.post(f"{ADMIN}/{item}/decisions", headers=admin, json=payload)
    assert stale.status_code == 409
    latest = client.get(f"{ADMIN}/{item}", headers=admin).json()
    resolved = client.post(
        f"{ADMIN}/{item}/decisions", headers=admin, json=decision(latest, "resolved", "addressed")
    )
    assert resolved.json()["status"] == "resolved" and resolved.json()["confirmed_at"]
    logs = db_session.scalars(
        select(AuditLog).where(AuditLog.action == "moderation:decision")
    ).all()
    assert len(logs) == 2
    assert all(log.actor_id is None and log.target_id is None and log.ip is None for log in logs)
    db_session.rollback()
    exported = client.get("/api/v1/me/export", headers=auth)
    assert exported.status_code == 200, exported.text
    assert exported.json()["moderation_reports"][0]["status"] == "resolved"
    assert exported.json()["moderation_reports"][0]["evidence"] == shown["evidence"]
    changed = client.post(f"{OWNER}/{item}/withdraw", headers=auth, json={"expected_revision": 3})
    assert changed.status_code == 200 and changed.json()["status"] == "withdrawn"
    assert db_session.get(ModerationEvidence, UUID(item)) is None
    db_session.rollback()
    after = client.get(f"{ADMIN}/{item}", headers=admin).json()
    assert after["evidence_state"] == "withdrawn" and after["evidence"] is None
    assert (
        client.get("/api/v1/me/export", headers=auth).json()["moderation_reports"][0]["evidence"]
        is None
    )


def test_forged_or_ineligible_claim_can_only_be_submitted_without_evidence(
    client, accounts, db_session
):
    _, auth = accounts["owner"]
    _, peer = accounts["peer"]
    _publish(db_session, text=PASSAGE, explanation_reviewed=True)
    part = _ask_parts(client, auth, "What is Moon?").json()["parts"][0]
    pick = selection(part)
    forged = {**pick, "claim": {**pick["claim"], "citation_id": "fictional@1/absent@1"}}
    body = draft(forged, reason="unsupported_claim")
    shown = preview(client, auth, body)
    assert shown["evidence_state"] == "unavailable" and shown["evidence"] is None
    rejected = client.post(OWNER, headers=auth, json=consent(body, shown))
    assert rejected.status_code == 409
    report = submit(client, auth, {**body, "include_evidence": False})
    item = client.get(f"{OWNER}/{report['report_id']}", headers=auth).json()
    assert item["evidence_state"] == "reason_only" and item["evidence"] is None
    assert db_session.scalar(select(func.count()).select_from(ModerationEvidence)) == 0
    db_session.rollback()
    raw_forgery = {**pick, "claim": {**pick["claim"], "text": "Private fabricated output"}}
    invalid = client.post(f"{OWNER}/preview", headers=auth, json=draft(raw_forgery))
    assert invalid.status_code == 422 and "Private fabricated output" not in invalid.text
    foreign = client.post(
        f"{OWNER}/preview",
        headers=peer,
        json=draft(
            {
                **pick,
                "snapshot_id": str(uuid4()),
            }
        ),
    )
    assert foreign.status_code == 404 and foreign.json() == {"detail": "Item not found"}
    assert client.post(f"{OWNER}/preview", headers=auth, content=b" " * 4097).status_code == 413


@pytest.mark.parametrize("replace_approval", [False, True])
def test_saved_access_approval_revocation_and_conversation_deletion(
    client, accounts, db_session, test_clock, replace_approval
):
    _, auth = accounts["owner"]
    _, peer = accounts["peer"]
    actor, admin = accounts["admin"]
    _publish(db_session, text=PASSAGE, explanation_reviewed=True)
    saved = create(client, auth).json()
    turn = send(client, auth, saved).json()["turn"]
    pick = {
        "kind": "saved",
        "conversation_id": saved["id"],
        "turn_id": turn["id"],
        "part_id": "part-1",
    }
    foreign = client.post(f"{OWNER}/preview", headers=peer, json=draft(pick, include=False))
    missing = client.post(
        f"{OWNER}/preview",
        headers=peer,
        json=draft(
            {
                **pick,
                "conversation_id": str(uuid4()),
            },
            include=False,
        ),
    )
    assert foreign.status_code == missing.status_code == 404 and foreign.json() == missing.json()
    cite = submit(client, auth, draft(pick, scope="citation"))
    answer = submit(client, auth, draft(pick))
    stale_view = client.get(f"{ADMIN}/{cite['report_id']}", headers=admin).json()
    assert stale_view["evidence"]["citation"]["passage"] == PASSAGE
    assert "Private synthetic title" not in str(stale_view)
    assert client.get(f"/api/v1/conversations/{saved['id']}", headers=admin).status_code == 404
    before = db_session.scalar(select(KnowledgeDisplayApproval))
    if replace_approval:
        review_passage_explanation(
            db_session,
            citation_id=before.citation_id,
            expected_approval_id=before.id,
            expected_content_sha256=before.content_sha256,
            expected_language=before.language,
            expected_source_version=before.source_version,
            expected_applicability=PlanetGeneral(topic="planet_general", planet="Moon"),
            attest=False,
            actor_id=actor,
            review_reference="Synthetic attestation removal",
            clock=test_clock,
        )
    else:
        revoke_passage_display(
            db_session,
            citation_id=before.citation_id,
            actor_id=actor,
            reason="Synthetic evidence was withdrawn",
            clock=test_clock,
        )
    assert db_session.get(ModerationEvidence, UUID(cite["report_id"])) is None
    db_session.rollback()
    assert (
        client.post(
            f"{ADMIN}/{cite['report_id']}/decisions", headers=admin, json=decision(stale_view)
        ).status_code
        == 409
    )
    stripped = client.get(f"{ADMIN}/{answer['report_id']}", headers=admin).json()
    assert stripped["evidence"] is None and stripped["evidence_state"] == "unavailable"
    assert client.delete(f"/api/v1/conversations/{saved['id']}", headers=auth).status_code == 204


def test_profile_deletion_and_saved_conversation_deletion_cascade_only_evidence(
    client, accounts, db_session
):
    _, auth = accounts["owner"]
    profile, path, _ = _chart(client, auth)
    snapshot_id = path.rsplit("/", 1)[-1]
    question = "Which house is my Moon in?"
    part = _ask_parts(client, auth, question, snapshot_id=snapshot_id).json()["parts"][0]
    direct = submit(client, auth, draft(selection(part)))
    saved = create(client, auth, snapshot_id=snapshot_id).json()
    turn = send(client, auth, saved, question).json()["turn"]
    saved_report = submit(
        client,
        auth,
        draft(
            {
                "kind": "saved",
                "conversation_id": saved["id"],
                "turn_id": turn["id"],
                "part_id": "part-1",
            }
        ),
    )
    assert client.delete(f"/api/v1/conversations/{saved['id']}", headers=auth).status_code == 204
    assert db_session.get(ModerationEvidence, UUID(saved_report["report_id"])) is None
    db_session.rollback()
    assert client.get(f"{OWNER}/{direct['report_id']}", headers=auth).json()["evidence"]
    deleted = client.delete(f"/api/v1/profiles/{profile['id']}", headers=auth)
    assert deleted.status_code == 204, deleted.text
    assert db_session.get(ModerationEvidence, UUID(direct["report_id"])) is None
    db_session.rollback()
    assert (
        client.get(f"{OWNER}/{direct['report_id']}", headers=auth).json()["evidence_state"]
        == "unavailable"
    )


def test_expiration_deactivation_and_erasure_remove_report_rows(
    client, accounts, db_session, test_clock
):
    owner, auth = accounts["owner"]
    actor, admin = accounts["admin"]
    expired = submit(client, auth, draft(include=False))
    test_clock.advance(timedelta(days=31))
    assert client.get(f"{ADMIN}/{expired['report_id']}", headers=admin).status_code == 404
    assert client.get(f"{OWNER}/{expired['report_id']}", headers=auth).status_code == 404
    purge_expired_reports(db_session, test_clock.now())
    db_session.commit()
    assert db_session.get(ModerationReport, UUID(expired["report_id"])) is None
    fresh = submit(client, auth, draft(include=False))
    deactivate_user(db_session, owner, actor, test_clock)
    assert db_session.get(ModerationReport, UUID(fresh["report_id"])) is None
    db_session.rollback()
    assert client.get(f"{ADMIN}/{fresh['report_id']}", headers=admin).status_code == 404

    peer_id, peer = accounts["peer"]
    erased = submit(client, peer, draft(include=False))
    db_session.execute(delete(User).where(User.id == peer_id))
    db_session.commit()
    assert db_session.get(ModerationReport, UUID(erased["report_id"])) is None
