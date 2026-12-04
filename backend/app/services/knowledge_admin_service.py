"""Read-only queries, validation previews, and readiness views for editorial administration."""

from __future__ import annotations

import hmac
import json
import uuid
from typing import Literal

from pydantic import ValidationError
from sqlalchemy import and_, func, or_, select
from sqlalchemy.orm import Session

from app.ai.guardrails import passage_is_safe
from app.api.schemas.knowledge import (
    MAX_MANIFEST_UPLOAD_BYTES,
    MAX_MANIFEST_UPLOAD_CHUNKS,
    DisplayApprovalListResponse,
    DisplayApprovalRecord,
    KnowledgeChunkDetail,
    KnowledgeChunkListResponse,
    KnowledgeChunkSummary,
    KnowledgeSourceDetail,
    KnowledgeSourceListResponse,
    KnowledgeSourceSummary,
    ManifestChunkPreview,
    ManifestValidationPreview,
    PublicationReadinessSummary,
)
from app.core.permissions import Permission, has_permission
from app.db.models.knowledge import KnowledgeChunk, KnowledgeDisplayApproval, KnowledgeSource
from app.db.models.user import User
from app.knowledge.ingestion import Manifest, ManifestConflict, citation_id, parse_manifest
from app.knowledge.provenance import canonical_bytes, sha256
from app.knowledge.retrieval import verify_display_approval
from app.services.knowledge_publication_service import (
    KnowledgeAuthorizationError,
    KnowledgeNotFoundError,
    KnowledgeValidationError,
    _validate_clearable_rights,
)

ServingStateFilter = Literal["serving", "enabled_empty", "draft", "withdrawn"]


class KnowledgeAdminValidationError(KnowledgeValidationError):
    """Validation error carrying a stable API machine code."""

    def __init__(self, message: str, *, code: str = "validation_error") -> None:
        super().__init__(message)
        self.code = code


def verify_active_editorial_admin(db: Session, actor_id: uuid.UUID) -> User:
    """Verify via plain SELECT that actor is an active admin with KNOWLEDGE_PUBLISH."""
    actor = db.scalar(
        select(User).where(User.id == actor_id).execution_options(populate_existing=True)
    )
    if (
        actor is None
        or not actor.is_active
        or actor.deleted_at is not None
        or not has_permission(actor.role, Permission.KNOWLEDGE_PUBLISH)
    ):
        raise KnowledgeAuthorizationError(
            "Active administrator with knowledge publication permission required"
        )
    return actor


def _bibliography_str(bib: dict[str, object], key: str) -> str | None:
    value = bib.get(key)
    return value if isinstance(value, str) and value.strip() else None


def _source_approval_map(
    db: Session, source_id: str, version: int
) -> dict[str, KnowledgeDisplayApproval]:
    rows = db.scalars(
        select(KnowledgeDisplayApproval).where(
            KnowledgeDisplayApproval.source_id == source_id,
            KnowledgeDisplayApproval.source_version == version,
            KnowledgeDisplayApproval.status == "active",
        )
    ).all()
    return {row.citation_id: row for row in rows}


def _chunk_preview(content: str, limit: int = 180) -> str:
    collapsed = " ".join(content.split())
    if len(collapsed) <= limit:
        return collapsed
    return collapsed[: limit - 1].rstrip() + "…"


def _to_approval_record(row: KnowledgeDisplayApproval) -> DisplayApprovalRecord:
    return DisplayApprovalRecord(
        id=row.id,
        citation_id=row.citation_id,
        source_id=row.source_id,
        source_version=row.source_version,
        content_sha256=row.content_sha256,
        language=row.language,
        status=row.status,  # type: ignore[arg-type]
        approved_by=row.approved_by,
        approved_at=row.approved_at,
        review_reference=row.review_reference,
        revoked_by=row.revoked_by,
        revoked_at=row.revoked_at,
        revocation_reason=row.revocation_reason,
    )


