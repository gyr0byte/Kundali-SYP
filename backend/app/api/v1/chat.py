"""Authenticated, locally selected and template-rendered chart chat."""

import asyncio
from collections.abc import Callable, Coroutine
from time import monotonic
from typing import Any, Literal
from uuid import UUID

from fastapi import APIRouter, Depends, HTTPException, Request, Response
from fastapi.exceptions import RequestValidationError
from fastapi.responses import JSONResponse
from fastapi.routing import APIRoute
from sqlalchemy.orm import Session
from starlette.exceptions import HTTPException as StarletteHTTPException
from starlette.requests import ClientDisconnect
from starlette.types import Message

from app.ai.guardrails import SafetyAction, assess_input
from app.ai.personalized import Proof
from app.ai.rendering import FallbackCode, fallback_text
from app.ai.validator import ResponseDecodeError, decode_response
from app.api.schemas.chat import (
    MAX_CHAT_BODY_BYTES,
    MAX_CHAT_RESPONSE_BYTES,
    CalculationResponse,
    ChatRequest,
    ChatResponse,
    ContextQuestion,
    MultipartChatResponse,
)
from app.api.v1.milan import _local_request
from app.core.clock import Clock
from app.core.config import Settings
from app.core.dependencies import get_clock, get_db, get_rate_limiter, get_settings
from app.core.permissions import Permission, require_permission
from app.core.quality_observation import observe
from app.core.rate_limit import InMemoryRateLimiter
from app.db.models import User
from app.knowledge import tier1_scope
from app.services.chart_service import get_owned_snapshot_revisions
from app.services.chat_service import (
    chat_fallback,
    multipart_fallback,
    recheck_chat_account,
    respond_to_chat,
    respond_to_multipart_chat,
)
from app.services.entitlements import require_feature
from app.services.interactive_chat import (
    InteractiveRequest,
    Prompt,
    describe_limit,
    fallback_choice,
    offer,
    prepare,
)
from app.services.quality_capture import INVITATION_HEADER, capture
from app.services.tool_chat import TurnContext, respond_with_tools
from app.services.unified import unified

CHAT_PATH = "/api/v1/chat"


def _error(status: int, code: str, detail: str) -> JSONResponse:
    return JSONResponse(
        status_code=status,
        content={"code": code, "detail": detail},
        headers={"Cache-Control": "no-store"},
    )


class BoundedChatRoute(APIRoute):
    """Bound incoming bytes before FastAPI buffers or validates JSON."""

    def get_route_handler(self) -> Callable[[Request], Coroutine[Any, Any, Response]]:
        handler = super().get_route_handler()

        async def bounded(request: Request) -> Response:
            try:
                if request.method in {"GET", "DELETE"}:
                    return await handler(request)
                return await bounded_body(request)
            except (StarletteHTTPException, RequestValidationError):
                raise
            except Exception:
                # Includes failures in dependencies. Keep internal values out of responses and logs.
                return _error(503, "chat_unavailable", "Chat is temporarily unavailable")

        async def bounded_body(request: Request) -> Response:
            declared = request.headers.get("content-length")
            if declared is not None:
                if not declared.isascii() or not declared.isdecimal():
                    return _error(400, "invalid_request", "Invalid chat request")
                significant = declared.lstrip("0") or "0"
                if len(significant) > len(str(MAX_CHAT_BODY_BYTES)) or (
                    int(significant) > MAX_CHAT_BODY_BYTES
                ):
                    return _error(413, "request_too_large", "Chat request is too large")
            body = bytearray()
            try:
                async for chunk in request.stream():
                    if len(chunk) + len(body) > MAX_CHAT_BODY_BYTES:
                        return _error(413, "request_too_large", "Chat request is too large")
                    body.extend(chunk)
            except ClientDisconnect:
                return _error(400, "invalid_request", "Incomplete chat request")
            try:
                raw, _ = decode_response(bytes(body))
            except ResponseDecodeError:
                return _error(422, "invalid_request", "Invalid chat request")

            delivered = False

            async def receive() -> Message:
                nonlocal delivered
                if delivered:
                    return await request.receive()
                delivered = True
                return {"type": "http.request", "body": raw, "more_body": False}

            return await handler(Request(request.scope, receive))

        return bounded


router = APIRouter(tags=["chat"], route_class=BoundedChatRoute)


