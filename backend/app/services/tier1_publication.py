"""Controlled publication of explicitly synthetic contributions in a local qualification DB."""

from datetime import datetime
from typing import Literal, TypedDict
from uuid import UUID, uuid4

from pydantic import StrictBool
from sqlalchemy import insert, select
from sqlalchemy.orm import Session

from app.ai.evidence_adequacy import is_reference_only
from app.api.schemas.chat import MAX_CHAT_PASSAGE_CHARS
from app.db.models import KnowledgeChunk, KnowledgeDisplayApproval, KnowledgeSource, User
from app.db.models.contribution import KnowledgeContribution
from app.db.models.tier1 import Tier1Publication
from app.knowledge.evidence_purpose import explanation_reference
from app.knowledge.practitioner_promotion import (
    PublicationAuthorization,
    PublicationPermission,
    promotion_source_id,
)
from app.knowledge.provenance import Digest, Record, Version, sha256
from app.knowledge.tier1_eligibility import (
    JURISDICTIONS,
    LABEL,
    REFERENCE,
    TERMS,
    Candidate,
    authorizer_active,
    bibliography,
    candidate,
    corpus_rights,
    qualified,
    read_permission,
)
from app.knowledge.tier1_scope import enabled
from app.services.account_locks import (
    lock_administration,
    lock_knowledge_exclusive,
    lock_knowledge_shared,
)
from app.services.audit_service import log_action
from app.services.contribution_service import ContributionError

Action = Literal["grant", "revoke", "authorize", "publish", "withdraw"]


class _ReleaseBinding(TypedDict):
    revision: int
    digest: str | None
    attribution: str | None


class ReleaseAction(Record):
    action: Action
    revision: Version
    digest: Digest
    confirm_synthetic: StrictBool
    confirm_rights: StrictBool = False
    confirm_explanation: StrictBool = False


class ReleaseStatus(Record):
    revision: Version
    digest: Digest | None
    attribution: str | None
    state: Literal[
        "unavailable",
        "permission_required",
        "authorization_required",
        "ready",
        "published",
        "retired",
    ]
    actions: tuple[Action, ...] = ()
    citation_id: str | None = None
    synthetic: Literal[True] = True


def _usable(target: Candidate) -> bool:
    passage = target.content.passage
    return len(passage) <= MAX_CHAT_PASSAGE_CHARS and not is_reference_only(
        passage, target.content.applicability
    )


def _context(
    db: Session, actor: UUID, entry: UUID, owner: bool, now: datetime
) -> tuple[Candidate | None, Tier1Publication | None]:
    if not enabled(db):
        raise ContributionError(404, "contribution_not_found")
    if owner:
        belongs = db.scalar(
            select(KnowledgeContribution.id)
            .join(User, User.id == KnowledgeContribution.owner_id)
            .where(
                KnowledgeContribution.id == entry,
                KnowledgeContribution.owner_id == actor,
                User.is_active.is_(True),
                User.deleted_at.is_(None),
            )
        )
        if belongs is None:
            raise ContributionError(404, "contribution_not_found")
    elif not authorizer_active(db, actor):
        raise ContributionError(403, "contribution_access_denied")
    target = candidate(db, entry, now)
    record = db.get(Tier1Publication, entry, populate_existing=True)
    if not owner and target is None and record is None:
        raise ContributionError(404, "contribution_not_found")
    return target, record


def _status(
    db: Session,
    actor: UUID,
    revision: int,
    owner: bool,
    now: datetime,
    target: Candidate | None,
    record: Tier1Publication | None,
) -> ReleaseStatus:
    binding = target.binding if target is not None and target.binding.revision == revision else None
    digest = binding.digest if binding else None
    attribution = binding.attribution if binding else None
    values: _ReleaseBinding = dict(revision=revision, digest=digest, attribution=attribution)
    if record is not None and record.revision == revision and record.revoked_at is not None:
        return ReleaseStatus(**values, state="retired")
    if target is None or binding is None or not _usable(target):
        # Permit revocation even if qualification evidence has since become inconsistent.
        actions: tuple[Action, ...] = ("revoke",) if owner else ("withdraw",)
        return ReleaseStatus(
            **values,
            state="unavailable",
            actions=actions if record and record.revision == revision else (),
        )
    if record is None:
        return ReleaseStatus(
            **values, state="permission_required", actions=("grant",) if owner else ()
        )
    if record.revision != revision:
        return ReleaseStatus(**values, state="unavailable")
    if qualified(db, record, target, now):
        if record.published_at is not None:
            return ReleaseStatus(
                **values,
                state="published",
                actions=("revoke",) if owner else ("withdraw",),
                citation_id=f"{record.source_id}@1/passage@1",
            )
        actions = (
            ("revoke",)
            if owner
            else (("publish", "withdraw") if actor == record.authorizer_id else ("withdraw",))
        )
        return ReleaseStatus(**values, state="ready", actions=actions)
    grant = read_permission(record, target)
    can_authorize = (
        not owner
        and record.authorization is None
        and actor not in {target.owner_id, target.decision_by}
        and grant is not None
        and grant.withdrawn_at is None
        and grant.granted_at <= now
        and (grant.expires_at is None or grant.expires_at > now)
    )
    return ReleaseStatus(
        **values,
        state="authorization_required",
        actions=("revoke",)
        if owner
        else (("authorize", "withdraw") if can_authorize else ("withdraw",)),
    )


