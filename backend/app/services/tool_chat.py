"""Bounded local tool routing shared by saved and temporary conversations."""

import asyncio
import json
from collections.abc import Callable
from dataclasses import dataclass, field, replace
from datetime import UTC, timedelta
from uuid import UUID

from langchain_core.messages import AIMessage
from sqlalchemy.orm import Session

from app.ai.chart_tools import Context, Result, ToolSelectionModel, run_tools
from app.ai.context_router import PROMPTS, candidates
from app.ai.conversation_context import Focus, Reference, Temporary, follow_up, references
from app.ai.natural_reading import natural_reading
from app.ai.overview import build_overview, compose_topic, relevant_lesson
from app.ai.overview_scope import Topic, needs_period_level, topic_for
from app.ai.personalized import Proof
from app.ai.rendering import FallbackCode, disclaimer_text
from app.ai.response_planning import (
    UnavailablePart,
    plan_resolved_response,
    response_evidence,
    screen_question,
)
from app.ai.semantic_fallback import Selector, options
from app.ai.tool_scope import Scope, request_scope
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
from app.core.security import decrypt_text, encrypt_text
from app.services import chat_service as chat
from app.services.chart_service import SnapshotEvidenceStamp
from app.services.dasha_service import derive_snapshot_dasha


@dataclass
class TurnContext:
    previous: Focus = ()
    inherited: bool = False
    calculation: Reference | None = None
    stamps: list[SnapshotEvidenceStamp] = field(default_factory=list)
    token: Temporary | None = None
    selector: Selector | None = None

    def restore(
        self, request: ChatRequest, session: UUID, owner: UUID, settings: Settings, clock: Clock
    ) -> None:
        if not request.context_token:
            return
        try:
            value = Temporary.model_validate_json(
                decrypt_text(request.context_token.encode(), settings.ENCRYPTION_KEY)
            )
        except ValueError:
            return
        if (value.session, value.owner, value.snapshot) == (
            session,
            owner,
            request.snapshot_id,
        ) and timedelta(0) <= clock.now() - value.issued < timedelta(minutes=15):
            self.previous = value.focus
            self.token = value

    def issue(
        self,
        response: MultipartChatResponse | CalculationResponse,
        request: ChatRequest,
        session: UUID,
        owner: UUID,
        settings: Settings,
        clock: Clock,
    ) -> str | None:
        focus = (
            references(response)
            if isinstance(response, MultipartChatResponse)
            else ((self.calculation,) if self.calculation else ())
        )
        if not focus:
            return None
        stamp = self.stamps[0] if self.stamps else None
        if request.snapshot_id and not stamp:
            return None
        value = Temporary(
            session=session,
            owner=owner,
            snapshot=request.snapshot_id,
            revision=stamp.profile_revision if stamp else None,
            digest=stamp.ciphertext_sha256.hex() if stamp else None,
            issued=clock.now(),
            focus=focus,
        )
        return encrypt_text(value.model_dump_json(), settings.ENCRYPTION_KEY).decode()


def clarify(request: ChatRequest) -> MultipartChatResponse:
    message = (
        "कुन ग्रह, भाव वा दशाको कुन तहबारे सोध्नुभएको हो?"
        if request.language == "ne"
        else "Which planet, house or Dasha level do you mean?"
    )
    return chat.multipart_fallback(request.language, FallbackCode.UNSUPPORTED_REQUEST).model_copy(
        update={"message": message}
    )


@dataclass
class Qualification:
    """Internal, single-use handoff. Never populated by a client request."""

    scope: Scope
    proposal: AIMessage | None
    recheck: Callable[[dict[str, Proof]], MultipartChatResponse | None] | None = None


