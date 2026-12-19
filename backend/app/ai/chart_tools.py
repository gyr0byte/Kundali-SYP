"""Request-local LangChain tools. Only status codes enter message content."""

import asyncio
import re
from collections.abc import Callable
from dataclasses import dataclass
from datetime import datetime
from typing import Any, Literal
from uuid import UUID

from langchain.chat_models import BaseChatModel
from langchain_core.messages import AIMessage, BaseMessage, HumanMessage, ToolCall, ToolMessage
from langchain_core.outputs import ChatGeneration, ChatResult
from langchain_core.tools import StructuredTool
from langchain_core.utils.function_calling import convert_to_openai_tool

from app.ai.intent import AuthorizedEvidence, question_options
from app.ai.response_planning import ResolvedClause, ScreenedClause, resolve_clauses
from app.ai.tool_scope import (
    LEVELS,
    PLANET_NE,
    REGISTRY,
    Body,
    House,
    Operation,
    Period,
    Scope,
    Varga,
    operation,
)
from app.ai.turn_graph import State, run_graph
from app.api.schemas.chart import ChartSnapshotResponse
from app.api.schemas.dasha import DashaResponse
from app.api.schemas.transit import TransitSettings
from app.calc.divisional import Division
from app.calc.houses import sign_name
from app.db.models.profile import TimeCertainty
from app.knowledge.conditions import ConditionStatus
from app.knowledge.retrieval import Match, Search, condition_status, matches_target
from app.services.divisional_service import derive_snapshot_division
from app.services.transit_service import run_transit_calculation, transit_positions


class ToolSelectionModel(BaseChatModel):
    """Transport and reservations belong to the injected qualification dispatcher."""

    dispatch: Callable[[str, list[dict[str, Any]]], AIMessage]
    cache: Literal[False] = False

    @property
    def _llm_type(self) -> str:
        return "kundali-offline-tool-selection"

    def _generate(
        self,
        messages: list[BaseMessage],
        stop: list[str] | None = None,
        run_manager: Any = None,
        **kwargs: Any,
    ) -> ChatResult:
        (question,) = messages
        if not isinstance(question, HumanMessage):
            raise ValueError("Expected one screened question")
        proposal = self.dispatch(question.text, kwargs["tools"])
        return ChatResult(generations=[ChatGeneration(message=proposal)])


Status = Literal[
    "verified",
    "approximate",
    "unavailable",
    "unsupported",
    "unknown_applicability",
    "contradiction",
    "failed",
    "stale",
]


@dataclass(frozen=True, repr=False)
class Result:
    snapshot_id: UUID
    revision: int
    engine: str
    settings: str
    operation: Operation
    status: Status
    clause: ResolvedClause | None = None
    candidates: tuple[Match, ...] = ()
    summary: tuple[str, str] | None = None
    instant: datetime | None = None
    method: str | None = None


