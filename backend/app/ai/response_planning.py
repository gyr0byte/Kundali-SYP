"""Plan a bounded local response from explicit clauses and server-authorized evidence."""

import re
from collections.abc import Mapping
from dataclasses import dataclass
from datetime import datetime
from uuid import UUID

from app.ai.generation import generate_reading
from app.ai.guardrails import MAX_QUESTION_CHARS, SafetyAction, assess_input
from app.ai.intent import (
    AuthorizedEvidence,
    IntentResolution,
    QuestionOptions,
    canonical_keyword_text,
    general_continuation,
    intent_search,
    project_authorized_evidence,
    question_options,
)
from app.ai.llm_adapter import OfflineExecution
from app.ai.public_explanation import resolve_assistant_intent
from app.ai.rendering import (
    FallbackCode,
    PassageApproval,
    RenderedClaim,
    disclaimer_text,
    fallback_text,
    passage_approval,
)
from app.ai.schemas import Abstention, ActiveDashaClaim, Locale, PlacementClaim, ReviewableClaim
from app.ai.tool_scope import malformed_compound
from app.ai.validator import ClaimIdentity, GroundingEvidence, claim_identity, index_matches
from app.api.schemas.chart import ChartSnapshotResponse, SnapshotResponse
from app.api.schemas.chat import MAX_CHAT_PARTS, MAX_CHAT_PASSAGE_CHARS
from app.api.schemas.dasha import DashaResponse
from app.knowledge.retrieval import (
    Evaluation,
    Match,
    Search,
    matches_target,
    passage_condition,
    rank_keyword,
)

_SENTENCE_SEPARATOR = re.compile(r"[?!।;？！；]+|[.．]+(?=\s|$)")
_CONJUNCTION = re.compile(
    r"(?<=\s)(?:and|also|र|अनि|साथै|ani|ra|ａｎｄ|ａｌｓｏ|ａｎｉ|ｒａ)(?=\s)", re.I
)
_SAFETY_FALLBACK = {
    SafetyAction.CRISIS: FallbackCode.CRISIS_SUPPORT,
    SafetyAction.RESTRICTED: FallbackCode.RESTRICTED_REQUEST,
    SafetyAction.ABSTAIN: FallbackCode.UNSUPPORTED_REQUEST,
}


@dataclass(frozen=True, slots=True, repr=False)
class PlannedClaim:
    snapshot_id: UUID | None
    claim: ReviewableClaim
    rendered: RenderedClaim
    search: Search | None = None
    match: Match | None = None


@dataclass(frozen=True, slots=True)
class UnavailablePart:
    reason: FallbackCode
    message: str


@dataclass(frozen=True, slots=True, repr=False)
class ResponsePlan:
    language: Locale
    parts: tuple[PlannedClaim | UnavailablePart, ...] = ()
    fallback: FallbackCode | None = None

    @property
    def disclaimer(self) -> str | None:
        return (
            None if self.fallback == FallbackCode.CRISIS_SUPPORT else disclaimer_text(self.language)
        )


@dataclass(frozen=True, slots=True, repr=False)
class ScreenedClause:
    question: str
    options: QuestionOptions


@dataclass(frozen=True, slots=True, repr=False)
class ResolvedClause:
    clause: ScreenedClause
    intent: IntentResolution
    search: Search | None = None


def _single_concept(question: str) -> bool:
    intent = resolve_assistant_intent(question)
    return intent.intent is not None or intent.reason == "authorized_evidence_unavailable"


