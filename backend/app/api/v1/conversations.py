"""Private, owner-only saved Assistant routes."""

from threading import BoundedSemaphore
from time import monotonic
from typing import Annotated
from uuid import UUID

from fastapi import APIRouter, Depends, HTTPException, Query, Request, Response
from sqlalchemy.orm import Session

from app.api.schemas.conversation import (
    ConversationPage,
    ConversationView,
    CreateConversation,
    RenameConversation,
    SubmitTurn,
    TurnPage,
    TurnReceipt,
)
from app.api.v1.chat import BoundedChatRoute, _prototype_enabled
from app.core.clock import Clock
from app.core.config import Settings
from app.core.dependencies import get_clock, get_db, get_rate_limiter, get_settings
from app.core.permissions import Permission, require_permission
from app.core.quality_observation import observe
from app.core.rate_limit import InMemoryRateLimiter
from app.db.models import User
from app.db.models.conversation import CONVERSATION_LIMIT, TURN_LIMIT
from app.services import conversation_service as service
from app.services.quality_capture import INVITATION_HEADER, capture

CONVERSATIONS_PATH = "/api/v1/conversations"
router = APIRouter(prefix="/conversations", tags=["conversations"], route_class=BoundedChatRoute)
Owner = Annotated[User, Depends(require_permission(Permission.CHAT_USE))]
Database = Annotated[Session, Depends(get_db)]
Config = Annotated[Settings, Depends(get_settings)]
Time = Annotated[Clock, Depends(get_clock)]
_send_slots = BoundedSemaphore(4)


@router.post("", status_code=201)
def create(
    request: CreateConversation, user: Owner, db: Database, settings: Config, clock: Time
) -> ConversationView:
    return service.create_conversation(db, request, user.id, settings, clock)


@router.get("")
def list_owned(
    user: Owner,
    db: Database,
    settings: Config,
    clock: Time,
    offset: Annotated[int, Query(ge=0, le=CONVERSATION_LIMIT)] = 0,
    limit: Annotated[int, Query(ge=1, le=CONVERSATION_LIMIT)] = 4,
) -> ConversationPage:
    return service.list_conversations(db, user.id, settings, clock, offset, limit)


@router.get("/{item_id}")
def get(
    item_id: UUID, user: Owner, db: Database, settings: Config, clock: Time
) -> ConversationView:
    return service.get_conversation(db, item_id, user.id, settings, clock)


@router.patch("/{item_id}")
def rename(
    item_id: UUID,
    request: RenameConversation,
    user: Owner,
    db: Database,
    settings: Config,
    clock: Time,
) -> ConversationView:
    return service.rename_conversation(db, item_id, request, user.id, settings, clock)


@router.delete("/{item_id}", status_code=204)
def remove(item_id: UUID, user: Owner, db: Database, clock: Time) -> Response:
    service.delete_conversation(db, item_id, user.id, clock)
    return Response(status_code=204)


@router.get("/{item_id}/turns", response_model=TurnPage)
def history(
    item_id: UUID,
    user: Owner,
    db: Database,
    settings: Config,
    clock: Time,
    before: Annotated[int, Query(ge=1, le=TURN_LIMIT + 1)] = TURN_LIMIT + 1,
    limit: Annotated[int, Query(ge=1, le=6)] = 4,
) -> Response:
    try:
        page = service.list_turns(db, item_id, user.id, settings, clock, before, limit)
        return Response(page.model_dump_json(), media_type="application/json")
    finally:
        db.rollback()


@router.post("/{item_id}/turns", response_model=TurnReceipt)
def send(
    item_id: UUID,
    request: SubmitTurn,
    http: Request,
    user: Owner,
    db: Database,
    settings: Config,
    clock: Time,
    limiter: Annotated[InMemoryRateLimiter, Depends(get_rate_limiter)],
) -> Response:
    owner_id = user.id
    allowed, retry_after = limiter.check_rate_limit(f"chat:{owner_id}", 10, 60)
    if not allowed:
        raise HTTPException(
            429, "Too many chat requests", headers={"Retry-After": str(retry_after)}
        )
    if not _send_slots.acquire(blocking=False):
        raise HTTPException(429, "Too many chat requests", headers={"Retry-After": "1"})
    try:
        started = monotonic()
        with observe() as observation:
            receipt = service.submit_turn(
                db,
                item_id,
                request,
                owner_id,
                settings,
                clock,
                prototype=_prototype_enabled(http, settings, db),
                selector=getattr(http.app.state, "semantic_selector", None),
            )
        payload = receipt.model_dump_json()
        result = receipt.turn.response if receipt.turn is not None else receipt.transient_response
        headers = {}
        if result is not None:
            invitation = capture(
                db,
                settings,
                clock.now(),
                owner_id,
                result,
                observation,
                int((monotonic() - started) * 1000),
                saved_key=(item_id, request.request_id),
            )
            if invitation is not None:
                headers[INVITATION_HEADER] = invitation
        return Response(payload, media_type="application/json", headers=headers)
    finally:
        _send_slots.release()
        db.rollback()
