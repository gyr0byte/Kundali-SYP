"""Credentialed authoring and editorial review without serving-corpus writes."""

from datetime import datetime
from typing import cast
from uuid import UUID

from pydantic import ValidationError
from sqlalchemy import Select, and_, select
from sqlalchemy.orm import Session

from app.api.schemas.contributions import (
    AttributionPreview,
    ContributionContent,
    ContributionPage,
    ContributionSummary,
    ContributionView,
    Decision,
    DecisionInput,
    DecisionView,
    DraftContent,
    DraftEdit,
    OwnerPage,
    PromotionInspection,
    RevisionPage,
    RevisionView,
    RightsDeclaration,
    Status,
    SubmitInput,
    contains_private_or_markup,
)
from app.core.clock import ensure_utc
from app.core.permissions import Permission, UserRole, has_permission
from app.db.models import AstrologerProfile, AstrologerStatus, KnowledgeSource, User
from app.db.models.contribution import KnowledgeContribution as Entry
from app.db.models.contribution import KnowledgeContributionRevision as Revision
from app.knowledge.practitioner_promotion import (
    PromotionBinding,
    PromotionBlocker,
    promotion_source_id,
    qualification_blockers,
)
from app.services.account_locks import (
    lock_administration,
    lock_knowledge_exclusive,
    lock_knowledge_shared,
    lock_user,
)
from app.services.audit_service import log_action
from app.services.review_service import (
    ReviewInvalidEvidenceError,
    ReviewOriginTextError,
    ReviewResourceNotFoundError,
    ReviewStateConflictError,
    require_standalone_review_origin,
)


class ContributionError(Exception):
    def __init__(self, status: int, code: str) -> None:
        self.status = status
        self.code = code


def _active(user: User | None) -> bool:
    return user is not None and user.is_active and user.deleted_at is None


def _account(db: Session, owner: UUID) -> User:
    user = lock_user(db, owner)
    if user is None or not _active(user):
        raise ContributionError(403, "contribution_access_denied")
    return user


def _author(db: Session, user: User) -> AttributionPreview | None:
    if user.role != UserRole.ASTROLOGER or not has_permission(
        user.role, Permission.KNOWLEDGE_AUTHOR
    ):
        return None
    profile = db.get(AstrologerProfile, user.id, populate_existing=True)
    if (
        profile is None
        or profile.status != AstrologerStatus.APPROVED
        or profile.approved_at is None
    ):
        return None
    # Only the approved public name and approval time leave the credential record.
    name = profile.display_name.strip()
    if not name or "\n" in name or contains_private_or_markup(name):
        return None
    return AttributionPreview(attribution=name, credential_approved_at=profile.approved_at)


def _require_author(db: Session, owner: UUID) -> AttributionPreview:
    preview = _author(db, _account(db, owner))
    if preview is None:
        raise ContributionError(403, "contribution_author_required")
    return preview


def _editor(
    db: Session,
    actor_id: UUID,
    *,
    writing: bool = False,
    permission: Permission = Permission.KNOWLEDGE_EDIT_CONTRIBUTIONS,
) -> None:
    if writing:
        # Role changes and owner suspension/deactivation take L1 before the owner lock.
        lock_administration(db)
    actor = db.get(User, actor_id, populate_existing=True)
    if actor is None or not _active(actor) or not has_permission(actor.role, permission):
        raise ContributionError(403, "contribution_access_denied")


def _current() -> Select[Entry, Revision]:
    return (
        select(Entry, Revision)
        .outerjoin(
            Revision,
            and_(Revision.contribution_id == Entry.id, Revision.revision == Entry.current_revision),
        )
        .execution_options(populate_existing=True)
    )


def _owned(db: Session, owner: UUID, entry_id: UUID) -> tuple[Entry, Revision | None]:
    row = db.execute(_current().where(Entry.owner_id == owner, Entry.id == entry_id)).one_or_none()
    if row is None:
        raise ContributionError(404, "contribution_not_found")
    return row[0], row[1]


def _expect(entry: Entry, version: int, *statuses: str) -> None:
    if entry.version != version or entry.status not in statuses:
        raise ContributionError(409, "contribution_stale")


def _revision_view(revision: Revision) -> RevisionView:
    editorial = None
    if revision.decision is not None and revision.decided_at is not None:
        editorial = DecisionView(
            decision=cast(Decision, revision.decision),
            reason=revision.reason,
            decided_at=revision.decided_at,
        )
    return RevisionView(
        revision=revision.revision,
        content=ContributionContent.model_validate(revision.content),
        rights=RightsDeclaration.model_validate(revision.rights),
        editorial=editorial,
    )


