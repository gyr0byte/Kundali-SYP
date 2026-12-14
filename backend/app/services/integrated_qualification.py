"""Internal synthetic assessment. No HTTP route, conversation writes or provider credentials."""

import os
from dataclasses import dataclass, field, replace
from uuid import UUID

from langchain_core.messages import AIMessage
from langsmith import tracing_context
from sqlalchemy.orm import Session

from app.ai.chart_tools import validate
from app.ai.conversation_context import follow_up
from app.ai.integrated_cases import CASES, Case, prior_for
from app.ai.integrated_live import LiveStudy
from app.ai.integrated_seal import Branch, Pin, Rehearsal
from app.ai.llm_adapter import HostedAttempt, ProviderError
from app.ai.native_selection import select
from app.ai.overview_scope import topic_for
from app.ai.personalized import Draft, Plan, Proof
from app.ai.reading_model import personalized
from app.ai.reading_validation import Issue
from app.ai.rendering import FallbackCode
from app.ai.response_planning import screen_question
from app.ai.tool_scope import Scope, operation, request_scope
from app.api.schemas.chart import ChartSnapshotResponse
from app.api.schemas.chat import ChatRequest, GeneratedPart, MultipartChatResponse
from app.core.clock import Clock
from app.core.config import Settings
from app.knowledge.provenance import canonical_bytes, sha256
from app.services import chat_service as chat
from app.services.section_qualification import Sections, bind_sections
from app.services.tool_chat import Qualification, TurnContext, clarify, respond_with_tools


@dataclass(repr=False)
class Assessment:
    attempts: list[HostedAttempt] = field(default_factory=list)
    issues: list[Issue] = field(default_factory=list)
    raw: AIMessage | None = None
    selected: bool = False
    deterministic: MultipartChatResponse | None = None
    candidate: Draft | None = None
    released: tuple[GeneratedPart, ...] = ()
    branch: Branch | None = None
    pin: Pin | None = None
    preparation: Plan | None = None


