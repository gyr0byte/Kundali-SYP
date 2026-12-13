"""Read-only orchestration for the authenticated, locally selected assistant."""

import asyncio
from collections.abc import Sequence
from datetime import UTC
from typing import Protocol
from unicodedata import category
from uuid import UUID

from fastapi import HTTPException
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.ai.evidence_adequacy import is_reference_only
from app.ai.generation import generate_reading
from app.ai.guardrails import SafetyAction, assess_input
from app.ai.intent import (
    AuthorizedEvidence,
    canonical_keyword_text,
    general_question,
    intent_search,
    project_authorized_evidence,
    question_options,
)
from app.ai.llm_adapter import HostedAttempt
from app.ai.personalized import Proof
from app.ai.public_explanation import resolve_assistant_intent
from app.ai.rendering import (
    FallbackCode,
    PassageApproval,
    disclaimer_text,
    fallback_text,
    passage_approval,
    render_claim,
)
from app.ai.response_planning import (
    PlannedClaim,
    ResponsePlan,
    UnavailablePart,
    plan_resolved_response,
    resolve_clauses,
    response_evidence,
    screen_question,
)
from app.ai.schemas import (
    Abstention,
    ActiveDashaClaim,
    GeneralExplanation,
    Interpretation,
    Locale,
    ReviewableClaim,
)
from app.ai.validator import GroundingEvidence
from app.api.schemas.chart import ChartSnapshotResponse, SnapshotResponse
from app.api.schemas.chat import (
    MAX_CHAT_PASSAGE_CHARS,
    ChatCitation,
    ChatClaim,
    ChatPart,
    ChatPartCitation,
    ChatRequest,
    ChatResponse,
    ChatSnapshotContext,
    MultipartChatResponse,
    Overview,
    SupportedChatPart,
    UnavailableChatPart,
)
from app.calc.dasha import DashaInputError
from app.core.clock import Clock
from app.core.config import Settings
from app.core.permissions import Permission, UserRole, has_permission
from app.db.models import RefreshToken
from app.knowledge.chunking import HouseGeneral, PlanetGeneral, SignGeneral
from app.knowledge.retrieval import (
    Evaluation,
    Match,
    Search,
    active_display_approval_tuples,
    matches_target,
    rank_keyword,
)
from app.knowledge.retrieval import (
    approved_current_matches as approved_current_matches,
)
from app.services.account_locks import lock_knowledge_shared, lock_user
from app.services.chart_service import (
    SnapshotEvidenceStamp,
    get_chart_snapshot,
)
from app.services.chart_service import (
    get_owned_snapshot_revisions as get_owned_snapshot_revisions,
)
from app.services.chart_service import (
    read_owned_snapshot_evidence as read_owned_snapshot_evidence,
)
from app.services.chart_service import (
    recheck_owned_snapshot_evidence as recheck_owned_snapshot_evidence,
)
from app.services.dasha_service import derive_snapshot_dasha

_MAX_RETRIEVED = 6
_MAX_SCANNED_PER_CLAUSE = 24
_MAX_CHART_FACTS = 16

GeneralTarget = PlanetGeneral | SignGeneral | HouseGeneral


class GeneralAssistance(Protocol):
    """Explicit internal port for qualifying single, stateless, general requests."""

    async def recover(
        self, question: str, language: Locale, *, trace: list[HostedAttempt] | None
    ) -> GeneralTarget | None: ...

    async def choose(
        self,
        question: str,
        language: Locale,
        target: GeneralTarget,
        matches: tuple[Match, ...],
        *,
        trace: list[HostedAttempt] | None,
    ) -> Match | None: ...


def get_chat_passage_approvals(
    db: Session,
    *,
    citation_ids: Sequence[str] | None = None,
) -> frozenset[PassageApproval]:
    """Resolve active exact-text display approvals from persisted database records."""
    return frozenset(
        PassageApproval(citation_id, digest, language)
        for citation_id, digest, language in active_display_approval_tuples(
            db, citation_ids=citation_ids
        )
    )


