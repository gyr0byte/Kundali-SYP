"""Offline tests for controlled publication, persistent display approvals, and withdrawal."""

from __future__ import annotations

import json
from datetime import timedelta
from typing import Any

import httpx
import pytest
from fastapi.testclient import TestClient
from sqlalchemy import select, text
from sqlalchemy.orm import Session

import app.services.chat_service as chat_service
import app.services.knowledge_publication_service as pub_service
from app.ai.guardrails import passage_is_safe
from app.ai.schemas import GeneralExplanation
from app.core.clock import FrozenClock
from app.core.config import Settings
from app.core.permissions import UserRole
from app.db.models import (
    AstrologerStatus,
    AuditLog,
    KnowledgeChunk,
    KnowledgeDisplayApproval,
    KnowledgeSource,
    ReviewDecisionType,
    ReviewItem,
    ReviewReasonCode,
    ReviewStatus,
    ReviewSubmissionReason,
    User,
)
from app.knowledge.chunking import PlanetGeneral
from app.knowledge.evidence_purpose import explains_rule, explanation_reference
from app.knowledge.ingestion import import_manifest, parse_manifest
from app.knowledge.provenance import canonical_bytes, sha256
from app.knowledge.retrieval import (
    Search,
    approved_current_matches,
    resolve_citation,
    retrieve,
)
from app.services.chat_service import get_chat_passage_approvals
from app.services.knowledge_publication_service import (
    KnowledgeAuthorizationError,
    KnowledgeStateConflictError,
    KnowledgeValidationError,
    approve_chunk_editorial,
    approve_passage_display,
    clear_source_rights,
    ingest_draft_manifest,
    publish_source_release,
    reconcile_withdrawn_source_review_evidence,
    reject_chunk_editorial,
    reject_source_rights,
    review_passage_explanation,
    revoke_passage_display,
    withdraw_source_release,
)
from app.services.review_service import (
    ReviewDecisionInput,
    ReviewInvalidEvidenceError,
    ReviewStateConflictError,
    ReviewSubmissionRequest,
    claim_review,
    get_review_for_reviewer,
    record_review_decision,
    submit_review,
    withdraw_review_consent,
)
from tests.integration.test_charts_api import _auth_headers, _create_profile
from tests.knowledge_fixtures import payload


@pytest.fixture(autouse=True)
def forbid_external_transport(monkeypatch: pytest.MonkeyPatch) -> None:
    def unexpected(*_args: Any, **_kwargs: Any) -> None:
        pytest.fail("Knowledge publication and chat tests must remain strictly offline")

    monkeypatch.setattr(httpx.AsyncHTTPTransport, "handle_async_request", unexpected)
    monkeypatch.setattr(httpx.HTTPTransport, "handle_request", unexpected)


def _manifest_for(
    *,
    source_id: str,
    version: int = 1,
    revision: int = 1,
    collection: str = "production",
    language: str = "en",
    rights_status: str = "public_domain_mark",
    chunks: list[tuple[str, dict[str, Any], str]] | None = None,
):
    data = payload(
        source_id=source_id,
        collection=collection,
        version=version,
        revision=revision,
    )
    data["source"]["language"] = language
    data["source"]["rights"]["status"] = rights_status
    if rights_status in {"unresolved", "excluded"}:
        data["source"]["rights"]["permitted_uses"] = []
    if chunks is not None:
        data["chunks"] = [
            {
                "key": key,
                "revision": revision,
                "language": language,
                "text": body,
                "locator": {
                    "chapter": "1",
                    "page": "1",
                    "canvas": "fixture",
                    "image_sha256": sha256(b""),
                },
                "applicability": rule,
                "content_sha256": sha256(body.encode("utf-8")),
            }
            for key, rule, body in chunks
        ]
        data["source"]["content_sha256"] = sha256(
            canonical_bytes([[key, body] for key, _, body in sorted(chunks)])
        )
    return parse_manifest(canonical_bytes(data))


def _approve_and_publish(
    db: Session,
    *,
    admin: User,
    clock: FrozenClock,
    source_id: str,
    version: int = 1,
    language: str = "en",
    chunks: list[tuple[str, dict[str, Any], str]],
    approve_display: bool = True,
    explanation_keys: frozenset[str] = frozenset(),
) -> dict[str, KnowledgeDisplayApproval]:
    manifest = _manifest_for(
        source_id=source_id,
        version=version,
        revision=version,
        language=language,
        chunks=chunks,
    )
    ingest_draft_manifest(db, manifest=manifest, actor_id=admin.id)
    clear_source_rights(
        db,
        source_id=source_id,
        version=version,
        actor_id=admin.id,
        review_reference=f"rights-cleared-{source_id}-v{version}",
        clock=clock,
    )
    approvals: dict[str, KnowledgeDisplayApproval] = {}
    for key, _, body in chunks:
        cid = f"{source_id}@{version}/{key}@{version}"
        approve_chunk_editorial(
            db,
            citation_id=cid,
            actor_id=admin.id,
            review_reference=f"editorial-approved-{key}",
            clock=clock,
        )
        if approve_display:
            approvals[cid] = approve_passage_display(
                db,
                citation_id=cid,
                expected_content_sha256=sha256(body.encode("utf-8")),
                expected_language=language,
                expected_source_version=version,
                actor_id=admin.id,
                review_reference=f"display-approved-{key}",
                explanation_for=(
                    next(chunk.applicability for chunk in manifest.chunks if chunk.key == key)
                    if key in explanation_keys
                    else None
                ),
                clock=clock,
            )
    publish_source_release(
        db,
        source_id=source_id,
        version=version,
        actor_id=admin.id,
        publication_review=f"published-{source_id}-v{version}",
        clock=clock,
    )
    return approvals