def _summary(entry: Entry, revision: Revision | None) -> ContributionSummary:
    content = entry.draft if entry.draft is not None else revision.content if revision else None
    if content is None:
        raise ValueError("Contribution has no content")
    return ContributionSummary(
        id=entry.id,
        title=content["title"],
        language=content["language"],
        status=cast(Status, entry.status),
        version=entry.version,
        current_revision=entry.current_revision,
        updated_at=entry.updated_at,
    )


def _view(entry: Entry, revision: Revision | None) -> ContributionView:
    return ContributionView(
        **_summary(entry, revision).model_dump(),
        draft=ContributionContent.model_validate(entry.draft) if entry.draft is not None else None,
        latest=_revision_view(revision) if revision else None,
        attribution_withdrawn_at=entry.attribution_withdrawn_at,
    )


def _save(db: Session, entry: Entry, revision: Revision | None) -> ContributionView:
    db.flush()
    result = _view(entry, revision)
    db.commit()
    return result


def _advance(entry: Entry, status: Status, now: datetime) -> None:
    entry.status = status
    entry.version += 1
    entry.updated_at = now


def create(db: Session, owner: UUID, content: DraftContent, now: datetime) -> ContributionView:
    _require_author(db, owner)
    return _create_draft(db, owner, content, now)


def create_from_review(
    db: Session, owner: UUID, review_id: UUID, content: DraftContent, now: datetime
) -> ContributionView:
    lock_knowledge_shared(db)
    author = _require_author(db, owner)
    try:
        require_standalone_review_origin(
            db,
            review_id,
            owner,
            author.credential_approved_at,
            tuple(
                filter(
                    None,
                    (
                        content.title,
                        content.passage,
                        content.limitations,
                        content.convention,
                        content.reference,
                    ),
                )
            ),
        )
    except ReviewResourceNotFoundError:
        raise ContributionError(404, "contribution_not_found") from None
    except ReviewOriginTextError:
        raise ContributionError(422, "contribution_review_text_reused") from None
    except (ReviewInvalidEvidenceError, ReviewStateConflictError):
        raise ContributionError(409, "contribution_review_unavailable") from None
    # Review consent only gates this handoff. Store the new text, without origin IDs or evidence.
    return _create_draft(db, owner, content, now)


def _create_draft(
    db: Session, owner: UUID, content: DraftContent, now: datetime
) -> ContributionView:
    entry = Entry(
        owner_id=owner,
        draft=content.model_dump(mode="json"),
        status="draft",
        version=1,
        current_revision=0,
        updated_at=now,
    )
    db.add(entry)
    return _save(db, entry, None)


def edit(
    db: Session, owner: UUID, entry_id: UUID, request: DraftEdit, now: datetime
) -> ContributionView:
    _require_author(db, owner)
    entry, latest = _owned(db, owner, entry_id)
    _expect(entry, request.version, "draft", "changes_requested")
    entry.draft = request.content.model_dump(mode="json")
    _advance(entry, "draft", now)
    return _save(db, entry, latest)


def submit(
    db: Session, owner: UUID, entry_id: UUID, request: SubmitInput, now: datetime
) -> ContributionView:
    author = _require_author(db, owner)
    entry, _ = _owned(db, owner, entry_id)
    _expect(entry, request.version, "draft")
    if request.attribution != author.attribution:
        raise ContributionError(409, "contribution_attribution_changed")
    try:
        content = DraftContent.model_validate(entry.draft)
    except ValidationError:
        raise ContributionError(422, "contribution_invalid") from None
    rights = RightsDeclaration(**author.model_dump(), accepted_at=now, digest=content.digest())
    entry.current_revision += 1
    revision = Revision(
        contribution_id=entry.id,
        revision=entry.current_revision,
        content=entry.draft,
        rights=rights.model_dump(mode="json"),
        credential_approved_at=author.credential_approved_at,
    )
    db.add(revision)
    entry.draft = None
    _advance(entry, "submitted", now)
    return _save(db, entry, revision)


