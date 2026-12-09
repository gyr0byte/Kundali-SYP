"""Fictional passages exercised through ingestion and retrieval with a mocked session."""

from datetime import UTC, datetime
from pathlib import Path
from unittest.mock import MagicMock
from uuid import uuid4

import pytest
from fastapi import HTTPException, Request, Response
from sqlalchemy.orm import Session

from app.api.schemas.knowledge import ManifestImportRequest
from app.api.v1.admin_knowledge import import_manifest_endpoint
from app.core.permissions import UserRole
from app.db.models.knowledge import KnowledgeDisplayApproval
from app.db.models.user import User
from app.knowledge.ingestion import (
    ManifestConflict,
    import_manifest,
    manifest_digest,
    parse_manifest,
    verify_offline_lineage,
)
from app.knowledge.provenance import canonical_bytes, sha256
from app.knowledge.retrieval import Search, approved_current_matches, resolve_citation
from app.services.knowledge_admin_service import (
    KnowledgeAdminValidationError,
    validate_manifest_upload,
)
from app.services.knowledge_publication_service import KnowledgeAuthorizationError
from tests.knowledge_fixtures import payload

ARCHITECTURE = Path(__file__).resolve().parents[3] / "docs" / "architecture"


def test_offline_forward_release_preserves_revision_of_a_reintroduced_fictional_chunk():
    first = parse_manifest(canonical_bytes(payload()))
    second_raw = payload(version=2)
    omitted = second_raw["chunks"].pop(1)
    assert omitted["key"] == "moon-fifth"
    second_raw["source"]["content_sha256"] = sha256(
        canonical_bytes(sorted([chunk["key"], chunk["text"]] for chunk in second_raw["chunks"]))
    )
    second = parse_manifest(canonical_bytes(second_raw))
    ancestors = ((first, manifest_digest(first)), (second, manifest_digest(second)))
    changed = parse_manifest(canonical_bytes(payload(version=3, text="Changed fictional passage.")))
    with pytest.raises(ManifestConflict, match="new logical revision"):
        verify_offline_lineage(changed, ancestors)
    revised = parse_manifest(
        canonical_bytes(payload(version=3, revision=2, text="Changed fictional passage."))
    )
    verify_offline_lineage(revised, ancestors)
    with pytest.raises(ManifestConflict, match="complete preceding release chain"):
        verify_offline_lineage(revised, ancestors[1:])
    with pytest.raises(ManifestConflict, match="does not match"):
        verify_offline_lineage(revised, ((first, "0" * 64), ancestors[1]))


@pytest.mark.parametrize(
    ("filename", "published_digest"),
    [
        (
            "brihat-jataka-iyer-1885.json",
            "2fd14babb3eedb3501996c5ca8f321a13c50a5580e1cf1f7981f48f4b84fe64e",
        ),
        (
            "brihat-samhita-iyer-1884-1885.json",
            "7be33fa632f684fedb16bef4e22b5b3697eb55a6d82f21ed482b65014828d935",
        ),
    ],
)
def test_published_fingerprints_match_recorded_digests_and_distinguish_drafts(
    filename, published_digest
):
    published = parse_manifest(
        (ARCHITECTURE / "knowledge-proposed-releases" / filename).read_bytes()
    )
    candidate = parse_manifest((ARCHITECTURE / "knowledge-candidates" / filename).read_bytes())
    assert (published.source.source_id, published.source.version) == (
        candidate.source.source_id,
        candidate.source.version,
    )
    assert manifest_digest(published) == published_digest
    assert manifest_digest(candidate) != published_digest


