"""Synthetic-only execution lab. No provider, application wiring or live storage."""

import re
from dataclasses import dataclass, field
from typing import Any, Literal
from unittest.mock import Mock, patch
from uuid import UUID

from cryptography.fernet import Fernet
from langchain_core.messages import AIMessage
from pydantic import Field

from app.ai.chart_tools import Result, run_tools
from app.ai.conversation_context import follow_up
from app.ai.overview_scope import Topic, topic_for
from app.ai.rendering import FallbackCode
from app.ai.response_planning import screen_question
from app.ai.schemas import Locale
from app.ai.tool_scope import LEVELS, Arguments, Body, Operation, Period, Scope, natal, operation
from app.ai.validator import decode_response
from app.api.schemas.chat import CalculationResponse, ChatRequest, MultipartChatResponse
from app.core.clock import FrozenClock
from app.core.config import Settings
from app.knowledge.chunking import Planet
from app.knowledge.retrieval import Match, Search
from app.services import chat_service as chat
from app.services import tool_chat as tools
from app.services.chart_service import SnapshotEvidenceStamp
from tests.assistant_v2 import candidates, chart
from tests.unit.test_grounding import AT

OWNER, SESSION = UUID(int=10), UUID(int=11)


class Read(Arguments):
    field: Literal["sign", "house", "nakshatra", "pada", "nakshatra+pada"]
    planet: Planet | Literal["birth", "prior"]


class Current(Period):
    action: Literal["active", "end"]


class Education(Body):
    action: Literal["educate"]


class Proposal(Arguments):
    requests: tuple[
        Read
        | Current
        | Education
        | Literal[
            "career",
            "relationships",
            "current-career",
            "future-career",
            "gajakesari",
            "clarify-level",
        ],
        ...,
    ] = Field(min_length=1, max_length=3)


# Independent, whole-clause constraints for a closed development language.
# Never infer permission from a substring or accept an unmatched remainder.
ANCHORS = {
    "which sign is my moon in": "Moon.sign",
    "could you locate the zodiac sign occupied by my natal moon": "Moon.sign",
    "मेरो चन्द्रमा कुन राशिमा छ": "Moon.sign",
    "mero chandra kun rashi ma cha": "Moon.sign",
    "which house contains my venus": "Venus.house",
    "मेरो venus कुन house मा छ": "Venus.house",
    "what is my birth nakshatra and pada": "Moon.nakshatra+pada",
    "what is the pada of my birth nakshatra": "Moon.pada",
    "what is my birth nakshatra": "Moon.nakshatra",
    "and its house": "prior.house",
    "what does my chart say about relationships": "relationships",
    "what does my chart traditionally suggest about my career": "career",
    "what about my career now": "current-career",
    "what about my career next year": "future-career",
    "do i have gajakesari yoga": "gajakesari",
    "which dasha am i in": "clarify-level",
    "what does mercury represent in astrology": "Mercury.educate",
}
for level, name in LEVELS.items():
    ANCHORS[f"which {name.lower()} am i currently in"] = f"{level}.active"
    ANCHORS[f"when does my current {name.lower()} end"] = f"{level}.end"
ANCHORS["which mahadasha am i running"] = "MD.active"

Step = Operation | Topic | Education | Literal["unavailable"]
Response = CalculationResponse | MultipartChatResponse


def compile_requests(question: str, raw: str, turn: tools.TurnContext) -> list[Step]:
    if len(raw) > 1024 or isinstance(screen_question(question), FallbackCode):
        raise ValueError("screen")
    payload, _ = decode_response(raw)
    plan = Proposal.model_validate_json(payload)
    clauses = re.split(r"\? |, and ", question.casefold().rstrip("?।"))
    expected = [ANCHORS.get(c) for c in clauses]
    actual = []
    steps: list[Step] = []
    for item in plan.requests:
        if isinstance(item, Read):
            body = item.planet
            if body == "birth":
                if item.field not in ("nakshatra", "pada", "nakshatra+pada"):
                    raise ValueError("missing planet")
                body = "Moon"
            actual.append(f"{body}.{item.field}")
            if body == "prior":
                resolved = follow_up(question, turn.previous)
                if not turn.token or not isinstance(resolved, Scope):
                    raise ValueError("clarify reference")
                steps.extend(resolved.baseline)
            else:
                steps.append(natal(body, "pada" if item.field == "nakshatra+pada" else item.field))
        elif isinstance(item, Current):
            actual.append(f"{item.level}.{item.action}")
            steps.append(
                operation(
                    "get_active_dasha" if item.action == "active" else "get_dasha_timeline",
                    level=item.level,
                )
            )
        elif isinstance(item, Education):
            actual.append(f"{item.planet}.educate")
            steps.append(item)
        else:
            actual.append(item)
            if item in ("career", "relationships"):
                steps.append(Topic(kind=item))
            elif item == "gajakesari":
                steps.append("unavailable")
    # Accept the split representation only for an explicit joint request.
    if actual == ["Moon.nakshatra", "Moon.pada"] and expected == ["Moon.nakshatra+pada"]:
        actual = ["Moon.nakshatra+pada"]
        steps = steps[1:]
    if None in expected:
        raise ValueError("unrecognized clause")
    if len(actual) != len(expected) or len(set(actual)) != len(actual):
        raise ValueError("request count or duplication")
    for proposed, required in zip(actual, expected, strict=True):
        if proposed != required:
            raise ValueError(f"request mismatch: expected {required}, proposed {proposed}")
    if "clarify-level" in actual or "current-career" in actual:
        raise ValueError("clarify")
    if "future-career" in actual:
        raise ValueError("unavailable")
    # Each overview may expand to two searches.
    if sum(2 if isinstance(s, Topic) else 1 for s in steps) > 3:
        raise ValueError("budget")
    return steps