def chat_fallback(
    language: Locale, outcome: FallbackCode, snapshot: ChatSnapshotContext | None = None
) -> ChatResponse:
    return ChatResponse(
        language=language,
        outcome=outcome,
        answer=fallback_text(outcome, language),
        disclaimer=None if outcome == FallbackCode.CRISIS_SUPPORT else disclaimer_text(language),
        snapshot=snapshot,
    )


def multipart_fallback(language: Locale, code: FallbackCode) -> MultipartChatResponse:
    return MultipartChatResponse(
        language=language,
        outcome="fallback",
        fallback_code=code,
        message=fallback_text(code, language),
        disclaimer=None if code == FallbackCode.CRISIS_SUPPORT else disclaimer_text(language),
    )


def recheck_chat_account(db: Session, owner_id: UUID) -> None:
    user = lock_user(db, owner_id)
    if user is None or not user.is_active or user.deleted_at is not None:
        raise HTTPException(401, "Authentication required", headers={"WWW-Authenticate": "Bearer"})
    # HTTP authentication precedes planning. Logout can commit while we wait
    # for the owner lock or between transactions. Rotation preserves the family.
    family = db.info.get("chat_session")
    if user.role == UserRole.ADMIN and db.info.get("chat_admin_token") is False:
        raise HTTPException(401, "Sign in again to access this account")
    if (
        isinstance(family, UUID)
        and db.scalar(
            select(RefreshToken.id).where(
                RefreshToken.user_id == owner_id,
                RefreshToken.family_id == family,
                RefreshToken.revoked_at.is_(None),
            )
        )
        is None
    ):
        raise HTTPException(
            401, "Invalid or expired session", headers={"WWW-Authenticate": "Bearer"}
        )
    if not has_permission(user.role, Permission.CHAT_USE):
        raise HTTPException(403, "Insufficient permissions")


def _safe_label(value: object) -> str | None:
    if not isinstance(value, str):
        return None
    value = value.strip()
    if not 1 <= len(value) <= 250 or any(category(char) in {"Cc", "Cf", "Cs"} for char in value):
        return None
    return value


def _public_citation(match: Match) -> ChatCitation | None:
    title = _safe_label(match.bibliography.get("title"))
    attribution = _safe_label(match.rights.attribution)
    if title is None or attribution is None:
        return None
    return ChatCitation.model_validate(
        {
            "citation_id": match.citation_id,
            "source_version": match.source_version,
            "language": match.language,
            "tier": match.tier,
            "title": title,
            "author": _safe_label(match.bibliography.get("author")),
            "edition": _safe_label(match.bibliography.get("edition")),
            "chapter": _safe_label(match.locator.get("chapter")),
            "page": _safe_label(match.locator.get("page")),
            "verse": _safe_label(match.locator.get("verse")),
            "attribution": attribution,
        }
    )


def _retrieve(
    db: Session, search: Search, approvals: frozenset[PassageApproval]
) -> tuple[Match, ...]:
    ids = tuple(sorted({approval.citation_id for approval in approvals}))
    candidates = approved_current_matches(
        db,
        search,
        citation_ids=ids,
        max_content_chars=MAX_CHAT_PASSAGE_CHARS,
        require_explanation=True,
    )
    return rank_keyword(
        search,
        (
            match
            for match in candidates
            if passage_approval(match) in approvals
            and not is_reference_only(match.content, match.applicability)
        ),
    )


def _retrieve_approved(
    db: Session, search: Search, *, scan_limit: int | None = None
) -> tuple[Match, ...]:
    candidates = approved_current_matches(
        db,
        search,
        max_content_chars=MAX_CHAT_PASSAGE_CHARS,
        require_explanation=True,
        scan_limit=scan_limit,
    )
    return rank_keyword(
        search,
        (
            match
            for match in candidates
            if not is_reference_only(match.content, match.applicability)
        ),
    )