@dataclass(frozen=True, repr=False)
class Context:
    snapshot: ChartSnapshotResponse
    evidence: AuthorizedEvidence
    dasha: DashaResponse | None
    now: datetime
    retrieve: Callable[[Search], tuple[Match, ...]]
    limit: int
    explain_period: bool = False
    explain_house: int | None = None
    show_remaining: bool = False

    def result(self, op: Operation, status: Status, **values: Any) -> Result:
        chart = self.snapshot.chart
        return Result(
            self.snapshot.snapshot_id,
            self.snapshot.profile_revision,
            chart.engine_version,
            chart.settings.model_dump_json(),
            op,
            status,
            **values,
        )

    def execute(self, op: Operation) -> Result:
        if not self.snapshot.is_current_profile_revision:
            return self.result(op, "stale")
        if not self.evidence.placements:
            return self.result(op, "unavailable")
        status: Status = (
            "approximate"
            if self.snapshot.time_certainty == TimeCertainty.APPROXIMATE
            else "verified"
        )
        question = op.clause()
        if isinstance(op.args, House) and op.args.house == self.explain_house:
            question = f"What is house {op.args.house}?"
        if question:
            if self.explain_period and op.name == "get_active_dasha" and op.level == "MD":
                question = "What does my current Mahadasha mean?"
            (item,) = resolve_clauses(
                (ScreenedClause(question, question_options(question)),),
                self.evidence,
                candidate_limit=self.limit,
            )
            matches: tuple[Match, ...] = ()
            if item.intent.status != "resolved":
                status = "unavailable"
            elif item.search:
                matches = self.retrieve(item.search)
                if any(
                    not m.explanation_reviewed
                    or not matches_target(m.applicability, item.search.targets[0])
                    or condition_status(m.applicability, item.search) != ConditionStatus.SATISFIED
                    for m in matches
                ):
                    return self.result(op, "contradiction")
                if len(matches) > self.limit:
                    raise ValueError("Candidate bound")
                if not matches:
                    status = "unknown_applicability"
            return self.result(
                op,
                status,
                clause=item,
                candidates=matches,
                instant=self.now if op.level else None,
                method=self.dasha.timeline_id if op.level and self.dasha else None,
            )
        args = op.args
        method = None
        instant = None
        if isinstance(args, House):
            facts = self.evidence.placements
            if len(facts) != 9 or any(f.house is None for f in facts):
                return self.result(op, "unavailable")
            names = ", ".join(f.planet for f in facts if f.house == args.house)
            summary = (
                f"House {args.house} contains {names or 'no planets or lunar nodes'}.",
                f"{args.house} औँ भावमा {names} छन्।" if names else f"{args.house} औँ भाव खाली छ।",
            )
            method = "whole_sign"
        elif isinstance(args, Varga):
            chart = derive_snapshot_division(self.snapshot, Division(args.division.lower()))
            position = next(p for p in chart.placements if p.body.value == args.planet.lower())
            if position.status == "unavailable":
                return self.result(op, "unsupported")
            if position.sign_index is None or len(position.possible_signs) != 1:
                return self.result(op, "unavailable")
            sign = sign_name(position.sign_index)
            summary = (
                f"In {args.division}, {args.planet} is in {sign}.",
                f"{args.division} मा {args.planet} {sign} राशिमा छ।",
            )
            method = chart.method
        elif isinstance(args, Period):
            if (
                not self.evidence.current_dasha_lookup
                or not self.dasha
                or not (periods := self.dasha.lookup.periods)
            ):
                return self.result(op, "unavailable")
            period = {
                "MD": periods.mahadasha,
                "AD": periods.antardasha,
                "PD": periods.pratyantardasha,
            }[args.level]
            start, end = period.start_utc.isoformat(), period.end_utc_exclusive.isoformat()
            label = {"MD": "महादशा", "AD": "अन्तर्दशा", "PD": "प्रत्यन्तर्दशा"}[args.level]
            summary = (
                f"The current {period.lord} {LEVELS[args.level]} starts at {start} "
                f"and ends at {end} (exclusive).",
                f"हालको {period.lord} {label} {start} मा सुरु भएर {end} मा सकिन्छ।",
            )
            if self.show_remaining:
                if not period.start_utc <= self.now < period.end_utc_exclusive:
                    return self.result(op, "unavailable")
                delta = period.end_utc_exclusive - self.now
                days, hours = delta.days, delta.seconds // 3600
                units = []
                nepali = []
                for value, unit, local in ((days, "day", "दिन"), (hours, "hour", "घण्टा")):
                    if value:
                        units.append(f"{value} {unit}" + ("s" if value != 1 else ""))
                        nepali.append(f"{value} {local}")
                left = "about " + " and ".join(units) if units else "less than an hour"
                baki = "करिब " + " ".join(nepali) if nepali else "एक घण्टाभन्दा कम समय"
                summary = (
                    f"Time remaining is {left}. {summary[0]}",
                    f"{baki} बाँकी छ। हालको {PLANET_NE[period.lord]} {label} "
                    f"{start} मा सुरु भएर {end} मा सकिन्छ।",
                )
            method = self.dasha.timeline_id
            instant = self.now
        elif isinstance(args, Body) and op.name == "get_transit_details":
            saved = self.snapshot.chart.settings
            settings = TransitSettings(ayanamsha=saved.ayanamsha, node_type=saved.node_type)
            sky = asyncio.run(
                run_transit_calculation(lambda: transit_positions(self.now, settings))
            )
            pos = next(p for p in sky.positions if p.body.value == args.planet.lower())
            sign = sign_name(pos.sign_index)
            summary = (
                f"{args.planet} is transiting {sign}.",
                f"{args.planet} अहिले {sign} राशिमा गोचर गर्दै छ।",
            )
            method = sky.engine_version
            instant = sky.at_utc
        else:
            return self.result(op, "unsupported")
        if max(map(len, summary)) > 400:
            raise ValueError("Summary bound")
        return self.result(op, status, summary=summary, instant=instant, method=method)