def withdraw(
    db: Session, owner: UUID, entry_id: UUID, version: int, now: datetime
) -> ContributionView | None:
    # The owner can withdraw consent even after losing credentialed authoring access.
    lock_knowledge_exclusive(db)
    _account(db, owner)
    entry, latest = _owned(db, owner, entry_id)
    _expect(entry, version, "draft", "submitted", "accepted", "changes_requested", "rejected")
    if entry.current_revision == 0:
        db.delete(entry)
        db.commit()
        return None
    entry.draft = None
    entry.attribution_withdrawn_at = now
    _advance(entry, "withdrawn", now)
    return _save(db, entry, latest)


def owner_page(db: Session, owner: UUID, offset: int, limit: int) -> OwnerPage:
    user = _account(db, owner)
    rows = db.execute(
        _current()
        .where(Entry.owner_id == owner)
        .order_by(Entry.updated_at.desc(), Entry.id.desc())
        .offset(offset)
        .limit(limit + 1)
    ).all()
    return OwnerPage(
        items=[_summary(entry, revision) for entry, revision in rows[:limit]],
        next_offset=offset + limit if len(rows) > limit else None,
        author=_author(db, user),
    )


def owner_detail(db: Session, owner: UUID, entry_id: UUID) -> ContributionView:
    _account(db, owner)
    return _view(*_owned(db, owner, entry_id))


def history(db: Session, owner: UUID, entry_id: UUID, offset: int, limit: int) -> RevisionPage:
    _account(db, owner)
    _owned(db, owner, entry_id)
    rows = db.scalars(
        select(Revision)
        .where(Revision.contribution_id == entry_id)
        .order_by(Revision.revision.desc())
        .offset(offset)
        .limit(limit + 1)
    ).all()
    return RevisionPage(
        items=[_revision_view(row) for row in rows[:limit]],
        next_offset=offset + limit if len(rows) > limit else None,
    )


def _queue() -> Select[Entry, Revision]:
    return (
        _current()
        .join(User, User.id == Entry.owner_id)
        .join(
            AstrologerProfile,
            AstrologerProfile.user_id == Entry.owner_id,
        )
        .where(
            Entry.status == "submitted",
            User.is_active.is_(True),
            User.deleted_at.is_(None),
            User.role == UserRole.ASTROLOGER,
            AstrologerProfile.status == AstrologerStatus.APPROVED,
            AstrologerProfile.approved_at == Revision.credential_approved_at,
        )
    )


def editorial_queue(db: Session, actor: UUID, offset: int, limit: int) -> ContributionPage:
    _editor(db, actor)
    rows = db.execute(
        _queue().order_by(Entry.updated_at, Entry.id).offset(offset).limit(limit + 1)
    ).all()
    return ContributionPage(
        items=[_summary(entry, revision) for entry, revision in rows[:limit]],
        next_offset=offset + limit if len(rows) > limit else None,
    )


def editorial_revision(db: Session, actor: UUID, entry_id: UUID, number: int) -> RevisionView:
    _editor(db, actor)
    row = db.execute(
        _queue().where(Entry.id == entry_id, Revision.revision == number)
    ).one_or_none()
    if row is None:
        raise ContributionError(404, "contribution_not_found")
    return _revision_view(row[1])


def accepted_page(db: Session, actor: UUID, offset: int, limit: int) -> ContributionPage:
    _editor(db, actor, permission=Permission.KNOWLEDGE_PUBLISH)
    rows = db.execute(
        _current()
        .where(
            Entry.status == "accepted",
            Entry.attribution_withdrawn_at.is_(None),
            Revision.decision == "accepted",
            Entry.owner_id != actor,
        )
        .order_by(Entry.updated_at.desc(), Entry.id.desc())
        .offset(offset)
        .limit(limit + 1)
    ).all()
    return ContributionPage(
        items=[_summary(entry, revision) for entry, revision in rows[:limit]],
        next_offset=offset + limit if len(rows) > limit else None,
    )


