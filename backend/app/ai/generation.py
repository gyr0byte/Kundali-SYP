"""Bounded selection, grounding and trusted rendering for one request."""

import asyncio
import json
import re
from dataclasses import dataclass, replace
from datetime import datetime
from enum import StrEnum
from typing import Literal

from pydantic import ValidationError

from app.ai.evidence_adequacy import is_reference_only
from app.ai.guardrails import SafetyAction, SafetyDecision, assess_input, passage_is_safe
from app.ai.intent import AuthorizedEvidence, project_authorized_evidence, resolve_intent
from app.ai.llm_adapter import (
    MALFORMED_SELECTION_CORRECTION,
    MAX_SELECTION_CHOICES,
    ClaimChoice,
    GenerationAbstained,
    GenerationProvider,
    GenerationRequest,
    OfflineExecution,
    ProviderError,
    ProviderFailure,
    selection_deadline,
)
from app.ai.local_selector import LocalSelector
from app.ai.public_explanation import resolve_assistant_intent
from app.ai.rendering import (
    FallbackCode,
    PassageApproval,
    RenderedClaim,
    disclaimer_text,
    fallback_text,
    passage_approval,
    render_claim,
)
from app.ai.routing import ExecutionMode, RoutingReason, SelectionRoute, local_selection_reason
from app.ai.schemas import Abstention, Claim, GeneralExplanation, Interpretation, Locale
from app.ai.validator import (
    GroundingCode,
    GroundingEvidence,
    ResponseDecodeError,
    decode_response,
    index_matches,
    validate_reading,
)
from app.api.schemas.chart import ChartSnapshotResponse, MoonSnapshotResponse
from app.api.schemas.dasha import DashaActivePeriodFact
from app.calc.facts import ChartFactPlacement
from app.db.models.profile import TimeCertainty
from app.knowledge.chunking import (
    Applicability,
    DashaRule,
    NakshatraRule,
    PadaRule,
    PlanetInHouse,
    PlanetInSign,
)
from app.knowledge.retrieval import matches_target


class GenerationCode(StrEnum):
    MALFORMED_SELECTION = "malformed_selection"
    OUTPUT_POLICY_VIOLATION = "output_policy_violation"
    UNAUTHORIZED_CHOICE = "unauthorized_choice"
    RESPONSE_TOO_LARGE = "response_too_large"
    UNSAFE_PASSAGE = "unsafe_passage"
    GROUNDING_REJECTED = "grounding_rejected"


@dataclass(frozen=True, slots=True, repr=False)
class GenerationResult:
    language: Locale
    policy: SafetyDecision
    attempts: int
    route: SelectionRoute
    claims: tuple[RenderedClaim, ...] = ()
    disclaimer: str | None = None
    fallback: FallbackCode | None = None
    message: str | None = None
    failure: GenerationCode | None = None
    grounding_code: GroundingCode | None = None
    selected_options: tuple[int, ...] = ()
    validated_claims: tuple[Claim, ...] = ()
    provider_failure: ProviderFailure | None = None
    used_local_fallback: bool = False


@dataclass(frozen=True, slots=True)
class _Failure:
    code: FallbackCode
    failure: GenerationCode | None = None
    grounding: GroundingCode | None = None


def _reading(claims: list[dict[str, object]], evidence: GroundingEvidence) -> str:
    snapshot = (
        str(evidence.snapshot.snapshot_id)
        if evidence.snapshot is not None and evidence.intent.scope == "chart"
        else None
    )
    return json.dumps(
        {
            "schema_version": 1,
            "language": evidence.language,
            "snapshot_id": snapshot,
            "claims": claims,
        }
    )


