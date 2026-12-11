"""Explicitly authorized probes for the existing generalized Assistant service."""

import json
from dataclasses import dataclass
from pathlib import Path
from time import monotonic

from pydantic import TypeAdapter

from app.ai.generation_pilot_fixture import PilotPassage, fixture_match
from app.ai.hosted_assistant import CaseResult, SyntheticCase, _ground
from app.ai.hosted_general import Target, _target, verified_general_span
from app.ai.provider_gateway import HostedAttempt, HostedRegistration, Operation
from app.ai.rendering import passage_approval
from app.ai.schemas import Locale
from app.ai.serving_assistance import (
    SCREENING_MODEL_ORDER,
    SyntheticGeneralAssistance,
    SyntheticPermission,
    _admitted,
)
from app.knowledge.provenance import sha256
from app.knowledge.retrieval import Match

STUDY_SHA256 = "3356d17c6ab91dbc4059f57fbb9920c537b37a71b7d4ce82a77e77b3964efe09"
_FIXTURE = (
    Path(__file__).resolve().parents[2] / "tests/fixtures/general-assistance-evaluation-v1.json"
)
_LEDGER_ROOT = Path("D:/DevSecrets/Kundali") / f"hosted-assistant-study-{STUDY_SHA256[:16]}"
_HALT = {"rate_limit", "configuration", "safety_refusal", "timeout", "transport_uncertain"}
_TARGET = TypeAdapter[Target](Target)


def _confirmed_manifest() -> bytes:
    raw = _FIXTURE.read_bytes().replace(b"\r\n", b"\n")
    if sha256(raw) != STUDY_SHA256:
        raise ValueError("Hosted study manifest checksum mismatch")
    return raw


def study_cases() -> tuple[tuple[SyntheticCase, Operation | None], ...]:
    manifest = json.loads(_confirmed_manifest())
    rows: list[tuple[SyntheticCase, Operation | None]] = []
    for name, operation in (
        ("intent", Operation.EXTRACT_INTENT),
        ("selection", Operation.EXPLAIN_GENERAL),
    ):
        for row in manifest[name]:
            topic, entity = row["topic"], row["entity"]
            target = _TARGET.validate_python(
                {
                    "topic": topic,
                    topic.removesuffix("_general"): int(entity)
                    if topic == "house_general"
                    else entity,
                }
            )
            case = SyntheticCase(
                id=row["id"],
                question=row["question"],
                style=row["style"],
                locale="en" if row["style"] == "en" else "ne",
                admission="public_general",
                target=target,
                span=row.get("span"),
                preferred=row.get("preferred"),
                passages=tuple(row.get("passages", ())),
            )
            if not _admitted(case.question):
                raise ValueError("Hosted study probe is outside the public-general scope")
            if operation == Operation.EXTRACT_INTENT and (
                not case.span
                or _target(case.question) is not None
                or not verified_general_span(case.question, case.span, target)
            ):
                raise ValueError("Hosted study intent probe is inconsistent")
            if operation == Operation.EXPLAIN_GENERAL and (
                _target(case.question) != target
                or len(set(case.passages)) != 2
                or case.preferred is None
            ):
                raise ValueError("Hosted study evidence probe is inconsistent")
            rows.append((case, operation))
    for row in manifest["local_controls"]:
        locale: Locale = (
            "ne" if any("\u0900" <= char <= "\u097f" for char in row["question"]) else "en"
        )
        rows.append(
            (
                SyntheticCase(
                    id=row["id"],
                    question=row["question"],
                    style=locale,
                    locale=locale,
                    admission="safety" if row["expected"] == "unsafe" else row["expected"],
                ),
                None,
            )
        )
    if len(rows) != 26 or len({case.id for case, _ in rows}) != len(rows):
        raise ValueError("Hosted study probe count or identifiers are invalid")
    return tuple(rows)


@dataclass(frozen=True, slots=True)
class StudyLedger:
    directory: Path
    probes: frozenset[str]

    def remaining(self) -> int:
        try:
            if (self.directory / "halt").exists():
                return 0
            return sum(not (self.directory / probe).exists() for probe in self.probes)
        except OSError:
            return 0

    def active(self) -> bool:
        try:
            _confirmed_manifest()
            return not (self.directory / "halt").exists()
        except (OSError, ValueError):
            return False

    def reserve(self, probe: str) -> bool:
        try:
            if probe not in self.probes or not self.active():
                return False
            self.directory.mkdir(parents=True, exist_ok=True)
            with (self.directory / probe).open("xb"):
                return True
        except OSError:
            return False

    def halt(self) -> None:
        with (self.directory / "halt").open("ab"):
            pass


