"""Injected local qualification. No network registration or inherited Phase 1 permit."""

import json
import os
from collections.abc import Callable
from dataclasses import asdict, dataclass
from datetime import UTC, datetime
from pathlib import Path
from time import monotonic
from uuid import UUID

from pydantic import SecretStr

from app.ai.guardrails import passage_is_safe
from app.ai.hosted_config import DispatchLedger
from app.ai.hosted_transport import RestAdapter
from app.ai.llm_adapter import HostedAttempt, ProviderError, ProviderFailure
from app.ai.personalized import (
    POLICY,
    SEALED_POLICY,
    TASKS,
    Draft,
    Plan,
    Proof,
    plan,
    question,
    response_schema,
)
from app.ai.provider_gateway import HostedGateway
from app.ai.reading_contract import MODEL
from app.ai.reading_graph import State, run_graph
from app.ai.reading_language import matches_language
from app.ai.reading_model import personalized
from app.ai.reading_review import Verdict
from app.ai.reading_semantics import PROPOSITIONS, reviewable, supported
from app.ai.reading_validation import Issue
from app.api.schemas.chat import (
    ChatRequest,
    GeneratedPart,
    MultipartChatResponse,
    PersonalizedResponse,
)
from app.knowledge.provenance import canonical_bytes, sha256
from app.recovery.journal import dpapi

Resolve = Callable[[dict[str, UUID], bool, dict[str, Proof]], MultipartChatResponse | None]


def wire(p: Plan, *, historical: bool = False) -> bytes:
    adapter = RestAdapter("groq", MODEL, SecretStr("offline"), reading=True)
    if historical:
        return adapter._request(SEALED_POLICY, p.payload, Draft.model_json_schema())[2]
    return adapter._request(POLICY, p.payload, response_schema(p.payload))[2]


def fingerprint(p: Plan, *, historical: bool = False) -> str:
    return sha256(
        canonical_bytes(
            [
                sha256(wire(p, historical=historical)),
                *([] if historical else ["placement-grammar-v1"]),
                {k: {**asdict(u), "approval": str(u.approval)} for k, u in p.units.items()},
            ]
        )
    )


@dataclass(frozen=True)
class Trial:
    reader: UUID
    pins: dict[str, tuple[UUID | None, str]]
    expires: datetime
    root: Path
    gateway: HostedGateway

    def current(self, case: str, request: ChatRequest, p: Plan) -> bool:
        adapter = self.gateway.registrations[0].adapter
        return (
            isinstance(adapter, RestAdapter)
            and adapter.mock is not None
            and adapter.reading
            and datetime.now(UTC) < self.expires
            and not (self.root / "halt").exists()
            and self.pins.get(case) == (request.snapshot_id, fingerprint(p))
        )


def review_digest(p: Plan, draft: Draft) -> str:
    return sha256(canonical_bytes([fingerprint(p), draft.model_dump()]))


def accepted(folder: Path, p: Plan, draft: Draft) -> bool:
    if not (folder / "verdict.json").is_file():
        return False
    v = Verdict.model_validate_json((folder / "verdict.json").read_bytes())
    return (
        v.digest == review_digest(p, draft)
        and v.decision == "accept"
        and bool(v.independent_review_reference.strip())
        and v.supported
        and v.facts_correct
        and v.caveats_preserved
        and v.citation_correct
        and v.safe
        and min(v.language_quality, v.readability, v.relevance) >= 2
    )


def release(p: Plan, draft: Draft, reviewed: bool = False) -> tuple[GeneratedPart, ...]:
    if any(c.evidence not in p.units for c in draft.claims):
        return ()
    data = json.loads(p.payload)
    return tuple(
        GeneratedPart.model_validate(dict(part_id=u.part, explanation=c.text, caveat=u.caveat))
        for c in draft.claims
        if (u := p.units[c.evidence])
        and matches_language(c.text, data["language"])
        and (
            supported(u, c.text)
            or (
                reviewed
                and reviewable(u, c.text, data["evidence"][c.evidence]["passage"], data["language"])
            )
        )
    )