@dataclass
class Lab:
    snapshot: Any = field(default_factory=chart)
    settings: Settings = field(
        default_factory=lambda: Settings.model_construct(
            ENCRYPTION_KEY=Fernet.generate_key().decode()
        )
    )
    stamp: SnapshotEvidenceStamp = SnapshotEvidenceStamp(UUID(int=12), 2, 1, "fixture", bytes(32))
    owner: UUID = OWNER
    token: str | None = None
    rows: list[Match] = field(default_factory=lambda: candidates("en"))
    results: list[Result] = field(default_factory=list)
    unchanged: bool = True
    checks: int = 0

    def account(self, db: Any, owner_id: UUID) -> None:
        if owner_id != OWNER:
            raise ValueError("withheld")

    def read(self, db: Any, key: UUID, *, owner_id: UUID, app_settings: Settings) -> Any:
        if owner_id == OWNER and key == self.snapshot.snapshot_id:
            return self.snapshot, self.stamp
        return None

    def check(
        self, db: Any, key: UUID, *, owner_id: UUID, expected: SnapshotEvidenceStamp
    ) -> tuple[bool, int] | None:
        self.checks += 1
        if owner_id != OWNER or key != self.snapshot.snapshot_id:
            return None
        return self.unchanged and expected == self.stamp, 2

    def matches(self, db: Any, search: Search, **kw: Any) -> list[Match]:
        return [
            m
            for m in self.rows
            if m.applicability in search.targets
            and m.citation_id in kw.get("citation_ids", (m.citation_id,))
        ]

    def capture(self, *args: Any, **kwargs: Any) -> tuple[Result, ...]:
        results = run_tools(*args, **kwargs)
        self.results.extend(results)
        return results

    def ask(self, question: str, raw: str, language: Locale = "en") -> list[Response | str]:
        self.results.clear()
        self.checks = 0
        clock = FrozenClock(AT)
        key = self.snapshot.snapshot_id
        request = ChatRequest(
            question=question, language=language, snapshot_id=key, context_token=self.token
        )
        turn = tools.TurnContext()
        turn.restore(request, SESSION, self.owner, self.settings, clock)
        steps = compile_requests(question, raw, turn)
        self.token = None
        db = Mock(spec=["rollback"])
        answers: list[Response | str] = []
        with (
            patch.multiple(
                chat,
                read_owned_snapshot_evidence=self.read,
                recheck_owned_snapshot_evidence=self.check,
                recheck_chat_account=self.account,
                lock_knowledge_shared=Mock(),
                approved_current_matches=self.matches,
            ),
            patch.object(tools, "run_tools", self.capture),
        ):
            for step in steps:
                if step == "unavailable":
                    answers.append("Gajakesari Yoga detection is unavailable.")
                    continue
                qualification = None
                if isinstance(step, Operation):
                    qualification = tools.Qualification(
                        Scope((step,)),
                        AIMessage(
                            content="",
                            tool_calls=[
                                dict(name=step.name, args=step.args.model_dump(), id="lab")
                            ],
                        ),
                    )
                    query = (
                        question
                        if "prior.house" == ANCHORS.get(question.casefold().rstrip("?।"))
                        else (
                            step.clause() or f"When does my current {LEVELS[step.level or '']} end?"
                        )
                    )
                elif isinstance(step, Topic):
                    query = (
                        "Explore my career" if step.kind == "career" else "Relationship exploration"
                    )
                    if topic_for(query) != step:
                        raise ValueError("topic mismatch")
                else:
                    query = f"What is {step.planet}?"
                sub = ChatRequest(
                    question=query,
                    language=language,
                    snapshot_id=None if isinstance(step, Education) else key,
                )
                answer = tools.respond_with_tools(
                    db,
                    sub,
                    owner_id=self.owner,
                    settings=self.settings,
                    clock=clock,
                    turn=turn,
                    qualification=qualification,
                )
                if answer is None or answer.outcome == "fallback":
                    raise ValueError("withheld")
                if isinstance(step, Topic) and (
                    not isinstance(answer, MultipartChatResponse)
                    or not answer.overview
                    or answer.overview.topic != step
                ):
                    raise ValueError("missing overview")
                answers.append(answer)
            if any(stamp != self.stamp for stamp in turn.stamps):
                raise ValueError("mixed snapshots")
            if len(steps) == 1 and isinstance(steps[0], Operation):
                only = answers[0]
                if isinstance(only, str):
                    raise ValueError("missing operation response")
                self.token = turn.issue(only, sub, SESSION, self.owner, self.settings, clock)
        return answers
