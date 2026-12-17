"""Internal only. Use a dedicated clean read session with authenticated chat metadata."""

from dataclasses import dataclass
from datetime import datetime, timedelta
from uuid import UUID

from fastapi import HTTPException
from langchain_core.messages import AIMessage
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.ai.capability_constraints import Decision, Education, Status, validate_request
from app.ai.chart_tools import Result
from app.ai.conversation_context import Reference, Temporary, references
from app.ai.overview_scope import Topic
from app.ai.personalized import Proof
from app.ai.rendering import FallbackCode, fallback_text
from app.ai.tool_scope import LEVELS, Operation, Scope
from app.api.schemas.chart import ChartSnapshotResponse
from app.api.schemas.chat import (
    MAX_CHAT_PASSAGE_CHARS,
    CalculationResponse,
    ChatRequest,
    MultipartChatResponse,
    SupportedChatPart,
)
from app.calc.dasha import DashaInputError
from app.core.clock import Clock, FrozenClock
from app.core.config import Settings
from app.core.security import DecryptionError, encrypt_text
from app.db.models import RefreshToken
from app.knowledge.conditions import ConditionStatus
from app.knowledge.retrieval import applicability_condition
from app.services import chat_service as chat
from app.services import tool_chat as tools
from app.services.account_locks import lock_knowledge_shared
from app.services.chart_service import SnapshotEvidenceStamp
from app.services.dasha_service import derive_snapshot_dasha

Response = CalculationResponse | MultipartChatResponse


@dataclass(frozen=True, repr=False)
class Outcome:
    status: Status
    answers: tuple[Response | str, ...] = ()
    token: str | None = None
    message: str | None = None


@dataclass(repr=False)
class Evidence:
    answer: Response
    proofs: dict[str, Proof]
    approvals: dict[str, UUID]
    results: tuple[Result, ...]


def _failure(req: ChatRequest, status: Status, code: FallbackCode | None = None) -> Outcome:
    if status == "clarify" or status == "unverified":
        return Outcome(status, message=tools.clarify(req).message)
    fallback = code or (
        FallbackCode.GROUNDING_FAILED
        if status in ("grounding", "denied")
        else FallbackCode.UNSUPPORTED_REQUEST
    )
    return Outcome(status, message=fallback_text(fallback, req.language))


def _session(db: Session, owner: UUID, family: UUID) -> datetime | None:
    if (
        not isinstance(family, UUID)
        or db.info.get("chat_session") != family
        or type(db.info.get("chat_admin_token")) is not bool
    ):
        return None
    chat.recheck_chat_account(db, owner)
    return db.scalar(
        select(RefreshToken.expires_at)
        .where(
            RefreshToken.user_id == owner,
            RefreshToken.family_id == family,
            RefreshToken.revoked_at.is_(None),
        )
        .order_by(RefreshToken.expires_at.desc())
        .limit(1)
        .with_for_update(read=True)
    )


def _query(step: Operation | Topic | Education) -> tuple[str, tools.Qualification | None]:
    if isinstance(step, Topic):
        return ("Explore my career" if step.kind == "career" else "Relationship exploration"), None
    if isinstance(step, Education):
        return f"What is {step.planet}?", None
    proposal = AIMessage(
        content="", tool_calls=[dict(name=step.name, args=step.args.model_dump(), id="verified")]
    )
    question = step.clause() or f"When does my current {LEVELS[step.level or '']} end?"
    return question, tools.Qualification(Scope((step,)), proposal)


def _current_parts(db: Session, item: Evidence, req: ChatRequest, at: datetime) -> bool:
    answer = item.answer
    if answer.language != req.language:
        return False
    if isinstance(answer, CalculationResponse):
        return (
            answer.snapshot.snapshot_id == req.snapshot_id
            and answer.evaluated_at == at
            and len(item.results) == 1
            and item.results[0].operation.name == answer.calculation
            and item.results[0].summary is not None
            and answer.answer == item.results[0].summary[req.language == "ne"]
        )
    if answer.overview and (
        answer.overview.snapshot.snapshot_id != req.snapshot_id
        or answer.overview.evaluated_at != (at if answer.overview.topic.timed else None)
    ):
        return False
    cited = set()
    for part in answer.parts:
        if not isinstance(part, SupportedChatPart):
            continue
        if (part.snapshot and part.snapshot.snapshot_id != req.snapshot_id) or (
            part.evaluated_at is not None and part.evaluated_at != at
        ):
            return False
        match = None
        if part.citation:
            proof = item.proofs.get(part.id)
            if not proof or proof.status() != ConditionStatus.SATISFIED:
                return False
            match = proof.match
            cited.add(part.id)
            if (
                not match.explanation_reviewed
                or not match.display_approval_id
                or item.approvals.get(part.id) != match.display_approval_id
                or applicability_condition(match.applicability, proof.search) != match.conditional
            ):
                return False
            latest = tuple(
                chat.approved_current_matches(
                    db,
                    proof.search,
                    citation_ids=(match.citation_id,),
                    max_content_chars=MAX_CHAT_PASSAGE_CHARS,
                    require_explanation=True,
                )
            )
            if latest != (match,):
                return False
        if (
            chat.render_supported_part(
                part.reviewable_claim, part.id, part.snapshot, req.language, match
            )
            != part
        ):
            return False
    return cited == item.proofs.keys() == item.approvals.keys()


