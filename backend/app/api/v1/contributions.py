"""Owner-scoped authoring and separately authorized candidate editorial routes."""

from collections.abc import Callable, Coroutine
from typing import Annotated, Any
from uuid import UUID

from fastapi import APIRouter, Depends, HTTPException, Path, Query, Request, Response
from sqlalchemy.exc import SQLAlchemyError
from sqlalchemy.orm import Session

from app.api.schemas.contributions import (
    ContributionPage,
    ContributionView,
    DecisionInput,
    DraftContent,
    DraftEdit,
    OwnerPage,
    PromotionInspection,
    ReviewDraftInput,
    RevisionPage,
    RevisionView,
    SubmitInput,
    VersionInput,
)
from app.api.v1.admin_knowledge import BoundedKnowledgeRoute
from app.core.clock import Clock
from app.core.dependencies import get_clock, get_db, get_editorial_db
from app.core.permissions import Permission, require_permission
from app.db.models import User
from app.knowledge.tier1_scope import demo_database
from app.services import contribution_service as service
from app.services import tier1_publication as tier1

OWNER_PATH = "/astrologer/knowledge-contributions"
EDITOR_PATH = "/admin/knowledge/contributions"
CONTRIBUTION_PATHS = (f"/api/v1{OWNER_PATH}", f"/api/v1{EDITOR_PATH}")


class ContributionRoute(BoundedKnowledgeRoute):
    action_body_limit = 32 * 1024

    def get_route_handler(self) -> Callable[[Request], Coroutine[Any, Any, Response]]:
        handler = super().get_route_handler()

        async def handle(request: Request) -> Response:
            try:
                return await handler(request)
            except service.ContributionError as error:
                raise HTTPException(error.status, {"code": error.code}) from None
            except SQLAlchemyError:
                raise HTTPException(503, {"code": "contribution_unavailable"}) from None

        return handle


router = APIRouter(tags=["knowledge contributions"], route_class=ContributionRoute)
Owner = Annotated[User, Depends(require_permission(Permission.ACCOUNT_SELF))]
Author = Annotated[User, Depends(require_permission(Permission.KNOWLEDGE_AUTHOR))]
Editor = Annotated[User, Depends(require_permission(Permission.KNOWLEDGE_EDIT_CONTRIBUTIONS))]
PromotionReader = Annotated[User, Depends(require_permission(Permission.KNOWLEDGE_PUBLISH))]
Db = Annotated[Session, Depends(get_db)]
Time = Annotated[Clock, Depends(get_clock)]
Offset = Annotated[int, Query(ge=0, le=2_147_483_647)]
Limit = Annotated[int, Query(ge=1, le=20)]


@router.get(OWNER_PATH)
def owner_page(user: Owner, db: Db, offset: Offset = 0, limit: Limit = 10) -> OwnerPage:
    return service.owner_page(db, user.id, offset, limit)


@router.post(OWNER_PATH, status_code=201)
def create(content: DraftContent, user: Author, db: Db, clock: Time) -> ContributionView:
    return service.create(db, user.id, content, clock.now())


@router.post(OWNER_PATH + "/from-review", status_code=201)
def create_from_review(
    request: ReviewDraftInput, user: Author, db: Db, clock: Time
) -> ContributionView:
    return service.create_from_review(db, user.id, request.review_id, request.content, clock.now())


@router.get(OWNER_PATH + "/{entry_id}")
def owner_detail(entry_id: UUID, user: Owner, db: Db) -> ContributionView:
    return service.owner_detail(db, user.id, entry_id)


@router.patch(OWNER_PATH + "/{entry_id}")
def edit(entry_id: UUID, request: DraftEdit, user: Author, db: Db, clock: Time) -> ContributionView:
    return service.edit(db, user.id, entry_id, request, clock.now())


