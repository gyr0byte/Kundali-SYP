"""Owner-scoped saved Assistant conversations and atomic turn submission."""

from datetime import UTC, datetime, timedelta
from uuid import UUID, uuid4

from fastapi import HTTPException
from sqlalchemy import delete, select
from sqlalchemy.orm import Session
from sqlalchemy.sql.elements import ColumnElement

from app.ai.conversation_context import Focus, follow_up, references
from app.ai.intent import general_question
from app.ai.rendering import FallbackCode
from app.ai.response_planning import screen_question
from app.ai.schemas import GeneralExplanation
from app.ai.semantic_fallback import Selector
from app.api.schemas.chart import SnapshotResponse
from app.api.schemas.chat import (
    CalculationResponse,
    ChatRequest,
    MultipartChatResponse,
    SupportedChatPart,
)
from app.api.schemas.conversation import (
    ConversationPage,
    ConversationView,
    CreateConversation,
    ExportConversation,
    RenameConversation,
    SubmitTurn,
    TurnInput,
    TurnPage,
    TurnReceipt,
    TurnView,
)
from app.core.clock import Clock, ensure_utc
from app.core.config import Settings
from app.core.quality_observation import current as quality_observation
from app.db.models import Conversation, ConversationTurn
from app.db.models.conversation import CONVERSATION_LIMIT, TURN_BYTES, TURN_LIMIT
from app.services.account_locks import lock_knowledge_shared
from app.services.chart_service import read_owned_snapshot_evidence
from app.services.chat_service import (
    multipart_fallback,
    recheck_chat_account,
    respond_to_multipart_chat,
)
from app.services.conversation_history import (
    StoredCalculation,
    historical_calculation,
    read_title,
    read_turn,
    reconstruct,
    seal_title,
    seal_turn,
)
from app.services.interactive_chat import describe_limit, saved_clarification
from app.services.tool_chat import TurnContext, respond_with_tools

_CLEANUP_BATCH = 64


def active_conversations(owner_id: UUID, now: datetime) -> tuple[ColumnElement[bool], ...]:
    return Conversation.owner_id == owner_id, Conversation.expires_at > now


def purge_expired(db: Session, now: datetime, *, owner_id: UUID | None = None) -> int:
    """Delete at most one batch. A concurrent refresh must still satisfy the DELETE predicate."""
    candidates = select(Conversation.id).where(Conversation.expires_at <= now)
    if owner_id is not None:
        candidates = candidates.where(Conversation.owner_id == owner_id)
    candidates = candidates.order_by(Conversation.expires_at, Conversation.id).limit(_CLEANUP_BATCH)
    return len(
        list(
            db.scalars(
                delete(Conversation)
                .where(Conversation.id.in_(candidates), Conversation.expires_at <= now)
                .returning(Conversation.id)
            )
        )
    )


def _owned(db: Session, item_id: UUID, owner_id: UUID, now: datetime) -> Conversation:
    row = db.scalar(
        select(Conversation)
        .where(Conversation.id == item_id, *active_conversations(owner_id, now))
        .execution_options(populate_existing=True)
    )
    if row is None:
        raise HTTPException(404, "Item not found")
    return row


def _view(row: Conversation, title: str, chart: SnapshotResponse | None) -> ConversationView:
    return ConversationView.model_validate(
        dict(
            id=row.id,
            title=title,
            scope=row.scope,
            snapshot_id=row.snapshot_id,
            snapshot_revision=row.snapshot_revision,
            revision=row.revision,
            turn_count=row.turn_count,
            is_current_profile_revision=chart.is_current_profile_revision if chart else None,
            time_certainty=chart.time_certainty if chart else None,
            created_at=ensure_utc(row.created_at),
            updated_at=ensure_utc(row.updated_at),
            expires_at=ensure_utc(row.expires_at),
        )
    )


def _context(
    db: Session, row: Conversation, settings: Settings
) -> tuple[ConversationView, SnapshotResponse | None]:
    title = read_title(row, settings.ENCRYPTION_KEY)
    chart = None
    if row.snapshot_id is not None:
        loaded = read_owned_snapshot_evidence(
            db, row.snapshot_id, owner_id=row.owner_id, app_settings=settings
        )
        if loaded is None:
            raise HTTPException(404, "Item not found")
        chart, stamp = loaded
        if (stamp.profile_id, stamp.profile_revision, stamp.ciphertext_sha256.hex()) != (
            row.profile_id,
            row.snapshot_revision,
            title.snapshot_digest,
        ):
            raise ValueError("Conversation snapshot binding failed")
    return _view(row, title.title, chart), chart