def screen_question(question: str) -> tuple[ScreenedClause, ...] | FallbackCode:
    """Screen the whole request and the explicit clauses before acquiring evidence."""
    complete = assess_input(question).action
    if len(question) > MAX_QUESTION_CHARS or complete == SafetyAction.CRISIS:
        return _SAFETY_FALLBACK[complete]
    actions: set[SafetyAction] = {complete}
    groups: list[list[str]] = []
    for sentence in _SENTENCE_SEPARATOR.split(question):
        pieces = [piece.strip() for piece in _CONJUNCTION.split(sentence) if piece.strip()]
        if len(pieces) == 2 and _single_concept(sentence) and not all(map(_single_concept, pieces)):
            pieces = [sentence.strip()]
        if pieces:
            groups.append(pieces)
    actions.update(assess_input(clause).action for group in groups for clause in group)
    for action, fallback in _SAFETY_FALLBACK.items():
        if action in actions:
            return fallback
    if not 1 <= sum(map(len, groups)) <= MAX_CHAT_PARTS or malformed_compound(question):
        return FallbackCode.UNSUPPORTED_REQUEST
    clauses = []
    for first, *fragments in groups:
        clauses.append(ScreenedClause(first, question_options(first)))
        previous = first
        for fragment in fragments:
            resolved = general_continuation(previous, fragment) or fragment
            clauses.append(ScreenedClause(resolved, question_options(resolved)))
            previous = resolved
    return tuple(clauses)


def resolve_clauses(
    clauses: tuple[ScreenedClause, ...], authorized: AuthorizedEvidence, *, candidate_limit: int
) -> tuple[ResolvedClause, ...]:
    resolved = []
    for clause in clauses:
        intent = resolve_assistant_intent(clause.question, authorized)
        search = None
        if intent.intent is not None and clause.options.mode == "interpretation":
            search = intent_search(
                intent.intent,
                authorized if intent.scope == "chart" else AuthorizedEvidence(),
                query=canonical_keyword_text(intent.intent),
                limit=candidate_limit,
            )
        resolved.append(ResolvedClause(clause, intent, search))
    return tuple(resolved)


def response_evidence(
    snapshot: SnapshotResponse | None, dasha: DashaResponse | None, *, current_at: datetime | None
) -> AuthorizedEvidence:
    authorized = (
        project_authorized_evidence(snapshot, dasha, current_at=current_at)
        if snapshot is not None
        else AuthorizedEvidence()
    )
    # Each planet has exactly one placement. Reject conflicting or repeated rows even
    # when the question happens to use a different planet.
    if len({fact.planet for fact in authorized.placements}) != len(authorized.placements):
        raise ValueError("Conflicting authorized placements")
    return authorized


async def plan_response(
    question: str,
    language: Locale,
    *,
    snapshot: SnapshotResponse | None = None,
    dasha: DashaResponse | None = None,
    evaluation: Evaluation | None = None,
    current_at: datetime | None = None,
    matches: tuple[Match, ...] = (),
    approvals: frozenset[PassageApproval] = frozenset(),
    offline_selection: OfflineExecution | None = None,
) -> ResponsePlan:
    """Plan from an offline pool. Serving resolves and loads each clause separately."""
    clauses = screen_question(question)
    if isinstance(clauses, FallbackCode):
        return ResponsePlan(language, fallback=clauses)
    if index_matches(matches) is None:
        return ResponsePlan(language, fallback=FallbackCode.GROUNDING_FAILED)

    try:
        authorized = response_evidence(snapshot, dasha, current_at=current_at)
    except (AttributeError, ValueError, OverflowError):
        return ResponsePlan(language, fallback=FallbackCode.GROUNDING_FAILED)
    resolved = resolve_clauses(clauses, authorized, candidate_limit=5)
    pools = {
        search: rank_keyword(
            search,
            (
                match
                for match in matches
                if matches_target(match.applicability, search.targets[0])
                and passage_condition(match.applicability, search, match.citation_id) is not None
                and len(match.content) <= MAX_CHAT_PASSAGE_CHARS
                and passage_approval(match) in approvals
                and (offline_selection is None or match.explanation_reviewed)
            ),
        )
        for item in resolved
        if (search := item.search) is not None
    }
    return await plan_resolved_response(
        language,
        resolved,
        pools,
        snapshot=snapshot,
        dasha=dasha,
        evaluation=evaluation,
        current_at=current_at,
        offline_selection=offline_selection,
    )