def _compute_readiness(
    db: Session,
    source: KnowledgeSource,
    chunks: list[KnowledgeChunk],
    active_approvals: dict[str, KnowledgeDisplayApproval],
) -> PublicationReadinessSummary:
    editorial_approved = [
        chunk
        for chunk in chunks
        if chunk.editorial_status == "approved"
        and chunk.editorial_review is not None
        and chunk.editorial_review.strip()
        and chunk.editorial_reviewed_at is not None
    ]
    editorial_pending_count = sum(1 for c in chunks if c.editorial_status == "pending")
    editorial_rejected_count = sum(1 for c in chunks if c.editorial_status == "rejected")
    approved_ids = {c.citation_id for c in editorial_approved}

    ready_on_publish_count = 0
    retrieval_eligible_count = 0
    for chunk in editorial_approved:
        approval = active_approvals.get(chunk.citation_id)
        if approval is None:
            continue
        computed_digest = sha256(chunk.content.encode("utf-8"))
        if (
            approval.status == "active"
            and approval.approved_at is not None
            and approval.revoked_at is None
            and approval.revocation_reason is None
            and bool(approval.review_reference and approval.review_reference.strip())
            and approval.citation_id == chunk.citation_id
            and approval.source_id == source.source_id
            and approval.source_version == source.version
            and approval.language == chunk.language
            and bool(chunk.content_sha256)
            and bool(approval.content_sha256)
            and hmac.compare_digest(computed_digest, chunk.content_sha256)
            and hmac.compare_digest(computed_digest, approval.content_sha256)
            and passage_is_safe(chunk.content)
        ):
            ready_on_publish_count += 1
        if verify_display_approval(chunk, source, approval) and passage_is_safe(chunk.content):
            retrieval_eligible_count += 1

    # Count only active approvals belonging to chunks (matches DB state accurately).
    chunk_cids = {c.citation_id for c in chunks}
    active_display_approval_count = sum(1 for cid in active_approvals if cid in chunk_cids)
    if not active_display_approval_count:
        active_display_approval_count = len(active_approvals)

    lineage = list(
        db.scalars(
            select(KnowledgeSource)
            .where(KnowledgeSource.source_id == source.source_id)
            .order_by(KnowledgeSource.version.asc())
        ).all()
    )
    has_newer_published = any(
        sib.version > source.version and sib.published_at is not None for sib in lineage
    )
    is_withdrawn = (
        source.withdrawn_at is not None
        or source.rights_clearance_status == "withdrawn"
        or source.rights_status == "excluded"
    )
    active_predecessor = (
        None
        if source.enabled or is_withdrawn or has_newer_published
        else next(
            (sib for sib in reversed(lineage) if sib.version < source.version and sib.enabled),
            None,
        )
    )
    predecessor_approval_count = 0
    if active_predecessor is not None:
        predecessor_approval_count = int(
            db.scalar(
                select(func.count(KnowledgeDisplayApproval.id)).where(
                    KnowledgeDisplayApproval.source_id == active_predecessor.source_id,
                    KnowledgeDisplayApproval.source_version == active_predecessor.version,
                    KnowledgeDisplayApproval.status == "active",
                )
            )
            or 0
        )

    rights_clearable = False
    rights_blocker: str | None = None
    try:
        _validate_clearable_rights(source)
        rights_clearable = (
            source.rights_clearance_status == "cleared"
            and source.rights_cleared_at is not None
            and bool(
                source.rights_clearance_reference and source.rights_clearance_reference.strip()
            )
        )
        if not rights_clearable:
            rights_blocker = "rights_clearance_required"
    except Exception:
        if source.rights_clearance_status == "withdrawn" or source.withdrawn_at is not None:
            rights_blocker = "source_withdrawn"
        elif source.collection != "production":
            rights_blocker = "test_collection_not_publishable"
        else:
            rights_blocker = "rights_not_clearable"

    blockers: list[str] = []
    if source.enabled:
        blockers.append("already_enabled")
    if rights_blocker:
        blockers.append(rights_blocker)
    if has_newer_published:
        blockers.append("newer_version_published")
    if not approved_ids:
        blockers.append("no_editorial_approvals")
    if ready_on_publish_count == 0:
        blockers.append("no_display_approvals")

    can_publish_lifecycle = (
        not source.enabled
        and rights_clearable
        and not has_newer_published
        and len(approved_ids) > 0
    )
    can_publish_with_usable_passages = can_publish_lifecycle and ready_on_publish_count > 0

    return PublicationReadinessSummary(
        rights_cleared=rights_clearable,
        editorial_approved_count=len(approved_ids),
        editorial_pending_count=editorial_pending_count,
        editorial_rejected_count=editorial_rejected_count,
        active_display_approval_count=active_display_approval_count,
        retrieval_eligible_count=retrieval_eligible_count,
        ready_on_publish_count=ready_on_publish_count,
        has_newer_published_version=has_newer_published,
        active_predecessor_version=(
            active_predecessor.version if active_predecessor is not None else None
        ),
        active_predecessor_approval_count=predecessor_approval_count,
        can_publish_lifecycle=can_publish_lifecycle,
        can_publish_with_usable_passages=can_publish_with_usable_passages,
        blockers=blockers,
    )