def _refresh(row: Conversation, settings: Settings, now: datetime) -> None:
    row.revision += 1
    row.updated_at = now
    row.expires_at = now + timedelta(days=settings.CONVERSATION_RETENTION_DAYS)


def create_conversation(
    db: Session, request: CreateConversation, owner_id: UUID, settings: Settings, clock: Clock
) -> ConversationView:
    recheck_chat_account(db, owner_id)
    now = clock.now().astimezone(UTC)
    purge_expired(db, now, owner_id=owner_id)
    if (
        len(
            list(
                db.scalars(
                    select(Conversation.id)
                    .where(*active_conversations(owner_id, now))
                    .limit(CONVERSATION_LIMIT)
                )
            )
        )
        == CONVERSATION_LIMIT
    ):
        raise HTTPException(409, "conversation_limit")
    row = Conversation(
        id=uuid4(),
        owner_id=owner_id,
        scope=request.scope,
        snapshot_id=request.snapshot_id,
        turn_count=0,
        revision=0,
        created_at=now,
    )
    chart = None
    digest = None
    if request.snapshot_id is not None:
        loaded = read_owned_snapshot_evidence(
            db, request.snapshot_id, owner_id=owner_id, app_settings=settings
        )
        if loaded is None:
            raise HTTPException(404, "Item not found")
        chart, stamp = loaded
        row.profile_id = stamp.profile_id
        row.snapshot_revision = stamp.profile_revision
        digest = stamp.ciphertext_sha256.hex()
    _refresh(row, settings, now)
    row.title_enc = seal_title(row, request.title, digest, settings.ENCRYPTION_KEY)
    result = _view(row, request.title, chart)
    db.add(row)
    db.commit()
    return result


def list_conversations(
    db: Session, owner_id: UUID, settings: Settings, clock: Clock, offset: int, limit: int
) -> ConversationPage:
    recheck_chat_account(db, owner_id)
    rows = list(
        db.scalars(
            select(Conversation)
            .where(*active_conversations(owner_id, clock.now()))
            .order_by(Conversation.updated_at.desc(), Conversation.id)
            .offset(offset)
            .limit(limit + 1)
        )
    )
    return ConversationPage(
        items=tuple(_context(db, row, settings)[0] for row in rows[:limit]),
        next_offset=offset + limit if len(rows) > limit else None,
        retention_days=settings.CONVERSATION_RETENTION_DAYS,
    )


def get_conversation(
    db: Session, item_id: UUID, owner_id: UUID, settings: Settings, clock: Clock
) -> ConversationView:
    recheck_chat_account(db, owner_id)
    return _context(db, _owned(db, item_id, owner_id, clock.now()), settings)[0]


def rename_conversation(
    db: Session,
    item_id: UUID,
    request: RenameConversation,
    owner_id: UUID,
    settings: Settings,
    clock: Clock,
) -> ConversationView:
    recheck_chat_account(db, owner_id)
    now = clock.now().astimezone(UTC)
    row = _owned(db, item_id, owner_id, now)
    if request.expected_revision != row.revision:
        raise HTTPException(409, "stale_conversation")
    _, chart = _context(db, row, settings)
    stored = read_title(row, settings.ENCRYPTION_KEY)
    row.title_enc = seal_title(row, request.title, stored.snapshot_digest, settings.ENCRYPTION_KEY)
    _refresh(row, settings, now)
    result = _view(row, request.title, chart)
    db.commit()
    return result


def delete_conversation(db: Session, item_id: UUID, owner_id: UUID, clock: Clock) -> None:
    recheck_chat_account(db, owner_id)
    db.delete(_owned(db, item_id, owner_id, clock.now()))
    db.commit()


def _turn_view(
    db: Session,
    row: Conversation,
    turn: ConversationTurn,
    chart: SnapshotResponse | None,
    settings: Settings,
) -> TurnView:
    stored = read_turn(row, turn, settings.ENCRYPTION_KEY)
    return TurnView(
        id=turn.id,
        position=turn.position,
        created_at=stored.created_at,
        question=stored.question,
        language=stored.submission.language,
        follow_up=stored.submission.follow_up is not None,
        response=historical_calculation(stored, chart)
        if isinstance(stored.parts[0], StoredCalculation)
        else reconstruct(db, stored, chart),
    )


