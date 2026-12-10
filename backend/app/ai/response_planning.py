"""Plan a bounded local response from explicit clauses and server-authorized evidence."""

import re
from dataclasses import dataclass
from datetime import datetime
from uuid import UUID

from app.ai.generation import generate_reading
from app.ai.guardrails import SafetyAction, assess_input
from app.ai.intent import (
    AuthorizedEvidence,
    canonical_keyword_text,
    intent_search,
    project_authorized_evidence,
    question_options,
    resolve_intent,
)
from app.ai.local_selector import LocalSelector
from app.ai.rendering import (
    FallbackCode,
    PassageApproval,
    RenderedClaim,
    disclaimer_text,
    fallback_text,
    passage_approval,
)
from app.ai.schemas import Abstention, Locale, ReviewableClaim
from app.ai.validator import ClaimIdentity, GroundingEvidence, claim_identity, index_matches
from app.api.schemas.chart import ChartSnapshotResponse, SnapshotResponse
from app.api.schemas.chat import MAX_CHAT_PASSAGE_CHARS, MAX_CHAT_RESPONSE_BYTES
from app.api.schemas.dasha import DashaResponse
from app.knowledge.retrieval import (
    Evaluation,
    Match,
    applicability_condition,
    matches_target,
    rank_keyword,
)

_MAX_PARTS = 3
_CLAUSE_SEPARATOR = re.compile(r"[?!।.;]+(?=\s|$)|(?<=\s)(?:and|also|र|अनि|साथै|ani|ra)(?=\s)", re.I)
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
) -> ResponsePlan:
    """Use owner-authorized evidence and current retrieval results supplied by the caller.

    This internal plan is not a public response. Serving would also need live
    authorization and publication rechecks for every released part.
    """
    action = assess_input(question).action
    if action != SafetyAction.ALLOWED:
        return ResponsePlan(language, fallback=_SAFETY_FALLBACK[action])
    clauses = tuple(part.strip() for part in _CLAUSE_SEPARATOR.split(question) if part.strip())
    if not 1 <= len(clauses) <= _MAX_PARTS:
        return ResponsePlan(language, fallback=FallbackCode.UNSUPPORTED_REQUEST)
    actions = {assess_input(clause).action for clause in clauses}
    for action, fallback in _SAFETY_FALLBACK.items():
        if action in actions:
            return ResponsePlan(language, fallback=fallback)
    if index_matches(matches) is None:
        return ResponsePlan(language, fallback=FallbackCode.GROUNDING_FAILED)

    try:
        authorized = (
            project_authorized_evidence(snapshot, dasha, current_at=current_at)
            if snapshot is not None
            else AuthorizedEvidence()
        )
    except (AttributeError, ValueError, OverflowError):
        return ResponsePlan(language, fallback=FallbackCode.GROUNDING_FAILED)
    parts: list[PlannedClaim | UnavailablePart] = []
    identities: set[ClaimIdentity] = set()
    text_bytes = 0
    for clause in clauses:
        options = question_options(clause)
        resolution = resolve_intent(clause, authorized)
        if options.chart_scoped and snapshot is None:
            code = FallbackCode.SNAPSHOT_REQUIRED
        elif (
            options.active_dasha
            and isinstance(snapshot, ChartSnapshotResponse)
            and not authorized.dashas
        ):
            code = FallbackCode.DASHA_UNAVAILABLE
        else:
            target = None
            candidates: tuple[Match, ...] = ()
            if resolution.intent is not None:
                target = resolution.intent.targets[0]
                if options.mode == "interpretation":
                    search = intent_search(
                        resolution.intent,
                        authorized,
                        query=canonical_keyword_text(resolution.intent),
                    )
                    candidates = rank_keyword(
                        search,
                        (
                            match
                            for match in matches
                            if matches_target(match.applicability, target)
                            and applicability_condition(match.applicability, search) is not None
                            and len(match.content) <= MAX_CHAT_PASSAGE_CHARS
                            and passage_approval(match) in approvals
                        ),
                    )
            result = await generate_reading(
                clause,
                GroundingEvidence(resolution, language, snapshot, dasha, evaluation, candidates),
                LocalSelector(target, candidates),
                approvals=approvals,
                mode=options.mode,
                current_at=current_at,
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
                    parts.append(PlannedClaim(snapshot_id, claim, rendered))
                    text_bytes += len(rendered.text.encode()) + len(
                        (rendered.passage or "").encode()
                    )
                continue
            code = result.fallback
            if code not in {
                FallbackCode.INSUFFICIENT_KNOWLEDGE,
                FallbackCode.UNSUPPORTED_REQUEST,
                FallbackCode.UNCERTAIN_BIRTH_TIME,
            }:
                return ResponsePlan(language, fallback=code)
        message = fallback_text(code, language)
        parts.append(UnavailablePart(code, message))
        text_bytes += len(message.encode())
    if text_bytes > MAX_CHAT_RESPONSE_BYTES:
        return ResponsePlan(language, fallback=FallbackCode.GROUNDING_FAILED)
    return ResponsePlan(language, tuple(parts))
