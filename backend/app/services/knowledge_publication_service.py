"""Controlled, transactional knowledge publication and exact-text display approval services."""

from __future__ import annotations

import hmac
import uuid
from dataclasses import dataclass
from datetime import UTC, datetime
from unicodedata import category

from pydantic import TypeAdapter, ValidationError
from sqlalchemy import delete, select
from sqlalchemy.orm import Session

from app.ai.evidence_adequacy import is_reference_only
from app.ai.guardrails import passage_is_safe
from app.api.schemas.chat import MAX_CHAT_PASSAGE_CHARS
from app.core.clock import Clock
from app.core.permissions import Permission, has_permission
from app.db.models.knowledge import KnowledgeChunk, KnowledgeDisplayApproval, KnowledgeSource
from app.db.models.moderation import ModerationEvidence
from app.db.models.user import User
from app.knowledge.chunking import Applicability
from app.knowledge.evidence_purpose import (
    EXPLANATION_PREFIX,
    explains_rule,
    explanation_reference,
    parse_explanation_rule,
)
from app.knowledge.ingestion import (
    ImportResult,
    Manifest,
    ManifestConflict,
    _insert_release,
    manifest_digest,
)
from app.knowledge.provenance import (
    CLEARED,
    CONTRIBUTION_SOURCE_PREFIX,
    SERVING_USES,
    Rights,
    sha256,
)
from app.knowledge.retrieval import validated_citation, verify_display_approval
from app.services.account_locks import (
    AdministrativeAuthorizationError,
    lock_administration,
    lock_knowledge_exclusive,
    require_active_admin,
)
from app.services.audit_service import log_knowledge_action
from app.services.review_cleanup import purge_withdrawn_source_review_evidence

_RULE_ADAPTER: TypeAdapter[Applicability] = TypeAdapter(Applicability)


class KnowledgePublicationError(Exception):
    """Base error for controlled knowledge publication and approval operations."""


class KnowledgeAuthorizationError(KnowledgePublicationError):
    """Raised when an actor lacks active administrative publication authority."""


class KnowledgeNotFoundError(KnowledgePublicationError):
    """Raised when a target source release, chunk, or display approval is missing."""


class KnowledgeStateConflictError(KnowledgePublicationError):
    """Raised when the current publication, rights, or approval state forbids an operation."""


class KnowledgeNoUsablePassagesError(KnowledgeStateConflictError):
    """Raised when publication requires at least one usable active exact-text display approval."""


class KnowledgeValidationError(KnowledgePublicationError):
    """Raised when publication inputs, digests, applicability, or safety checks fail."""


@dataclass(frozen=True, slots=True)
class KnowledgeWithdrawalResult:
    """Outcome summary of withdrawing a published or staged knowledge release."""

    source_id: str
    version: int
    rights_withdrawn: bool
    revoked_approval_count: int
    purged_review_count: int
    review_evidence_erased: bool


def _utc_now(clock: Clock) -> datetime:
    current = clock.now()
    return current.astimezone(UTC) if current.tzinfo is not None else current.replace(tzinfo=UTC)


def _clean_text(value: str, *, field_name: str, min_len: int = 3, max_len: int = 500) -> str:
    if not isinstance(value, str):
        raise KnowledgeValidationError(f"{field_name} must be text")
    cleaned = value.strip()
    if len(cleaned) < min_len or len(cleaned) > max_len:
        raise KnowledgeValidationError(
            f"{field_name} must be between {min_len} and {max_len} characters"
        )
    if any(category(ch) in {"Cc", "Cf", "Cs"} for ch in cleaned):
        raise KnowledgeValidationError(f"{field_name} contains disallowed control characters")
    return cleaned


def _safe_public_label(value: object) -> str | None:
    if not isinstance(value, str):
        return None
    cleaned = value.strip()
    if not 1 <= len(cleaned) <= 250 or any(category(ch) in {"Cc", "Cf", "Cs"} for ch in cleaned):
        return None
    return cleaned


def _authorize_publication_actor(db: Session, actor_id: uuid.UUID) -> User:
    """Acquire L1 admin + L2 exclusive knowledge locks and verify active admin via SELECT only."""
    lock_administration(db)
    try:
        require_active_admin(db, actor_id)
    except AdministrativeAuthorizationError as exc:
        raise KnowledgeAuthorizationError("Active administrator authorization required") from exc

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
    lock_knowledge_exclusive(db)
    return actor


def _lock_source(db: Session, source_id: str, version: int) -> KnowledgeSource:
    if source_id.startswith(CONTRIBUTION_SOURCE_PREFIX):
        raise KnowledgeNotFoundError("Knowledge source release not found")
    source = db.scalar(
        select(KnowledgeSource)
        .where(
            KnowledgeSource.source_id == source_id,
            KnowledgeSource.version == version,
        )
        .with_for_update()
        .execution_options(populate_existing=True)
    )
    if source is None:
        raise KnowledgeNotFoundError("Knowledge source release not found")
    return source