def status(
    db: Session, actor: UUID, entry: UUID, revision: int, *, owner: bool, now: datetime
) -> ReleaseStatus:
    lock_knowledge_shared(db)
    return _status(db, actor, revision, owner, now, *_context(db, actor, entry, owner, now))


def transition(
    db: Session, actor: UUID, entry: UUID, request: ReleaseAction, *, owner: bool, now: datetime
) -> ReleaseStatus:
    lock_administration(db)
    lock_knowledge_exclusive(db)
    target, record = _context(db, actor, entry, owner, now)
    before = _status(db, actor, request.revision, owner, now, target, record)
    if not request.confirm_synthetic or request.action not in before.actions:
        raise ContributionError(409, "contribution_stale")
    if before.digest is not None and request.digest != before.digest:
        raise ContributionError(409, "contribution_stale")
    if request.action in {"revoke", "withdraw"}:
        assert record is not None
        record.revoked_at = now
    elif target is None or before.digest is None:
        raise ContributionError(409, "contribution_stale")
    elif request.action == "grant":
        if not request.confirm_rights:
            raise ContributionError(422, "contribution_invalid")
        grant = PublicationPermission(
            binding=target.binding,
            terms_version=TERMS,
            grant_reference=f"synthetic-{uuid4().hex}",
            uses=frozenset(("reproduce", "redistribute", "adapt")),
            audience="academic",
            jurisdictions=JURISDICTIONS,
            granted_at=now,
        )
        db.execute(
            insert(Tier1Publication).values(
                contribution_id=entry,
                revision=request.revision,
                source_id=promotion_source_id(entry),
                permission=grant.model_dump(mode="json"),
            )
        )
        record = db.get(Tier1Publication, entry, populate_existing=True)
    elif request.action == "authorize":
        if not request.confirm_rights or not request.confirm_explanation:
            raise ContributionError(422, "contribution_invalid")
        assert record is not None
        permission = read_permission(record, target)
        assert permission is not None
        authorization = PublicationAuthorization(
            binding=target.binding,
            grant_reference=permission.grant_reference,
            authorization_reference=f"synthetic-{uuid4().hex}",
            audience="academic",
            jurisdictions=JURISDICTIONS,
            authorized_by=actor,
            authorized_at=now,
        )
        record.authorizer_id = actor
        record.authorization = authorization.model_dump(mode="json")
    else:
        assert record is not None and request.action == "publish"
        _publish(db, actor, target, record, now)
    log_action(
        db,
        f"knowledge:synthetic_tier1_{request.action}",
        actor_id=actor,
        target_type="knowledge_contribution",
    )
    db.flush()
    result = _status(db, actor, request.revision, owner, now, target, record)
    db.commit()
    return result


def _publish(
    db: Session, actor: UUID, target: Candidate, record: Tier1Publication, now: datetime
) -> None:
    content = target.content
    digest = sha256(content.passage.encode("utf-8"))
    source_id = record.source_id
    citation = f"{source_id}@1/passage@1"
    db.add(
        KnowledgeSource(
            source_id=source_id,
            version=1,
            tier=1,
            collection="production",
            enabled=True,
            rights_status="licensed",
            rights_clearance_status="cleared",
            rights_cleared_by=actor,
            rights_cleared_at=now,
            rights_clearance_reference=REFERENCE,
            bibliography=bibliography(target),
            rights=corpus_rights(target, now).model_dump(mode="json"),
            artifact_sha256=target.binding.digest,
            content_sha256=digest,
            manifest_sha256=target.binding.digest,
            publication_review=REFERENCE,
            published_by=actor,
            published_at=now,
        )
    )
    db.flush()
    db.add(
        KnowledgeChunk(
            citation_id=citation,
            source_id=source_id,
            source_version=1,
            chunk_key="passage",
            revision=1,
            language=content.language,
            topic=content.applicability.topic,
            tradition=LABEL,
            locator={"chapter": LABEL, "page": "1", "canvas": "synthetic", "image_sha256": digest},
            applicability=content.applicability.model_dump(mode="json"),
            content=content.passage,
            content_sha256=digest,
            editorial_status="approved",
            editorial_review=REFERENCE,
            editorial_reviewed_by=target.decision_by,
            editorial_reviewed_at=target.decided_at,
        )
    )
    db.flush()
    db.add(
        KnowledgeDisplayApproval(
            citation_id=citation,
            source_id=source_id,
            source_version=1,
            language=content.language,
            content_sha256=digest,
            status="active",
            approved_by=actor,
            approved_at=now,
            review_reference=explanation_reference(content.applicability, REFERENCE),
        )
    )
    record.published_at = now