def _release_part(
    db: Session,
    part: PlannedClaim,
    position: str,
    context: ChatSnapshotContext | None,
    language: Locale,
) -> SupportedChatPart | FallbackCode:
    claim = part.claim
    basis = claim.basis if isinstance(claim, Interpretation) else claim
    if isinstance(basis, GeneralExplanation):
        context = None
    if part.snapshot_id != (context.snapshot_id if context else None):
        return FallbackCode.GROUNDING_FAILED

    match = part.match
    if isinstance(claim, GeneralExplanation | Interpretation):
        search = part.search
        if (
            match is None
            or not match.explanation_reviewed
            or search is None
            or search.targets != (basis.target,)
            or match.citation_id != claim.citation_id
            or not matches_target(match.applicability, basis.target)
        ):
            return FallbackCode.GROUNDING_FAILED
        latest = tuple(
            approved_current_matches(
                db,
                search,
                citation_ids=(match.citation_id,),
                max_content_chars=MAX_CHAT_PASSAGE_CHARS,
                require_explanation=True,
            )
        )
        if not latest:
            return FallbackCode.INSUFFICIENT_KNOWLEDGE
        if latest != (match,):
            return FallbackCode.GROUNDING_FAILED
    elif match is not None or part.search is not None:
        return FallbackCode.GROUNDING_FAILED

    restored = render_supported_part(claim, position, context, language, match)
    if (
        restored is None
        or restored.claim.text != part.rendered.text
        or restored.claim.target != part.rendered.target
        or restored.claim.kind != part.rendered.kind
        or restored.claim.conditional != part.rendered.conditional
        or restored.claim.citation_id != part.rendered.citation_id
        or restored.approved_passage != part.rendered.passage
    ):
        return FallbackCode.GROUNDING_FAILED
    return restored


def render_supported_part(
    claim: ReviewableClaim,
    position: str,
    context: ChatSnapshotContext | None,
    language: Locale,
    match: Match | None,
) -> SupportedChatPart | None:
    """Render an already grounded part from its current exact-text passage."""
    basis = claim.basis if isinstance(claim, Interpretation) else claim
    citation = None
    if match is not None:
        public = _public_citation(match)
        if public is None:
            return None
        citation = ChatPartCitation(
            **public.model_dump(),
            applicability=match.applicability,
            content_sha256=passage_approval(match).content_sha256,
        )
    rendered = render_claim(
        claim,
        language,
        {match.citation_id: match} if match else {},
        frozenset({passage_approval(match)}) if match else frozenset(),
    )
    if rendered is None:
        return None
    return SupportedChatPart.model_validate(
        {
            "id": position,
            "claim": ChatClaim(
                kind=rendered.kind,
                target=rendered.target,
                text=rendered.text,
                conditional=rendered.conditional,
                citation_id=rendered.citation_id,
            ),
            "snapshot": context,
            "evaluated_at": basis.evaluated_at if isinstance(basis, ActiveDashaClaim) else None,
            "citation": citation,
            "approved_passage": rendered.passage,
            "reviewable_claim": claim,
        }
    )