def _lock_source_lineage(db: Session, source_id: str) -> list[KnowledgeSource]:
    if source_id.startswith(CONTRIBUTION_SOURCE_PREFIX):
        raise KnowledgeNotFoundError("Knowledge source release not found")
    return list(
        db.scalars(
            select(KnowledgeSource)
            .where(KnowledgeSource.source_id == source_id)
            .order_by(KnowledgeSource.version.asc())
            .with_for_update()
            .execution_options(populate_existing=True)
        ).all()
    )


def _lock_chunk_and_source(db: Session, citation_id: str) -> tuple[KnowledgeChunk, KnowledgeSource]:
    """Lock KnowledgeSource first (L4.5), then KnowledgeChunk (L4.6) to keep lock order acyclic."""
    ref = db.execute(
        select(KnowledgeChunk.source_id, KnowledgeChunk.source_version).where(
            KnowledgeChunk.citation_id == citation_id
        )
    ).one_or_none()
    if ref is None:
        raise KnowledgeNotFoundError("Knowledge chunk not found")
    source_id, source_version = ref
    source = _lock_source(db, source_id, source_version)
    chunk = db.scalar(
        select(KnowledgeChunk)
        .where(KnowledgeChunk.citation_id == citation_id)
        .with_for_update()
        .execution_options(populate_existing=True)
    )
    if chunk is None:
        raise KnowledgeNotFoundError("Knowledge chunk not found")
    return chunk, source


def _validate_clearable_rights(source: KnowledgeSource) -> Rights:
    if source.collection != "production":
        raise KnowledgeStateConflictError(
            "Test-collection sources cannot be cleared or published for production serving"
        )
    if source.tier not in (2, 3):
        raise KnowledgeStateConflictError("Only Tier 2 and Tier 3 sources are eligible")
    if source.withdrawn_at is not None or source.rights_clearance_status == "withdrawn":
        raise KnowledgeStateConflictError("Withdrawn sources cannot be cleared or republished")
    try:
        rights = Rights.model_validate(source.rights)
    except ValidationError as exc:
        raise KnowledgeValidationError("Stored source rights failed schema validation") from exc
    if rights.status != source.rights_status or source.rights_status not in CLEARED:
        raise KnowledgeStateConflictError(
            "Source rights status is unresolved, excluded, or inconsistent"
        )
    if not SERVING_USES.issubset(rights.permitted_uses):
        raise KnowledgeStateConflictError(
            "Source rights do not include required reproduction and redistribution uses"
        )
    return rights


def _revoke_active_approvals_for_source(
    db: Session,
    *,
    source_id: str,
    version: int,
    actor_id: uuid.UUID,
    now: datetime,
    target_status: str,
    reason: str,
) -> list[KnowledgeDisplayApproval]:
    approvals = list(
        db.scalars(
            select(KnowledgeDisplayApproval)
            .where(
                KnowledgeDisplayApproval.source_id == source_id,
                KnowledgeDisplayApproval.source_version == version,
                KnowledgeDisplayApproval.status == "active",
            )
            .order_by(KnowledgeDisplayApproval.id.asc())
            .with_for_update()
            .execution_options(populate_existing=True)
        ).all()
    )
    for approval in approvals:
        approval.status = target_status
        approval.revoked_by = actor_id
        approval.revoked_at = now
        approval.revocation_reason = reason
    _purge_moderation_copies(db, [approval.id for approval in approvals])
    return approvals


def _revoke_active_approval_for_chunk(
    db: Session,
    *,
    citation_id: str,
    actor_id: uuid.UUID,
    now: datetime,
    reason: str,
) -> KnowledgeDisplayApproval | None:
    approval = _lock_active_display(db, citation_id)
    if approval is None:
        return None
    approval.status = "revoked"
    approval.revoked_by = actor_id
    approval.revoked_at = now
    approval.revocation_reason = reason
    _purge_moderation_copies(db, [approval.id])
    return approval


def _purge_moderation_copies(db: Session, approvals: list[uuid.UUID]) -> None:
    if approvals:
        db.execute(
            delete(ModerationEvidence)
            .where(ModerationEvidence.approval_id.in_(approvals))
            .execution_options(synchronize_session=False)
        )