def test_editorial_preview_import_and_retrieval_trace():
    # Production-shaped fake rows exercise the real validators. No session has a database bind.
    db = MagicMock(spec=Session)
    admin = User(id=uuid4(), role=UserRole.ADMIN, is_active=True)
    db.scalar.return_value = admin
    db.get.return_value = None
    raw = payload()
    manifest, preview = validate_manifest_upload(
        db, actor_id=admin.id, raw_json=canonical_bytes(raw).decode()
    )
    assert not preview.identical_exists and preview.conflict_reason is None
    db.add.assert_not_called()
    db.commit.assert_not_called()

    assert import_manifest(db, manifest).inserted
    source = db.add.call_args.args[0]
    chunk = next(row for row in db.add_all.call_args.args[0] if row.chunk_key == "moon-general")
    assert preview.manifest_sha256 == source.manifest_sha256
    assert next(item.citation_id for item in preview.chunks if item.key == chunk.chunk_key) == (
        chunk.citation_id
    )
    assert chunk.citation_id == "fixture-corpus@1/moon-general@1"
    assert not source.enabled and chunk.editorial_status != "approved"

    db.get.return_value = source
    raw["chunks"].reverse()
    raw["source"]["rights"]["permitted_uses"].reverse()
    reordered, preview = validate_manifest_upload(
        db, actor_id=admin.id, raw_json=canonical_bytes(raw).decode()
    )
    assert preview.identical_exists and preview.manifest_sha256 == source.manifest_sha256
    assert not import_manifest(db, reordered).inserted
    db.add.assert_called_once()

    changed = canonical_bytes(payload(text="A different fictional passage."))
    conflict, preview = validate_manifest_upload(db, actor_id=admin.id, raw_json=changed.decode())
    assert preview.conflict_reason == "Release already exists with different immutable content"
    with pytest.raises(ManifestConflict, match=preview.conflict_reason):
        import_manifest(db, conflict)

    now = datetime(2026, 12, 9, tzinfo=UTC)
    approval = KnowledgeDisplayApproval(
        citation_id=chunk.citation_id,
        source_id=chunk.source_id,
        source_version=chunk.source_version,
        language=chunk.language,
        content_sha256=chunk.content_sha256,
        status="active",
        approved_at=now,
        review_reference="Fictional test display review",
    )
    search = Search(query="Moon", topics=("planet_general",), languages=("en",))
    db.execute.return_value = [(chunk, source, approval)]
    assert tuple(approved_current_matches(db, search)) == ()

    # Simulate persisted review and publication state to exercise the production retrieval gate.
    source.enabled = True
    source.published_at = now
    source.publication_review = "Fictional test publication"
    source.rights_clearance_status = "cleared"
    source.rights_cleared_at = now
    source.rights_clearance_reference = "Fictional test rights review"
    chunk.editorial_status = "approved"
    chunk.editorial_reviewed_at = now
    chunk.editorial_review = "Fictional test editorial review"
    approval.source_version = 2
    assert tuple(approved_current_matches(db, search)) == ()
    approval.source_version = 1
    (match,) = approved_current_matches(db, search)
    assert match.citation_id == chunk.citation_id and match.source_version == 1
    assert match.content == chunk.content

    source.withdrawn_at = now
    assert tuple(approved_current_matches(db, search)) == ()
    db.execute.return_value = MagicMock()
    db.execute.return_value.one_or_none.return_value = (chunk, source)
    assert resolve_citation(db, chunk.citation_id) is None


def test_preview_and_import_agree_on_forward_revision_conflicts():
    db = MagicMock(spec=Session)
    admin = User(id=uuid4(), role=UserRole.ADMIN, is_active=True)
    db.scalar.return_value = admin
    db.get.return_value = None
    first = parse_manifest(canonical_bytes(payload()))
    assert import_manifest(db, first).inserted
    source = db.add.call_args.args[0]
    stored_chunks = db.add_all.call_args.args[0]

    db.get.side_effect = lambda _model, identity: source if identity[1] == 1 else None
    db.scalars.return_value = stored_chunks
    changed = payload(version=2)
    changed["chunks"][0]["locator"]["page"] = "2"
    manifest, preview = validate_manifest_upload(
        db, actor_id=admin.id, raw_json=canonical_bytes(changed).decode()
    )
    assert preview.conflict_reason == "Changed chunk requires a new logical revision"
    with pytest.raises(ManifestConflict, match=preview.conflict_reason):
        import_manifest(db, manifest)

    changed["chunks"][0]["revision"] = 2
    manifest, preview = validate_manifest_upload(
        db, actor_id=admin.id, raw_json=canonical_bytes(changed).decode()
    )
    assert preview.conflict_reason is None
    assert import_manifest(db, manifest).inserted
    assert db.add.call_args.args[0].manifest_sha256 == preview.manifest_sha256
    assert any(
        chunk.citation_id == "fixture-corpus@2/moon-general@2"
        for chunk in db.add_all.call_args.args[0]
    )


def test_editorial_preview_keeps_role_and_test_collection_controls():
    db = MagicMock(spec=Session)
    actor = User(id=uuid4(), role=UserRole.ASTROLOGER, is_active=True)
    db.scalar.return_value = actor
    with pytest.raises(KnowledgeAuthorizationError):
        validate_manifest_upload(
            db, actor_id=actor.id, raw_json=canonical_bytes(payload()).decode()
        )
    actor.role = UserRole.ADMIN
    raw = canonical_bytes(payload(source_id="test-fixture", collection="test")).decode()
    with pytest.raises(KnowledgeAdminValidationError) as exc:
        validate_manifest_upload(db, actor_id=actor.id, raw_json=raw)
    assert exc.value.code == "test_collection_forbidden"
    db.get.assert_not_called()
    db.add.assert_not_called()
    db.commit.assert_not_called()


def test_admin_import_rejects_a_manifest_that_changed_after_preview():
    db = MagicMock(spec=Session)
    admin = User(id=uuid4(), role=UserRole.ADMIN, is_active=True)
    db.scalar.return_value = admin
    db.get.return_value = None
    original = parse_manifest(canonical_bytes(payload()))
    request = ManifestImportRequest(
        manifest_json=canonical_bytes(payload(text="Changed fictional passage.")).decode(),
        expected_manifest_sha256=manifest_digest(original),
    )
    with pytest.raises(HTTPException) as exc:
        import_manifest_endpoint(request, MagicMock(spec=Request), Response(), admin, db)
    assert exc.value.status_code == 422
    assert exc.value.detail["code"] == "digest_mismatch"
    db.add.assert_not_called()
    db.commit.assert_not_called()
