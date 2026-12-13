"""Stateless chart tool entry point for authenticated, unsaved Assistant requests."""

import asyncio
from datetime import UTC
from uuid import UUID

from sqlalchemy.orm import Session

from app.ai.chart_tools import Context, ToolSelectionModel, run_tools
from app.ai.rendering import FallbackCode, disclaimer_text
from app.ai.response_planning import plan_resolved_response, response_evidence, screen_question
from app.ai.tool_scope import request_scope
from app.api.schemas.chart import ChartSnapshotResponse
from app.api.schemas.chat import (
    CalculationResponse,
    ChatRequest,
    ChatSnapshotContext,
    MultipartChatResponse,
)
from app.calc.dasha import DashaInputError
from app.core.clock import Clock
from app.core.config import Settings
from app.services import chat_service as chat
from app.services.dasha_service import derive_snapshot_dasha


def respond_with_tools(
    db: Session,
    request: ChatRequest,
    *,
    owner_id: UUID,
    settings: Settings,
    clock: Clock,
    offline_model: ToolSelectionModel | None = None,
) -> MultipartChatResponse | CalculationResponse | None:
    language, key = request.language, request.snapshot_id
    if isinstance(screen_question(request.question), FallbackCode) or not (
        scope := request_scope(request.question)
    ):
        return chat.respond_to_multipart_chat(
            db, request, owner_id=owner_id, settings=settings, clock=clock
        )
    if key is None:
        chat.recheck_chat_account(db, owner_id)
        return chat.multipart_fallback(language, FallbackCode.SNAPSHOT_REQUIRED)
    loaded = chat.read_owned_snapshot_evidence(db, key, owner_id=owner_id, app_settings=settings)
    if loaded is None:
        return None
    snapshot, stamp = loaded
    db.rollback()
    failed = chat.multipart_fallback(language, FallbackCode.GROUNDING_FAILED)
    if not isinstance(snapshot, ChartSnapshotResponse):
        return chat.multipart_fallback(language, FallbackCode.UNCERTAIN_BIRTH_TIME)
    if (
        snapshot.snapshot_id != key
        or snapshot.profile_revision != stamp.profile_revision
        or not snapshot.is_current_profile_revision
        or len(snapshot.chart.facts) > chat._MAX_CHART_FACTS
    ):
        return failed

    now = clock.now().astimezone(UTC)
    dasha = None
    if any(op.level for op in scope.baseline):
        try:
            dasha = derive_snapshot_dasha(snapshot, now)
        except DashaInputError:
            pass
    try:
        evidence = response_evidence(snapshot, dasha, current_at=now)
        context = Context(
            snapshot,
            evidence,
            dasha,
            now,
            lambda search: chat._retrieve_approved(
                db, search, scan_limit=chat._MAX_SCANNED_PER_CLAUSE
            ),
            chat._MAX_RETRIEVED,
        )
        results = run_tools(context, request.question, scope, offline_model=offline_model)
    except Exception:
        return failed
    finally:
        db.rollback()
    if not results or any(r.status in {"failed", "stale", "contradiction"} for r in results):
        return failed
    if len(results) == 1 and results[0].clause is None:
        result = results[0]
        chat.recheck_chat_account(db, owner_id)
        check = chat.recheck_owned_snapshot_evidence(db, key, owner_id=owner_id, expected=stamp)
        if check is None:
            return None
        if check != (True, stamp.profile_revision):
            return failed
        if result.summary is None:
            return chat.multipart_fallback(
                language,
                FallbackCode.DASHA_UNAVAILABLE
                if result.operation.level
                else FallbackCode.UNSUPPORTED_REQUEST,
            )
        return CalculationResponse.model_validate(
            dict(
                language=language,
                calculation=result.operation.name,
                answer=result.summary[language == "ne"],
                disclaimer=disclaimer_text(language),
                evaluated_at=result.instant,
                snapshot=ChatSnapshotContext(
                    snapshot_id=key,
                    is_current_profile_revision=True,
                    time_certainty=snapshot.time_certainty,
                ),
            )
        )
    clauses = tuple(r.clause for r in results if r.clause)
    if len(clauses) != len(results):
        return failed
    pools = {r.clause.search: r.candidates for r in results if r.clause and r.clause.search}
    plan = asyncio.run(
        plan_resolved_response(
            language,
            clauses,
            pools,
            snapshot=snapshot,
            dasha=dasha,
            evaluation=evidence.evaluation,
            current_at=now,
            include_unexplained_fact=True,
        )
    )
    return chat.release_plan(
        db, owner_id, language, key, snapshot, stamp, plan, require_current=True
    )