def ingest_draft_manifest(
    db: Session,
    *,
    manifest: Manifest,
    actor_id: uuid.UUID,
    allow_test: bool = False,
    ip: str | None = None,
) -> ImportResult:
    """Ingest a validated manifest strictly as a disabled, pending-clearance draft release."""
    if manifest.source.collection == "test" and not allow_test:
        raise KnowledgeValidationError("Test manifests require explicit test-mode import")
    digest = manifest_digest(manifest)

    try:
        _authorize_publication_actor(db, actor_id)
        if manifest.source.supersedes_version is not None:
            _lock_source_lineage(db, manifest.source.source_id)
        try:
            result = _insert_release(db, manifest, digest)
        except ManifestConflict as exc:
            raise KnowledgeStateConflictError(str(exc)) from exc

        if result.inserted:
            log_knowledge_action(
                db,
                action="knowledge:ingest_draft",
                actor_id=actor_id,
                target_type="knowledge_source",
                target_id=f"{result.source_id}@{result.version}",
                ip=ip,
                metadata={
                    "source_id": result.source_id,
                    "source_version": result.version,
                    "collection": manifest.source.collection,
                    "tier": manifest.source.tier,
                    "rights_status": manifest.source.rights.status,
                    "rights_clearance_status": "pending",
                    "chunk_count": result.chunk_count,
                },
            )
        db.commit()
        return result
    except Exception:
        db.rollback()
        raise


def clear_source_rights(
    db: Session,
    *,
    source_id: str,
    version: int,
    actor_id: uuid.UUID,
    review_reference: str,
    clock: Clock,
    expected_manifest_sha256: str | None = None,
    ip: str | None = None,
) -> KnowledgeSource:
    """Record explicit human rights clearance separately from a manifest's asserted rights."""
    cleaned_ref = _clean_text(review_reference, field_name="review_reference")
    now = _utc_now(clock)

    try:
        _authorize_publication_actor(db, actor_id)
        source = _lock_source(db, source_id, version)
        if expected_manifest_sha256 is not None and not hmac.compare_digest(
            source.manifest_sha256, expected_manifest_sha256
        ):
            raise KnowledgeValidationError("Source manifest digest does not match expected digest")
        _validate_clearable_rights(source)

        source.rights_clearance_status = "cleared"
        source.rights_cleared_by = actor_id
        source.rights_cleared_at = now
        source.rights_clearance_reference = cleaned_ref
        db.flush()

        log_knowledge_action(
            db,
            action="knowledge:rights_clear",
            actor_id=actor_id,
            target_type="knowledge_source",
            target_id=f"{source.source_id}@{source.version}",
            ip=ip,
            metadata={
                "source_id": source.source_id,
                "source_version": source.version,
                "collection": source.collection,
                "tier": source.tier,
                "rights_status": source.rights_status,
                "rights_clearance_status": source.rights_clearance_status,
            },
        )
        db.commit()
        db.refresh(source)
        return source
    except Exception:
        db.rollback()
        raise


def reject_source_rights(
    db: Session,
    *,
    source_id: str,
    version: int,
    actor_id: uuid.UUID,
    reason: str,
    clock: Clock,
    ip: str | None = None,
) -> KnowledgeSource:
    """Mark a disabled source release as rights-rejected and revoke any staged display approvals."""
    cleaned_reason = _clean_text(reason, field_name="reason")
    now = _utc_now(clock)

    try:
        _authorize_publication_actor(db, actor_id)
        source = _lock_source(db, source_id, version)
        if source.enabled:
            raise KnowledgeStateConflictError(
                "Enabled source release must be withdrawn rather than rights-rejected"
            )
        if source.rights_clearance_status == "withdrawn":
            raise KnowledgeStateConflictError("Source rights are already permanently withdrawn")

        revoked = _revoke_active_approvals_for_source(
            db,
            source_id=source_id,
            version=version,
            actor_id=actor_id,
            now=now,
            target_status="revoked",
            reason=f"Rights rejected: {cleaned_reason}",
        )
        source.rights_clearance_status = "rejected"
        source.rights_cleared_by = actor_id
        source.rights_cleared_at = now
        source.rights_clearance_reference = cleaned_reason
        db.flush()

        log_knowledge_action(
            db,
            action="knowledge:rights_reject",
            actor_id=actor_id,
            target_type="knowledge_source",
            target_id=f"{source.source_id}@{source.version}",
            ip=ip,
            metadata={
                "source_id": source.source_id,
                "source_version": source.version,
                "collection": source.collection,
                "tier": source.tier,
                "rights_status": source.rights_status,
                "rights_clearance_status": source.rights_clearance_status,
                "revoked_approval_count": len(revoked),
            },
        )
        db.commit()
        db.refresh(source)
        return source
    except Exception:
        db.rollback()
        raise