def test_draft_and_unapproved_content_remains_unavailable_despite_manifest_rights(
    db_session: Session,
    client: TestClient,
    user_factory: Any,
) -> None:
    user = user_factory(email="draft-reader@example.com")
    headers = _auth_headers(client, user.email)
    manifest = _manifest_for(
        source_id="draft-asserted-pd",
        rights_status="public_domain_mark",
        chunks=[
            (
                "moon-general",
                {"topic": "planet_general", "planet": "Moon"},
                "Synthetic draft Moon symbolism entry.",
            )
        ],
    )
    import_manifest(db_session, manifest)
    source = db_session.get(KnowledgeSource, ("draft-asserted-pd", 1))
    assert source is not None
    assert source.rights_status == "public_domain_mark"
    assert source.rights_clearance_status == "pending"
    assert source.enabled is False

    search = Search(query="Moon symbolism", topics=("planet_general",), languages=("en",))
    assert retrieve(db_session, search) == ()
    assert list(approved_current_matches(db_session, search)) == []
    assert get_chat_passage_approvals(db_session) == frozenset()

    resp = client.post(
        "/api/v1/chat",
        headers=headers,
        json={"question": "What is Moon?", "language": "en"},
    )
    assert resp.status_code == 200
    assert resp.json()["outcome"] == "insufficient_knowledge"
    assert resp.json()["citations"] == []


def test_clearance_editorial_and_display_prerequisites_and_rejections(
    db_session: Session,
    test_clock: FrozenClock,
    user_factory: Any,
) -> None:
    admin = user_factory(email="prereq-admin@example.com", role=UserRole.ADMIN)
    source_id = "prereq-source"
    text_body = "Synthetic editorial Moon summary for prereq checks."
    manifest = _manifest_for(
        source_id=source_id,
        chunks=[("moon-general", {"topic": "planet_general", "planet": "Moon"}, text_body)],
    )
    ingest_draft_manifest(db_session, manifest=manifest, actor_id=admin.id)
    cid = f"{source_id}@1/moon-general@1"
    digest = sha256(text_body.encode("utf-8"))

    # Cannot publish without clearance or editorial approval.
    with pytest.raises(KnowledgeStateConflictError, match="rights clearance"):
        publish_source_release(
            db_session,
            source_id=source_id,
            version=1,
            actor_id=admin.id,
            publication_review="too early",
            clock=test_clock,
        )

    # Cannot approve display before rights clearance.
    with pytest.raises(KnowledgeStateConflictError, match="rights clearance"):
        approve_passage_display(
            db_session,
            citation_id=cid,
            expected_content_sha256=digest,
            expected_language="en",
            expected_source_version=1,
            actor_id=admin.id,
            review_reference="display too early",
            clock=test_clock,
        )

    # Clear rights first; still cannot publish or approve display without editorial approval.
    clear_source_rights(
        db_session,
        source_id=source_id,
        version=1,
        actor_id=admin.id,
        review_reference="rights ok",
        clock=test_clock,
    )
    with pytest.raises(KnowledgeStateConflictError, match="approved chunk"):
        publish_source_release(
            db_session,
            source_id=source_id,
            version=1,
            actor_id=admin.id,
            publication_review="no approved chunk",
            clock=test_clock,
        )
    with pytest.raises(KnowledgeStateConflictError, match="editorial approval"):
        approve_passage_display(
            db_session,
            citation_id=cid,
            expected_content_sha256=digest,
            expected_language="en",
            expected_source_version=1,
            actor_id=admin.id,
            review_reference="no editorial",
            clock=test_clock,
        )

    # Rejecting chunk editorial revokes any active approval once approved and re-rejected.
    approve_chunk_editorial(
        db_session,
        citation_id=cid,
        actor_id=admin.id,
        review_reference="editorial ok",
        clock=test_clock,
    )
    intended = PlanetGeneral(topic="planet_general", planet="Moon")
    wrong = intended.model_copy(update={"planet": "Venus"})
    with pytest.raises(KnowledgeValidationError, match="does not match"):
        approve_passage_display(
            db_session,
            citation_id=cid,
            expected_content_sha256=digest,
            expected_language="en",
            expected_source_version=1,
            actor_id=admin.id,
            review_reference="wrong rule",
            explanation_for=wrong,
            clock=test_clock,
        )
    with pytest.raises(KnowledgeValidationError, match="typed explanation_for"):
        approve_passage_display(
            db_session,
            citation_id=cid,
            expected_content_sha256=digest,
            expected_language="en",
            expected_source_version=1,
            actor_id=admin.id,
            review_reference=explanation_reference(intended, "simulated injection"),
            clock=test_clock,
        )
    approved = approve_passage_display(
        db_session,
        citation_id=cid,
        expected_content_sha256=digest,
        expected_language="en",
        expected_source_version=1,
        actor_id=admin.id,
        review_reference="display ok",
        explanation_for=intended,
        clock=test_clock,
    )
    assert explains_rule(intended, approved.review_reference)
    assert not explains_rule(wrong, approved.review_reference)
    reject_chunk_editorial(
        db_session,
        citation_id=cid,
        actor_id=admin.id,
        reason="editorial retracted",
        clock=test_clock,
    )
    assert get_chat_passage_approvals(db_session) == frozenset()

    # Re-approve editorial & display, then reject source rights -> revokes display approval.
    approve_chunk_editorial(
        db_session,
        citation_id=cid,
        actor_id=admin.id,
        review_reference="editorial ok 2",
        clock=test_clock,
    )
    approve_passage_display(
        db_session,
        citation_id=cid,
        expected_content_sha256=digest,
        expected_language="en",
        expected_source_version=1,
        actor_id=admin.id,
        review_reference="display ok 2",
        clock=test_clock,
    )
    reject_source_rights(
        db_session,
        source_id=source_id,
        version=1,
        actor_id=admin.id,
        reason="jurisdiction exclusion found",
        clock=test_clock,
    )
    assert get_chat_passage_approvals(db_session) == frozenset()
    rows = db_session.scalars(
        select(KnowledgeDisplayApproval).where(KnowledgeDisplayApproval.citation_id == cid)
    ).all()
    assert len(rows) == 2 and all(r.status == "revoked" for r in rows)