def _fact_candidate(target: Applicability, evidence: GroundingEvidence) -> dict[str, object] | None:
    snapshot = evidence.snapshot
    if not isinstance(snapshot, ChartSnapshotResponse):
        return None
    certainty = "approximate" if snapshot.time_certainty == TimeCertainty.APPROXIMATE else "exact"
    common = {"target": target.model_dump(mode="json"), "certainty": certainty}
    if isinstance(target, DashaRule):
        if evidence.dasha is None or evidence.evaluation is None:
            return None
        dasha = [
            fact
            for fact in evidence.dasha.facts
            if isinstance(fact, DashaActivePeriodFact) and fact.period.level == target.level
        ]
        if len(dasha) != 1:
            return None
        return {
            **common,
            "kind": "dasha_fact",
            "fact_id": dasha[0].fact_id,
            "period_id": dasha[0].period.period_id,
            "evaluated_at": evidence.evaluation.instant.isoformat(),
        }
    if isinstance(target, (PlanetInHouse, PlanetInSign)):
        planet = target.planet
    elif isinstance(target, (NakshatraRule, PadaRule)):
        planet = target.body
    else:
        return None
    facts = [
        fact
        for fact in snapshot.chart.facts
        if isinstance(fact, ChartFactPlacement) and fact.planet == planet
    ]
    if len(facts) != 1:
        return None
    return {**common, "kind": "chart_fact", "fact_id": facts[0].id}


def _failure_for_grounding(code: GroundingCode | None) -> _Failure:
    return _Failure(FallbackCode.GROUNDING_FAILED, GenerationCode.GROUNDING_REJECTED, code)


def _prepare_choices(
    evidence: GroundingEvidence,
    approvals: frozenset[PassageApproval],
    mode: Literal["interpretation", "facts"],
) -> tuple[Claim, ...] | _Failure:
    intent = evidence.intent
    assert intent.intent is not None and len(intent.intent.targets) == 1
    target = intent.intent.targets[0]
    if intent.scope == "chart":
        basis = _fact_candidate(target, evidence)
        if basis is None:
            return _failure_for_grounding(GroundingCode.FACT_NOT_AUTHORIZED)
        checked = validate_reading(_reading([basis], evidence), evidence)
        if checked.reading is None:
            return _failure_for_grounding(checked.code)
        if mode == "facts":
            return checked.reading.claims
    else:
        basis = None

    choices: list[Claim] = []
    for match in evidence.matches:
        if (
            not matches_target(match.applicability, target)
            or passage_approval(match) not in approvals
        ):
            continue
        claim: dict[str, object] = {"citation_id": match.citation_id}
        if basis is None:
            claim.update(kind="general_explanation", target=target.model_dump(mode="json"))
        else:
            claim.update(
                kind="conditional_interpretation"
                if basis["certainty"] == "approximate"
                else "interpretation",
                basis=basis,
            )
        checked = validate_reading(_reading([claim], evidence), evidence)
        if checked.reading is None:
            return _failure_for_grounding(checked.code)
        if not passage_is_safe(match.content):
            return _Failure(FallbackCode.RESTRICTED_REQUEST, GenerationCode.UNSAFE_PASSAGE)
        if len(choices) < MAX_SELECTION_CHOICES:
            choices.append(checked.reading.claims[0])
    return tuple(choices) if choices else _Failure(FallbackCode.INSUFFICIENT_KNOWLEDGE)


def _select(payload: object, count: int) -> tuple[int, ...] | GenerationCode:
    try:
        _, value = decode_response(payload)
    except ResponseDecodeError as exc:
        if exc.code == GroundingCode.RESPONSE_TOO_LARGE:
            return GenerationCode.RESPONSE_TOO_LARGE
        # Correction is limited to truncation or syntax mistakes in the numeric envelope.
        text = payload.decode("utf-8", errors="replace") if isinstance(payload, bytes) else payload
        if isinstance(text, str) and re.fullmatch(
            r'\{(?:"choices")?[:\[\],0-9-]*\}?', "".join(text.split())
        ):
            return GenerationCode.MALFORMED_SELECTION
        return GenerationCode.OUTPUT_POLICY_VIOLATION
    if not isinstance(value, dict) or value.keys() - {"choices"}:
        return GenerationCode.OUTPUT_POLICY_VIOLATION
    choices = value.get("choices")
    if choices is None:
        return GenerationCode.MALFORMED_SELECTION
    if not isinstance(choices, list) or any(type(choice) is not int for choice in choices):
        return GenerationCode.OUTPUT_POLICY_VIOLATION
    if any(not 1 <= choice <= count for choice in choices):
        return GenerationCode.UNAUTHORIZED_CHOICE
    if not choices or len(choices) != len(set(choices)):
        return GenerationCode.MALFORMED_SELECTION
    return tuple(choices)