def approve_chunk_editorial(
    db: Session,
    *,
    citation_id: str,
    actor_id: uuid.UUID,
    review_reference: str,
    clock: Clock,
    expected_content_sha256: str | None = None,
    ip: str | None = None,
) -> KnowledgeChunk:
    """Record accountable editorial approval for a single production knowledge chunk."""
    cleaned_ref = _clean_text(review_reference, field_name="review_reference")
    now = _utc_now(clock)

    try:
        _authorize_publication_actor(db, actor_id)
        chunk, source = _lock_chunk_and_source(db, citation_id)
        if source.collection != "production":
            raise KnowledgeStateConflictError(
                "Test-collection chunks cannot be editorially approved"
            )
        if source.withdrawn_at is not None or source.rights_clearance_status == "withdrawn":
            raise KnowledgeStateConflictError(
                "Chunks belonging to a withdrawn source cannot be approved"
            )

        computed_digest = sha256(chunk.content.encode("utf-8"))
        if not hmac.compare_digest(computed_digest, chunk.content_sha256):
            raise KnowledgeValidationError("Stored chunk content digest does not match content")
        if expected_content_sha256 is not None and not hmac.compare_digest(
            chunk.content_sha256, expected_content_sha256
        ):
            raise KnowledgeValidationError("Chunk content digest does not match expected digest")

        try:
            rule = _RULE_ADAPTER.validate_python(chunk.applicability)
        except ValidationError as exc:
            raise KnowledgeValidationError("Chunk applicability metadata is invalid") from exc
        if rule.topic != chunk.topic:
            raise KnowledgeValidationError("Chunk applicability topic mismatch")

        chunk.editorial_status = "approved"
        chunk.editorial_review = cleaned_ref
        chunk.editorial_reviewed_by = actor_id
        chunk.editorial_reviewed_at = now
        db.flush()

        log_knowledge_action(
            db,
            action="knowledge:chunk_approve",
            actor_id=actor_id,
            target_type="knowledge_chunk",
            target_id=chunk.citation_id,
            ip=ip,
            metadata={
                "source_id": chunk.source_id,
                "source_version": chunk.source_version,
                "citation_id": chunk.citation_id,
                "language": chunk.language,
                "editorial_status": chunk.editorial_status,
            },
        )
        db.commit()
        db.refresh(chunk)
        return chunk
    except Exception:
        db.rollback()
        raise


def reject_chunk_editorial(
    db: Session,
    *,
    citation_id: str,
    actor_id: uuid.UUID,
    reason: str,
    clock: Clock,
    ip: str | None = None,
) -> KnowledgeChunk:
    """Reject a knowledge chunk editorially and revoke any active display approval for it."""
    cleaned_reason = _clean_text(reason, field_name="reason")
    now = _utc_now(clock)

    try:
        _authorize_publication_actor(db, actor_id)
        chunk, source = _lock_chunk_and_source(db, citation_id)
        if source.collection != "production":
            raise KnowledgeStateConflictError("Test-collection chunks cannot be modified here")

        revoked = _revoke_active_approval_for_chunk(
            db,
            citation_id=chunk.citation_id,
            actor_id=actor_id,
            now=now,
            reason=f"Editorial rejection: {cleaned_reason}",
        )
        chunk.editorial_status = "rejected"
        chunk.editorial_review = cleaned_reason
        chunk.editorial_reviewed_by = actor_id
        chunk.editorial_reviewed_at = now
        db.flush()

        log_knowledge_action(
            db,
            action="knowledge:chunk_reject",
            actor_id=actor_id,
            target_type="knowledge_chunk",
            target_id=chunk.citation_id,
            ip=ip,
            metadata={
                "source_id": chunk.source_id,
                "source_version": chunk.source_version,
                "citation_id": chunk.citation_id,
                "language": chunk.language,
                "editorial_status": chunk.editorial_status,
                "revoked_approval_count": 1 if revoked is not None else 0,
            },
        )
        db.commit()
        db.refresh(chunk)
        return chunk
    except Exception:
        db.rollback()
        raise


def _lock_display_target(db: Session, citation_id: str) -> tuple[KnowledgeChunk, KnowledgeSource]:
    """Lock the source lineage before locking the passage, and exclude superseded releases."""
    ref = db.execute(
        select(KnowledgeChunk.source_id, KnowledgeChunk.source_version).where(
            KnowledgeChunk.citation_id == citation_id
        )
    ).one_or_none()
    if ref is None:
        raise KnowledgeNotFoundError("Knowledge chunk not found")
    source_id, source_version = ref
    lineage = _lock_source_lineage(db, source_id)
    source = next((row for row in lineage if row.version == source_version), None)
    if source is None:
        raise KnowledgeNotFoundError("Knowledge source release not found")
    chunk = db.scalar(
        select(KnowledgeChunk)
        .where(KnowledgeChunk.citation_id == citation_id)
        .with_for_update()
        .execution_options(populate_existing=True)
    )
    if chunk is None:
        raise KnowledgeNotFoundError("Knowledge chunk not found")
    if any(
        sibling.version > source.version and sibling.published_at is not None for sibling in lineage
    ):
        raise KnowledgeStateConflictError(
            "A newer version of this source has already been published"
        )
    return chunk, source


