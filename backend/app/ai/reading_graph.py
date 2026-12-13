"""Ephemeral graph for the unsaved synthetic Assistant. No checkpoint or tools."""

import os
from collections.abc import Callable
from time import monotonic
from typing import Literal, TypedDict
from uuid import UUID

from langgraph.graph import END, START, StateGraph
from langsmith import tracing_context

from app.ai.llm_adapter import ProviderError, ProviderFailure
from app.ai.provider_gateway import HostedAttempt
from app.ai.reading_contract import CASES, Evidence, ProseReading, packet
from app.ai.reading_model import generate
from app.ai.reading_review import record, reviewed
from app.ai.reading_study import Study
from app.ai.schemas import Interpretation
from app.api.schemas.chat import (
    ChatRequest,
    MultipartChatResponse,
    QualifiedResponse,
    SupportedChatPart,
)

Resolve = Callable[[dict[str, UUID], bool], MultipartChatResponse | None]


class State(TypedDict, total=False):
    retry: bool
    eligible: bool
    candidate: ProseReading | None
    decision: Literal["repair", "validate", "fallback", "release"]


def bind(
    case: str, result: MultipartChatResponse | None, approvals: dict[str, UUID], study: Study
) -> Evidence | None:
    row = CASES[case]
    if not result or len(result.parts) != 1 or result.outcome != "answered":
        return None
    part = result.parts[0]
    if not isinstance(part, SupportedChatPart):
        return None
    citation = part.citation
    if (
        not citation
        or not part.approved_passage
        or part.claim.conditional
        or citation.language != result.language
        or citation.citation_id != row["citation"]
        or citation.content_sha256 != row["digest"]
        or citation.applicability.model_dump() != row["scope"]
        or part.claim.target.model_dump() != row["scope"]
        or part.id not in approvals
        or study.approvals.get(citation.citation_id) != approvals[part.id]
        or isinstance(part.reviewable_claim, Interpretation) != (not case.startswith("F"))
        or (
            part.snapshot
            and (
                part.snapshot.snapshot_id != study.permit.synthetic_snapshot
                or not part.snapshot.is_current_profile_revision
            )
        )
    ):
        return None
    return packet(case, part.approved_passage)


def qualify(
    study: Study, request: ChatRequest, owner: UUID, resolve: Resolve, unlock: Callable[[], None]
) -> MultipartChatResponse | None:
    if (
        owner != study.permit.synthetic_reader
        or not study.current()
        or any(
            k.startswith(("LANGSMITH_", "LANGCHAIN_", "LANGGRAPH_", "OTEL_")) for k in os.environ
        )
    ):
        return resolve({}, False)
    case = next(
        (
            key
            for key, row in CASES.items()
            if row["question"] == request.question and key.endswith(request.language)
        ),
        "",
    )
    if not case or request.snapshot_id != (
        None if case.startswith("F") else study.permit.synthetic_snapshot
    ):
        return resolve({}, request.snapshot_id == study.permit.synthetic_snapshot)

    # Keep database handles, account data and the actual question outside graph state.
    started = monotonic()
    attempts: list[HostedAttempt] = []
    rejected: list[bytes] = []
    original: Evidence | None = None
    response: MultipartChatResponse | None = None

    def resolve_current() -> Evidence | None:
        nonlocal response
        ids: dict[str, UUID] = {}
        response = resolve(ids, True)
        return bind(case, response, ids, study) if study.current() else None

    def prepare(state: State) -> State:
        nonlocal original
        evidence = resolve_current()
        if not state["retry"]:
            original = evidence
        return {"eligible": evidence is not None and original == evidence}

    def dispatch(state: State) -> State:
        assert original is not None
        if not state["retry"]:
            prior = reviewed(study, case)
            if prior is not None:
                return {"candidate": prior, "decision": "validate"}
        unlock()
        retry = state["retry"]
        try:
            reading = generate(
                study.gateway,
                original,
                lambda: study.reserve(case, retry),
                attempts,
                retry,
                rejected,
            )
            return {"candidate": reading, "decision": "validate"}
        except ProviderError as error:
            if error.reason == ProviderFailure.RATE_LIMIT:
                (study.root / "halt").touch()
            if (
                error.reason == ProviderFailure.INVALID_RESPONSE
                and not retry
                and study.permit.retry_limit
                and attempts
                and attempts[-1].detail in {"output_schema", "json_decode", "provider_schema"}
            ):
                return {"retry": True, "decision": "repair"}
            return {"decision": "fallback"}

    def supported(candidate: ProseReading, evidence: Evidence) -> bool:
        return candidate.reviewable(evidence) and (
            candidate.supported(evidence) if attempts else reviewed(study, case) == candidate
        )

    def validate(state: State) -> State:
        candidate = state.get("candidate")
        if original and candidate and supported(candidate, original):
            return {"decision": "release"}
        return {"decision": "fallback"}

    def finish(state: State) -> State:
        nonlocal response
        current = resolve_current()
        candidate = state.get("candidate")
        if (
            response
            and current
            and current == original
            and candidate
            and state["decision"] == "release"
            and supported(candidate, current)
        ):
            response = QualifiedResponse(
                **dict(response),
                generation="generated",
                explanation=candidate.claims[0].text,
                caveat=next(iter(current.caveats), None),
            )
        elif response:
            response = QualifiedResponse(**dict(response), generation="fallback")
        record(
            study,
            case,
            attempts,
            round((monotonic() - started) * 1000),
            isinstance(response, QualifiedResponse) and response.generation == "generated",
            candidate if current and current == original else None,
            eligible=bool(candidate and current and candidate.reviewable(current)),
            rejected=rejected if current and current == original else [],
        )
        return {}

    def stop(state: State) -> State:
        return {}

    try:
        run_graph(prepare, dispatch, validate, finish, stop)
        return response
    except Exception:
        # Never release the original response after unlocking, even on graph failure.
        unlock()
        return resolve({}, True)


Step = Callable[[State], State]


def run_graph(prepare: Step, dispatch: Step, validate: Step, finish: Step, stop: Step) -> None:
    with tracing_context(enabled=False):
        graph = StateGraph(State)
        graph.add_node("prepare", lambda state: prepare(state))
        graph.add_node("generate", lambda state: dispatch(state))
        graph.add_node("validate", lambda state: validate(state))
        graph.add_node("recheck", lambda state: finish(state))
        graph.add_node("fallback", lambda state: stop(state))
        graph.add_edge(START, "prepare")
        graph.add_conditional_edges(
            "prepare", lambda s: "generate" if s["eligible"] else "fallback"
        )
        graph.add_conditional_edges(
            "generate",
            lambda s: s["decision"],
            {"repair": "prepare", "validate": "validate", "fallback": "recheck"},
        )
        graph.add_edge("validate", "recheck")
        graph.add_edge("recheck", END)
        graph.add_edge("fallback", END)
        graph.compile().invoke({"retry": False}, config={"recursion_limit": 10, "callbacks": []})