def respond_to_multipart_chat(
    db: Session,
    request: ChatRequest,
    *,
    owner_id: UUID,
    settings: Settings,
    clock: Clock,
    approval_ids: dict[str, UUID] | None = None,
    proofs: dict[str, Proof] | None = None,
    general_assistance: GeneralAssistance | None = None,
    assistance_trace: list[HostedAttempt] | None = None,
    include_unexplained_fact: bool = False,
    stamps: list[SnapshotEvidenceStamp] | None = None,
) -> MultipartChatResponse | None:
    """Keep release locks held until the caller has serialized the response."""
    language, snapshot_id = request.language, request.snapshot_id
    screened = screen_question(request.question)
    snapshot = None
    stamp = None
    if snapshot_id is not None:
        if not isinstance(screened, FallbackCode) and any(
            clause.options.chart_scoped for clause in screened
        ):
            loaded = read_owned_snapshot_evidence(
                db, snapshot_id, owner_id=owner_id, app_settings=settings
            )
            if loaded is None:
                return None
            snapshot, stamp = loaded
            if stamps is not None:
                stamps.append(stamp)
        elif get_owned_snapshot_revisions(db, snapshot_id, owner_id=owner_id) is None:
            return None
    db.rollback()

    if isinstance(screened, FallbackCode):
        recheck_chat_account(db, owner_id)
        if (
            snapshot_id is not None
            and get_owned_snapshot_revisions(db, snapshot_id, owner_id=owner_id) is None
        ):
            return None
        return multipart_fallback(language, screened)

    evaluated_at = None
    dasha = None
    if isinstance(snapshot, ChartSnapshotResponse):
        if len(snapshot.chart.facts) > _MAX_CHART_FACTS:
            return multipart_fallback(language, FallbackCode.GROUNDING_FAILED)
        if any(clause.options.active_dasha for clause in screened):
            evaluated_at = clock.now().astimezone(UTC)
            try:
                dasha = derive_snapshot_dasha(snapshot, evaluated_at)
            except DashaInputError:
                pass  # The planner marks only the Dasha clauses unavailable.
    try:
        authorized = response_evidence(snapshot, dasha, current_at=evaluated_at)
    except (AttributeError, ValueError, OverflowError):
        return multipart_fallback(language, FallbackCode.GROUNDING_FAILED)

    resolved = resolve_clauses(screened, authorized, candidate_limit=_MAX_RETRIEVED)
    if (
        general_assistance is not None
        and snapshot_id is None
        and approval_ids is None
        and len(screened) == 1
        and not screened[0].options.chart_scoped
    ):
        recheck_chat_account(db, owner_id)
        db.rollback()
        if resolved[0].intent.status != "resolved":
            recovered = asyncio.run(
                general_assistance.recover(request.question, language, trace=assistance_trace)
            )
            if recovered is not None:
                normalized = screen_question(general_question(recovered))
                if not isinstance(normalized, FallbackCode):
                    resolved = resolve_clauses(
                        normalized,
                        authorized,
                        candidate_limit=_MAX_RETRIEVED,
                    )
    else:
        general_assistance = None
    searches = dict.fromkeys(item.search for item in resolved if item.search is not None)
    pools = {
        search: _retrieve_approved(db, search, scan_limit=_MAX_SCANNED_PER_CLAUSE)
        for search in searches
    }
    db.rollback()
    if general_assistance is not None and len(resolved) == 1:
        search = resolved[0].search
        if search is not None and len(search.targets) == 1 and len(pools[search]) >= 2:
            target = search.targets[0]
            if isinstance(target, (PlanetGeneral, SignGeneral, HouseGeneral)):
                recheck_chat_account(db, owner_id)
                db.rollback()
                chosen = asyncio.run(
                    general_assistance.choose(
                        request.question, language, target, pools[search], trace=assistance_trace
                    )
                )
                if chosen is not None and chosen in pools[search]:
                    pools[search] = (chosen,)
    plan = asyncio.run(
        plan_resolved_response(
            language,
            resolved,
            pools,
            include_unexplained_fact=include_unexplained_fact,
            snapshot=snapshot,
            dasha=dasha,
            evaluation=authorized.evaluation,
            current_at=evaluated_at,
        )
    )

    return release_plan(
        db, owner_id, language, snapshot_id, snapshot, stamp, plan, proofs, approval_ids
    )