def _lock_active_display(db: Session, citation_id: str) -> KnowledgeDisplayApproval | None:
    return db.scalar(
        select(KnowledgeDisplayApproval)
        .where(
            KnowledgeDisplayApproval.citation_id == citation_id,
            KnowledgeDisplayApproval.status == "active",
        )
        .with_for_update()
        .execution_options(populate_existing=True)
    )


def approve_passage_display(
    db: Session,
    *,
    citation_id: str,
    expected_content_sha256: str,
    expected_language: str,
    expected_source_version: int,
    actor_id: uuid.UUID,
    review_reference: str,
    clock: Clock,
    explanation_for: Applicability | None = None,
    ip: str | None = None,
) -> KnowledgeDisplayApproval:
    """Persist an exact-text display approval bound to citation, digest, language, and version."""
    cleaned_ref = _clean_text(review_reference, field_name="review_reference")
    if cleaned_ref.startswith(EXPLANATION_PREFIX):
        raise KnowledgeValidationError("Use the typed explanation_for field to attest purpose")
    now = _utc_now(clock)

    try:
        _authorize_publication_actor(db, actor_id)
        chunk, source = _lock_display_target(db, citation_id)

        rights = _validate_clearable_rights(source)
        if (
            source.rights_clearance_status != "cleared"
            or source.rights_cleared_at is None
            or not source.rights_clearance_reference
            or not source.rights_clearance_reference.strip()
        ):
            raise KnowledgeStateConflictError(
                "Source rights clearance is required before exact-text display approval"
            )
        if (
            chunk.editorial_status != "approved"
            or not chunk.editorial_review
            or not chunk.editorial_review.strip()
            or chunk.editorial_reviewed_at is None
        ):
            raise KnowledgeStateConflictError(
                "Chunk editorial approval is required before exact-text display approval"
            )

        if (
            chunk.source_version != expected_source_version
            or source.version != expected_source_version
        ):
            raise KnowledgeValidationError("Chunk source version does not match expected version")
        if chunk.language != expected_language:
            raise KnowledgeValidationError("Chunk language does not match expected language")

        computed_digest = sha256(chunk.content.encode("utf-8"))
        if not hmac.compare_digest(
            computed_digest, chunk.content_sha256
        ) or not hmac.compare_digest(chunk.content_sha256, expected_content_sha256):
            raise KnowledgeValidationError("Chunk content digest does not match expected SHA-256")

        if not passage_is_safe(chunk.content):
            raise KnowledgeValidationError("Chunk text failed display safety screening")
        if explanation_for is not None:
            rule = parse_explanation_rule(chunk.applicability, topic=chunk.topic)
            if rule != explanation_for or is_reference_only(chunk.content, explanation_for):
                raise KnowledgeValidationError("Explanation purpose does not match the passage")
            cleaned_ref = explanation_reference(explanation_for, cleaned_ref)
        if (
            _safe_public_label(source.bibliography.get("title")) is None
            or _safe_public_label(rights.attribution) is None
        ):
            raise KnowledgeValidationError(
                "Source citation labels failed public display validation"
            )

        existing_active = _lock_active_display(db, chunk.citation_id)
        if existing_active is not None:
            raise KnowledgeStateConflictError(
                "An active display approval already exists for this citation"
            )

        approval = KnowledgeDisplayApproval(
            citation_id=chunk.citation_id,
            source_id=chunk.source_id,
            source_version=chunk.source_version,
            content_sha256=chunk.content_sha256,
            language=chunk.language,
            status="active",
            approved_by=actor_id,
            approved_at=now,
            review_reference=cleaned_ref,
        )
        db.add(approval)
        db.flush()

        log_knowledge_action(
            db,
            action="knowledge:display_approve",
            actor_id=actor_id,
            target_type="knowledge_display_approval",
            target_id=str(approval.id),
            ip=ip,
            metadata={
                "source_id": approval.source_id,
                "source_version": approval.source_version,
                "citation_id": approval.citation_id,
                "language": approval.language,
                "approval_status": approval.status,
            },
        )
        db.commit()
        db.refresh(approval)
        return approval
    except Exception:
        db.rollback()
        raise


def explanation_review_rule(
    chunk: KnowledgeChunk, source: KnowledgeSource, approval: KnowledgeDisplayApproval
) -> Applicability | None:
    """Return the typed rule only when active evidence is fit to present for human review."""
    rule = parse_explanation_rule(chunk.applicability, topic=chunk.topic)
    if rule is None or not verify_display_approval(chunk, source, approval):
        return None
    citation = validated_citation(chunk, source)
    if (
        citation is None
        or not SERVING_USES.issubset(citation.rights.permitted_uses)
        or _safe_public_label(citation.bibliography.get("title")) is None
        or _safe_public_label(citation.rights.attribution) is None
        or len(chunk.content) > MAX_CHAT_PASSAGE_CHARS
        or not passage_is_safe(chunk.content)
        or is_reference_only(chunk.content, rule)
    ):
        return None
    return rule