def _prototype_enabled(http: Request, settings: Settings, db: Session) -> bool:
    if settings.UNIFIED_V2_DEMO:
        return (
            settings.ASSISTANT_PROTOTYPE_ENABLED
            and _local_request(http)
            and http.headers.get("origin") == settings.KUNDALI_FRONTEND_ORIGIN
            and unified(db, settings)
        )
    demo = tier1_scope.demo_database.get()
    return bool(
        settings.ASSISTANT_PROTOTYPE_ENABLED
        and settings.ENVIRONMENT == "dev"
        and not settings.HOSTED_ASSISTANT_DEMO_ENABLED
        and _local_request(http)
        and http.headers.get("origin")
        == settings.KUNDALI_FRONTEND_ORIGIN
        == "http://127.0.0.1:3201"
        and demo
        and demo.name == "kundali_tier1_unified"
        and db.get_bind().engine.url.port == 56607
        and tier1_scope.enabled(db)
    )


@router.get("/charts/{snapshot_id}/report-readings", response_model=MultipartChatResponse)
def report_readings(
    snapshot_id: UUID,
    language: Literal["en", "ne"],
    http: Request,
    current_user: User = Depends(require_permission(Permission.CHART_READ_OWN)),
    db: Session = Depends(get_db),
    settings: Settings = Depends(get_settings),
    clock: Clock = Depends(get_clock),
    limiter: InMemoryRateLimiter = Depends(get_rate_limiter),
) -> Response:
    """Release only deterministic, currently approved excerpts for a local report."""
    owner_id = current_user.id
    if not _prototype_enabled(http, settings, db):
        return _error(404, "missing", "Item not found")
    require_feature(db, settings, owner_id, "reports", clock.now())
    allowed, _ = limiter.check_rate_limit(f"report:{owner_id}", 10, 60)
    if not allowed:
        return _error(429, "busy", "Try again later")
    # Keep the same evidence and publication locks as interactive readings.
    # No provider, conversation, review invitation or quality observation.
    try:
        request = ChatRequest(
            language=language,
            snapshot_id=snapshot_id,
            question=(
                "What does my Moon sign mean? What does my Moon nakshatra mean? "
                "What does my Sun sign mean?"
                if language == "en"
                else "मेरो चन्द्रमाको राशिको अर्थ के हो? मेरो चन्द्रमाको नक्षत्रको अर्थ के हो? "
                "मेरो सूर्यको राशिको अर्थ के हो?"
            ),
        )
        result = respond_to_multipart_chat(
            db, request, owner_id=owner_id, settings=settings, clock=clock
        )
        revisions = get_owned_snapshot_revisions(db, snapshot_id, owner_id=owner_id)
        if result is None or revisions is None:
            return _error(404, "missing", "Item not found")
        if revisions[0] != revisions[1]:
            return _error(409, "stale_snapshot", "Select a current saved chart")
        return Response(
            result.model_dump_json(),
            media_type="application/json",
            headers={"Cache-Control": "no-store"},
        )
    finally:
        db.rollback()


