"""Authenticated loopback access to the pinned hosted Assistant demonstration."""

from typing import Annotated, cast

from fastapi import APIRouter, Depends, HTTPException, Request
from pydantic import ValidationError
from sqlalchemy.orm import Session
from starlette.requests import ClientDisconnect

from app.ai.hosted_assistant import CaseResult
from app.ai.hosted_config import HostedDemo
from app.ai.hosted_study import StudyAssistant
from app.ai.validator import ResponseDecodeError, decode_response
from app.api.v1.milan import _local_request
from app.core.dependencies import get_db
from app.core.permissions import Permission, UserRole, require_permission, require_role
from app.db.models import User
from app.knowledge.provenance import Key, Record
from app.services.chat_service import recheck_chat_account

ASSISTANT_DEMO_PATH = "/assistant-academic"
ADMIN_DEMO_PATH = "/admin/assistant-academic"


class DemoRequest(Record):
    case_id: Key


def _demo(request: Request) -> HostedDemo:
    state = getattr(request.app.state, "hosted_assistant_demo", None)
    origin = request.headers.get("origin")
    if (
        state is None
        or not _local_request(request)
        or (origin is not None and origin != request.app.state.hosted_assistant_origin)
        or "x-real-ip" in request.headers
        or any(name.startswith("x-forwarded-") for name in request.headers)
    ):
        raise HTTPException(404, "Item not found")
    return cast(HostedDemo, state)


Demo = Annotated[HostedDemo, Depends(_demo)]
router = APIRouter()


@router.get(
    f"{ASSISTANT_DEMO_PATH}/cases",
    dependencies=[Depends(_demo), Depends(require_permission(Permission.CHAT_USE))],
)
def cases(demo: Demo) -> list[dict[str, str]]:
    return demo.assistant.case_choices()


@router.post(
    f"{ASSISTANT_DEMO_PATH}/run",
    dependencies=[Depends(_demo)],
)
async def run(
    request: Request,
    demo: Demo,
    actor: Annotated[User, Depends(require_permission(Permission.CHAT_USE))],
    db: Annotated[Session, Depends(get_db)],
) -> CaseResult:
    content_type = request.headers.get("content-type", "").split(";", 1)[0].strip().lower()
    if content_type != "application/json":
        raise HTTPException(415, "Academic demonstration requests require JSON")
    body = bytearray()
    try:
        async for chunk in request.stream():
            if len(body) + len(chunk) > 160:
                raise HTTPException(413, "Academic demonstration request is too large")
            body.extend(chunk)
        _, decoded = decode_response(bytes(body))
        selected = DemoRequest.model_validate(decoded, strict=True)
    except (ResponseDecodeError, ValidationError, ClientDisconnect):
        raise HTTPException(422, "Invalid academic demonstration request") from None
    if not any(case["id"] == selected.case_id for case in demo.assistant.case_choices()):
        raise HTTPException(404, "Item not found")
    if not isinstance(demo.assistant, StudyAssistant):
        return await demo.assistant.run(selected.case_id)
    owner_id = actor.id
    recheck_chat_account(db, owner_id)
    db.rollback()
    result = await demo.assistant.run(selected.case_id)
    recheck_chat_account(db, owner_id)
    return result


@router.get(
    ADMIN_DEMO_PATH,
    dependencies=[Depends(_demo), Depends(require_role(UserRole.ADMIN))],
)
def status(demo: Demo) -> dict[str, object]:
    return demo.status()