def test_exact_text_digest_language_version_and_safety_checks(
    db_session: Session,
    test_clock: FrozenClock,
    user_factory: Any,
) -> None:
    admin = user_factory(email="binding-admin@example.com", role=UserRole.ADMIN)
    safe_text = "Synthetic neutral symbol note about the Moon."
    unsafe_text = "The Moon means you will die in an accident."
    assert passage_is_safe(safe_text) and not passage_is_safe(unsafe_text)

    manifest = _manifest_for(
        source_id="binding-source",
        chunks=[
            ("moon-safe", {"topic": "planet_general", "planet": "Moon"}, safe_text),
            ("moon-unsafe", {"topic": "planet_general", "planet": "Moon"}, unsafe_text),
        ],
    )
    ingest_draft_manifest(db_session, manifest=manifest, actor_id=admin.id)
    clear_source_rights(
        db_session,
        source_id="binding-source",
        version=1,
        actor_id=admin.id,
        review_reference="binding clearance",
        clock=test_clock,
    )
    safe_cid = "binding-source@1/moon-safe@1"
    unsafe_cid = "binding-source@1/moon-unsafe@1"
    safe_digest = sha256(safe_text.encode("utf-8"))
    unsafe_digest = sha256(unsafe_text.encode("utf-8"))
    approve_chunk_editorial(
        db_session,
        citation_id=safe_cid,
        actor_id=admin.id,
        review_reference="safe editorial",
        clock=test_clock,
    )
    approve_chunk_editorial(
        db_session,
        citation_id=unsafe_cid,
        actor_id=admin.id,
        review_reference="unsafe editorial",
        clock=test_clock,
    )

    with pytest.raises(KnowledgeValidationError, match="SHA-256"):
        approve_passage_display(
            db_session,
            citation_id=safe_cid,
            expected_content_sha256="0" * 64,
            expected_language="en",
            expected_source_version=1,
            actor_id=admin.id,
            review_reference="bad digest",
            clock=test_clock,
        )
    with pytest.raises(KnowledgeValidationError, match="language"):
        approve_passage_display(
            db_session,
            citation_id=safe_cid,
            expected_content_sha256=safe_digest,
            expected_language="ne",
            expected_source_version=1,
            actor_id=admin.id,
            review_reference="bad lang",
            clock=test_clock,
        )
    with pytest.raises(KnowledgeValidationError, match="version"):
        approve_passage_display(
            db_session,
            citation_id=safe_cid,
            expected_content_sha256=safe_digest,
            expected_language="en",
            expected_source_version=2,
            actor_id=admin.id,
            review_reference="bad version",
            clock=test_clock,
        )
    with pytest.raises(KnowledgeValidationError, match="safety"):
        approve_passage_display(
            db_session,
            citation_id=unsafe_cid,
            expected_content_sha256=unsafe_digest,
            expected_language="en",
            expected_source_version=1,
            actor_id=admin.id,
            review_reference="unsafe rejected",
            clock=test_clock,
        )


def test_publication_supersession_and_withdrawal_lifecycle_and_audit(
    db_session: Session,
    test_clock: FrozenClock,
    user_factory: Any,
) -> None:
    admin = user_factory(email="lifecycle-admin@example.com", role=UserRole.ADMIN)
    v1_body = "Synthetic edition one passage about Moon reflection."
    v2_body = "Synthetic edition two revised passage about Moon reflection."
    _approve_and_publish(
        db_session,
        admin=admin,
        clock=test_clock,
        source_id="lineage-source",
        version=1,
        chunks=[("moon-general", {"topic": "planet_general", "planet": "Moon"}, v1_body)],
    )
    v1_cid = "lineage-source@1/moon-general@1"
    v2_cid = "lineage-source@2/moon-general@2"
    search = Search(query="Moon reflection", topics=("planet_general",), languages=("en",))
    assert [m.citation_id for m in approved_current_matches(db_session, search)] == [v1_cid]

    # Publish version 2 -> atomically supersedes version 1 and its display approvals.
    test_clock.advance(timedelta(minutes=5))
    _approve_and_publish(
        db_session,
        admin=admin,
        clock=test_clock,
        source_id="lineage-source",
        version=2,
        chunks=[("moon-general", {"topic": "planet_general", "planet": "Moon"}, v2_body)],
    )
    v1_src = db_session.get(KnowledgeSource, ("lineage-source", 1))
    v2_src = db_session.get(KnowledgeSource, ("lineage-source", 2))
    assert v1_src is not None and v1_src.enabled is False
    assert v2_src is not None and v2_src.enabled is True
    assert [m.citation_id for m in approved_current_matches(db_session, search)] == [v2_cid]
    assert resolve_citation(db_session, v1_cid) is not None  # Rights still cleared for v1.

    v1_approval = db_session.scalar(
        select(KnowledgeDisplayApproval).where(KnowledgeDisplayApproval.citation_id == v1_cid)
    )
    assert v1_approval is not None and v1_approval.status == "superseded"

    with pytest.raises(KnowledgeStateConflictError, match="newer version"):
        review_passage_explanation(
            db_session,
            citation_id=v1_cid,
            expected_approval_id=v1_approval.id,
            expected_content_sha256=v1_approval.content_sha256,
            expected_language="en",
            expected_source_version=1,
            expected_applicability=PlanetGeneral(topic="planet_general", planet="Moon"),
            attest=True,
            actor_id=admin.id,
            review_reference="Synthetic review of obsolete edition",
            clock=test_clock,
        )

    # Cannot re-publish or grant new display approval to superseded version 1.
    with pytest.raises(KnowledgeStateConflictError):
        publish_source_release(
            db_session,
            source_id="lineage-source",
            version=1,
            actor_id=admin.id,
            publication_review="rollback forbidden",
            clock=test_clock,
        )
    with pytest.raises(KnowledgeStateConflictError):
        approve_passage_display(
            db_session,
            citation_id=v1_cid,
            expected_content_sha256=sha256(v1_body.encode("utf-8")),
            expected_language="en",
            expected_source_version=1,
            actor_id=admin.id,
            review_reference="new approval on old version",
            clock=test_clock,
        )

    # Editorial withdrawal vs rights withdrawal.
    result = withdraw_source_release(
        db_session,
        source_id="lineage-source",
        version=2,
        actor_id=admin.id,
        reason="rights withdrawal notice received",
        clock=test_clock,
        rights_withdrawn=True,
    )
    assert result.revoked_approval_count == 1
    assert list(approved_current_matches(db_session, search)) == []
    assert resolve_citation(db_session, v2_cid) is None
    assert get_chat_passage_approvals(db_session) == frozenset()

    # Audit logs exist and never contain passage prose.
    logs = db_session.scalars(select(AuditLog).where(AuditLog.action.like("knowledge:%"))).all()
    assert len(logs) >= 6
    serialized_logs = json.dumps([log.event_metadata for log in logs])
    assert v1_body not in serialized_logs and v2_body not in serialized_logs


