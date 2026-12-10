"""Revalidate synthetic publication against its current accepted revision and grant."""

from dataclasses import dataclass
from datetime import UTC, datetime
from uuid import UUID

from pydantic import HttpUrl, ValidationError
from sqlalchemy import select, text
from sqlalchemy.orm import Session

from app.api.schemas.contributions import (
    DraftContent,
    RightsDeclaration,
    contains_private_or_markup,
)
from app.db.models.knowledge import KnowledgeChunk, KnowledgeDisplayApproval, KnowledgeSource
from app.db.models.tier1 import Tier1Publication
from app.db.models.user import User
from app.knowledge.evidence_purpose import explains_rule
from app.knowledge.practitioner_promotion import (
    PromotionBinding,
    PublicationAuthorization,
    PublicationPermission,
    promotion_source_id,
    qualification_blockers,
)
from app.knowledge.provenance import SERVING_USES, Rights, sha256
from app.knowledge.tier1_scope import enabled

TERMS = "synthetic-academic-publication-v1"
JURISDICTIONS = frozenset({"NP"})
LABEL = "Synthetic academic demonstration"
REFERENCE = "synthetic-local-academic-only"


@dataclass(frozen=True)
class Candidate:
    binding: PromotionBinding
    content: DraftContent
    owner_id: UUID
    decision_by: UUID
    decided_at: datetime


def candidate(db: Session, entry_id: UUID, now: datetime) -> Candidate | None:
    row = (
        db.execute(
            text("""
        SELECT * FROM public.tier1_accepted_candidates WHERE contribution_id = :entry
    """),
            {"entry": entry_id},
        )
        .mappings()
        .one_or_none()
    )
    if row is None:
        return None
    try:
        if (
            any(
                row["rights"].get(flag) is not True
                for flag in (
                    "original_authorship",
                    "submission_rights",
                    "scope_consent",
                    "attribution_consent",
                )
            )
            or not {"scope", "terms_version"} <= row["rights"].keys()
        ):
            return None
        rights = RightsDeclaration.model_validate(row["rights"])
        content = DraftContent.model_validate(row["content"])
        if (
            content.digest() != rights.digest
            or contains_private_or_markup(rights.attribution)
            or "\n" in rights.attribution
            or rights.credential_approved_at != row["credential_approved_at"]
            or not rights.credential_approved_at <= rights.accepted_at <= row["decided_at"] <= now
        ):
            return None
        return Candidate(
            PromotionBinding(
                contribution_id=entry_id,
                revision=row["revision"],
                digest=rights.digest,
                language=content.language,
                applicability=content.applicability,
                attribution=rights.attribution,
                credential_approved_at=rights.credential_approved_at,
            ),
            content,
            row["owner_id"],
            row["decided_by"],
            row["decided_at"],
        )
    except (AttributeError, TypeError, ValidationError):
        return None


def authorizer_active(db: Session, actor: UUID) -> bool:
    return (
        db.scalar(
            select(User.id).where(
                User.id == actor,
                User.role == "admin",
                User.is_active.is_(True),
                User.deleted_at.is_(None),
                User.email.like("tier1-%@example.com"),
            )
        )
        is not None
    )


def read_permission(record: Tier1Publication, target: Candidate) -> PublicationPermission | None:
    try:
        grant = PublicationPermission.model_validate(record.permission)
        if (
            grant.terms_version == TERMS
            and grant.audience == "academic"
            and grant.jurisdictions == JURISDICTIONS
            and grant.uses == SERVING_USES
            and grant.granted_at >= target.decided_at
            and grant.binding == target.binding
        ):
            return grant
    except ValidationError:
        pass
    return None


def qualified(db: Session, record: Tier1Publication, target: Candidate, now: datetime) -> bool:
    if (
        record.revoked_at is not None
        or record.revision != target.binding.revision
        or record.source_id != promotion_source_id(target.binding.contribution_id)
        or record.authorizer_id is None
        or record.authorizer_id == target.decision_by
    ):
        return False
    try:
        authorization = PublicationAuthorization.model_validate(record.authorization)
    except ValidationError:
        return False
    return (
        authorization.authorized_by == record.authorizer_id
        and not qualification_blockers(
            target.binding,
            owner_id=target.owner_id,
            now=now,
            release_exists=False,
            permission=read_permission(record, target),
            authorization=authorization,
            lifecycle_qualified=True,
        )
        and authorizer_active(db, authorization.authorized_by)
    )


def corpus_rights(target: Candidate, published_at: datetime) -> Rights:
    return Rights(
        status="licensed",
        basis=TERMS,
        holder_or_custodian=target.binding.attribution,
        evidence=(HttpUrl("https://example.test/kundali/synthetic-academic-publication"),),
        attribution=target.binding.attribution,
        jurisdictions=("NP",),
        permitted_uses=frozenset(("reproduce", "redistribute", "adapt")),
        reviewed_on=published_at.date(),
        review_reference=REFERENCE,
    )


def active_tier1(
    db: Session,
    chunk: KnowledgeChunk,
    source: KnowledgeSource,
    approval: KnowledgeDisplayApproval,
) -> bool:
    if not enabled(db):
        return False
    now = datetime.now(UTC)
    record = db.scalar(
        select(Tier1Publication)
        .where(
            Tier1Publication.source_id == source.source_id,
            Tier1Publication.revoked_at.is_(None),
        )
        .execution_options(populate_existing=True)
    )
    if record is None or record.published_at is None or not record.published_at <= now:
        return False
    target = candidate(db, record.contribution_id, now)
    if target is None or not qualified(db, record, target, now):
        return False
    content = target.content
    try:
        rights = Rights.model_validate(source.rights)
    except ValidationError:
        return False
    return (
        source.version == 1
        and source.artifact_sha256 == target.binding.digest
        and source.published_by == record.authorizer_id
        and source.published_at == record.published_at
        and source.bibliography == bibliography(target)
        and rights == corpus_rights(target, record.published_at.astimezone(UTC))
        and chunk.citation_id == f"{record.source_id}@1/passage@1"
        and chunk.revision == 1
        and chunk.editorial_reviewed_by == target.decision_by
        and chunk.editorial_reviewed_at == target.decided_at
        and chunk.content == content.passage
        and source.content_sha256 == sha256(chunk.content.encode("utf-8"))
        and chunk.language == content.language
        and chunk.topic == content.applicability.topic
        and chunk.applicability == content.applicability.model_dump(mode="json")
        and approval.approved_by == record.authorizer_id
        and approval.approved_at == record.published_at
        and explains_rule(content.applicability, approval.review_reference)
    )


def bibliography(target: Candidate) -> dict[str, object]:
    return {"title": target.content.title, "author": target.binding.attribution, "edition": LABEL}