def review_passage_explanation(
    db: Session,
    *,
    citation_id: str,
    expected_approval_id: uuid.UUID,
    expected_content_sha256: str,
    expected_language: str,
    expected_source_version: int,
    expected_applicability: Applicability,
    attest: bool,
    actor_id: uuid.UUID,
    review_reference: str,
    clock: Clock,
    ip: str | None = None,
) -> KnowledgeDisplayApproval:
    """Replace an inspected approval atomically, retaining its original decision and history."""
    cleaned_ref = _clean_text(review_reference, field_name="review_reference")
    if cleaned_ref.startswith(EXPLANATION_PREFIX):
        raise KnowledgeValidationError("Enter a review reference without an attestation marker")

    try:
        _authorize_publication_actor(db, actor_id)
        chunk, source = _lock_display_target(db, citation_id)
        current = _lock_active_display(db, citation_id)
        if current is None or current.id != expected_approval_id:
            raise KnowledgeStateConflictError(
                "The inspected display approval has changed. Refresh and inspect the passage again."
            )
        if (
            source.version != expected_source_version
            or chunk.language != expected_language
            or not hmac.compare_digest(chunk.content_sha256, expected_content_sha256)
            or parse_explanation_rule(chunk.applicability, topic=chunk.topic)
            != expected_applicability
        ):
            raise KnowledgeStateConflictError(
                "The inspected passage binding has changed. Refresh and inspect the passage again."
            )
        if not verify_display_approval(chunk, source, current):
            raise KnowledgeStateConflictError(
                "The inspected display approval is no longer valid for the published passage"
            )

        rule = explanation_review_rule(chunk, source, current)
        if rule is None:
            raise KnowledgeValidationError("Passage is ineligible for explanation review")
        if explains_rule(rule, current.review_reference) == attest:
            raise KnowledgeStateConflictError(
                "This explanation decision is already in effect. Refresh the passage."
            )

        now = _utc_now(clock)
        current.status = "superseded"
        current.revoked_by = actor_id
        current.revoked_at = now
        current.revocation_reason = (
            "Replaced by explanation attestation" if attest else "Explanation eligibility removed"
        )
        _purge_moderation_copies(db, [current.id])
        # Flush the old active row first to satisfy the partial unique index.
        # Both writes and the audit record commit together under the same locks.
        db.flush()
        replacement = KnowledgeDisplayApproval(
            citation_id=current.citation_id,
            source_id=current.source_id,
            source_version=current.source_version,
            content_sha256=current.content_sha256,
            language=current.language,
            status="active",
            approved_by=actor_id,
            approved_at=now,
            review_reference=explanation_reference(rule, cleaned_ref) if attest else cleaned_ref,
        )
        db.add(replacement)
        db.flush()
        log_knowledge_action(
            db,
            action="knowledge:explanation_attest" if attest else "knowledge:explanation_remove",
            actor_id=actor_id,
            target_type="knowledge_display_approval",
            target_id=str(replacement.id),
            ip=ip,
            metadata={
                "source_id": replacement.source_id,
                "source_version": replacement.source_version,
                "citation_id": replacement.citation_id,
                "language": replacement.language,
                "approval_status": replacement.status,
                "previous_approval_id": str(current.id),
            },
        )
        db.commit()
        db.refresh(replacement)
        return replacement
    except Exception:
        db.rollback()
        raise


def revoke_passage_display(
    db: Session,
    *,
    citation_id: str,
    actor_id: uuid.UUID,
    reason: str,
    clock: Clock,
    ip: str | None = None,
) -> KnowledgeDisplayApproval:
    """Revoke an active exact-text display approval while preserving historical traceability."""
    cleaned_reason = _clean_text(reason, field_name="reason")
    now = _utc_now(clock)

    try:
        _authorize_publication_actor(db, actor_id)
        ref = db.execute(
            select(
                KnowledgeDisplayApproval.source_id,
                KnowledgeDisplayApproval.source_version,
            ).where(
                KnowledgeDisplayApproval.citation_id == citation_id,
                KnowledgeDisplayApproval.status == "active",
            )
        ).one_or_none()
        if ref is None:
            raise KnowledgeNotFoundError("Active display approval not found for citation")
        _lock_source(db, ref[0], ref[1])
        approval = db.scalar(
            select(KnowledgeDisplayApproval)
            .where(
                KnowledgeDisplayApproval.citation_id == citation_id,
                KnowledgeDisplayApproval.status == "active",
            )
            .with_for_update()
            .execution_options(populate_existing=True)
        )
        if approval is None:
            raise KnowledgeNotFoundError("Active display approval not found for citation")

        approval.status = "revoked"
        approval.revoked_by = actor_id
        approval.revoked_at = now
        approval.revocation_reason = cleaned_reason
        _purge_moderation_copies(db, [approval.id])
        db.flush()

        log_knowledge_action(
            db,
            action="knowledge:display_revoke",
            actor_id=actor_id,
            target_type="knowledge_display_approval",
            target_id=str(approval.id),
            ip=ip,
            metadata={
                "source_id": approval.source_id,
                "source_version": approval.source_version,
                "citation_id": approval.citation_id,
                "language": approval.language,
                "approval_status": approval.status,
            },
        )
        db.commit()
        db.refresh(approval)
        return approval
    except Exception:
        db.rollback()
        raise