def list_turns(
    db: Session,
    item_id: UUID,
    owner_id: UUID,
    settings: Settings,
    clock: Clock,
    before: int,
    limit: int,
) -> TurnPage:
    lock_knowledge_shared(db)
    recheck_chat_account(db, owner_id)
    row = _owned(db, item_id, owner_id, clock.now())
    conversation, chart = _context(db, row, settings)
    rows = list(
        db.scalars(
            select(ConversationTurn)
            .where(ConversationTurn.conversation_id == row.id, ConversationTurn.position < before)
            .order_by(ConversationTurn.position.desc())
            .limit(limit + 1)
        )
    )
    page = rows[:limit]
    return TurnPage(
        conversation=conversation,
        items=tuple(_turn_view(db, row, turn, chart, settings) for turn in reversed(page)),
        before=page[-1].position if len(rows) > limit else None,
    )


def export_conversations(
    db: Session, owner_id: UUID, settings: Settings, now: datetime
) -> list[ExportConversation]:
    result = []
    rows = list(
        db.scalars(
            select(Conversation)
            .where(*active_conversations(owner_id, now))
            .order_by(Conversation.id)
            .limit(CONVERSATION_LIMIT + 1)
        )
    )
    if len(rows) > CONVERSATION_LIMIT:
        raise ValueError("Conversation count exceeds limit")
    for row in rows:
        conversation, chart = _context(db, row, settings)
        turns = list(
            db.scalars(
                select(ConversationTurn)
                .where(ConversationTurn.conversation_id == row.id)
                .order_by(ConversationTurn.position)
                .limit(TURN_LIMIT)
            )
        )
        result.append(
            ExportConversation(
                conversation=conversation,
                turns=tuple(_turn_view(db, row, turn, chart, settings) for turn in turns),
            )
        )
    return result


def _resolve_question(
    db: Session,
    row: Conversation,
    request: TurnInput,
    settings: Settings,
    chart: SnapshotResponse | None,
) -> str:
    if request.question is not None:
        return request.question
    assert request.follow_up is not None
    turn = db.scalar(
        select(ConversationTurn).where(
            ConversationTurn.id == request.follow_up.turn_id,
            ConversationTurn.conversation_id == row.id,
        )
    )
    if turn is not None:
        response = _turn_view(db, row, turn, chart, settings).response
        if isinstance(response, MultipartChatResponse):
            for part in response.parts:
                if not isinstance(part, SupportedChatPart) or part.id != request.follow_up.part_id:
                    continue
                if isinstance(part.reviewable_claim, GeneralExplanation):
                    return general_question(part.reviewable_claim.target)
    raise HTTPException(409, "follow_up_unavailable")


def _prepare_turn(
    db: Session,
    item_id: UUID,
    request: SubmitTurn,
    submission: TurnInput,
    owner_id: UUID,
    settings: Settings,
    clock: Clock,
    *,
    for_storage: bool = True,
) -> tuple[Conversation, ConversationView, SnapshotResponse | None, TurnReceipt | None]:
    lock_knowledge_shared(db)
    recheck_chat_account(db, owner_id)
    row = _owned(db, item_id, owner_id, clock.now())
    view, chart = _context(db, row, settings)
    previous = db.scalar(
        select(ConversationTurn).where(
            ConversationTurn.conversation_id == row.id,
            ConversationTurn.request_id == request.request_id,
        )
    )
    if previous is not None:
        if read_turn(row, previous, settings.ENCRYPTION_KEY).submission != submission:
            raise HTTPException(409, "request_conflict")
        if (observation := quality_observation.get()) is not None:
            observation.replayed = True
        return (
            row,
            view,
            chart,
            TurnReceipt(conversation=view, turn=_turn_view(db, row, previous, chart, settings)),
        )
    if for_storage and row.revision != request.expected_revision:
        raise HTTPException(409, "stale_conversation")
    if for_storage and row.turn_count >= TURN_LIMIT:
        raise HTTPException(409, "turn_limit")
    return row, view, chart, None


def _latest(
    db: Session,
    row: Conversation,
    settings: Settings,
    chart: SnapshotResponse | None,
    clock: Clock | None = None,
) -> Focus:
    if not row.turn_count or (chart and not chart.is_current_profile_revision):
        return ()
    prior = db.scalar(
        select(ConversationTurn).where(
            ConversationTurn.conversation_id == row.id, ConversationTurn.position == row.turn_count
        )
    )
    if prior is None:
        return ()
    stored = read_turn(row, prior, settings.ENCRYPTION_KEY)
    if clock:
        issued = ensure_utc(stored.created_at)
        if not issued or not timedelta(0) <= clock.now() - issued < timedelta(minutes=15):
            return ()
    first = stored.parts[0]
    if isinstance(first, StoredCalculation):
        return (first.reference,) if historical_calculation(stored, chart) else ()
    answer = reconstruct(db, stored, chart)
    return references(answer) if answer else ()