@router.post("/chat", response_model=CalculationResponse | ChatResponse | MultipartChatResponse)
def chat(
    request: InteractiveRequest,
    http: Request,
    format: Literal["parts-v1", "prototype"] | None = None,
    current_user: User = Depends(require_permission(Permission.CHAT_USE)),
    db: Session = Depends(get_db),
    settings: Settings = Depends(get_settings),
    clock: Clock = Depends(get_clock),
    limiter: InMemoryRateLimiter = Depends(get_rate_limiter),
) -> Response:
    owner_id = current_user.id
    allowed, retry_after = limiter.check_rate_limit(f"chat:{owner_id}", 10, 60)
    if not allowed:
        raise HTTPException(
            429, "Too many chat requests", headers={"Retry-After": str(retry_after)}
        )
    try:
        started = monotonic()
        turn = TurnContext()
        session = db.info.get("chat_session")
        result: ChatResponse | MultipartChatResponse | None
        with observe() as observation:
            qualify = getattr(http.app.state, "qualify_reading", None)
            if request.reply and format != "prototype":
                raise HTTPException(422, "Unexpected choice")
            if format == "prototype":
                if not isinstance(session, UUID) or not _prototype_enabled(http, settings, db):
                    raise HTTPException(404, "Item not found")
                turn.selector = getattr(http.app.state, "semantic_selector", None)
                turn.restore(request, session, owner_id, settings, clock)
                selection = prepare(db, request, owner_id, session, settings, clock, turn)
                if isinstance(selection, Prompt):
                    return JSONResponse(
                        selection.model_dump(), headers={"Cache-Control": "no-store"}
                    )
                if selection == "cancel":
                    return JSONResponse({"cancelled": True}, headers={"Cache-Control": "no-store"})
                scope, stamp = selection
                result = respond_with_tools(
                    db,
                    request,
                    owner_id=owner_id,
                    settings=settings,
                    clock=clock,
                    turn=turn,
                    prototype=True,
                    verified_scope=scope,
                    expected_stamp=stamp,
                )
                if isinstance(result, MultipartChatResponse):
                    if choice := fallback_choice(request, turn, result):
                        pending = offer(
                            db, request, owner_id, session, settings, clock, turn, choice
                        )
                        if isinstance(pending, Prompt):
                            return JSONResponse(
                                pending.model_dump(), headers={"Cache-Control": "no-store"}
                            )
                    result = describe_limit(request, result)
                    if settings.ASSISTANT_MOCK_COMPOSITION_ENABLED:
                        from app.ai.composition import compose

                        result = asyncio.run(compose(result))
            elif (
                format == "parts-v1"
                and qualify
                and _local_request(http)
                and http.headers.get("origin") == settings.KUNDALI_FRONTEND_ORIGIN
                and "x-real-ip" not in http.headers
                and not any(k.startswith("x-forwarded-") for k in http.headers)
            ):

                def resolve(
                    ids: dict[str, UUID], explain_gap: bool, proofs: dict[str, Proof] | None = None
                ) -> MultipartChatResponse | None:
                    return respond_to_multipart_chat(
                        db,
                        request,
                        owner_id=owner_id,
                        settings=settings,
                        clock=clock,
                        approval_ids=ids,
                        proofs=proofs,
                        include_unexplained_fact=explain_gap,
                    )

                result = qualify(request, owner_id, resolve, db.rollback)
            elif format == "parts-v1":
                if isinstance(session, UUID):
                    turn.restore(request, session, owner_id, settings, clock)
                result = respond_with_tools(
                    db, request, owner_id=owner_id, settings=settings, clock=clock, turn=turn
                )
            else:
                result = respond_to_chat(
                    db, request, owner_id=owner_id, settings=settings, clock=clock
                )
        if result is None:
            raise HTTPException(404, "Item not found")
        payload = result.model_dump_json().encode("utf-8")
        if len(payload) > MAX_CHAT_RESPONSE_BYTES:
            fallback = multipart_fallback if format in {"parts-v1", "prototype"} else chat_fallback
            result = fallback(request.language, FallbackCode.GROUNDING_FAILED)
            payload = result.model_dump_json().encode("utf-8")
        headers = {"Cache-Control": "no-store"}
        if isinstance(session, UUID) and isinstance(
            result, (MultipartChatResponse, CalculationResponse)
        ):
            if token := turn.issue(result, request, session, owner_id, settings, clock):
                headers["X-Kundali-Context"] = token
        invitation = capture(
            db,
            settings,
            clock.now(),
            owner_id,
            result,
            observation,
            int((monotonic() - started) * 1000),
        )
        if invitation is not None:
            headers[INVITATION_HEADER] = invitation
        return Response(payload, media_type="application/json", headers=headers)
    finally:
        db.rollback()


@router.post("/chat/context")
def check_context(
    request: ContextQuestion,
    http: Request,
    current_user: User = Depends(require_permission(Permission.CHAT_USE)),
    db: Session = Depends(get_db),
    settings: Settings = Depends(get_settings),
    clock: Clock = Depends(get_clock),
) -> Response:
    """Screen a temporary question. Each calculation independently authorizes its inputs."""
    if not _prototype_enabled(http, settings, db) or not isinstance(
        db.info.get("chat_session"), UUID
    ):
        return _error(404, "missing", "Item not found")
    recheck_chat_account(db, current_user.id)
    require_feature(db, settings, current_user.id, "context", clock.now())
    # The capability is never a grant to read a chart, comparison or overlay.
    policy = assess_input(request.question)
    message = None
    if policy.action != SafetyAction.ALLOWED:
        code = (
            FallbackCode.CRISIS_SUPPORT
            if policy.action == SafetyAction.CRISIS
            else FallbackCode.RESTRICTED_REQUEST
        )
        message = fallback_text(code, request.language)
    return JSONResponse(
        {"capability": request.capability, "message": message},
        headers={"Cache-Control": "no-store"},
    )