@dataclass(repr=False)
class Runner:
    db: Session
    owner: UUID
    family: UUID
    settings: Settings
    clock: Clock

    def authenticate(self) -> None:
        if (
            not isinstance(self.family, UUID)
            or self.db.info.get("chat_session") != self.family
            or type(self.db.info.get("chat_admin_token")) is not bool
        ):
            raise PermissionError("Authenticated session required")
        chat.recheck_chat_account(self.db, self.owner)

    def check(self, case: Case, request: ChatRequest) -> tuple[TurnContext, Pin]:
        self.authenticate()
        key = request.snapshot_id
        if (
            not key
            or (request.question, request.language) != (case.question, case.language)
            or isinstance(screen_question(request.question), FallbackCode)
            or bool(request.context_token) != bool(case.prior)
        ):
            raise PermissionError("Outside reviewed synthetic scope")
        loaded = chat.read_owned_snapshot_evidence(
            self.db, key, owner_id=self.owner, app_settings=self.settings
        )
        if not loaded:
            raise PermissionError("No chart")
        snapshot, stamp = loaded
        if (
            not isinstance(snapshot, ChartSnapshotResponse)
            or snapshot.snapshot_id != key
            or snapshot.profile_revision != stamp.profile_revision
            or not snapshot.is_current_profile_revision
        ):
            raise PermissionError("Invalid chart")
        turn = TurnContext()
        turn.restore(request, self.family, self.owner, self.settings, self.clock)
        if case.prior and (
            not turn.token
            or turn.previous != (prior_for(case),)
            or turn.token.revision != stamp.profile_revision
            or turn.token.digest != stamp.ciphertext_sha256.hex()
            or follow_up(case.question, turn.previous) != case.expected
        ):
            raise PermissionError("Missing or stale focus")
        digest = sha256(
            canonical_bytes(
                [
                    str(stamp.profile_id),
                    stamp.profile_revision,
                    stamp.ciphertext_sha256.hex(),
                    snapshot.chart.engine_version,
                    snapshot.chart.settings.model_dump(mode="json"),
                ]
            )
        )
        return turn, Pin(self.owner, key, digest, sha256(case.wire()))

    def run(
        self, index: int, request: ChatRequest, study: Rehearsal | LiveStudy | None = None
    ) -> Assessment:
        """Without a study, build the proposed local branch only. No inferred accuracy."""
        if any(
            k.startswith(("LANGSMITH_", "LANGCHAIN_", "LANGGRAPH_", "OTEL_")) for k in os.environ
        ):
            raise PermissionError("Tracing must be disabled")
        with tracing_context(enabled=False):
            try:
                return self._run(index, request, study)
            except Exception:
                if study:
                    study.halted = True
                raise
            finally:
                self.db.rollback()

    def _run(self, index: int, req: ChatRequest, study: Rehearsal | LiveStudy | None) -> Assessment:
        case = CASES[index]
        if isinstance(study, LiveStudy):
            self.db.rollback()
            study.pace()
        turn, pin = self.check(case, req)
        out = Assessment(pin=pin)
        expected = case.expected
        approved = None
        if study:
            approved = study.pins.get(index)
            if not study.current() or not approved or replace(approved, generation=None) != pin:
                study.halted = True
                raise PermissionError("Study binding changed")
            gateway, reserve = study.gateway(index)
            self.db.rollback()
            try:
                out.raw = select(gateway, case.packet(), reserve, out.attempts)
            except ProviderError:
                pass
            finally:
                metered = study.settle(out.attempts)
            if (
                metered
                and isinstance(study, LiveStudy)
                and approved.generation
                and out.raw
                and out.raw.tool_calls
            ):
                # No release locks during pacing. Reauthenticate before local execution.
                study.pace()
            turn, current = self.check(case, req)
            if current != pin:
                study.halted = True
                raise PermissionError("Chart changed")
            if metered and out.raw and isinstance(expected, Scope):
                try:
                    calls = validate(out.raw, expected)
                    proposed = tuple(operation(c["name"], **c["args"]) for c in calls)
                    baseline = request_scope(req.question)
                    out.selected = not baseline or baseline.permits(proposed)
                except ValueError:
                    pass
        if not isinstance(expected, Scope):
            out.deterministic = (
                clarify(req)
                if expected == "CLARIFY"
                else chat.multipart_fallback(req.language, FallbackCode.UNSUPPORTED_REQUEST)
            )
            return out

        if study and not out.selected:
            # Baseline only. Never substitute a hidden answer key on an unfamiliar turn.
            if not (request_scope(req.question) or topic_for(req.question) or case.prior):
                out.deterministic = clarify(req)
                return out
            result = respond_with_tools(
                self.db,
                req,
                owner_id=self.owner,
                settings=self.settings,
                clock=self.clock,
                turn=turn,
            )
            if isinstance(result, MultipartChatResponse):
                out.deterministic = result
            return out

        proposal = out.raw
        if proposal:
            # Keep provider IDs and arguments. Canonical part order keeps one sealed
            # generation branch for either permutation of a complete batch.
            ordered = sorted(
                proposal.tool_calls,
                key=lambda c: expected.baseline.index(operation(c["name"], **c["args"])),
            )
            proposal = proposal.model_copy(update={"tool_calls": ordered})
        handoff = Qualification(expected, proposal)
        proofs: dict[str, Proof] = {}
        response = respond_with_tools(
            self.db,
            req,
            owner_id=self.owner,
            settings=self.settings,
            clock=self.clock,
            turn=turn,
            proofs=proofs,
            qualification=handoff,
        )
        if not isinstance(response, MultipartChatResponse):
            if study:
                study.halted = True
            return out
        out.deterministic = response
        original = bind_sections(req, response, proofs, turn.stamps, self.owner)
        if not original or not handoff.recheck:
            if study and approved and approved.generation:
                study.halted = True
            return out
        try:
            branch = Branch.capture(original.plan)
        except ProviderError:
            if study:
                study.halted = True
            return out
        out.branch = branch
        if study is None:
            out.preparation = original.plan
        if not study or not approved or not approved.generation:
            return out
        if approved.generation != branch:
            study.halted = True
            return out
        self.authenticate()
        gateway, reserve = study.gateway(index, branch)
        self.db.rollback()
        out.deterministic = None
        draft = None
        try:
            draft = personalized(gateway, original.plan.payload, reserve, out.attempts, out.issues)
        except ProviderError:
            pass
        finally:
            metered = study.settle(out.attempts[1:])
        # L2 before L3 inside release_plan, then session, stamp and exact approval checks.
        fresh_proofs: dict[str, Proof] = {}
        fresh_response = handoff.recheck(fresh_proofs)
        _, current = self.check(case, req)
        if current != pin:
            study.halted = True
            raise PermissionError("Chart changed")
        out.deterministic = fresh_response
        fresh: Sections | None = (
            bind_sections(req, fresh_response, fresh_proofs, turn.stamps, self.owner)
            if fresh_response
            else None
        )
        if fresh != original:
            study.halted = True
        elif (
            draft
            and metered
            and study.current()
            and approved.generation == Branch.capture(fresh.plan)
        ):
            out.candidate = draft
            out.released = original.assess(draft, fresh)
        return out
