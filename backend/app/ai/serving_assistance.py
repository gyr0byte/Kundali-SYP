"""Provider-assisted general chat qualification with an in-process transport boundary."""

import re
from collections.abc import Callable
from dataclasses import dataclass

import httpx

from app.ai.evidence_adequacy import is_reference_only
from app.ai.guardrails import SafetyAction, assess_input, passage_is_safe
from app.ai.hosted_general import (
    _EXPLANATION_PROMPT,
    _INTENT_PROMPT,
    IntentOutput,
    SelectionOutput,
    Target,
    _entity,
    _selection,
    general_subject,
    verified_general_span,
)
from app.ai.hosted_transport import GEMINI_MODELS, GROQ_MODELS, RestAdapter
from app.ai.intent import _words, resolve_intent
from app.ai.llm_adapter import ProviderError, ProviderFailure
from app.ai.provider_gateway import (
    HostedAttempt,
    HostedFailure,
    HostedGateway,
    HostedRegistration,
    Operation,
)
from app.ai.rendering import PassageApproval, passage_approval
from app.ai.response_planning import screen_question
from app.ai.schemas import Locale
from app.knowledge.chunking import HouseGeneral, PlanetGeneral, SignGeneral
from app.knowledge.provenance import canonical_bytes, sha256
from app.knowledge.retrieval import Match, matches_target

# Keep the historical model-to-directory mapping independent of routing changes.
SCREENING_MODEL_ORDER = (
    ("groq", GROQ_MODELS[1]),
    ("groq", GROQ_MODELS[0]),
    ("gemini", GEMINI_MODELS[0]),
)
_INTENT_SPECIALIST = SCREENING_MODEL_ORDER[0]
_SELECTION_SPECIALIST = SCREENING_MODEL_ORDER[1]
_PRIVATE_MARKERS = {
    "i",
    "me",
    "my",
    "mine",
    "our",
    "your",
    "birthdate",
    "birthplace",
    "born",
    "mero",
    "merai",
    "malai",
    "tapai",
    "मेरो",
    "मलाई",
    "मेरै",
    "जन्ममिति",
}


@dataclass(frozen=True, slots=True, repr=False)
class SyntheticPermission:
    """Independent, exact grants for a declared synthetic sample and direction of use."""

    model: tuple[str, str]
    operation: Operation
    question_sha256: str
    locale: Locale
    passages: frozenset[PassageApproval] = frozenset()


def _admitted(question: str) -> bool:
    if (
        len(question) > 300
        or re.search(r"[@:/<>#]|\d[.\-]\d|\d{3,}", question)
        or _PRIVATE_MARKERS.intersection(_words(question))
        or assess_input(question).action != SafetyAction.ALLOWED
        or general_subject(question) is None
    ):
        return False
    clauses = screen_question(question)
    return (
        isinstance(clauses, tuple)
        and len(clauses) == 1
        and not clauses[0].options.chart_scoped
        and resolve_intent(question).scope != "chart"
    )


def _verified_intent(
    question: str,
    value: object,
    *,
    expected_span: str | None = None,
) -> Target | None:
    if isinstance(value, dict) and (
        value.keys() - IntentOutput.model_fields.keys()
        or (
            isinstance(topic := value.get("topic"), str)
            and topic not in {"planet_general", "sign_general", "house_general", "none"}
        )
    ):
        raise HostedFailure(ProviderFailure.INTEGRITY, detail="intent_fields_or_scope")
    result = IntentOutput.model_validate(value, strict=True)
    if (result.action, result.topic, result.entity, result.span) == ("abstain", "none", "", ""):
        return None
    canonical = {
        "planet_general": f"What is {result.entity}?",
        "sign_general": f"What is the {result.entity} sign?",
        "house_general": f"What is house {result.entity}?",
    }.get(result.topic, "")
    intent = resolve_intent(canonical)
    target = intent.intent.targets[0] if intent.intent and intent.scope == "general" else None
    if (
        result.action == "resolve"
        and isinstance(target, (PlanetGeneral, SignGeneral, HouseGeneral))
        and result.topic == target.topic
        and result.entity == _entity(target)[1]
        and verified_general_span(question, result.span, target)
    ):
        if expected_span is not None and result.span != expected_span:
            raise HostedFailure(ProviderFailure.INTEGRITY, detail="intent_reference_span")
        return target
    raise HostedFailure(ProviderFailure.INTEGRITY, detail="intent_span_or_target")