async def plan_resolved_response(
    language: Locale,
    clauses: tuple[ResolvedClause, ...],
    pools: Mapping[Search, tuple[Match, ...]],
    *,
    snapshot: SnapshotResponse | None,
    dasha: DashaResponse | None,
    evaluation: Evaluation | None,
    current_at: datetime | None,
    offline_selection: OfflineExecution | None = None,
    include_unexplained_fact: bool = False,
) -> ResponsePlan:
    parts: list[PlannedClaim | UnavailablePart] = []
    identities: set[ClaimIdentity] = set()
    for item in clauses:
        clause, resolution, search = item.clause, item.intent, item.search
        options = clause.options
        if options.chart_scoped and snapshot is None:
            code = FallbackCode.SNAPSHOT_REQUIRED
        elif (
            options.active_dasha
            and isinstance(snapshot, ChartSnapshotResponse)
            and evaluation is None
        ):
            code = FallbackCode.DASHA_UNAVAILABLE
        else:
            candidates = pools[search] if search is not None else ()
            indexed = index_matches(candidates)
            if indexed is None:
                return ResponsePlan(language, fallback=FallbackCode.GROUNDING_FAILED)
            chart = snapshot if options.chart_scoped else None
            result = await generate_reading(
                clause.question,
                GroundingEvidence(
                    resolution,
                    language,
                    chart,
                    dasha if chart else None,
                    evaluation if chart else None,
                    candidates,
                ),
                approvals=frozenset(passage_approval(match) for match in candidates),
                mode=options.mode,
                current_at=current_at,
                offline_selection=offline_selection,
                public_explanations=True,
            )
            if result.fallback is None:
                if (
                    len(result.validated_claims) != 1
                    or isinstance(claim := result.validated_claims[0], Abstention)
                    or len(result.claims) != 1
                ):
                    return ResponsePlan(language, fallback=FallbackCode.GROUNDING_FAILED)
                identity = claim_identity(claim)
                if identity not in identities:
                    identities.add(identity)
                    rendered = result.claims[0]
                    snapshot_id = (
                        snapshot.snapshot_id
                        if resolution.scope == "chart" and snapshot is not None
                        else None
                    )
                    match = indexed.get(rendered.citation_id) if rendered.citation_id else None
                    parts.append(PlannedClaim(snapshot_id, claim, rendered, search, match))
                continue
            code = result.fallback
            if (
                include_unexplained_fact
                and len(clauses) < MAX_CHAT_PARTS
                and code == FallbackCode.INSUFFICIENT_KNOWLEDGE
                and options.mode == "interpretation"
                and resolution.scope == "chart"
                and chart is not None
            ):
                fact = await generate_reading(
                    clause.question,
                    GroundingEvidence(resolution, language, chart, dasha, evaluation),
                    mode="facts",
                    current_at=current_at,
                    public_explanations=True,
                )
                if (
                    fact.fallback is None
                    and len(fact.validated_claims) == len(fact.claims) == 1
                    and isinstance(fact.validated_claims[0], (PlacementClaim, ActiveDashaClaim))
                ):
                    parts.append(
                        PlannedClaim(chart.snapshot_id, fact.validated_claims[0], fact.claims[0])
                    )
            if code not in {
                FallbackCode.INSUFFICIENT_KNOWLEDGE,
                FallbackCode.UNSUPPORTED_REQUEST,
                FallbackCode.UNCERTAIN_BIRTH_TIME,
            }:
                return ResponsePlan(language, fallback=code)
        if (
            include_unexplained_fact
            and code == FallbackCode.INSUFFICIENT_KNOWLEDGE
            and any(isinstance(p, UnavailablePart) and p.reason == code for p in parts)
        ):
            continue
        message = fallback_text(code, language)
        parts.append(UnavailablePart(code, message))
    return ResponsePlan(language, tuple(parts))
