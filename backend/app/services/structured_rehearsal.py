"""Local-only exercise of a supplied mock response. No provider or route registration."""

from uuid import UUID

from sqlalchemy.orm import Session

from app.ai.rendering import FallbackCode
from app.ai.response_planning import screen_question
from app.ai.structured_intent import Decision, assess
from app.ai.tool_scope import Scope
from app.api.schemas.chat import CalculationResponse, ChatRequest, MultipartChatResponse
from app.core.clock import Clock
from app.core.config import Settings
from app.services import chat_service as chat
from app.services.tool_chat import Qualification, TurnContext, clarify, respond_with_tools


def rehearse(
    db: Session,
    request: ChatRequest,
    raw: bytes,
    *,
    owner: UUID,
    family: UUID,
    settings: Settings,
    clock: Clock,
) -> tuple[Decision, MultipartChatResponse | CalculationResponse | None]:
    """Consume a single preconstructed response under the current session."""
    if (
        not isinstance(family, UUID)
        or db.info.get("chat_session") != family
        or type(db.info.get("chat_admin_token")) is not bool
    ):
        raise PermissionError("Authenticated session required")
    chat.recheck_chat_account(db, owner)
    turn = TurnContext()
    turn.restore(request, family, owner, settings, clock)
    if request.context_token and not turn.token:
        return Decision("clarify", "blocked"), clarify(request)
    decision = assess(request.question, raw, turn.previous)
    target = decision.target
    if target == "clarify":
        return decision, clarify(request)
    if target == "abstain":
        code = screen_question(request.question)
        return decision, chat.multipart_fallback(
            request.language,
            code if isinstance(code, FallbackCode) else FallbackCode.UNSUPPORTED_REQUEST,
        )
    # Topics are rebuilt from the question and chart by the existing overview engine.
    qualification = Qualification(target, decision.selected) if isinstance(target, Scope) else None
    return decision, respond_with_tools(
        db,
        request,
        owner_id=owner,
        settings=settings,
        clock=clock,
        turn=turn,
        qualification=qualification,
    )