def _source_summary_from_parts(
    source: KnowledgeSource,
    chunks: list[KnowledgeChunk],
    readiness: PublicationReadinessSummary,
) -> KnowledgeSourceSummary:
    bib = source.bibliography or {}
    return KnowledgeSourceSummary(
        source_id=source.source_id,
        version=source.version,
        supersedes_version=source.supersedes_version,
        tier=source.tier,
        collection=source.collection,  # type: ignore[arg-type]
        title=_bibliography_str(bib, "title") or source.source_id,
        author=_bibliography_str(bib, "author") or "—",
        translator=_bibliography_str(bib, "translator"),
        edition=_bibliography_str(bib, "edition") or "—",
        language=_bibliography_str(bib, "language") or (chunks[0].language if chunks else "en"),
        tradition=_bibliography_str(bib, "tradition") or (chunks[0].tradition if chunks else "—"),
        rights_status=source.rights_status,
        rights_clearance_status=source.rights_clearance_status,  # type: ignore[arg-type]
        enabled=source.enabled,
        published_at=source.published_at,
        withdrawn_at=source.withdrawn_at,
        chunk_count=len(chunks),
        editorial_approved_count=readiness.editorial_approved_count,
        active_display_approval_count=readiness.active_display_approval_count,
        retrieval_eligible_count=readiness.retrieval_eligible_count,
        manifest_sha256=source.manifest_sha256,
    )


def build_source_detail(db: Session, source: KnowledgeSource) -> KnowledgeSourceDetail:
    chunks = list(
        db.scalars(
            select(KnowledgeChunk)
            .where(
                KnowledgeChunk.source_id == source.source_id,
                KnowledgeChunk.source_version == source.version,
            )
            .order_by(KnowledgeChunk.chunk_key.asc())
        ).all()
    )
    active_approvals = _source_approval_map(db, source.source_id, source.version)
    readiness = _compute_readiness(db, source, chunks, active_approvals)
    bib = dict(source.bibliography or {})
    return KnowledgeSourceDetail(
        source_id=source.source_id,
        version=source.version,
        supersedes_version=source.supersedes_version,
        tier=source.tier,
        collection=source.collection,  # type: ignore[arg-type]
        title=_bibliography_str(bib, "title") or source.source_id,
        author=_bibliography_str(bib, "author") or "—",
        translator=_bibliography_str(bib, "translator"),
        editor=_bibliography_str(bib, "editor"),
        edition=_bibliography_str(bib, "edition") or "—",
        publisher=_bibliography_str(bib, "publisher") or "—",
        publication=_bibliography_str(bib, "publication") or "—",
        language=_bibliography_str(bib, "language") or (chunks[0].language if chunks else "en"),
        tradition=_bibliography_str(bib, "tradition") or (chunks[0].tradition if chunks else "—"),
        source_url=_bibliography_str(bib, "source_url"),
        artifact_url=_bibliography_str(bib, "artifact_url"),
        archive_id=_bibliography_str(bib, "archive_id"),
        retrieved_on=_bibliography_str(bib, "retrieved_on"),
        artifact_format=_bibliography_str(bib, "artifact_format"),
        selection=_bibliography_str(bib, "selection"),
        transcription=_bibliography_str(bib, "transcription"),
        artifact_sha256=source.artifact_sha256,
        content_sha256=source.content_sha256,
        manifest_sha256=source.manifest_sha256,
        rights_status=source.rights_status,
        rights=dict(source.rights or {}),
        rights_clearance_status=source.rights_clearance_status,  # type: ignore[arg-type]
        rights_cleared_by=source.rights_cleared_by,
        rights_cleared_at=source.rights_cleared_at,
        rights_clearance_reference=source.rights_clearance_reference,
        enabled=source.enabled,
        publication_review=source.publication_review,
        published_by=source.published_by,
        published_at=source.published_at,
        withdrawn_by=source.withdrawn_by,
        withdrawn_at=source.withdrawn_at,
        withdrawal_reason=source.withdrawal_reason,
        chunk_count=len(chunks),
        readiness=readiness,
    )