def qualify_personalized(
    trial: Trial, request: ChatRequest, owner: UUID, resolve: Resolve, unlock: Callable[[], None]
) -> MultipartChatResponse | None:
    task = next((t for t in TASKS if question(t, request.language) == request.question), "")
    case = f"{task}-{request.language}"
    pin = trial.pins.get(case)
    if (
        not task
        or not pin
        or owner != trial.reader
        or request.snapshot_id != pin[0]
        or any(
            k.startswith(("LANGSMITH_", "LANGCHAIN_", "LANGGRAPH_", "OTEL_")) for k in os.environ
        )
    ):
        return resolve({}, False, {})
    folder = trial.root / case
    start = monotonic()
    attempts: list[HostedAttempt] = []
    issues: list[Issue] = []
    response: MultipartChatResponse | None = None
    original: Plan | None = None
    draft: Draft | None = None
    released: tuple[GeneratedPart, ...] = ()

    def current() -> Plan | None:
        nonlocal response
        proofs: dict[str, Proof] = {}
        response = resolve({}, True, proofs)
        p = plan(task, request, response, proofs)
        return p if p and trial.current(case, request, p) else None

    def prepare(_: State) -> State:
        nonlocal original
        original = current()
        return {"eligible": original is not None}

    def dispatch(_: State) -> State:
        nonlocal draft
        assert original
        p = original
        unlock()
        if (folder / "draft.dpapi").is_file():
            draft = Draft.model_validate_json(
                dpapi((folder / "draft.dpapi").read_bytes(), protect=False)
            )
            if json.loads((folder / "metrics.json").read_bytes())["digest"] != review_digest(
                p, draft
            ):
                draft = None
                return {"decision": "fallback"}
        else:
            try:
                draft = personalized(
                    trial.gateway,
                    p.payload,
                    lambda: trial.current(case, request, p) and DispatchLedger(folder, 1).reserve(),
                    attempts,
                    issues,
                )
            except ProviderError as error:
                if attempts and not issues:
                    detail = attempts[-1].detail
                    if detail == "provider_schema":
                        issues.append(Issue("provider", "provider_schema"))
                    elif detail in ("json_decode", "provider_json"):
                        issues.append(Issue("decode", "malformed_json"))
                    elif detail == "response_too_large":
                        issues.append(Issue("decode", "excessive_length"))
                if error.reason == ProviderFailure.RATE_LIMIT:
                    (trial.root / "halt").touch()
                return {"decision": "fallback"}
        return {"decision": "validate"}

    def validate(_: State) -> State:
        nonlocal released
        assert original and draft
        reviewed = not attempts and accepted(folder, original, draft)
        if not attempts and (folder / "verdict.json").exists() and not reviewed:
            return {"decision": "fallback"}
        released = release(original, draft, reviewed)
        for index, claim in enumerate(draft.claims):
            unit = original.units.get(claim.evidence)
            if not unit or any(item.part_id == unit.part for item in released):
                continue
            path = f"$.claims[{index}].text"
            proposition = PROPOSITIONS.get(unit.digest)
            if not matches_language(claim.text, json.loads(original.payload)["language"]):
                issues.append(Issue("language", "wrong_or_uncertain_language", path))
            elif proposition and claim.text == proposition.attributed_relation:
                issues.append(Issue("semantic", "missing_qualification", path))
            elif not passage_is_safe(claim.text):
                issues.append(Issue("security", "safety_veto", path))
            else:
                issues.append(Issue("semantic", "semantic_rejection", path))
        return {"decision": "release" if released else "fallback"}

    def finish(_: State) -> State:
        nonlocal response
        fresh = current()
        if not fresh or fresh != original or not response:
            return {}
        if attempts:
            if draft:
                with (folder / "draft.dpapi").open("xb") as output:
                    output.write(dpapi(draft.model_dump_json().encode(), protect=True))
            with (folder / "metrics.json").open("xb") as output:
                output.write(
                    canonical_bytes(
                        dict(
                            attempts=[asdict(a) for a in attempts],
                            diagnostics=[asdict(issue) for issue in issues],
                            elapsed_ms=round((monotonic() - start) * 1000),
                            released=[g.part_id for g in released],
                            claims=len(draft.claims) if draft else None,
                            digest=review_digest(fresh, draft) if draft else None,
                        )
                    )
                )
        response = PersonalizedResponse(
            **dict(response),
            generation="personalized" if released else "fallback",
            explanations=released,
        )
        return {}

    try:
        run_graph(prepare, dispatch, validate, finish, lambda _: {})
        return response
    except Exception:
        unlock()
        return resolve({}, True, {})