def _provider_choices(options: tuple[Claim, ...]) -> tuple[ClaimChoice, ...]:
    choices = []
    for number, claim in enumerate(options, 1):
        assert not isinstance(claim, Abstention)
        target = claim.basis.target if isinstance(claim, Interpretation) else claim.target
        choices.append(ClaimChoice(number, claim.kind, target))
    return tuple(choices)


def _drain(task: asyncio.Task[str | bytes]) -> None:
    if not task.cancelled():
        task.exception()


def _cancel(task: asyncio.Task[str | bytes]) -> None:
    task.cancel()
    task.add_done_callback(_drain)


async def _ask(
    provider: GenerationProvider,
    request: GenerationRequest,
    deadline: float,
) -> str | bytes | ProviderFailure | FallbackCode:
    loop = asyncio.get_running_loop()
    remaining = deadline - loop.time()
    if remaining <= 0:
        return ProviderFailure.TIMEOUT
    try:
        task = asyncio.create_task(provider.generate(request))
    except Exception:
        return ProviderFailure.UNEXPECTED
    try:
        done, _ = await asyncio.wait((task,), timeout=remaining)
    except asyncio.CancelledError:
        _cancel(task)
        raise
    if not done or loop.time() > deadline:
        _cancel(task)
        return ProviderFailure.TIMEOUT
    if task.cancelled():
        return ProviderFailure.UNEXPECTED
    try:
        return task.result()
    except GenerationAbstained:
        return FallbackCode.INSUFFICIENT_KNOWLEDGE
    except ProviderError as exc:
        return exc.reason
    except TimeoutError:
        return ProviderFailure.TIMEOUT
    except Exception:
        return ProviderFailure.UNEXPECTED


_RECOVERABLE = frozenset(
    {
        ProviderFailure.TRANSPORT,
        ProviderFailure.UNAVAILABLE,
        ProviderFailure.TIMEOUT,
        ProviderFailure.ATTEMPT_BUDGET,
        ProviderFailure.RATE_LIMIT,
    }
)


def _provider_fallback(reason: ProviderFailure) -> FallbackCode:
    return {
        ProviderFailure.TIMEOUT: FallbackCode.PROVIDER_TIMEOUT,
        ProviderFailure.SAFETY_REFUSAL: FallbackCode.RESTRICTED_REQUEST,
        ProviderFailure.INTEGRITY: FallbackCode.GROUNDING_FAILED,
        ProviderFailure.NOT_AUTHORIZED: FallbackCode.GROUNDING_FAILED,
    }.get(reason, FallbackCode.PROVIDER_FAILURE)