def list_knowledge_sources(
    db: Session,
    *,
    actor_id: uuid.UUID,
    q: str | None = None,
    rights_clearance_status: str | None = None,
    enabled: bool | None = None,
    collection: str | None = None,
    tier: int | None = None,
    serving_state: ServingStateFilter | None = None,
    limit: int = 20,
    offset: int = 0,
) -> KnowledgeSourceListResponse:
    verify_active_editorial_admin(db, actor_id)
    stmt = select(KnowledgeSource)
    if rights_clearance_status is not None:
        stmt = stmt.where(KnowledgeSource.rights_clearance_status == rights_clearance_status)
    if enabled is not None:
        stmt = stmt.where(KnowledgeSource.enabled.is_(enabled))
    if collection is not None:
        stmt = stmt.where(KnowledgeSource.collection == collection)
    if tier is not None:
        stmt = stmt.where(KnowledgeSource.tier == tier)

    stmt = stmt.order_by(KnowledgeSource.source_id.asc(), KnowledgeSource.version.desc())
    all_sources = list(db.scalars(stmt).all())

    needle = q.strip().casefold() if q and q.strip() else None
    summaries: list[KnowledgeSourceSummary] = []
    for source in all_sources:
        chunks = list(
            db.scalars(
                select(KnowledgeChunk).where(
                    KnowledgeChunk.source_id == source.source_id,
                    KnowledgeChunk.source_version == source.version,
                )
            ).all()
        )
        active_approvals = _source_approval_map(db, source.source_id, source.version)
        readiness = _compute_readiness(db, source, chunks, active_approvals)
        summary = _source_summary_from_parts(source, chunks, readiness)

        if needle is not None:
            haystack = " ".join(
                filter(
                    None,
                    [
                        summary.source_id,
                        summary.title,
                        summary.author,
                        summary.translator,
                        summary.edition,
                        summary.tradition,
                    ],
                )
            ).casefold()
            if needle not in haystack:
                continue

        if serving_state == "serving" and not (
            summary.enabled and summary.retrieval_eligible_count > 0
        ):
            continue
        if serving_state == "enabled_empty" and not (
            summary.enabled and summary.retrieval_eligible_count == 0
        ):
            continue
        if serving_state == "withdrawn" and summary.withdrawn_at is None:
            continue
        if serving_state == "draft" and (summary.enabled or summary.withdrawn_at is not None):
            continue

        summaries.append(summary)

    total = len(summaries)
    page_items = summaries[offset : offset + limit]
    return KnowledgeSourceListResponse(items=page_items, total=total, limit=limit, offset=offset)


def get_knowledge_source_detail(
    db: Session,
    *,
    actor_id: uuid.UUID,
    source_id: str,
    version: int,
) -> KnowledgeSourceDetail:
    verify_active_editorial_admin(db, actor_id)
    source = db.get(KnowledgeSource, (source_id, version))
    if source is None:
        raise KnowledgeNotFoundError("Knowledge source release not found")
    return build_source_detail(db, source)