class SyntheticGeneralAssistance:
    """Exercise the application service using the existing gateway and mock REST adapters."""

    def __init__(
        self,
        registrations: tuple[HostedRegistration, ...],
        permissions: tuple[SyntheticPermission, ...],
        *,
        max_calls: int,
    ):
        if any(
            type(entry.adapter) is not RestAdapter
            or not isinstance(entry.adapter.mock, httpx.MockTransport)
            or (entry.adapter.provider_id, entry.adapter.model_id) not in SCREENING_MODEL_ORDER
            for entry in registrations
        ):
            raise ValueError("General Assistant qualification requires allowed mock adapters")
        self._configure(
            tuple(
                sorted(
                    registrations,
                    key=lambda entry: SCREENING_MODEL_ORDER.index(
                        (entry.adapter.provider_id, entry.adapter.model_id)
                    ),
                )
            ),
            permissions,
            max_calls=max_calls,
        )

    @classmethod
    def provisional(
        cls,
        *,
        intent: RestAdapter,
        selection: RestAdapter,
        permissions: tuple[SyntheticPermission, ...],
        max_calls: int,
    ) -> "SyntheticGeneralAssistance":
        """Qualify the operation split using the existing mock-only boundary."""
        intent_identity = (intent.provider_id, intent.model_id)
        selection_identity = (selection.provider_id, selection.model_id)
        if intent_identity != _INTENT_SPECIALIST or selection_identity != _SELECTION_SPECIALIST:
            raise ValueError("Provisional routing requires the named specialists")
        return cls(
            (
                HostedRegistration(intent, frozenset({Operation.EXTRACT_INTENT})),
                HostedRegistration(selection, frozenset({Operation.EXPLAIN_GENERAL})),
            ),
            permissions,
            max_calls=max_calls,
        )

    def _configure(
        self,
        registrations: tuple[HostedRegistration, ...],
        permissions: tuple[SyntheticPermission, ...],
        *,
        max_calls: int,
        reserve_probe: Callable[[str, Operation], bool] | None = None,
    ) -> None:
        self._gateway = HostedGateway(registrations, max_calls)
        self._permissions = permissions
        self._reserve_probe = reserve_probe

    @classmethod
    def _pinned_study(
        cls,
        registration: HostedRegistration,
        permissions: tuple[SyntheticPermission, ...],
        reserve_probe: Callable[[str, Operation], bool],
    ) -> "SyntheticGeneralAssistance":
        """Internal entry for the checksum-pinned, singly registered study."""
        self = cls.__new__(cls)
        self._configure((registration,), permissions, max_calls=16, reserve_probe=reserve_probe)
        return self

    @property
    def gateway(self) -> HostedGateway:
        return self._gateway

    def _reservation(self, question: str, operation: Operation) -> Callable[[], bool] | None:
        reserve = self._reserve_probe
        return None if reserve is None else lambda: reserve(question, operation)

    def _grants(
        self,
        question: str,
        language: Locale,
        operation: Operation,
    ) -> tuple[SyntheticPermission, ...]:
        digest = sha256(question.encode("utf-8"))
        return tuple(
            permit
            for permit in self._permissions
            if permit.operation == operation
            and permit.question_sha256 == digest
            and permit.locale == language
        )

    async def recover(
        self,
        question: str,
        language: Locale,
        *,
        trace: list[HostedAttempt] | None = None,
        expected_span: str | None = None,
    ) -> Target | None:
        if not _admitted(question) or resolve_intent(question).status == "resolved":
            return None
        grants = self._grants(question, language, Operation.EXTRACT_INTENT)
        allowed = frozenset(grant.model for grant in grants)
        if not allowed:
            return None
        trace = trace if trace is not None else []
        try:
            return await self._gateway.run(
                Operation.EXTRACT_INTENT,
                _INTENT_PROMPT,
                canonical_bytes({"locale": language, "question": question}),
                IntentOutput.model_json_schema(),
                lambda value: _verified_intent(question, value, expected_span=expected_span),
                trace,
                allowed_models=allowed,
                reserve_probe=self._reservation(question, Operation.EXTRACT_INTENT),
            )
        except ProviderError:
            return None

    async def choose(
        self,
        question: str,
        language: Locale,
        target: Target,
        matches: tuple[Match, ...],
        *,
        trace: list[HostedAttempt] | None = None,
    ) -> Match | None:
        if not _admitted(question) or general_subject(question) != _entity(target):
            return None
        grants = self._grants(question, language, Operation.EXPLAIN_GENERAL)
        candidates = tuple(
            match
            for match in matches
            if match.tier in {2, 3}
            and match.explanation_reviewed
            and not match.conditional
            and "third_party_processing" in match.rights.permitted_uses
            and matches_target(match.applicability, target)
            and passage_is_safe(match.content)
            and not is_reference_only(match.content, match.applicability)
        )
        # Use the configured model order to choose one offer that can be permitted in full.
        eligible_models = {
            (entry.adapter.provider_id, entry.adapter.model_id)
            for entry in self._gateway.registrations
            if Operation.EXPLAIN_GENERAL in entry.operations
        }
        for grant in sorted(
            (grant for grant in grants if grant.model in eligible_models),
            key=lambda grant: SCREENING_MODEL_ORDER.index(grant.model),
        ):
            distinct: dict[str, Match] = {}
            for match in candidates:
                if passage_approval(match) in grant.passages:
                    distinct.setdefault(match.content, match)
            if len(distinct) >= 2:
                pair = tuple(distinct.values())[:2]
                break
        else:
            return None
        offers = {f"p{index}": match for index, match in enumerate(pair, 1)}
        approvals = frozenset(map(passage_approval, pair))
        allowed = frozenset(grant.model for grant in grants if approvals <= grant.passages)
        trace = trace if trace is not None else []
        try:
            chosen = await self._gateway.run(
                Operation.EXPLAIN_GENERAL,
                _EXPLANATION_PROMPT,
                canonical_bytes(
                    {
                        "locale": language,
                        "question": question,
                        "topic": target.model_dump(mode="json"),
                        "passages": [
                            {"passage_id": key, "text": match.content}
                            for key, match in offers.items()
                        ],
                    }
                ),
                SelectionOutput.model_json_schema(),
                lambda value: _selection(offers, value),
                trace,
                allowed_models=allowed,
                reserve_probe=self._reservation(question, Operation.EXPLAIN_GENERAL),
            )
        except ProviderError:
            return None
        return offers[chosen] if chosen is not None else None