def registry(context: Context) -> dict[str, StructuredTool]:
    def build(name: str) -> StructuredTool:
        schema, description = REGISTRY[name]

        def invoke(**values: Any) -> tuple[str, Result]:
            op = operation(name, **values)
            try:
                result = context.execute(op)
            except Exception:
                result = context.result(op, "failed")
            return result.status, result

        return StructuredTool.from_function(
            invoke,
            name=name,
            description=description,
            args_schema=schema,
            response_format="content_and_artifact",
        )

    return {name: build(name) for name in REGISTRY}


def validate(message: AIMessage, scope: Scope) -> list[ToolCall]:
    calls = message.tool_calls
    if (
        message.content
        or message.invalid_tool_calls
        or not 1 <= len(calls) <= 3
        or len({c["id"] for c in calls}) != len(calls)
    ):
        raise ValueError("Invalid proposal")
    proposed = []
    for call in calls:
        if (
            not re.fullmatch("[a-zA-Z0-9_-]{1,48}", call["id"] or "")
            or call["name"] not in REGISTRY
            or len(call["args"]) > 2
        ):
            raise ValueError("Invalid call")
        proposed.append(operation(call["name"], **call["args"]))
    if not scope.permits(tuple(proposed)):
        raise ValueError("Outside requested scope")
    return calls


def run_tools(
    context: Context,
    question: str,
    scope: Scope,
    *,
    offline_model: ToolSelectionModel | None = None,
    selected: AIMessage | None = None,
    trace: list[ToolMessage] | None = None,
) -> tuple[Result, ...]:
    """One proposal, atomic validation, one execution per call. No model sees results."""
    tools = registry(context)
    calls: list[ToolCall] = []
    messages: list[ToolMessage] = []
    results: list[Result] = []

    def prepare(_: State) -> State:
        return {"eligible": scope.permits(scope.baseline)}

    def propose(_: State) -> State:
        if selected is not None:
            calls.extend(validate(selected, scope))
            return {"decision": "validate"}
        # No arbitrary model or provider can be injected into this offline seam.
        if type(offline_model) is ToolSelectionModel:
            try:
                bound = offline_model.bind(
                    tools=[convert_to_openai_tool(t, strict=True) for t in tools.values()]
                )
                proposal = bound.invoke([HumanMessage(content=question)], config={"callbacks": []})
                if isinstance(proposal, AIMessage):
                    calls.extend(validate(proposal, scope))
            except Exception:
                pass  # An invalid proposal never runs, even in part.
        if not calls:
            calls.extend(
                ToolCall(name=op.name, args=op.args.model_dump(), id=f"local-{i}", type="tool_call")
                for i, op in enumerate(scope.baseline)
            )
        return {"decision": "validate"}

    def execute(_: State) -> State:
        for call in calls:
            message = tools[call["name"]].invoke(call, config={"callbacks": []})
            if not isinstance(message, ToolMessage) or message.tool_call_id != call["id"]:
                raise ValueError("Unbound tool response")
            messages.append(message)
        return {"decision": "release"}

    def collect(_: State) -> State:
        if len(messages) != len(calls):
            raise ValueError("Incomplete turn")
        for call, message in zip(calls, messages, strict=True):
            result = message.artifact
            if (
                not isinstance(result, Result)
                or result.snapshot_id != context.snapshot.snapshot_id
                or result.revision != context.snapshot.profile_revision
                or result.engine != context.snapshot.chart.engine_version
                or result.settings != context.snapshot.chart.settings.model_dump_json()
                or result.operation != operation(call["name"], **call["args"])
            ):
                raise ValueError("Unbound result")
            results.append(result)
        if trace is not None:
            trace.extend(messages)
        return {}

    run_graph(prepare, propose, execute, collect, lambda _: {})
    return tuple(results)