def list_source_chunks(
    db: Session,
    *,
    actor_id: uuid.UUID,
    source_id: str,
    version: int,
    editorial_status: str | None = None,
    display_approved: bool | None = None,
    topic: str | None = None,
    q: str | None = None,
    limit: int = 20,
    offset: int = 0,
) -> KnowledgeChunkListResponse:
    verify_active_editorial_admin(db, actor_id)
    source = db.get(KnowledgeSource, (source_id, version))
    if source is None:
        raise KnowledgeNotFoundError("Knowledge source release not found")

    stmt = select(KnowledgeChunk).where(
        KnowledgeChunk.source_id == source_id,
        KnowledgeChunk.source_version == version,
    )
    if editorial_status is not None:
        stmt = stmt.where(KnowledgeChunk.editorial_status == editorial_status)
    if topic is not None:
        stmt = stmt.where(KnowledgeChunk.topic == topic)
    if q and q.strip():
        pattern = f"%{q.strip()}%"
        stmt = stmt.where(
            or_(
                KnowledgeChunk.chunk_key.ilike(pattern),
                KnowledgeChunk.citation_id.ilike(pattern),
                KnowledgeChunk.content.ilike(pattern),
            )
        )
    stmt = stmt.order_by(KnowledgeChunk.chunk_key.asc())
    rows = list(db.scalars(stmt).all())

    all_approvals = list(
        db.scalars(
            select(KnowledgeDisplayApproval)
            .where(
                KnowledgeDisplayApproval.source_id == source_id,
                KnowledgeDisplayApproval.source_version == version,
            )
            .order_by(KnowledgeDisplayApproval.approved_at.desc())
        ).all()
    )
    active_by_cid: dict[str, KnowledgeDisplayApproval] = {}
    latest_status_by_cid: dict[str, str] = {}
    for app_row in all_approvals:
        latest_status_by_cid.setdefault(app_row.citation_id, app_row.status)
        if app_row.status == "active":
            active_by_cid[app_row.citation_id] = app_row

    filtered: list[KnowledgeChunkSummary] = []
    for chunk in rows:
        active = active_by_cid.get(chunk.citation_id)
        has_active = active is not None
        if display_approved is True and not has_active:
            continue
        if display_approved is False and has_active:
            continue
        safety_passed = passage_is_safe(chunk.content)
        retrieval_eligible = bool(
            active is not None
            and verify_display_approval(chunk, source, active)
            and safety_passed
        )
        filtered.append(
            KnowledgeChunkSummary(
                citation_id=chunk.citation_id,
                source_id=chunk.source_id,
                source_version=chunk.source_version,
                chunk_key=chunk.chunk_key,
                revision=chunk.revision,
                language=chunk.language,
                topic=chunk.topic,  # type: ignore[arg-type]
                tradition=chunk.tradition,
                locator=dict(chunk.locator or {}),
                applicability=dict(chunk.applicability or {}),
                content_preview=_chunk_preview(chunk.content),
                content_sha256=chunk.content_sha256,
                editorial_status=chunk.editorial_status,  # type: ignore[arg-type]
                editorial_review=chunk.editorial_review,
                editorial_reviewed_by=chunk.editorial_reviewed_by,
                editorial_reviewed_at=chunk.editorial_reviewed_at,
                has_active_display_approval=has_active,
                display_approval_status=(
                    "active"
                    if has_active
                    else latest_status_by_cid.get(chunk.citation_id)  # type: ignore[arg-type]
                ),
                retrieval_eligible=retrieval_eligible,
                safety_passed=safety_passed,
            )
        )

    total = len(filtered)
    return KnowledgeChunkListResponse(
        items=filtered[offset : offset + limit],
        total=total,
        limit=limit,
        offset=offset,
    )


def get_source_chunk_detail(
    db: Session,
    *,
    actor_id: uuid.UUID,
    source_id: str,
    version: int,
    chunk_key: str,
) -> KnowledgeChunkDetail:
    verify_active_editorial_admin(db, actor_id)
    source = db.get(KnowledgeSource, (source_id, version))
    if source is None:
        raise KnowledgeNotFoundError("Knowledge source release not found")
    chunk = db.scalar(
        select(KnowledgeChunk).where(
            KnowledgeChunk.source_id == source_id,
            KnowledgeChunk.source_version == version,
            KnowledgeChunk.chunk_key == chunk_key,
        )
    )
    if chunk is None:
        raise KnowledgeNotFoundError("Knowledge chunk not found")
    active = db.scalar(
        select(KnowledgeDisplayApproval).where(
            KnowledgeDisplayApproval.citation_id == chunk.citation_id,
            KnowledgeDisplayApproval.status == "active",
        )
    )
    safety_passed = passage_is_safe(chunk.content)
    retrieval_eligible = bool(
        active is not None and verify_display_approval(chunk, source, active) and safety_passed
    )
    return KnowledgeChunkDetail(
        citation_id=chunk.citation_id,
        source_id=chunk.source_id,
        source_version=chunk.source_version,
        chunk_key=chunk.chunk_key,
        revision=chunk.revision,
        language=chunk.language,
        topic=chunk.topic,  # type: ignore[arg-type]
        tradition=chunk.tradition,
        locator=dict(chunk.locator or {}),
        applicability=dict(chunk.applicability or {}),
        content=chunk.content,
        content_sha256=chunk.content_sha256,
        editorial_status=chunk.editorial_status,  # type: ignore[arg-type]
        editorial_review=chunk.editorial_review,
        editorial_reviewed_by=chunk.editorial_reviewed_by,
        editorial_reviewed_at=chunk.editorial_reviewed_at,
        safety_passed=safety_passed,
        active_display_approval=_to_approval_record(active) if active is not None else None,
        retrieval_eligible=retrieval_eligible,
    )