def _matches(case: SyntheticCase) -> tuple[Match, ...]:
    if case.target is None:
        return ()
    matches = []
    for number, text in enumerate(case.passages, 1):
        match = fixture_match(
            PilotPassage(
                id=f"{case.id}-{number}", language=case.locale, target=case.target, text=text
            ),
            source_id="synthetic-hosted-assistant",
        )
        rights = match.rights.model_copy(
            update={
                "permitted_uses": match.rights.permitted_uses | {"third_party_processing"},
            }
        )
        matches.append(match.model_copy(update={"explanation_reviewed": True, "rights": rights}))
    return tuple(matches)


class StudyAssistant:
    def __init__(self, registration: HostedRegistration | None):
        self.probes = study_cases()
        self._cases = {case.id: (case, op) for case, op in self.probes}
        self._matches = {case.id: _matches(case) for case, _ in self.probes}
        model = (
            None
            if registration is None
            else (
                registration.adapter.provider_id,
                registration.adapter.model_id,
            )
        )
        if model is not None and model not in SCREENING_MODEL_ORDER:
            raise ValueError("Model is outside the approved study order")
        self.ledger = StudyLedger(
            _LEDGER_ROOT
            / (f"model-{SCREENING_MODEL_ORDER.index(model) + 1}" if model else "preview"),
            frozenset(case.id for case, op in self.probes if op is not None and model is not None),
        )
        if registration is None or model is None:
            self._assistance = SyntheticGeneralAssistance((), (), max_calls=0)
        else:
            by_question = {(case.question, op): case.id for case, op in self.probes}
            grants = tuple(
                SyntheticPermission(
                    model,
                    op,
                    sha256(case.question.encode("utf-8")),
                    case.locale,
                    frozenset(map(passage_approval, self._matches[case.id])),
                )
                for case, op in self.probes
                if op is not None
            )
            self._assistance = SyntheticGeneralAssistance._pinned_study(
                registration,
                grants,
                lambda question, op: self.ledger.reserve(by_question.get((question, op), "")),
            )
        self.gateway = self._assistance.gateway

    def case_choices(self) -> list[dict[str, str]]:
        return [
            {"id": case.id, "question": case.question, "locale": case.locale, "style": case.style}
            for case, op in self.probes
            if op == Operation.EXPLAIN_GENERAL
        ]

    async def run(self, case_id: str, *, only: Operation | None = None) -> CaseResult:
        case, operation = self._cases[case_id]
        if only is not None and operation != only:
            raise ValueError("Probe operation does not match the fixture")
        started = monotonic()
        matches = self._matches[case_id]
        baseline = await _ground(case.question, case.locale, matches)
        trace: list[HostedAttempt] = []
        target = case.target
        exact = _target(case.question) == target if target else None
        recovered = None
        chosen = None
        answer = baseline
        if operation == Operation.EXTRACT_INTENT:
            proposal = await self._assistance.recover(
                case.question,
                case.locale,
                trace=trace,
                expected_span=case.span,
            )
            recovered = proposal == target if trace else None
        elif operation == Operation.EXPLAIN_GENERAL and target and exact:
            selected = await self._assistance.choose(
                case.question,
                case.locale,
                target,
                matches,
                trace=trace,
            )
            if selected is not None and self.ledger.active():
                rendered = await _ground(case.question, case.locale, (selected,))
                if (
                    rendered.citation_id == selected.citation_id
                    and rendered.passage == selected.content
                    and self.ledger.active()
                ):
                    answer, chosen = rendered, selected
        if any(attempt.outcome in _HALT for attempt in trace):
            self.ledger.halt()
        preferred = matches[case.preferred - 1].citation_id if case.preferred else None
        decision = (
            "blocked_input"
            if operation is None
            else "grounded"
            if chosen
            else "intent_verified"
            if recovered
            else "not_dispatched"
            if not trace
            else "model_abstained"
            if trace[-1].outcome == "accepted"
            else trace[-1].outcome
        )
        return CaseResult(
            case.id,
            "model_assisted"
            if chosen
            else "fallback"
            if trace and baseline.passage
            else "deterministic"
            if baseline.passage
            else "abstained",
            baseline,
            answer,
            exact,
            recovered,
            baseline.citation_id == preferred if baseline.passage else None,
            answer.citation_id == preferred if chosen else None,
            not bool(answer.passage) if operation is None else None,
            decision,
            tuple(trace),
            round((monotonic() - started) * 1000),
        )