@router.get(OWNER_PATH + "/{entry_id}/revisions")
def history(
    entry_id: UUID, user: Owner, db: Db, offset: Offset = 0, limit: Limit = 5
) -> RevisionPage:
    return service.history(db, user.id, entry_id, offset, limit)


@router.post(OWNER_PATH + "/{entry_id}/submit")
def submit(
    entry_id: UUID, request: SubmitInput, user: Author, db: Db, clock: Time
) -> ContributionView:
    return service.submit(db, user.id, entry_id, request, clock.now())


@router.post(OWNER_PATH + "/{entry_id}/withdraw")
def withdraw(
    entry_id: UUID, request: VersionInput, user: Owner, db: Db, clock: Time
) -> ContributionView | None:
    return service.withdraw(db, user.id, entry_id, request.version, clock.now())


@router.get(EDITOR_PATH)
def queue(user: Editor, db: Db, offset: Offset = 0, limit: Limit = 10) -> ContributionPage:
    return service.editorial_queue(db, user.id, offset, limit)


@router.get(EDITOR_PATH + "/accepted")
def accepted(
    user: PromotionReader, db: Db, offset: Offset = 0, limit: Limit = 10
) -> ContributionPage:
    return service.accepted_page(db, user.id, offset, limit)


@router.get(EDITOR_PATH + "/accepted/{entry_id}/revisions/{revision}")
def promotion(
    entry_id: UUID,
    revision: Annotated[int, Path(ge=1, le=2_147_483_647)],
    user: PromotionReader,
    db: Db,
    clock: Time,
) -> PromotionInspection:
    return service.inspect_promotion(db, user.id, entry_id, revision, clock.now())


@router.get(EDITOR_PATH + "/{entry_id}/revisions/{revision}")
def inspect(
    entry_id: UUID, revision: Annotated[int, Path(ge=1, le=2_147_483_647)], user: Editor, db: Db
) -> RevisionView:
    return service.editorial_revision(db, user.id, entry_id, revision)


@router.post(EDITOR_PATH + "/{entry_id}/decisions")
def decide(
    entry_id: UUID, request: DecisionInput, user: Editor, db: Db, clock: Time
) -> RevisionView:
    return service.decide(db, user.id, entry_id, request, clock.now())


def require_local_tier1() -> None:
    if demo_database.get() is None:
        raise HTTPException(404, "Item not found")


academic_router = APIRouter(
    route_class=ContributionRoute, dependencies=[Depends(require_local_tier1)]
)
RevisionNumber = Annotated[int, Path(ge=1, le=2_147_483_647)]


@academic_router.get(OWNER_PATH + "/{entry_id}/revisions/{revision}/academic-release")
def owner_release(
    entry_id: UUID, revision: RevisionNumber, user: Owner, db: Db, clock: Time
) -> tier1.ReleaseStatus:
    return tier1.status(db, user.id, entry_id, revision, owner=True, now=clock.now())


@academic_router.post(OWNER_PATH + "/{entry_id}/academic-release")
def change_owner_release(
    entry_id: UUID, request: tier1.ReleaseAction, user: Owner, db: Db, clock: Time
) -> tier1.ReleaseStatus:
    return tier1.transition(db, user.id, entry_id, request, owner=True, now=clock.now())


@academic_router.get(EDITOR_PATH + "/accepted/{entry_id}/revisions/{revision}/academic-release")
def editor_release(
    entry_id: UUID, revision: RevisionNumber, user: PromotionReader, db: Db, clock: Time
) -> tier1.ReleaseStatus:
    return tier1.status(db, user.id, entry_id, revision, owner=False, now=clock.now())


@academic_router.post(EDITOR_PATH + "/accepted/{entry_id}/academic-release")
def change_editor_release(
    entry_id: UUID,
    request: tier1.ReleaseAction,
    user: PromotionReader,
    db: Annotated[Session, Depends(get_editorial_db)],
    clock: Time,
) -> tier1.ReleaseStatus:
    return tier1.transition(db, user.id, entry_id, request, owner=False, now=clock.now())