@dataclass(repr=False)
class Rehearsal:
    db: Session
    owner: UUID
    family: UUID
    settings: Settings
    clock: Clock

    def run(self, req: ChatRequest, raw: str) -> Outcome:
        if self.db.in_transaction():
            raise RuntimeError("Use a fresh dedicated read session")
        turn = tools.TurnContext()
        turn.restore(req, self.family, self.owner, self.settings, self.clock)
        decision = validate_request(req.question, raw, turn.previous)
        if decision.status != "verified":
            return _failure(req, decision.status, decision.fallback)
        try:
            return self._execute(req, decision, turn.token)
        except DecryptionError:
            return _failure(req, "grounding")
        except HTTPException as exc:
            if exc.status_code not in (401, 403):
                raise
            return _failure(req, "denied")
        finally:
            self.db.rollback()

    def _execute(
        self,
        req: ChatRequest,
        decision: Decision,
        prior: Temporary | None,
        *,
        confirmed_stamp: SnapshotEvidenceStamp | None = None,
    ) -> Outcome:
        db = self.db
        expires = _session(db, self.owner, self.family)
        at = self.clock.now()
        if not expires or expires <= at:
            return _failure(req, "denied")
        db.rollback()
        frozen = FrozenClock(at)
        provenance = None
        stamp = None
        timeline = None
        deadline = None
        if any(isinstance(s, Operation | Topic) for s in decision.steps):
            if not req.snapshot_id:
                return _failure(req, "insufficient", FallbackCode.SNAPSHOT_REQUIRED)
            loaded = chat.read_owned_snapshot_evidence(
                db, req.snapshot_id, owner_id=self.owner, app_settings=self.settings
            )
            db.rollback()
            if not loaded:
                return _failure(req, "denied")
            snapshot, stamp = loaded
            if confirmed_stamp is not None and stamp != confirmed_stamp:
                return _failure(req, "denied")
            if not isinstance(snapshot, ChartSnapshotResponse):
                return _failure(req, "insufficient", FallbackCode.UNCERTAIN_BIRTH_TIME)
            if (
                snapshot.snapshot_id != req.snapshot_id
                or not snapshot.is_current_profile_revision
                or snapshot.profile_revision != stamp.profile_revision
                or len(snapshot.chart.facts) > chat._MAX_CHART_FACTS
            ):
                return _failure(req, "grounding")
            if decision.inherited and (
                not prior
                or (prior.revision, prior.digest)
                != (stamp.profile_revision, stamp.ciphertext_sha256.hex())
            ):
                return _failure(req, "clarify")
            if any(
                (isinstance(s, Operation) and s.level) or (isinstance(s, Topic) and s.timed)
                for s in decision.steps
            ):
                try:
                    dasha = derive_snapshot_dasha(snapshot, at)
                except DashaInputError:
                    return _failure(req, "insufficient", FallbackCode.DASHA_UNAVAILABLE)
                periods = dasha.lookup.periods
                if not periods:
                    return _failure(req, "insufficient", FallbackCode.DASHA_UNAVAILABLE)
                deadline = min(
                    p.end_utc_exclusive
                    for p in (periods.mahadasha, periods.antardasha, periods.pratyantardasha)
                )
                timeline = dasha.timeline_id
            provenance = (
                snapshot.chart.engine_version,
                snapshot.chart.settings.model_dump_json(),
                timeline,
            )
        collected: list[Evidence | str] = []
        for step in decision.steps:
            if step == "gajakesari":
                collected.append(
                    "गजकेसरी योगको जाँच उपलब्ध छैन।"
                    if req.language == "ne"
                    else "Gajakesari Yoga detection is unavailable."
                )
                continue
            query, handoff = _query(step)
            sub = ChatRequest(
                question=query,
                language=req.language,
                snapshot_id=None if isinstance(step, Education) else req.snapshot_id,
            )
            local = tools.TurnContext()
            proofs: dict[str, Proof] = {}
            approvals: dict[str, UUID] = {}
            trace: list[Result] = []
            answer = tools.respond_with_tools(
                db,
                sub,
                owner_id=self.owner,
                settings=self.settings,
                clock=frozen,
                turn=local,
                qualification=handoff,
                proofs=proofs,
                approval_ids=approvals,
                evidence_trace=trace,
            )
            db.rollback()
            if answer is None:
                return _failure(req, "denied")
            if isinstance(answer, MultipartChatResponse) and answer.fallback_code:
                code = answer.fallback_code
                return _failure(
                    req,
                    "grounding" if code == FallbackCode.GROUNDING_FAILED else "insufficient",
                    code,
                )
            if isinstance(step, Education):
                if (
                    local.stamps
                    or trace
                    or not isinstance(answer, MultipartChatResponse)
                    or (any(isinstance(p, SupportedChatPart) and p.snapshot for p in answer.parts))
                ):
                    return _failure(req, "grounding")
            else:
                if not stamp or local.stamps != [stamp]:
                    return _failure(req, "grounding")
                if isinstance(step, Topic):
                    if (
                        not isinstance(answer, MultipartChatResponse)
                        or not answer.overview
                        or answer.overview.topic != step
                    ):
                        return _failure(req, "grounding")
                elif tuple(r.operation for r in trace) != (step,):
                    return _failure(req, "grounding")
            collected.append(Evidence(answer, proofs, approvals, tuple(trace)))
        return self._release(req, decision, stamp, at, deadline, prior, provenance, collected)

    def _release(
        self,
        req: ChatRequest,
        decision: Decision,
        stamp: SnapshotEvidenceStamp | None,
        at: datetime,
        deadline: datetime | None,
        prior: Temporary | None,
        provenance: tuple[str, str, str | None] | None,
        collected: list[Evidence | str],
    ) -> Outcome:
        # One transaction, L2 before L3. Never re-enter planning or roll back between siblings.
        db = self.db
        if any(isinstance(i, Evidence) and i.proofs for i in collected):
            lock_knowledge_shared(db)
        expires = _session(db, self.owner, self.family)
        if expires is None:
            return _failure(req, "denied")
        if stamp and req.snapshot_id:
            check = chat.recheck_owned_snapshot_evidence(
                db, req.snapshot_id, owner_id=self.owner, expected=stamp
            )
            if check is None:
                return _failure(req, "denied")
            if check != (True, stamp.profile_revision):
                return _failure(req, "grounding")
        answers: list[Response | str] = []
        focus: list[Reference] = []
        partial = False
        supported = False
        for pos, (step, item) in enumerate(zip(decision.steps, collected, strict=True), 1):
            if isinstance(item, str):
                answers.append(item)
                partial = True
                continue
            for result in item.results:
                if (
                    not stamp
                    or not provenance
                    or result.snapshot_id != req.snapshot_id
                    or result.revision != stamp.profile_revision
                    or (result.engine, result.settings) != provenance[:2]
                    or (
                        result.operation.level
                        and (
                            result.instant != at
                            or not provenance[2]
                            or result.method != provenance[2]
                        )
                    )
                ):
                    return _failure(req, "grounding")
            if not _current_parts(db, item, req, at):
                return _failure(req, "grounding")
            answer = item.answer
            answers.append(answer)
            if isinstance(answer, MultipartChatResponse):
                partial |= answer.outcome != "answered"
                supported |= answer.outcome != "unavailable"
                if isinstance(step, Operation) and answer.outcome == "answered":
                    refs = references(answer)
                    if (
                        len(refs) != 1
                        or not isinstance(refs[0], Reference)
                        or refs[0].resolve() != step
                    ):
                        return _failure(req, "grounding")
                    focus.append(Reference.capture(step, pos))
            elif isinstance(step, Operation):
                supported = True
                focus.append(Reference.capture(step, pos))
        now = self.clock.now()
        if now >= expires:
            return _failure(req, "denied")
        if now < at or (deadline and now >= deadline):
            return _failure(req, "grounding")
        if decision.inherited and (not prior or now - prior.issued >= timedelta(minutes=15)):
            return _failure(req, "clarify")
        if not supported:
            return Outcome("insufficient", tuple(answers))
        token = None
        if stamp and not partial and len(focus) == len(answers):
            value = Temporary(
                session=self.family,
                owner=self.owner,
                snapshot=req.snapshot_id,
                revision=stamp.profile_revision,
                digest=stamp.ciphertext_sha256.hex(),
                issued=now,
                focus=tuple(focus),
            )
            token = encrypt_text(value.model_dump_json(), self.settings.ENCRYPTION_KEY).decode()
        return Outcome("partial" if partial else "verified", tuple(answers), token)