def inspect_promotion(
    db: Session, actor: UUID, entry_id: UUID, revision_number: int, now: datetime
) -> PromotionInspection:
    # Match owner and editorial transitions while checking the accepted snapshot.
    _editor(db, actor, writing=True, permission=Permission.KNOWLEDGE_PUBLISH)
    owner_id = db.scalar(
        select(Entry.owner_id).where(Entry.id == entry_id, Entry.status == "accepted")
    )
    if owner_id is None:
        raise ContributionError(404, "contribution_not_found")
    if owner_id == actor:
        raise ContributionError(403, "contribution_self_review")
    owner = lock_user(db, owner_id)
    row = db.execute(_current().where(Entry.id == entry_id)).one_or_none()
    if row is None or row[0].status != "accepted" or row[0].attribution_withdrawn_at is not None:
        raise ContributionError(404, "contribution_not_found")
    entry, revision = row
    if revision is None or revision.revision != revision_number or revision.decision != "accepted":
        raise ContributionError(409, "contribution_stale")
    if (
        any(
            revision.rights.get(flag) is not True
            for flag in (
                "original_authorship",
                "submission_rights",
                "scope_consent",
                "attribution_consent",
            )
        )
        or "terms_version" not in revision.rights
        or "scope" not in revision.rights
    ):
        raise ContributionError(409, "contribution_stale")
    try:
        view = _revision_view(revision)
        DraftContent.model_validate(revision.content)
        rights = view.rights
        binding = PromotionBinding(
            contribution_id=entry.id,
            revision=view.revision,
            digest=rights.digest,
            language=view.content.language,
            applicability=view.content.applicability,
            attribution=rights.attribution,
            credential_approved_at=rights.credential_approved_at,
        )
    except ValidationError:
        raise ContributionError(409, "contribution_stale") from None
    approved_at = binding.credential_approved_at
    decided_at = ensure_utc(revision.decided_at)
    accepted_at = ensure_utc(rights.accepted_at)
    if (
        view.content.digest() != binding.digest
        or view.editorial is None
        or ensure_utc(revision.credential_approved_at) != approved_at
        or decided_at is None
        or accepted_at is None
        or not approved_at <= accepted_at <= decided_at <= now
    ):
        raise ContributionError(409, "contribution_stale")
    blockers: list[PromotionBlocker] = []
    preview = _author(db, owner) if owner is not None and _active(owner) else None
    if preview is None or ensure_utc(preview.credential_approved_at) != approved_at:
        blockers.append("credential_unavailable")
    elif preview.attribution != binding.attribution:
        blockers.append("attribution_changed")
    if revision.decided_by is None or revision.decided_by == owner_id:
        blockers.append("editorial_independence_unverified")
    release_exists = (
        db.scalar(
            select(KnowledgeSource.source_id)
            .where(KnowledgeSource.source_id == promotion_source_id(entry.id))
            .limit(1)
        )
        is not None
    )
    # Approved publication grants and authorization presently have no runtime source.
    blockers.extend(
        qualification_blockers(binding, owner_id=owner_id, now=now, release_exists=release_exists)
    )
    return PromotionInspection(
        revision=view,
        binding=binding,
        blockers=blockers,
        release_status="existing_lineage" if release_exists else "unreleased",
    )


def decide(
    db: Session, actor: UUID, entry_id: UUID, request: DecisionInput, now: datetime
) -> RevisionView:
    _editor(db, actor, writing=True)
    owner = db.scalar(
        select(Entry.owner_id).where(Entry.id == entry_id, Entry.current_revision > 0)
    )
    if owner is None:
        raise ContributionError(404, "contribution_not_found")
    if owner == actor:
        raise ContributionError(403, "contribution_self_review")
    lock_user(db, owner)
    row = db.execute(
        _queue().where(Entry.id == entry_id, Revision.revision == request.revision)
    ).one_or_none()
    if row is None:
        raise ContributionError(409, "contribution_stale")
    entry, revision = row
    checked = _revision_view(revision)
    if (
        revision.decision is not None
        or checked.rights.digest != request.digest
        or checked.content.digest() != request.digest
    ):
        raise ContributionError(409, "contribution_stale")
    revision.decision = request.decision
    revision.reason = request.reason
    revision.decided_by = actor
    revision.decided_at = now
    _advance(entry, request.decision, now)
    # Keep an editorial activity record without a link to the author or submission.
    log_action(db, f"knowledge_contribution:{request.decision}", actor_id=actor)
    result = _revision_view(revision)
    db.commit()
    return result


def export_owned(db: Session, owner: UUID) -> list[ContributionView]:
    return [
        _view(entry, latest)
        for entry, latest in db.execute(
            _current().where(Entry.owner_id == owner).order_by(Entry.id)
        )
    ]


def export_revisions(db: Session, owner: UUID) -> list[tuple[UUID, RevisionView]]:
    rows = db.scalars(
        select(Revision)
        .join(Entry)
        .where(Entry.owner_id == owner)
        .order_by(Revision.contribution_id, Revision.revision)
    )
    return [(row.contribution_id, _revision_view(row)) for row in rows]