def respond_with_tools(
    db: Session,
    request: ChatRequest,
    *,
    owner_id: UUID,
    settings: Settings,
    clock: Clock,
    turn: TurnContext | None = None,
    approval_ids: dict[str, UUID] | None = None,
    offline_model: ToolSelectionModel | None = None,
    proofs: dict[str, Proof] | None = None,
    qualification: Qualification | None = None,
    prototype: bool = False,
    verified_scope: Scope | None = None,
    expected_stamp: SnapshotEvidenceStamp | None = None,
    evidence_trace: list[Result] | None = None,
) -> MultipartChatResponse | CalculationResponse | None:
    language, key = request.language, request.snapshot_id
    turn = turn or TurnContext()
    screened = screen_question(request.question)
    safe = not isinstance(screened, FallbackCode)
    menu = (
        candidates(request.question, turn.previous)
        if prototype and safe and not verified_scope
        else None
    )
    if menu and menu.prompt:
        chat.recheck_chat_account(db, owner_id)
        if key and chat.get_owned_snapshot_revisions(db, key, owner_id=owner_id) is None:
            return None
        response = (
            chat.multipart_fallback(language, FallbackCode.UNSUPPORTED_REQUEST)
            if menu.temporal == "unsupported"
            else clarify(request)
        )
        return response.model_copy(update={"message": PROMPTS[menu.prompt][language == "ne"]})
    if menu and menu.automatic:
        verified_scope = menu.automatic
        turn.inherited = menu.inherited
    scope = (verified_scope or request_scope(request.question)) if safe else None
    topic = topic_for(request.question) if safe and not scope else None
    if prototype and safe and not scope and not topic:
        reading_request = natural_reading(request.question)
        if isinstance(reading_request, Scope):
            scope = reading_request
        else:
            topic = reading_request
    if safe and scope is None and (topic is None or needs_period_level(request.question, topic)):
        resolved = "" if topic else follow_up(request.question, turn.previous)
        if resolved == "":
            chat.recheck_chat_account(db, owner_id)
            if key and chat.get_owned_snapshot_revisions(db, key, owner_id=owner_id) is None:
                return None
            return clarify(request)
        turn.inherited = resolved is not None
        if isinstance(resolved, Scope):
            scope = resolved
        elif isinstance(resolved, Topic):
            topic = resolved
        elif resolved:
            request = request.model_copy(update={"question": resolved})
    if qualification:
        if not safe:
            return clarify(request)
        if not scope and not topic and not turn.inherited:
            scope = qualification.scope
    if not scope and not topic:
        ordinary = chat.respond_to_multipart_chat(
            db,
            request,
            owner_id=owner_id,
            settings=settings,
            clock=clock,
            approval_ids=approval_ids,
            proofs=proofs,
            stamps=turn.stamps,
        )
        if (
            prototype
            and ordinary
            and ordinary.outcome == "partial"
            and any(
                getattr(part, "reason", None) == "unsupported_request" for part in ordinary.parts
            )
        ):
            return chat.multipart_fallback(language, FallbackCode.UNSUPPORTED_REQUEST)
        if not (
            prototype
            and turn.selector is not None
            and settings.ASSISTANT_SEMANTIC_FALLBACK_ENABLED
            and settings.ASSISTANT_PROTOTYPE_ENABLED
            and settings.ENVIRONMENT == "dev"
            and key
            and not turn.inherited
            and not isinstance(screened, FallbackCode)
            and len(screened) == 1
            and ordinary
            and ordinary.outcome == "unavailable"
            and len(ordinary.parts) == 1
            and getattr(ordinary.parts[0], "reason", None) == "unsupported_request"
        ):
            return ordinary
        menu_options = options(request.question, turn.previous)
        if not menu_options:
            return ordinary
        loaded = chat.read_owned_snapshot_evidence(
            db, key, owner_id=owner_id, app_settings=settings
        )
        if not loaded:
            return None
        snapshot, expected_stamp = loaded
        if (
            not isinstance(snapshot, ChartSnapshotResponse)
            or not snapshot.is_current_profile_revision
            or (
                turn.token
                and (turn.token.revision, turn.token.digest)
                != (expected_stamp.profile_revision, expected_stamp.ciphertext_sha256.hex())
            )
        ):
            return ordinary
        db.rollback()
        selected = (
            menu_options.select(turn.selector, request.question)
            if menu_options.operations
            else menu_options.prompt
        )
        chat.recheck_chat_account(db, owner_id)
        if chat.recheck_owned_snapshot_evidence(
            db, key, owner_id=owner_id, expected=expected_stamp
        ) != (True, expected_stamp.profile_revision):
            return None
        if selected is None:
            return ordinary
        if isinstance(selected, str):
            prompts = {
                "placement": (
                    "Do you mean the planet’s sign or house?",
                    "ग्रहको राशि वा भाव कुन चाहनुहुन्छ?",
                ),
                "action": (
                    "Do you want the ruling planet or dates?",
                    "दशाको स्वामी वा मिति कुन चाहनुहुन्छ?",
                ),
                "level": (
                    "Which period do you mean, Mahadasha, Antardasha or Pratyantardasha?",
                    "महादशा, अन्तर्दशा वा प्रत्यन्तर्दशा कुन चाहनुहुन्छ?",
                ),
            }
            return clarify(request).model_copy(
                update={"message": prompts[selected][language == "ne"]}
            )
        scope = selected
        turn.inherited = menu_options.inherited
        turn.stamps.clear()
        db.rollback()
    if key is None:
        chat.recheck_chat_account(db, owner_id)
        return chat.multipart_fallback(language, FallbackCode.SNAPSHOT_REQUIRED)
    loaded = chat.read_owned_snapshot_evidence(db, key, owner_id=owner_id, app_settings=settings)
    if loaded is None:
        return None
    snapshot, stamp = loaded
    if expected_stamp is not None and stamp != expected_stamp:
        return clarify(request)
    turn.stamps.append(stamp)
    if (
        turn.inherited
        and turn.token
        and (turn.token.revision, turn.token.digest)
        != (stamp.profile_revision, stamp.ciphertext_sha256.hex())
    ):
        chat.recheck_chat_account(db, owner_id)
        return clarify(request)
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
    if (topic and topic.timed) or (scope and any(op.level for op in scope.baseline)):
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
            show_remaining=prototype,
            explain_period=bool(topic and topic.kind == "periods"),
            explain_house=topic.house_number
            if prototype
            and topic
            and topic.kind in {"career", "education", "relationships", "house"}
            else None,
        )
        reading = build_overview(context, topic, language) if topic else None
        if reading:
            scope = Scope(reading.explanations) if reading.explanations else None
        selection = request.question
        if offline_model and scope and turn.inherited:
            # Only typed referents cross the offline selector boundary. No prior prose.
            selection = json.dumps(
                dict(
                    question=request.question,
                    resolved=[op.args.model_dump() for op in scope.baseline],
                ),
                sort_keys=True,
            )
        if qualification and scope != qualification.scope:
            return failed
        results = (
            run_tools(
                context,
                selection,
                scope,
                offline_model=offline_model,
                selected=qualification.proposal if qualification else None,
            )
            if scope
            else ()
        )
    except Exception:
        return failed
    finally:
        db.rollback()
    if evidence_trace is not None:
        evidence_trace.extend(results)
    if (scope and not results) or any(
        r.status in {"failed", "stale", "contradiction"} for r in results
    ):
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
        turn.calculation = Reference.capture(result.operation)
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
    if (
        prototype
        and topic
        and topic.kind in {"career", "education", "relationships"}
        and len(clauses) == 2
    ):
        house, placement = (c.search for c in clauses)
        if house and placement:
            pools[placement] = tuple(
                m
                for m in pools[placement]
                if any(
                    relevant_lesson(topic.kind, language, h.citation_id, m.citation_id)
                    for h in pools[house]
                )
            )
    plan = asyncio.run(
        plan_resolved_response(
            language,
            clauses,
            pools,
            snapshot=snapshot,
            dasha=dasha,
            evaluation=evidence.evaluation,
            current_at=now,
            include_unexplained_fact=reading is None,
        )
    )
    if reading and not plan.fallback:
        if reading.facts.topic.kind == "periods" and not evidence.current_dasha_lookup:
            plan = replace(plan, fallback=FallbackCode.DASHA_UNAVAILABLE)
        elif (
            len(plan.parts) == 2
            and isinstance(plan.parts[0], UnavailablePart)
            and plan.parts[0] == plan.parts[1]
        ):
            # A single identical missing-source notice covers both searches.
            plan = replace(plan, parts=plan.parts[:1])

    def release(current: dict[str, Proof] | None) -> MultipartChatResponse | None:
        response = chat.release_plan(
            db,
            owner_id,
            language,
            key,
            snapshot,
            stamp,
            plan,
            proofs=current,
            approval_ids=approval_ids,
            require_current=True,
            overview=reading.facts if reading else None,
        )
        if prototype and response and response.overview:
            response = response.model_copy(
                update={"overview": compose_topic(response.overview, response.parts, language)}
            )
        if qualification and dasha:
            active = dasha.lookup.periods
            instant = clock.now().astimezone(UTC)
            if not active or not all(
                p.start_utc <= instant < p.end_utc_exclusive
                for p in (active.mahadasha, active.antardasha, active.pratyantardasha)
            ):
                return failed
        return response

    if qualification:
        # Revalidate the same plan under fresh locks without another tool batch.
        qualification.recheck = release
    return release(proofs)