def test_mid_request_revocation_and_supersession_fail_closed(
    db_session: Session,
    client: TestClient,
    test_clock: FrozenClock,
    user_factory: Any,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    admin = user_factory(email="midflight-admin@example.com", role=UserRole.ADMIN)
    reader = user_factory(email="midflight-reader@example.com")
    headers = _auth_headers(client, reader.email)
    body = "Synthetic passage verifying mid-flight approval revocation."
    _approve_and_publish(
        db_session,
        admin=admin,
        clock=test_clock,
        source_id="midflight-source",
        chunks=[("moon-general", {"topic": "planet_general", "planet": "Moon"}, body)],
        explanation_keys=frozenset({"moon-general"}),
    )
    cid = "midflight-source@1/moon-general@1"

    real_generate = chat_service.generate_reading

    async def revoke_midflight(*args: Any, **kwargs: Any) -> Any:
        result = await real_generate(*args, **kwargs)
        assert result.claims
        revoke_passage_display(
            db_session,
            citation_id=cid,
            actor_id=admin.id,
            reason="mid-request display revocation",
            clock=test_clock,
        )
        return result

    monkeypatch.setattr(chat_service, "generate_reading", revoke_midflight)
    resp = client.post(
        "/api/v1/chat",
        headers=headers,
        json={"question": "What is Moon?", "language": "en"},
    )
    assert resp.status_code == 200
    data = resp.json()
    assert data["outcome"] == "insufficient_knowledge"
    assert data["claims"] == [] and data["citations"] == []
    assert body not in resp.text


def test_corrupted_or_inconsistent_stored_approvals_fail_closed(
    db_session: Session,
    test_clock: FrozenClock,
    user_factory: Any,
) -> None:
    admin = user_factory(email="corrupt-admin@example.com", role=UserRole.ADMIN)
    valid_body = "Synthetic valid passage that stays unaffected."
    tampered_body = "Synthetic passage whose content is later tampered."
    _approve_and_publish(
        db_session,
        admin=admin,
        clock=test_clock,
        source_id="corrupt-source",
        chunks=[
            ("moon-valid", {"topic": "planet_general", "planet": "Moon"}, valid_body),
            ("moon-tamper", {"topic": "planet_general", "planet": "Moon"}, tampered_body),
        ],
    )
    tamper_cid = "corrupt-source@1/moon-tamper@1"
    valid_cid = "corrupt-source@1/moon-valid@1"

    # Simulate direct SQL tampering bypassing FK/digest invariants.
    db_session.execute(text("PRAGMA foreign_keys=OFF"))
    try:
        db_session.execute(
            text(
                "UPDATE knowledge_display_approvals SET content_sha256 = :bad "
                "WHERE citation_id = :cid"
            ),
            {"bad": "a" * 64, "cid": tamper_cid},
        )
        db_session.commit()
    finally:
        db_session.execute(text("PRAGMA foreign_keys=ON"))
        db_session.commit()

    approvals = get_chat_passage_approvals(db_session)
    assert {a.citation_id for a in approvals} == {valid_cid}
    search = Search(query="Moon passage", topics=("planet_general",), languages=("en",))
    matches = list(approved_current_matches(db_session, search))
    assert [m.citation_id for m in matches] == [valid_cid]

    # Blank review_reference also fails closed without breaking valid_cid.
    db_session.execute(
        text(
            "UPDATE knowledge_display_approvals SET content_sha256 = :good, "
            "review_reference = '   ' WHERE citation_id = :cid"
        ),
        {"good": sha256(tampered_body.encode("utf-8")), "cid": tamper_cid},
    )
    db_session.commit()
    assert {a.citation_id for a in get_chat_passage_approvals(db_session)} == {valid_cid}


def test_unauthorized_publication_attempts_fail_without_mutation(
    db_session: Session,
    test_clock: FrozenClock,
    user_factory: Any,
) -> None:
    admin = user_factory(email="real-admin@example.com", role=UserRole.ADMIN)
    inactive_admin = user_factory(
        email="inactive-admin@example.com", role=UserRole.ADMIN, is_active=False
    )
    regular_user = user_factory(email="regular-user@example.com")
    astro = user_factory(
        email="approved-astro@example.com",
        role=UserRole.ASTROLOGER,
        astrologer_status=AstrologerStatus.APPROVED,
    )

    body = "Synthetic protected passage."
    manifest = _manifest_for(
        source_id="auth-source",
        chunks=[("moon-general", {"topic": "planet_general", "planet": "Moon"}, body)],
    )
    cid = "auth-source@1/moon-general@1"
    digest = sha256(body.encode("utf-8"))

    for bad_actor in (regular_user, astro, inactive_admin):
        with pytest.raises(KnowledgeAuthorizationError):
            ingest_draft_manifest(db_session, manifest=manifest, actor_id=bad_actor.id)

    ingest_draft_manifest(db_session, manifest=manifest, actor_id=admin.id)

    for bad_actor in (regular_user, astro, inactive_admin):
        with pytest.raises(KnowledgeAuthorizationError):
            clear_source_rights(
                db_session,
                source_id="auth-source",
                version=1,
                actor_id=bad_actor.id,
                review_reference="unauthorized clearance",
                clock=test_clock,
            )
        with pytest.raises(KnowledgeAuthorizationError):
            approve_chunk_editorial(
                db_session,
                citation_id=cid,
                actor_id=bad_actor.id,
                review_reference="unauthorized editorial",
                clock=test_clock,
            )
        with pytest.raises(KnowledgeAuthorizationError):
            approve_passage_display(
                db_session,
                citation_id=cid,
                expected_content_sha256=digest,
                expected_language="en",
                expected_source_version=1,
                actor_id=bad_actor.id,
                review_reference="unauthorized display",
                clock=test_clock,
            )
        with pytest.raises(KnowledgeAuthorizationError):
            publish_source_release(
                db_session,
                source_id="auth-source",
                version=1,
                actor_id=bad_actor.id,
                publication_review="unauthorized publish",
                clock=test_clock,
            )

    src = db_session.get(KnowledgeSource, ("auth-source", 1))
    assert src is not None and src.rights_clearance_status == "pending" and src.enabled is False


def test_publication_and_withdrawal_rollback_atomically_on_failure(
    db_session: Session,
    test_clock: FrozenClock,
    user_factory: Any,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    admin = user_factory(email="rollback-admin@example.com", role=UserRole.ADMIN)
    body = "Synthetic passage for atomic rollback checks."
    _approve_and_publish(
        db_session,
        admin=admin,
        clock=test_clock,
        source_id="rollback-source",
        version=1,
        chunks=[("moon-general", {"topic": "planet_general", "planet": "Moon"}, body)],
    )
    ingest_draft_manifest(
        db_session,
        manifest=_manifest_for(
            source_id="rollback-source",
            version=2,
            revision=2,
            chunks=[("moon-general", {"topic": "planet_general", "planet": "Moon"}, body + " v2")],
        ),
        actor_id=admin.id,
    )
    clear_source_rights(
        db_session,
        source_id="rollback-source",
        version=2,
        actor_id=admin.id,
        review_reference="v2 clearance",
        clock=test_clock,
    )
    approve_chunk_editorial(
        db_session,
        citation_id="rollback-source@2/moon-general@2",
        actor_id=admin.id,
        review_reference="v2 editorial",
        clock=test_clock,
    )

    real_log = pub_service.log_knowledge_action

    def fail_on_publish(*args: Any, **kwargs: Any) -> Any:
        if kwargs.get("action") in {"knowledge:source_publish", "knowledge:source_withdraw"}:
            raise RuntimeError("forced audit log failure")
        return real_log(*args, **kwargs)

    monkeypatch.setattr(pub_service, "log_knowledge_action", fail_on_publish)

    with pytest.raises(RuntimeError, match="forced audit log failure"):
        publish_source_release(
            db_session,
            source_id="rollback-source",
            version=2,
            actor_id=admin.id,
            publication_review="v2 publish must rollback",
            clock=test_clock,
        )

    v1 = db_session.get(KnowledgeSource, ("rollback-source", 1))
    v2 = db_session.get(KnowledgeSource, ("rollback-source", 2))
    v1_app = db_session.scalar(
        select(KnowledgeDisplayApproval).where(
            KnowledgeDisplayApproval.citation_id == "rollback-source@1/moon-general@1"
        )
    )
    assert v1 is not None and v1.enabled is True
    assert v2 is not None and v2.enabled is False and v2.published_at is None
    assert v1_app is not None and v1_app.status == "active"

    with pytest.raises(RuntimeError, match="forced audit log failure"):
        withdraw_source_release(
            db_session,
            source_id="rollback-source",
            version=1,
            actor_id=admin.id,
            reason="withdraw must rollback",
            clock=test_clock,
            rights_withdrawn=True,
        )
    v1_after = db_session.get(KnowledgeSource, ("rollback-source", 1))
    assert v1_after is not None and v1_after.enabled is True
    assert v1_after.rights_clearance_status == "cleared"


def test_grounded_chat_works_above_64_approved_passages_and_keeps_fact_answers_without_corpus(
    db_session: Session,
    client: TestClient,
    test_clock: FrozenClock,
    user_factory: Any,
) -> None:
    admin = user_factory(email="scale-admin@example.com", role=UserRole.ADMIN)
    reader = user_factory(email="scale-reader@example.com")
    headers = _auth_headers(client, reader.email)

    # First confirm deterministic chart & active Dasha facts work with ZERO approved knowledge.
    profile = _create_profile(client, headers, time_certainty="exact")
    chart_resp = client.post(f"/api/v1/profiles/{profile['id']}/chart", json={}, headers=headers)
    assert chart_resp.status_code == 200
    snapshot_id = chart_resp.headers["location"].rstrip("/").split("/")[-1]
    moon_house = next(
        f["house"] for f in chart_resp.json()["chart"]["facts"] if f["id"] == "f_moon"
    )
    fact_chat = client.post(
        "/api/v1/chat",
        headers=headers,
        json={
            "question": "Which house is my Moon in?",
            "snapshot_id": snapshot_id,
            "language": "en",
        },
    )
    assert fact_chat.status_code == 200 and fact_chat.json()["outcome"] == "answered"
    assert fact_chat.json()["citations"] == []
    dasha_chat = client.post(
        "/api/v1/chat",
        headers=headers,
        json={
            "question": "Which is my current AD?",
            "snapshot_id": snapshot_id,
            "language": "en",
        },
    )
    assert dasha_chat.status_code == 200 and dasha_chat.json()["outcome"] == "answered"

    # Now approve and publish 80 distinct synthetic passages (> 64!) across topics/planets.
    planets = ["Sun", "Mars", "Mercury", "Jupiter", "Venus", "Saturn", "Rahu", "Ketu"]
    batch_chunks: list[tuple[str, dict[str, Any], str]] = []
    for idx in range(79):
        planet = planets[idx % len(planets)]
        batch_chunks.append(
            (
                f"extra-entry-{idx:03d}",
                {"topic": "planet_general", "planet": planet},
                f"Synthetic catalog note number {idx} for {planet} symbolism.",
            )
        )
    moon_house_text = (
        f"In synthetic Jyotish notes, Moon in house {moon_house} reflects inner contemplation."
    )
    batch_chunks.append(
        (
            "moon-target-house",
            {"topic": "planet_in_house", "planet": "Moon", "house": moon_house},
            moon_house_text,
        )
    )
    _approve_and_publish(
        db_session,
        admin=admin,
        clock=test_clock,
        source_id="large-synthetic-corpus",
        chunks=batch_chunks,
        explanation_keys=frozenset({"moon-target-house"}),
    )
    all_active = get_chat_passage_approvals(db_session)
    assert len(all_active) == 80

    # Retrieval via POST /api/v1/chat still succeeds even though active approvals > 64.
    interpreted = client.post(
        "/api/v1/chat",
        headers=headers,
        json={
            "question": "What does my Moon house mean?",
            "snapshot_id": snapshot_id,
            "language": "en",
        },
    )
    assert interpreted.status_code == 200
    data = interpreted.json()
    assert data["outcome"] == "answered"
    assert data["claims"][0]["citation_id"] == "large-synthetic-corpus@1/moon-target-house@1"
    assert data["citations"][0]["title"] == "Synthetic fixture"
    assert moon_house_text in data["answer"]


def test_review_submission_uses_db_approvals_and_purges_on_rights_withdrawal(
    db_session: Session,
    test_clock: FrozenClock,
    test_settings: Settings,
    user_factory: Any,
) -> None:
    admin = user_factory(email="rev-pub-admin@example.com", role=UserRole.ADMIN)
    owner = user_factory(email="rev-pub-owner@example.com")
    astro = user_factory(
        email="rev-pub-astro@example.com",
        role=UserRole.ASTROLOGER,
        astrologer_status=AstrologerStatus.APPROVED,
    )

    body_approved = "Synthetic cleared Moon concept for shared review verification."
    body_unapproved = "Synthetic unapproved Moon concept without display approval."
    _approve_and_publish(
        db_session,
        admin=admin,
        clock=test_clock,
        source_id="review-pub-approved",
        chunks=[("moon-general", {"topic": "planet_general", "planet": "Moon"}, body_approved)],
        approve_display=True,
    )
    _approve_and_publish(
        db_session,
        admin=admin,
        clock=test_clock,
        source_id="review-pub-no-display",
        chunks=[("moon-general", {"topic": "planet_general", "planet": "Moon"}, body_unapproved)],
        approve_display=False,
    )

    # Unapproved display passage is rejected by submit_review even when source is published.
    with pytest.raises(ReviewInvalidEvidenceError, match="not approved for display"):
        submit_review(
            db_session,
            submitter_id=owner.id,
            request=ReviewSubmissionRequest(
                consent_granted=True,
                submission_reason=ReviewSubmissionReason.USER_REQUESTED,
                language="en",
                snapshot_id=None,
                claim=GeneralExplanation(
                    kind="general_explanation",
                    target=PlanetGeneral(topic="planet_general", planet="Moon"),
                    citation_id="review-pub-no-display@1/moon-general@1",
                ),
            ),
            settings=test_settings,
            clock=test_clock,
            approvals=None,
        )

    # Approved display passage succeeds and copies source evidence into review_items.
    submitted = submit_review(
        db_session,
        submitter_id=owner.id,
        request=ReviewSubmissionRequest(
            consent_granted=True,
            submission_reason=ReviewSubmissionReason.USER_FLAGGED,
            language="en",
            snapshot_id=None,
            claim=GeneralExplanation(
                kind="general_explanation",
                target=PlanetGeneral(topic="planet_general", planet="Moon"),
                citation_id="review-pub-approved@1/moon-general@1",
            ),
        ),
        settings=test_settings,
        clock=test_clock,
        approvals=None,
    )
    claimed = claim_review(
        db_session, review_id=submitted.review_id, astrologer_id=astro.id, clock=test_clock
    )
    assert claimed.evidence_available is True
    assert claimed.evidence is not None
    assert claimed.evidence.sources[0].passage_text == body_approved

    # Also test a second review item that gets decided; practitioner decision never alters corpus.
    submitted_two = submit_review(
        db_session,
        submitter_id=owner.id,
        request=ReviewSubmissionRequest(
            consent_granted=True,
            submission_reason=ReviewSubmissionReason.USER_REQUESTED,
            language="en",
            snapshot_id=None,
            claim=GeneralExplanation(
                kind="general_explanation",
                target=PlanetGeneral(topic="planet_general", planet="Moon"),
                citation_id="review-pub-approved@1/moon-general@1",
            ),
        ),
        settings=test_settings,
        clock=test_clock,
        approvals=None,
    )
    claimed_two = claim_review(
        db_session, review_id=submitted_two.review_id, astrologer_id=astro.id, clock=test_clock
    )
    decided = record_review_decision(
        db_session,
        review_id=claimed_two.review_id,
        astrologer_id=astro.id,
        decision_input=ReviewDecisionInput(
            decision=ReviewDecisionType.CORRECTION_REQUESTED,
            expected_evidence_sha256=claimed_two.evidence_sha256,
            reason_code=ReviewReasonCode.WRONG_RULE,
            reviewer_note="Private astrologer note never enters corpus.",
            proposed_text="Private proposed phrasing.",
        ),
        clock=test_clock,
    )
    assert decided.status == ReviewStatus.CORRECTION_REQUESTED
    assert (
        db_session.scalar(
            select(KnowledgeChunk).where(KnowledgeChunk.content == "Private proposed phrasing.")
        )
        is None
    )

    # Rights withdrawal always purges copied evidence and redacts decision notes atomically.
    withdrawal = withdraw_source_release(
        db_session,
        source_id="review-pub-approved",
        version=1,
        actor_id=admin.id,
        reason="rights withdrawn by custodian",
        clock=test_clock,
        rights_withdrawn=True,
    )
    assert withdrawal.purged_review_count == 2
    assert withdrawal.review_evidence_erased is True
    refreshed_one = db_session.get(ReviewItem, submitted.review_id)
    refreshed_two = db_session.get(ReviewItem, submitted_two.review_id)
    assert refreshed_one is not None
    assert refreshed_one.status == ReviewStatus.CANCELLED
    assert refreshed_one.evidence_payload is None and refreshed_one.evidence_purged_at is not None
    assert refreshed_two is not None and refreshed_two.evidence_payload is None
    assert refreshed_two.consent_withdrawn_at is None
    assert refreshed_two.decision is not None
    assert refreshed_two.decision.reviewer_note is None
    assert refreshed_two.decision.proposed_text is None
    assert refreshed_two.decision.notes_redacted_at is not None

    # User consent withdrawal continues to preserve independent consent timestamp.
    after_consent = withdraw_review_consent(
        db_session, review_id=submitted_two.review_id, submitter_id=owner.id, clock=test_clock
    )
    assert after_consent.consent_withdrawn_at is not None
    assert after_consent.decision is not None and after_consent.decision.reviewer_note is None

    # Defense in depth: if an out-of-band SQL exclusion leaves unpurged evidence, access is
    # blocked immediately while physical erasure is completed via privileged reconciliation.
    _approve_and_publish(
        db_session,
        admin=admin,
        clock=test_clock,
        source_id="review-pub-unpurged",
        chunks=[("moon-general", {"topic": "planet_general", "planet": "Moon"}, body_approved)],
        approve_display=True,
    )
    sub_three = submit_review(
        db_session,
        submitter_id=owner.id,
        request=ReviewSubmissionRequest(
            consent_granted=True,
            submission_reason=ReviewSubmissionReason.USER_REQUESTED,
            language="en",
            snapshot_id=None,
            claim=GeneralExplanation(
                kind="general_explanation",
                target=PlanetGeneral(topic="planet_general", planet="Moon"),
                citation_id="review-pub-unpurged@1/moon-general@1",
            ),
        ),
        settings=test_settings,
        clock=test_clock,
        approvals=None,
    )
    src_three = db_session.get(KnowledgeSource, ("review-pub-unpurged", 1))
    assert src_three is not None
    src_three.enabled = False
    src_three.rights_status = "excluded"
    src_three.rights_clearance_status = "withdrawn"
    db_session.commit()
    with pytest.raises(ReviewStateConflictError, match="rights have been withdrawn"):
        claim_review(
            db_session, review_id=sub_three.review_id, astrologer_id=astro.id, clock=test_clock
        )
    admin_view = get_review_for_reviewer(
        db_session, review_id=sub_three.review_id, viewer_id=admin.id
    )
    assert admin_view.evidence_available is False and admin_view.evidence is None
    # Physical row still holds payload until privileged recovery erasure completes.
    unpurged_row = db_session.get(ReviewItem, sub_three.review_id)
    assert unpurged_row is not None and unpurged_row.evidence_payload is not None
    reconciled = reconcile_withdrawn_source_review_evidence(
        db_session,
        source_id="review-pub-unpurged",
        version=1,
        actor_id=admin.id,
        clock=test_clock,
    )
    assert reconciled == 1
    erased_row = db_session.get(ReviewItem, sub_three.review_id)
    assert erased_row is not None and erased_row.evidence_payload is None
    assert erased_row.status == ReviewStatus.CANCELLED and erased_row.evidence_purged_at is not None


def test_test_collection_isolation(
    db_session: Session,
    test_clock: FrozenClock,
    user_factory: Any,
) -> None:
    admin = user_factory(email="test-iso-admin@example.com", role=UserRole.ADMIN)
    body = "Synthetic test-collection Moon passage."
    test_manifest = _manifest_for(
        source_id="test-isolated-corpus",
        collection="test",
        chunks=[("moon-general", {"topic": "planet_general", "planet": "Moon"}, body)],
    )
    ingest_draft_manifest(db_session, manifest=test_manifest, actor_id=admin.id, allow_test=True)
    cid = "test-isolated-corpus@1/moon-general@1"

    for action in (
        lambda: clear_source_rights(
            db_session,
            source_id="test-isolated-corpus",
            version=1,
            actor_id=admin.id,
            review_reference="cannot clear test collection",
            clock=test_clock,
        ),
        lambda: approve_chunk_editorial(
            db_session,
            citation_id=cid,
            actor_id=admin.id,
            review_reference="cannot approve test collection",
            clock=test_clock,
        ),
        lambda: approve_passage_display(
            db_session,
            citation_id=cid,
            expected_content_sha256=sha256(body.encode("utf-8")),
            expected_language="en",
            expected_source_version=1,
            actor_id=admin.id,
            review_reference="cannot display-approve test collection",
            clock=test_clock,
        ),
        lambda: publish_source_release(
            db_session,
            source_id="test-isolated-corpus",
            version=1,
            actor_id=admin.id,
            publication_review="cannot publish test collection",
            clock=test_clock,
        ),
    ):
        with pytest.raises(KnowledgeStateConflictError):
            action()

    search = Search(query="Moon", topics=("planet_general",), languages=("en",))
    assert retrieve(db_session, search) == ()
    assert list(approved_current_matches(db_session, search)) == []
    assert get_chat_passage_approvals(db_session) == frozenset()


def test_migration_0008_to_0009_preserves_populated_legacy_records_fail_closed() -> None:
    """Upgrading a populated 0008 database disables legacy releases without auto-approvals."""
    from importlib import import_module

    from alembic.autogenerate import compare_metadata
    from alembic.migration import MigrationContext
    from alembic.operations import Operations
    from sqlalchemy import MetaData, create_engine, inspect

    from app.db.models.user import User as UserModel

    engine = create_engine("sqlite://")
    pre_0009 = [
        import_module("migrations.versions.0001_initial_auth_tables"),
        import_module("migrations.versions.0002_birth_profiles_table"),
        import_module("migrations.versions.0004_chart_snapshots"),
        import_module("migrations.versions.0006_knowledge_corpus"),
        import_module("migrations.versions.0007_knowledge_embeddings"),
        import_module("migrations.versions.0008_astrologer_reviews"),
    ]
    rev_0009 = import_module("migrations.versions.0009_knowledge_publication")

    manifest = _manifest_for(
        source_id="legacy-enabled-0008",
        rights_status="public_domain_mark",
        chunks=[
            (
                "moon-approved",
                {"topic": "planet_general", "planet": "Moon"},
                "Legacy approved Moon note.",
            ),
            (
                "moon-pending",
                {"topic": "planet_general", "planet": "Moon"},
                "Legacy pending Moon note.",
            ),
            (
                "moon-rejected",
                {"topic": "planet_general", "planet": "Moon"},
                "Legacy rejected Moon note.",
            ),
        ],
    )
    serialized = manifest.model_dump(mode="json")
    serialized["source"]["rights"]["permitted_uses"].sort()
    manifest_digest = sha256(canonical_bytes(serialized))
    bibliography = json.dumps(manifest.source.model_dump(mode="json", exclude={"rights"}))
    rights_obj = manifest.source.rights.model_dump(mode="json")
    rights_obj["permitted_uses"].sort()
    rights_json = json.dumps(rights_obj)

    knowledge_tables = {
        "knowledge_sources",
        "knowledge_chunks",
        "knowledge_display_approvals",
    }
    # SQLite table-rebuild migrations require PRAGMA foreign_keys=OFF outside the transaction,
    # followed by PRAGMA foreign_key_check verification after upgrade and downgrade.
    with engine.begin() as connection:
        context = MigrationContext.configure(
            connection,
            opts={
                "compare_type": True,
                "compare_server_default": True,
                "include_object": lambda obj, name, type_, reflected, compare_to: (
                    (name in knowledge_tables)
                    if type_ == "table"
                    else getattr(obj, "table", None) is not None
                    and obj.table.name in knowledge_tables
                ),
            },
        )
        with Operations.context(context):
            for rev in pre_0009:
                rev.upgrade()

            connection.execute(
                text(
                    "INSERT INTO knowledge_sources "
                    "(source_id, version, supersedes_version, tier, collection, rights_status, "
                    "bibliography, rights, artifact_sha256, content_sha256, manifest_sha256, "
                    "enabled, publication_review) "
                    "VALUES (:source_id, :version, NULL, :tier, :collection, :rights_status, "
                    ":bibliography, :rights, :artifact_sha256, :content_sha256, "
                    ":manifest_sha256, :enabled, :publication_review)"
                ),
                {
                    "source_id": manifest.source.source_id,
                    "version": manifest.source.version,
                    "tier": manifest.source.tier,
                    "collection": manifest.source.collection,
                    "rights_status": manifest.source.rights.status,
                    "bibliography": bibliography,
                    "rights": rights_json,
                    "artifact_sha256": manifest.source.artifact_sha256,
                    "content_sha256": manifest.source.content_sha256,
                    "manifest_sha256": manifest_digest,
                    "enabled": True,
                    "publication_review": "legacy 0008 review",
                },
            )
            for chunk in manifest.chunks:
                status_val = chunk.key.split("-")[-1]
                review_val = "legacy editorial note" if status_val == "approved" else None
                connection.execute(
                    text(
                        "INSERT INTO knowledge_chunks "
                        "(citation_id, source_id, source_version, chunk_key, revision, language, "
                        "topic, tradition, locator, applicability, content, content_sha256, "
                        "editorial_status, editorial_review) "
                        "VALUES (:cid, :sid, :ver, :key, :rev, :lang, :topic, :trad, :loc, :app, "
                        ":content, :sha, :status, :review)"
                    ),
                    {
                        "cid": f"{manifest.source.source_id}@1/{chunk.key}@1",
                        "sid": manifest.source.source_id,
                        "ver": 1,
                        "key": chunk.key,
                        "rev": 1,
                        "lang": chunk.language,
                        "topic": chunk.applicability.topic,
                        "trad": manifest.source.tradition,
                        "loc": json.dumps(chunk.locator.model_dump(mode="json", exclude_none=True)),
                        "app": json.dumps(
                            chunk.applicability.model_dump(mode="json", exclude_none=True)
                        ),
                        "content": chunk.text,
                        "sha": chunk.content_sha256,
                        "status": status_val,
                        "review": review_val,
                    },
                )

            rev_0009.upgrade()
            assert connection.execute(text("PRAGMA foreign_key_check")).fetchall() == []

            schema = MetaData()
            for model in (UserModel, KnowledgeSource, KnowledgeChunk, KnowledgeDisplayApproval):
                model.__table__.to_metadata(schema)
            assert compare_metadata(context, schema) == []

            src_row = connection.execute(
                text(
                    "SELECT enabled, rights_clearance_status, rights_cleared_at, published_at, "
                    "content_sha256, manifest_sha256 FROM knowledge_sources "
                    "WHERE source_id = 'legacy-enabled-0008' AND version = 1"
                )
            ).one()
            assert not src_row.enabled
            assert src_row.rights_clearance_status == "pending"
            assert src_row.rights_cleared_at is None
            assert src_row.published_at is None
            assert src_row.content_sha256 == manifest.source.content_sha256
            assert src_row.manifest_sha256 == manifest_digest

            chunk_rows = {
                row.chunk_key: (row.editorial_status, row.content, row.content_sha256)
                for row in connection.execute(
                    text(
                        "SELECT chunk_key, editorial_status, content, content_sha256 "
                        "FROM knowledge_chunks WHERE source_id = 'legacy-enabled-0008'"
                    )
                )
            }
            assert chunk_rows["moon-approved"][0] == "pending"
            assert chunk_rows["moon-pending"][0] == "pending"
            assert chunk_rows["moon-rejected"][0] == "rejected"
            assert chunk_rows["moon-approved"][1] == "Legacy approved Moon note."
            assert connection.scalar(text("SELECT COUNT(*) FROM knowledge_display_approvals")) == 0

            rev_0009.downgrade()
            assert connection.execute(text("PRAGMA foreign_key_check")).fetchall() == []
            assert "knowledge_display_approvals" not in set(inspect(connection).get_table_names())
            assert not connection.scalar(
                text(
                    "SELECT enabled FROM knowledge_sources "
                    "WHERE source_id = 'legacy-enabled-0008' AND version = 1"
                )
            )