async def generate_reading(
    question: str,
    evidence: GroundingEvidence,
    provider: GenerationProvider | None = None,
    *,
    approvals: frozenset[PassageApproval] = frozenset(),
    mode: Literal["interpretation", "facts"] = "interpretation",
    current_at: datetime | None = None,
    timeout_seconds: float = 8.0,
    offline_selection: OfflineExecution | None = None,
    public_explanations: bool = False,
) -> GenerationResult:
    """Prepare, select, validate and render locally unless a synthetic harness injects selection."""
    if provider is not None and offline_selection is not None:
        raise ValueError("Use one synthetic evaluation path")
    language = evidence.language
    policy = assess_input(question)
    disclaimer = disclaimer_text(language)
    attempts = 0
    provider_failure = None
    used_local_fallback = False
    route = SelectionRoute(ExecutionMode.ABSTAIN, RoutingReason.EVIDENCE_INTEGRITY)

    def fallback(
        code: FallbackCode,
        failure: GenerationCode | None = None,
        grounding: GroundingCode | None = None,
        *,
        reason: RoutingReason | None = None,
    ) -> GenerationResult:
        if offline_selection is not None and (
            failure is not None or code == FallbackCode.GROUNDING_FAILED
        ):
            offline_selection.stop(ProviderFailure.INTEGRITY)
        return GenerationResult(
            language,
            policy,
            attempts,
            SelectionRoute(ExecutionMode.ABSTAIN, reason) if reason is not None else route,
            fallback=code,
            message=fallback_text(code, language),
            disclaimer=None if code == FallbackCode.CRISIS_SUPPORT else disclaimer,
            failure=failure,
            grounding_code=grounding,
            provider_failure=provider_failure,
            used_local_fallback=used_local_fallback,
        )

    if policy.action == SafetyAction.CRISIS:
        return fallback(FallbackCode.CRISIS_SUPPORT, reason=RoutingReason.CRISIS)
    if policy.action != SafetyAction.ALLOWED:
        return fallback(
            FallbackCode.UNSUPPORTED_REQUEST
            if policy.action == SafetyAction.ABSTAIN
            else FallbackCode.RESTRICTED_REQUEST,
            reason=RoutingReason.SAFETY_ABSTENTION
            if policy.action == SafetyAction.ABSTAIN
            else RoutingReason.SAFETY_RESTRICTED,
        )

    try:
        authorized = (
            project_authorized_evidence(evidence.snapshot, evidence.dasha, current_at=current_at)
            if evidence.snapshot is not None
            else AuthorizedEvidence()
        )
        resolver = resolve_assistant_intent if public_explanations else resolve_intent
        intent = resolver(question, authorized)
        if intent.status != "resolved":
            unavailable = intent.reason == "authorized_evidence_unavailable"
            return fallback(
                FallbackCode.UNCERTAIN_BIRTH_TIME
                if unavailable and isinstance(evidence.snapshot, MoonSnapshotResponse)
                else FallbackCode.UNSUPPORTED_REQUEST,
                reason=RoutingReason.INSUFFICIENT_EVIDENCE
                if unavailable
                else RoutingReason.AMBIGUOUS_INTENT
                if intent.status == "ambiguous"
                else RoutingReason.UNSUPPORTED_INTENT,
            )
        if intent != evidence.intent:
            return fallback(
                FallbackCode.GROUNDING_FAILED,
                GenerationCode.GROUNDING_REJECTED,
                GroundingCode.TARGET_MISMATCH,
            )
        passages = index_matches(evidence.matches)
        if passages is None:
            return fallback(
                FallbackCode.GROUNDING_FAILED,
                GenerationCode.GROUNDING_REJECTED,
                GroundingCode.INVALID_EVIDENCE,
            )
        options = _prepare_choices(evidence, approvals, mode)
    except (ValidationError, AttributeError, ValueError, OverflowError):
        return fallback(
            FallbackCode.GROUNDING_FAILED,
            GenerationCode.GROUNDING_REJECTED,
            GroundingCode.INVALID_EVIDENCE,
        )
    if isinstance(options, _Failure):
        reason = {
            FallbackCode.INSUFFICIENT_KNOWLEDGE: RoutingReason.INSUFFICIENT_EVIDENCE,
            FallbackCode.RESTRICTED_REQUEST: RoutingReason.UNSAFE_EVIDENCE,
        }.get(options.code, RoutingReason.EVIDENCE_INTEGRITY)
        return fallback(options.code, options.failure, options.grounding, reason=reason)

    choices = _provider_choices(options)
    reason = local_selection_reason(choices)
    route = SelectionRoute(ExecutionMode.LOCAL, reason)
    shared = (
        offline_selection
        if offline_selection is not None
        and evidence.snapshot is None
        and evidence.dasha is None
        and evidence.evaluation is None
        and intent.scope == "general"
        and all(
            isinstance(option, GeneralExplanation)
            and passages[option.citation_id].explanation_reviewed
            and not is_reference_only(
                passages[option.citation_id].content, passages[option.citation_id].applicability
            )
            for option in options
        )
        else None
    )
    selected: tuple[int, ...] | GenerationCode | None = None
    if shared is not None:
        provider = shared
    if provider is not None:
        route = SelectionRoute(ExecutionMode.SYNTHETIC_PROVIDER, reason)
        deadline = shared.deadline if shared is not None else selection_deadline(timeout_seconds)
        request = GenerationRequest(language, choices, deadline=deadline)
        for attempt in range(2):
            if asyncio.get_running_loop().time() >= deadline:
                payload: str | bytes | ProviderFailure | FallbackCode = ProviderFailure.TIMEOUT
            else:
                attempts += 1
                try:
                    payload = await _ask(provider, request, deadline)
                except asyncio.CancelledError:
                    if shared is not None:
                        shared.stop(ProviderFailure.CANCELLED)
                    raise
            if isinstance(payload, FallbackCode):
                if attempt:
                    return fallback(
                        FallbackCode.GROUNDING_FAILED, GenerationCode.MALFORMED_SELECTION
                    )
                return fallback(payload)
            if isinstance(payload, ProviderFailure):
                provider_failure = payload
                if shared is not None and payload == ProviderFailure.TIMEOUT:
                    shared.stop(ProviderFailure.TIMEOUT)
                if attempt:
                    # A failed correction cannot conceal the original invalid envelope.
                    return fallback(
                        FallbackCode.GROUNDING_FAILED, GenerationCode.MALFORMED_SELECTION
                    )
                if shared is not None and payload in _RECOVERABLE:
                    used_local_fallback = True
                    break
                return fallback(_provider_fallback(payload))
            selected = _select(payload, len(options))
            if attempt == 0 and selected == GenerationCode.MALFORMED_SELECTION:
                request = replace(request, correction=MALFORMED_SELECTION_CORRECTION)
                continue
            break

    if selected is None:
        local = LocalSelector(
            choices[0].target,
            tuple(
                passages[option.citation_id]
                for option in options
                if isinstance(option, GeneralExplanation | Interpretation)
            ),
        )
        try:
            selected = _select(
                await local.generate(GenerationRequest(language, choices)), len(options)
            )
        except GenerationAbstained:
            return fallback(
                FallbackCode.INSUFFICIENT_KNOWLEDGE, reason=RoutingReason.INSUFFICIENT_EVIDENCE
            )
    if isinstance(selected, GenerationCode):
        return fallback(FallbackCode.GROUNDING_FAILED, selected)

    final = validate_reading(
        _reading([options[number - 1].model_dump(mode="json") for number in selected], evidence),
        evidence,
    )
    if final.reading is None:
        return fallback(
            FallbackCode.GROUNDING_FAILED, GenerationCode.GROUNDING_REJECTED, final.code
        )
    rendered = []
    for claim in final.reading.claims:
        assert not isinstance(claim, Abstention)
        if isinstance(claim, GeneralExplanation | Interpretation):
            match = passages[claim.citation_id]
            if is_reference_only(match.content, match.applicability):
                return fallback(FallbackCode.INSUFFICIENT_KNOWLEDGE)
        item = render_claim(claim, language, passages, approvals)
        if item is None:
            return fallback(FallbackCode.RESTRICTED_REQUEST, GenerationCode.UNSAFE_PASSAGE)
        rendered.append(item)
    return GenerationResult(
        language,
        policy,
        attempts,
        route,
        tuple(rendered),
        disclaimer,
        selected_options=selected,
        validated_claims=final.reading.claims,
        provider_failure=provider_failure,
        used_local_fallback=used_local_fallback,
    )