def release_plan(
    db: Session,
    owner_id: UUID,
    language: Locale,
    snapshot_id: UUID | None,
    snapshot: SnapshotResponse | None,
    stamp: SnapshotEvidenceStamp | None,
    plan: ResponsePlan,
    proofs: dict[str, Proof] | None = None,
    approval_ids: dict[str, UUID] | None = None,
    *,
    require_current: bool = False,
    overview: Overview | None = None,
) -> MultipartChatResponse | None:
    # User/profile writers serialize through L3. Publication mutations serialize through L2;
    # acquire shared L2 first, then L3, and make all final reads inside the same transaction.
    if any(isinstance(part, PlannedClaim) and part.match is not None for part in plan.parts):
        lock_knowledge_shared(db)
    recheck_chat_account(db, owner_id)
    context = None
    if snapshot_id is not None:
        if snapshot is not None and stamp is not None:
            check = recheck_owned_snapshot_evidence(
                db, snapshot_id, owner_id=owner_id, expected=stamp
            )
            if check is None:
                return None
            unchanged, current = check
            if not unchanged or (require_current and stamp.profile_revision != current):
                return multipart_fallback(language, FallbackCode.GROUNDING_FAILED)
            context = ChatSnapshotContext(
                snapshot_id=snapshot_id,
                is_current_profile_revision=stamp.profile_revision == current,
                time_certainty=snapshot.time_certainty,
            )
        elif get_owned_snapshot_revisions(db, snapshot_id, owner_id=owner_id) is None:
            return None
    if plan.fallback is not None:
        return multipart_fallback(language, plan.fallback)

    parts: list[ChatPart] = []
    for index, part in enumerate(plan.parts, 1):
        position = f"part-{index}"
        if isinstance(part, UnavailablePart):
            parts.append(
                UnavailableChatPart.model_validate(
                    {
                        "id": position,
                        "reason": part.reason,
                        "message": part.message,
                    }
                )
            )
        else:
            released = _release_part(db, part, position, context, language)
            if isinstance(released, FallbackCode):
                return multipart_fallback(language, released)
            parts.append(released)
            if proofs is not None and part.match and part.search:
                proofs[position] = Proof.capture(part.match, part.search, snapshot)
            if approval_ids is not None and part.match is not None:
                if part.match.display_approval_id is None:
                    return multipart_fallback(language, FallbackCode.GROUNDING_FAILED)
                approval_ids[position] = part.match.display_approval_id
    supported = sum(isinstance(part, SupportedChatPart) for part in parts)
    return MultipartChatResponse(
        overview=overview,
        language=language,
        outcome="unavailable"
        if not supported and not overview
        else "answered"
        if supported == len(parts)
        else "partial",
        parts=tuple(parts),
        disclaimer=plan.disclaimer,
    )