def publish_source_release(
    db: Session,
    *,
    source_id: str,
    version: int,
    actor_id: uuid.UUID,
    publication_review: str,
    clock: Clock,
    ip: str | None = None,
    require_display_approval: bool = False,
) -> KnowledgeSource:
    """Publish a rights-cleared release atomically, superseding any active prior version."""
    cleaned_review = _clean_text(publication_review, field_name="publication_review")
    now = _utc_now(clock)

    try:
        _authorize_publication_actor(db, actor_id)
        lineage = _lock_source_lineage(db, source_id)
        target = next((row for row in lineage if row.version == version), None)
        if target is None:
            raise KnowledgeNotFoundError("Knowledge source release not found")

        _validate_clearable_rights(target)
        if (
            target.rights_clearance_status != "cleared"
            or target.rights_cleared_at is None
            or not target.rights_clearance_reference
            or not target.rights_clearance_reference.strip()
        ):
            raise KnowledgeStateConflictError(
                "Source release requires human rights clearance before publication"
            )
        if target.enabled:
            raise KnowledgeStateConflictError("Source release is already enabled")
        if any(
            sibling.version > version and sibling.published_at is not None for sibling in lineage
        ):
            raise KnowledgeStateConflictError(
                "Cannot publish an older release after a newer version has been published"
            )

        approved_chunks_query = (
            select(KnowledgeChunk)
            .where(
                KnowledgeChunk.source_id == source_id,
                KnowledgeChunk.source_version == version,
                KnowledgeChunk.editorial_status == "approved",
                KnowledgeChunk.editorial_review.is_not(None),
                KnowledgeChunk.editorial_reviewed_at.is_not(None),
            )
            .execution_options(populate_existing=True)
        )
        if require_display_approval:
            approved_chunks_query = approved_chunks_query.order_by(
                KnowledgeChunk.citation_id.asc()
            ).with_for_update()
        approved_chunks = [
            chunk
            for chunk in db.scalars(approved_chunks_query).all()
            if chunk.editorial_review and chunk.editorial_review.strip()
        ]
        approved_chunk_count = len(approved_chunks)
        if approved_chunk_count == 0:
            raise KnowledgeStateConflictError(
                "At least one editorially approved chunk is required before source publication"
            )

        if require_display_approval:
            active_approvals = {
                row.citation_id: row
                for row in db.scalars(
                    select(KnowledgeDisplayApproval)
                    .where(
                        KnowledgeDisplayApproval.source_id == source_id,
                        KnowledgeDisplayApproval.source_version == version,
                        KnowledgeDisplayApproval.status == "active",
                    )
                    .order_by(KnowledgeDisplayApproval.id.asc())
                    .with_for_update()
                    .execution_options(populate_existing=True)
                ).all()
            }
            usable_count = 0
            for chunk in approved_chunks:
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
                    and approval.source_id == target.source_id
                    and approval.source_version == target.version
                    and approval.language == chunk.language
                    and bool(chunk.content_sha256)
                    and bool(approval.content_sha256)
                    and hmac.compare_digest(computed_digest, chunk.content_sha256)
                    and hmac.compare_digest(computed_digest, approval.content_sha256)
                    and passage_is_safe(chunk.content)
                ):
                    usable_count += 1
            if usable_count == 0:
                raise KnowledgeNoUsablePassagesError(
                    "At least one active exact-text display approval is required before "
                    "enabling this release from the editorial console."
                )

        for prior in lineage:
            if prior.version < version and prior.enabled:
                prior.enabled = False
                db.flush()
                superseded = _revoke_active_approvals_for_source(
                    db,
                    source_id=prior.source_id,
                    version=prior.version,
                    actor_id=actor_id,
                    now=now,
                    target_status="superseded",
                    reason=f"Superseded by {source_id}@{version}",
                )
                log_knowledge_action(
                    db,
                    action="knowledge:source_supersede",
                    actor_id=actor_id,
                    target_type="knowledge_source",
                    target_id=f"{prior.source_id}@{prior.version}",
                    ip=ip,
                    metadata={
                        "source_id": prior.source_id,
                        "source_version": prior.version,
                        "superseded_by_version": version,
                        "revoked_approval_count": len(superseded),
                    },
                )

        target.enabled = True
        target.publication_review = cleaned_review
        target.published_by = actor_id
        target.published_at = now
        db.flush()

        log_knowledge_action(
            db,
            action="knowledge:source_publish",
            actor_id=actor_id,
            target_type="knowledge_source",
            target_id=f"{target.source_id}@{target.version}",
            ip=ip,
            metadata={
                "source_id": target.source_id,
                "source_version": target.version,
                "collection": target.collection,
                "tier": target.tier,
                "rights_status": target.rights_status,
                "rights_clearance_status": target.rights_clearance_status,
                "chunk_count": approved_chunk_count,
            },
        )
        db.commit()
        db.refresh(target)
        return target
    except Exception:
        db.rollback()
        raise