def list_source_display_approvals(
    db: Session,
    *,
    actor_id: uuid.UUID,
    source_id: str,
    version: int,
    status: str | None = None,
    citation_id_filter: str | None = None,
    limit: int = 20,
    offset: int = 0,
) -> DisplayApprovalListResponse:
    verify_active_editorial_admin(db, actor_id)
    source = db.get(KnowledgeSource, (source_id, version))
    if source is None:
        raise KnowledgeNotFoundError("Knowledge source release not found")

    predicates = [
        KnowledgeDisplayApproval.source_id == source_id,
        KnowledgeDisplayApproval.source_version == version,
    ]
    if status is not None:
        predicates.append(KnowledgeDisplayApproval.status == status)
    if citation_id_filter is not None and citation_id_filter.strip():
        predicates.append(KnowledgeDisplayApproval.citation_id == citation_id_filter.strip())

    total = int(
        db.scalar(select(func.count(KnowledgeDisplayApproval.id)).where(and_(*predicates))) or 0
    )
    rows = list(
        db.scalars(
            select(KnowledgeDisplayApproval)
            .where(and_(*predicates))
            .order_by(
                KnowledgeDisplayApproval.approved_at.desc(),
                KnowledgeDisplayApproval.id.asc(),
            )
            .limit(limit)
            .offset(offset)
        ).all()
    )
    return DisplayApprovalListResponse(
        items=[_to_approval_record(row) for row in rows],
        total=total,
        limit=limit,
        offset=offset,
    )


def assert_source_manifest_digest(
    db: Session,
    *,
    source_id: str,
    version: int,
    expected_manifest_sha256: str,
) -> KnowledgeSource:
    source = db.get(KnowledgeSource, (source_id, version))
    if source is None:
        raise KnowledgeNotFoundError("Knowledge source release not found")
    if not hmac.compare_digest(source.manifest_sha256, expected_manifest_sha256):
        raise KnowledgeAdminValidationError(
            "Source manifest digest does not match expected digest",
            code="digest_mismatch",
        )
    return source


def resolve_chunk_for_action(
    db: Session,
    *,
    source_id: str,
    version: int,
    chunk_key: str,
    expected_citation_id: str,
    expected_content_sha256: str | None = None,
) -> KnowledgeChunk:
    chunk = db.scalar(
        select(KnowledgeChunk).where(
            KnowledgeChunk.source_id == source_id,
            KnowledgeChunk.source_version == version,
            KnowledgeChunk.chunk_key == chunk_key,
        )
    )
    if chunk is None:
        raise KnowledgeNotFoundError("Knowledge chunk not found")
    if chunk.citation_id != expected_citation_id:
        raise KnowledgeAdminValidationError(
            "Chunk citation identifier does not match inspected passage",
            code="citation_mismatch",
        )
    if expected_content_sha256 is not None and not hmac.compare_digest(
        chunk.content_sha256, expected_content_sha256
    ):
        raise KnowledgeAdminValidationError(
            "Chunk content digest does not match expected SHA-256",
            code="digest_mismatch",
        )
    return chunk


def _manifest_digest(manifest: Manifest) -> str:
    serialized = manifest.model_dump(mode="json")
    serialized["source"]["rights"]["permitted_uses"].sort()
    return sha256(canonical_bytes(serialized))


def _check_manifest_lineage_read_only(
    db: Session, manifest: Manifest, digest: str
) -> tuple[bool, str | None]:
    src = manifest.source
    existing = db.get(KnowledgeSource, (src.source_id, src.version))
    if existing is not None:
        if existing.manifest_sha256 != digest:
            return False, "Release already exists with different immutable content"
        return True, None
    if src.supersedes_version is not None:
        earlier = db.get(KnowledgeSource, (src.source_id, src.supersedes_version))
        if earlier is None:
            return False, "Superseded release does not exist"
        previous: dict[str, KnowledgeChunk] = {}
        for prev_chunk in db.scalars(
            select(KnowledgeChunk)
            .where(
                KnowledgeChunk.source_id == src.source_id,
                KnowledgeChunk.source_version < src.version,
            )
            .order_by(KnowledgeChunk.source_version.desc())
        ):
            previous.setdefault(prev_chunk.chunk_key, prev_chunk)
        for chunk in manifest.chunks:
            prior = previous.get(chunk.key)
            if prior is not None and (
                chunk.revision < prior.revision
                or (
                    chunk.revision == prior.revision
                    and (
                        chunk.content_sha256 != prior.content_sha256
                        or chunk.locator.model_dump(mode="json", exclude_none=True) != prior.locator
                        or chunk.applicability.model_dump(mode="json", exclude_none=True)
                        != prior.applicability
                    )
                )
            ):
                return False, "Changed chunk requires a new logical revision"
    return False, None