def submit_turn(
    db: Session,
    item_id: UUID,
    request: SubmitTurn,
    owner_id: UUID,
    settings: Settings,
    clock: Clock,
    *,
    prototype: bool = False,
    selector: Selector | None = None,
) -> TurnReceipt:
    submission = TurnInput(
        language=request.language, question=request.question, follow_up=request.follow_up
    )
    screened = screen_question(submission.question) if submission.question is not None else None
    blocked = isinstance(screened, FallbackCode)
    row, view, chart, replay = _prepare_turn(
        db, item_id, request, submission, owner_id, settings, clock, for_storage=not blocked
    )
    if replay is not None:
        return replay
    if isinstance(screened, FallbackCode):
        return TurnReceipt(
            conversation=view,
            turn=None,
            transient_response=multipart_fallback(request.language, screened),
        )
    question = _resolve_question(db, row, submission, settings, chart)
    snapshot_id = row.snapshot_id
    context = TurnContext(selector=selector if submission.question is not None else None)
    continuation = submission.question is not None and follow_up(question, ()) is not None
    if continuation or (prototype and snapshot_id and submission.question is not None):
        context.previous = _latest(db, row, settings, chart, clock if prototype else None)
    db.rollback()

    approval_ids: dict[str, UUID] = {}
    prompt = ChatRequest(question=question, language=request.language, snapshot_id=snapshot_id)
    response: CalculationResponse | MultipartChatResponse | None
    if snapshot_id is None and not continuation:
        response = respond_to_multipart_chat(
            db, prompt, owner_id=owner_id, settings=settings, clock=clock, approval_ids=approval_ids
        )
    else:
        response = respond_with_tools(
            db,
            prompt,
            owner_id=owner_id,
            settings=settings,
            clock=clock,
            approval_ids=approval_ids,
            turn=context,
            prototype=prototype,
        )
    if prototype and isinstance(response, MultipartChatResponse):
        response = saved_clarification(prompt, context, describe_limit(prompt, response))
    # The stateless release can hold L3 without L2. Restart in the canonical order,
    # revalidate the exact released claims, then write under the final locks.
    db.rollback()
    row, view, chart, replay = _prepare_turn(
        db, item_id, request, submission, owner_id, settings, clock
    )
    if replay is not None:
        return replay
    if response is None or row.snapshot_id != snapshot_id:
        raise HTTPException(404, "Item not found")
    if _resolve_question(db, row, submission, settings, chart) != question:
        raise HTTPException(409, "follow_up_unavailable")
    if (
        context.inherited
        and _latest(db, row, settings, chart, clock if prototype else None) != context.previous
    ):
        raise HTTPException(409, "follow_up_unavailable")
    if (
        context.stamps
        and chart
        and not chart.is_current_profile_revision
        and (context.inherited or context.calculation)
    ):
        raise HTTPException(409, "follow_up_unavailable")
    if isinstance(response, MultipartChatResponse) and response.outcome not in {
        "answered",
        "partial",
    }:
        return TurnReceipt(conversation=view, turn=None, transient_response=response)

    now = clock.now().astimezone(UTC)
    if now >= view.expires_at:
        raise HTTPException(404, "Item not found")
    turn = ConversationTurn(
        id=uuid4(),
        conversation_id=row.id,
        request_id=request.request_id,
        position=row.turn_count + 1,
        created_at=now,
    )
    turn.payload_enc = seal_turn(
        row,
        turn,
        submission,
        question,
        response,
        approval_ids,
        settings.ENCRYPTION_KEY,
        context.calculation,
    )
    if len(turn.payload_enc) <= TURN_BYTES:
        released = _turn_view(db, row, turn, chart, settings)
        if released.response is not None:
            _refresh(row, settings, now)
            row.turn_count = turn.position
            result = TurnReceipt(conversation=_view(row, view.title, chart), turn=released)
            db.add(turn)
            db.commit()
            return result
    return TurnReceipt(
        conversation=view,
        turn=None,
        transient_response=multipart_fallback(request.language, FallbackCode.GROUNDING_FAILED),
    )