def withdraw_source_release(
    db: Session,
    *,
    source_id: str,
    version: int,
    actor_id: uuid.UUID,
    reason: str,
    clock: Clock,
    rights_withdrawn: bool = False,
    ip: str | None = None,
) -> KnowledgeWithdrawalResult:
    """Withdraw a release, revoke display approvals, and purge withdrawn-rights evidence."""
    cleaned_reason = _clean_text(reason, field_name="reason")
    now = _utc_now(clock)

    try:
        _authorize_publication_actor(db, actor_id)
        source = _lock_source(db, source_id, version)

        revoked = _revoke_active_approvals_for_source(
            db,
            source_id=source_id,
            version=version,
            actor_id=actor_id,
            now=now,
            target_status="revoked",
            reason=f"Source withdrawn: {cleaned_reason}",
        )
        source.enabled = False
        source.withdrawn_by = actor_id
        source.withdrawn_at = now
        source.withdrawal_reason = cleaned_reason

        if rights_withdrawn:
            source.rights_clearance_status = "withdrawn"
            source.rights_cleared_by = actor_id
            source.rights_cleared_at = now
            source.rights_clearance_reference = cleaned_reason
            source.rights_status = "excluded"
            source.rights = {
                **dict(source.rights),
                "status": "excluded",
                "permitted_uses": [],
            }

        db.flush()

        purged_reviews = 0
        if rights_withdrawn:
            purged_reviews = purge_withdrawn_source_review_evidence(
                db,
                source_id=source_id,
                source_version=version,
                actor_id=actor_id,
                now=now,
                ip=ip,
            )

        log_knowledge_action(
            db,
            action="knowledge:source_withdraw",
            actor_id=actor_id,
            target_type="knowledge_source",
            target_id=f"{source.source_id}@{source.version}",
            ip=ip,
            metadata={
                "source_id": source.source_id,
                "source_version": source.version,
                "rights_status": source.rights_status,
                "rights_clearance_status": source.rights_clearance_status,
                "rights_withdrawn": rights_withdrawn,
                "revoked_approval_count": len(revoked),
                "purged_review_count": purged_reviews,
            },
        )
        db.commit()
        return KnowledgeWithdrawalResult(
            source_id=source.source_id,
            version=source.version,
            rights_withdrawn=rights_withdrawn,
            revoked_approval_count=len(revoked),
            purged_review_count=purged_reviews,
            review_evidence_erased=rights_withdrawn,
        )
    except Exception:
        db.rollback()
        raise


def reconcile_withdrawn_source_review_evidence(
    db: Session,
    *,
    source_id: str,
    version: int,
    actor_id: uuid.UUID,
    clock: Clock,
    ip: str | None = None,
) -> int:
    """Privileged recovery helper to physically erase unpurged reviews of a withdrawn source."""
    now = _utc_now(clock)
    try:
        _authorize_publication_actor(db, actor_id)
        source = _lock_source(db, source_id, version)
        if source.rights_status != "excluded" and source.rights_clearance_status != "withdrawn":
            raise KnowledgeStateConflictError(
                "Source release is not rights-withdrawn; use withdraw_source_release first"
            )
        purged = purge_withdrawn_source_review_evidence(
            db,
            source_id=source_id,
            source_version=version,
            actor_id=actor_id,
            now=now,
            ip=ip,
        )
        db.commit()
        return purged
    except Exception:
        db.rollback()
        raise


__all__ = [
    "KnowledgeAuthorizationError",
    "KnowledgeNotFoundError",
    "KnowledgeNoUsablePassagesError",
    "KnowledgePublicationError",
    "KnowledgeStateConflictError",
    "KnowledgeValidationError",
    "KnowledgeWithdrawalResult",
    "approve_chunk_editorial",
    "approve_passage_display",
    "clear_source_rights",
    "ingest_draft_manifest",
    "publish_source_release",
    "reconcile_withdrawn_source_review_evidence",
    "reject_chunk_editorial",
    "reject_source_rights",
    "review_passage_explanation",
    "revoke_passage_display",
    "withdraw_source_release",
]