def respond_to_chat(
    db: Session,
    request: ChatRequest,
    *,
    owner_id: UUID,
    settings: Settings,
    clock: Clock,
    approvals: frozenset[PassageApproval] | None = None,
) -> ChatResponse | None:
    """Return None for missing or non-owned snapshots, including those deleted mid-request."""
    language = request.language
    snapshot_id = request.snapshot_id
    policy = assess_input(request.question)
    options = question_options(request.question) if policy.action == SafetyAction.ALLOWED else None
    snapshot = None
    if snapshot_id is not None:
        if options is not None and options.chart_scoped:
            snapshot = get_chart_snapshot(db, snapshot_id, owner_id=owner_id, app_settings=settings)
            if snapshot is None:
                return None
        elif get_owned_snapshot_revisions(db, snapshot_id, owner_id=owner_id) is None:
            return None

    if options is not None and options.chart_scoped and snapshot is None:
        return chat_fallback(language, FallbackCode.SNAPSHOT_REQUIRED)
    if isinstance(snapshot, ChartSnapshotResponse) and len(snapshot.chart.facts) > _MAX_CHART_FACTS:
        return chat_fallback(language, FallbackCode.GROUNDING_FAILED)

    evaluated_at = None
    evaluation = None
    dasha = None
    if options is not None and options.active_dasha and isinstance(snapshot, ChartSnapshotResponse):
        # Release the authentication/snapshot transaction before local computation.
        db.rollback()
        evaluated_at = clock.now().astimezone(UTC)
        try:
            dasha = derive_snapshot_dasha(snapshot, evaluated_at)
        except DashaInputError:
            return chat_fallback(language, FallbackCode.DASHA_UNAVAILABLE)
        if dasha.lookup.status != "active":
            return chat_fallback(language, FallbackCode.DASHA_UNAVAILABLE)
        evaluation = Evaluation(snapshot_id=snapshot.snapshot_id, instant=evaluated_at)

    authorized = (
        project_authorized_evidence(snapshot, dasha, current_at=evaluated_at)
        if snapshot is not None
        else AuthorizedEvidence()
    )
    intent = resolve_assistant_intent(request.question, authorized)
    mode = options.mode if options is not None else "interpretation"
    search = None
    matches: tuple[Match, ...] = ()
    if (
        options is not None
        and intent.intent is not None
        and mode == "interpretation"
        and (approvals is None or bool(approvals))
    ):
        search = intent_search(
            intent.intent,
            authorized,
            query=canonical_keyword_text(intent.intent),
            limit=_MAX_RETRIEVED,
        )
        matches = (
            _retrieve_approved(db, search)
            if approvals is None
            else _retrieve(db, search, approvals)
        )

    effective_approvals = (
        frozenset(passage_approval(match) for match in matches) if approvals is None else approvals
    )
    evidence = GroundingEvidence(intent, language, snapshot, dasha, evaluation, matches)
    db.rollback()
    # This service runs on FastAPI's synchronous route worker. DB work stays on that worker.
    result = asyncio.run(
        generate_reading(
            request.question,
            evidence,
            approvals=effective_approvals,
            mode=mode,
            current_at=evaluated_at,
            public_explanations=True,
        )
    )

    if any(claim.citation_id is not None for claim in result.claims):
        lock_knowledge_shared(db)
    recheck_chat_account(db, owner_id)
    context = None
    if snapshot is not None:
        revisions = get_owned_snapshot_revisions(db, snapshot.snapshot_id, owner_id=owner_id)
        if revisions is None:
            return None
        saved, current = revisions
        if saved != snapshot.profile_revision:
            return chat_fallback(language, FallbackCode.GROUNDING_FAILED)
        context = ChatSnapshotContext(
            snapshot_id=snapshot.snapshot_id,
            is_current_profile_revision=saved == current,
            time_certainty=snapshot.time_certainty,
        )
    if result.fallback is not None:
        return chat_fallback(language, result.fallback, context)
    if len(result.claims) != 1 or len(result.validated_claims) != 1:
        return chat_fallback(language, FallbackCode.GROUNDING_FAILED, context)
    validated_claim = result.validated_claims[0]
    if isinstance(validated_claim, Abstention):
        return chat_fallback(language, FallbackCode.GROUNDING_FAILED, context)

    claim = result.claims[0]
    citations: tuple[ChatCitation, ...] = ()
    if claim.citation_id is not None:
        if search is None:
            return chat_fallback(language, FallbackCode.GROUNDING_FAILED, context)
        original = next(
            (match for match in matches if match.citation_id == claim.citation_id), None
        )
        # Fresh SELECT refreshes ORM objects and checks publication, clearance, and approval.
        latest_iter = approved_current_matches(
            db,
            search,
            citation_ids=(claim.citation_id,),
            max_content_chars=MAX_CHAT_PASSAGE_CHARS,
            require_explanation=True,
        )
        latest = next(latest_iter, None)
        if (
            latest is None
            or latest != original
            or passage_approval(latest) not in effective_approvals
        ):
            return chat_fallback(language, FallbackCode.INSUFFICIENT_KNOWLEDGE, context)
        citation = _public_citation(latest)
        if citation is None:
            return chat_fallback(language, FallbackCode.INSUFFICIENT_KNOWLEDGE, context)
        citations = (citation,)
    return ChatResponse(
        language=language,
        outcome="answered",
        answer=f"{claim.text}\n\n{claim.passage}" if claim.passage is not None else claim.text,
        approved_passage=claim.passage,
        claims=(
            ChatClaim(
                kind=claim.kind,
                target=claim.target,
                text=claim.text,
                conditional=claim.conditional,
                citation_id=claim.citation_id,
            ),
        ),
        citations=citations,
        disclaimer=result.disclaimer,
        snapshot=context,
        evaluated_at=evaluated_at if claim.target.topic == "dasha" else None,
        reviewable_claim=validated_claim,
    )