def validate_manifest_upload(
    db: Session,
    *,
    actor_id: uuid.UUID,
    raw_json: str,
) -> tuple[Manifest, ManifestValidationPreview]:
    """Validate bounded JSON manifest upload without fetching URLs or writing to the database."""
    verify_active_editorial_admin(db, actor_id)
    try:
        raw_bytes = raw_json.encode("utf-8")
    except UnicodeEncodeError as exc:
        raise KnowledgeAdminValidationError(
            "Manifest must be valid UTF-8 JSON", code="invalid_manifest"
        ) from exc

    if len(raw_bytes) > MAX_MANIFEST_UPLOAD_BYTES:
        raise KnowledgeAdminValidationError(
            f"Manifest exceeds maximum size of {MAX_MANIFEST_UPLOAD_BYTES} bytes",
            code="manifest_too_large",
        )

    def _unique_keys(pairs: list[tuple[str, object]]) -> dict[str, object]:
        result = dict(pairs)
        if len(result) != len(pairs):
            raise ValueError("Duplicate JSON keys in manifest")
        return result

    try:
        decoded = json.loads(raw_bytes, object_pairs_hook=_unique_keys)
    except ValueError as exc:
        raise KnowledgeAdminValidationError(
            f"Invalid manifest JSON: {exc}", code="invalid_manifest"
        ) from exc

    if not isinstance(decoded, dict):
        raise KnowledgeAdminValidationError(
            "Manifest JSON root must be an object", code="invalid_manifest"
        )
    raw_chunks = decoded.get("chunks")
    if isinstance(raw_chunks, list) and len(raw_chunks) > MAX_MANIFEST_UPLOAD_CHUNKS:
        raise KnowledgeAdminValidationError(
            f"Manifest exceeds maximum of {MAX_MANIFEST_UPLOAD_CHUNKS} passages per release",
            code="too_many_chunks",
        )

    try:
        manifest = parse_manifest(raw_bytes)
    except (ValidationError, ValueError) as exc:
        raise KnowledgeAdminValidationError(
            f"Manifest validation failed: {exc}", code="invalid_manifest"
        ) from exc

    if len(manifest.chunks) > MAX_MANIFEST_UPLOAD_CHUNKS:
        raise KnowledgeAdminValidationError(
            f"Manifest exceeds maximum of {MAX_MANIFEST_UPLOAD_CHUNKS} passages per release",
            code="too_many_chunks",
        )
    if manifest.source.collection == "test":
        raise KnowledgeAdminValidationError(
            "Test-collection manifests cannot be imported through the production editorial console",
            code="test_collection_forbidden",
        )

    digest = _manifest_digest(manifest)
    try:
        identical_exists, conflict_reason = _check_manifest_lineage_read_only(db, manifest, digest)
    except ManifestConflict as exc:
        identical_exists, conflict_reason = False, str(exc)

    src = manifest.source
    rights_dict = src.rights.model_dump(mode="json")
    rights_dict["permitted_uses"] = sorted(rights_dict["permitted_uses"])
    preview = ManifestValidationPreview(
        source_id=src.source_id,
        version=src.version,
        supersedes_version=src.supersedes_version,
        tier=src.tier,
        collection=src.collection,
        title=src.title,
        author=src.author,
        translator=src.translator,
        edition=src.edition,
        language=src.language,
        tradition=src.tradition,
        rights_status=src.rights.status,
        rights=rights_dict,
        manifest_sha256=digest,
        content_sha256=src.content_sha256,
        artifact_sha256=src.artifact_sha256,
        chunk_count=len(manifest.chunks),
        identical_exists=identical_exists,
        conflict_reason=conflict_reason,
        chunks=[
            ManifestChunkPreview(
                key=chunk.key,
                revision=chunk.revision,
                citation_id=citation_id(src, chunk),
                language=chunk.language,
                topic=chunk.applicability.topic,
                content_sha256=chunk.content_sha256,
                safety_passed=passage_is_safe(chunk.text),
            )
            for chunk in sorted(manifest.chunks, key=lambda c: c.key)
        ],
    )
    return manifest, preview
