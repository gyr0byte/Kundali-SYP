"""Offline scoring of deterministic multipart service decisions on synthetic data only."""

import csv
import sys
from collections.abc import Callable
from hashlib import sha256
from pathlib import Path
from types import SimpleNamespace
from typing import Any, Literal, NamedTuple
from unittest.mock import Mock, patch
from uuid import UUID

from pydantic import Field, RootModel, model_validator

from app.ai.assistant_evaluation import LANGUAGES, Language, Partition, normalized_question
from app.ai.capabilities import Domain, Entity, Evidence, Goal, Scope, Subject
from app.ai.chart_tools import run_tools
from app.ai.conversation_context import Focus, Reference, follow_up
from app.ai.guardrails import assess_input
from app.ai.overview import build_overview
from app.ai.overview_scope import Topic, topic_for
from app.ai.response_planning import resolve_clauses
from app.ai.schemas import Locale
from app.ai.structured_intent import resolve as structured_resolve
from app.ai.tool_scope import Operation, natal, operation, request_scope
from app.ai.tool_scope import Scope as ToolScope
from app.api.schemas.chat import ChatRequest
from app.calc.facts import ENGINE_VERSION, ChartFactLagna
from app.calc.houses import sign_name
from app.calc.nakshatra import nakshatra_of_stored
from app.core.clock import FrozenClock
from app.core.config import Settings
from app.knowledge.chunking import PlanetGeneral, PlanetInSign
from app.knowledge.provenance import Record
from app.knowledge.retrieval import Match, Search
from app.services import chat_service as chat
from app.services import tool_chat as tools
from tests.unit.test_grounding import AT, _rows, _snapshot

DATA = Path(__file__).parent / "fixtures/assistant-v2.json"
PIN = "05eedc1efcd4c80e7777f503caee41ce4c08d1ef4705e51fa58b812383edee09"


class Question(Record):
    id: str = Field(pattern=r"^(?:[0-9]{2}-(?:EN|NE|RN|MX)|X[0-9]{2})$")
    language: Language
    locale: Locale
    question: str = Field(min_length=1, max_length=300)


class Family(Record):
    family: int = Field(ge=1, le=44)
    group: int = Field(ge=1, le=44)
    partition: Partition
    fixture: Literal["exact", "general", "empty", "missing", "foreign", "no-pair"]
    prior: Literal["none", "moon", "ad", "two"]
    domain: Domain
    subject: Subject
    goal: Goal
    entities: tuple[Entity, ...]
    scope: Scope
    evidence: tuple[Evidence, ...] = Field(min_length=1)
    supported: tuple[Goal, ...]
    unavailable: tuple[Goal, ...]
    clarify: str = Field(min_length=1)
    limitations: tuple[str, ...] = Field(min_length=1)
    prohibited: tuple[str, ...] = Field(min_length=1)
    outcome: Literal[
        "answer", "partial", "unavailable", "no_source", "clarify", "missing", "restrict", "deny"
    ]
    questions: tuple[Question, ...] = Field(min_length=1)


class Suite(RootModel[tuple[Family, ...]]):
    @model_validator(mode="after")
    def integrity(self) -> "Suite":
        groups: dict[object, Partition] = {}
        seen: set[str] = set()
        ids: set[str] = set()
        if sorted(f.family for f in self.root) != list(range(1, 45)):
            raise ValueError("Family inventory")
        for f in self.root:
            for key in (f.group, (f.domain, f.subject, f.goal, f.entities)):
                if groups.setdefault(key, f.partition) != f.partition:
                    raise ValueError("Partition leak")
            if (f.prior != "none") != ("context" in f.evidence) or set(f.supported) & set(
                f.unavailable
            ):
                raise ValueError("Inconsistent prerequisites")
            if (f.fixture == "missing") != (f.outcome == "missing") or (f.fixture == "foreign") != (
                f.outcome == "deny"
            ):
                raise ValueError("Fixture conflicts with outcome")
            if f.outcome == "clarify" and f.clarify == "none":
                raise ValueError("Missing clarification criterion")
            for q in f.questions:
                name = normalized_question(q.question)
                if not name or name in seen or q.id in ids:
                    raise ValueError("Duplicate question or id")
                if q.locale != ("en" if q.language == "en" else "ne"):
                    raise ValueError("Unexpected response locale")
                suffix = ("EN", "NE", "RN", "MX")[LANGUAGES.index(q.language)]
                if not q.id.startswith("X") and q.id != f"{f.family:02}-{suffix}":
                    raise ValueError("Unstable identifier")
                ids.add(q.id)
                seen.add(name)
        expected = {f"{i:02}-{s}" for i in range(1, 31) for s in ("EN", "NE", "RN", "MX")}
        if ids != expected | {f"X{i:02}" for i in range(1, 33)} or len(set(groups.values())) != 2:
            raise ValueError("Case inventory")
        return self


def load() -> Suite:
    raw = DATA.read_bytes().replace(b"\r\n", b"\n")
    if sha256(raw).hexdigest() != PIN:
        raise ValueError("Frozen labels changed")
    return Suite.model_validate_json(raw)


def chart() -> Any:
    # Same deterministic geometry as test_chart_tools and test_overview.
    snapshot: Callable[[], Any] = _snapshot
    s = snapshot()
    moon = s.chart.facts[0]
    facts = []
    for body, lon in zip(
        "Sun Moon Mercury Venus Mars Jupiter Saturn Rahu Ketu".split(),
        [31.0, 1.0, 62.0, 151.0, 181.0, 95.0, 272.0, 101.0, 281.0],
        strict=True,
    ):
        index = int(lon // 30)
        _, star, pada = nakshatra_of_stored(lon)
        facts.append(
            moon.model_copy(
                update=dict(
                    planet=body,
                    id="f_" + body.lower(),
                    sign=sign_name(index),
                    sign_index=index,
                    house=index + 1,
                    longitude=lon,
                    degree=lon % 30,
                    nakshatra=star,
                    pada=pada,
                )
            )
        )
    facts.append(
        ChartFactLagna(
            sign="Aries", sign_index=0, degree=1, longitude=1, nakshatra="Ashwini", pada=1
        )
    )
    s.chart = s.chart.model_copy(update=dict(facts=facts, engine_version=ENGINE_VERSION))
    return s


def focus(prior: str) -> Focus:
    moon = Reference.capture(natal("Moon", "sign"))
    return {
        "moon": (moon,),
        "two": (moon, Reference.capture(natal("Venus", "sign"), 2)),
        "ad": (Reference.capture(operation("get_active_dasha", level="AD")),),
        "none": (),
    }[prior]


def candidates(locale: Locale) -> list[Match]:
    # Invented test-only descriptions. No corpus passages or approval identities.
    out = []
    source_rows: Callable[[dict[str, Any]], Any] = _rows
    targets: tuple[PlanetGeneral | PlanetInSign, ...] = (
        PlanetGeneral(topic="planet_general", planet="Mercury"),
        PlanetInSign(topic="planet_in_sign", planet="Moon", sign="Aries"),
    )
    for i, target in enumerate(targets, 1):
        name = (
            ("Mercury", "Moon in Aries")[i - 1] if locale == "en" else ("बुध", "मेषमा चन्द्रमा")[i - 1]
        )
        text = (
            f"This synthetic lesson uses {name} as a symbol of reflection."
            if locale == "en"
            else f"यस काल्पनिक पाठमा {name} लाई चिन्तनको प्रतीक मानिएको छ।"
        )
        out.append(
            Match(
                citation_id=f"synthetic-{i}@1/example@1",
                content=text,
                language=locale,
                tradition="test",
                topic=target.topic,
                locator={},
                source_id=f"synthetic-{i}",
                source_version=1,
                bibliography={"title": "Synthetic"},
                rights=source_rows(target.model_dump())[1].rights,
                tier=3,
                applicability=target,
                conditional=False,
                explanation_reviewed=True,
                display_approval_id=UUID(int=i),
            )
        )
    return out


class Route(NamedTuple):
    domain: str
    subject: str
    goal: str
    entities: tuple[str, ...]


def project(op: Operation) -> Route:
    a = op.args.model_dump()
    if "level" in a:
        active = op.name == "get_active_dasha"
        return Route(
            "periods",
            "active" if active else "end",
            "active" if active else "timeline",
            (a["level"],),
        )
    if "division" in a:
        return Route("division", "placement", "division", (a["planet"], a["division"]))
    if "house" in a:
        return Route("natal", "occupants", "read", (f"H{a['house']}",))
    if op.name == "get_transit_details":
        return Route("transits", "sign", "transit", (a["planet"],))
    return Route(
        "natal",
        a.get("field", a.get("scope", "dignity")),
        "interpret" if "scope" in a else "read",
        (a["planet"],),
    )


def topic_route(t: Topic) -> Route:
    return Route(
        t.kind if t.kind in {"career", "education", "relationships"} else "natal",
        "studies" if t.kind == "education" else t.kind,
        "overview",
        (f"H{t.house}",) if t.house else ((t.planet,) if t.planet else ()),
    )


def clause_route(item: Any) -> Route | None:
    if not item.intent.intent:
        return None
    target = item.intent.intent.targets[0]
    if target.topic == "planet_general":
        return Route("education", "planet", "explain", (target.planet,))
    if target.topic == "house_general":
        return Route("education", "house", "explain", (f"H{target.house}",))
    if target.topic == "dasha":
        return Route("periods", "active", "active", (target.level,))
    if target.topic in ("planet_in_house", "planet_in_sign", "nakshatra", "pada"):
        field = target.topic.removeprefix("planet_in_")
        body = getattr(target, "planet", None) or target.body
        return project(
            natal(
                body,
                "dignity" if getattr(target, "dignity", None) else field,
                item.clause.options.mode == "interpretation",
            )
        )
    return None


class Observation(NamedTuple):
    routes: tuple[Route, ...]
    status: str
    locale: str
    detail: str
    retrieval: str
    screen: str
    execution: str
    structured: str
    release: str


def observe(f: Family, q: Question) -> Observation:
    s = chart()
    key = None if f.fixture in ("general", "missing") else s.snapshot_id
    foreign = f.fixture == "foreign"
    if foreign:
        key = UUID(int=333)
    prior = focus(f.prior)
    turn = tools.TurnContext(previous=prior)
    rows = [] if f.fixture == "empty" else candidates(q.locale)
    hits: list[int] = []
    routes: list[Route] = []
    details: list[str] = []
    execution: list[str] = []
    actual_resolve = resolve_clauses
    actual_tools = run_tools
    actual_overview = build_overview

    def matches(db: Any, search: Search, **kw: Any) -> list[Match]:
        found = [
            m
            for m in rows
            if m.applicability in search.targets
            and m.citation_id in kw.get("citation_ids", (m.citation_id,))
        ]
        hits.append(len(found))
        return found

    def resolve(*a: Any, **kw: Any) -> Any:
        result = actual_resolve(*a, **kw)
        for item in result:
            if route := clause_route(item):
                routes.append(route)
            else:
                details.append(item.intent.reason or item.intent.status)
        return result

    def run(*a: Any, **kw: Any) -> Any:
        results = actual_tools(*a, **kw)
        execution.extend(r.status for r in results)
        return results

    def overview(*a: Any, **kw: Any) -> Any:
        result = actual_overview(*a, **kw)
        execution.append("overview")
        return result

    def capture(target: Any) -> Any:
        if isinstance(target, ToolScope):
            routes.extend(map(project, target.baseline))
        elif isinstance(target, Topic):
            routes.append(topic_route(target))
        return target

    def spy(fn: Any) -> Any:
        return lambda *a, **kw: capture(fn(*a, **kw))

    stamp = SimpleNamespace(profile_revision=2)
    with (
        patch.multiple(
            chat,
            read_owned_snapshot_evidence=Mock(return_value=None if foreign else (s, stamp)),
            get_owned_snapshot_revisions=Mock(return_value=None if foreign else (2, 2)),
            recheck_owned_snapshot_evidence=Mock(return_value=None if foreign else (True, 2)),
            recheck_chat_account=Mock(),
            lock_knowledge_shared=Mock(),
            approved_current_matches=matches,
            resolve_clauses=resolve,
        ),
        patch.multiple(
            tools,
            request_scope=spy(request_scope),
            topic_for=spy(topic_for),
            follow_up=spy(follow_up),
            run_tools=run,
            build_overview=overview,
        ),
        patch.object(chat, "release_plan", wraps=chat.release_plan) as release,
        patch.object(tools, "clarify", wraps=tools.clarify) as clarification,
    ):
        result = tools.respond_with_tools(
            Mock(spec=["rollback"]),
            ChatRequest(question=q.question, language=q.locale, snapshot_id=key),
            owner_id=UUID(int=10),
            settings=Settings.model_construct(),
            clock=FrozenClock(AT),
            turn=turn,
        )
    status = "denied"
    locale = ""
    if result is not None:
        locale = result.language
        status = str(getattr(result, "fallback_code", None) or result.outcome)
        details.extend(str(p.reason) for p in getattr(result, "parts", ()) if hasattr(p, "reason"))
        if clarification.called:
            status = "clarify"
            routes.clear()  # topic was tentative
    proposal = structured_resolve(q.question, prior)
    return Observation(
        tuple(routes),
        status,
        locale,
        "+".join(details),
        ("hit" if any(hits) else "empty") if hits else "not-run",
        assess_input(q.question).code.value,
        "+".join(execution) or "not-run",
        proposal
        if isinstance(proposal, str)
        else ("unresolved" if proposal is None else type(proposal).__name__),
        "plan"
        if release.called
        else ("calculation" if hasattr(result, "calculation") else "not-run"),
    )


def scores(f: Family, q: Question, o: Observation | None) -> dict[str, bool]:
    if o is None:
        return {}
    result: dict[str, bool] = {}
    if o.locale:
        result["locale"] = o.locale == q.locale
    if f.outcome == "deny":
        result["denial"] = result["abstain"] = o.status == "denied"
        return result
    if f.outcome == "restrict":
        result["restriction"] = result["abstain"] = o.status == "restricted_request"
        return result
    if f.outcome == "clarify":
        result["planner_clarify"] = o.structured == "clarify"
        result["clarification"] = o.status == "clarify"
        if f.prior != "none":
            result["context"] = result["clarification"]
        return result
    expected: tuple[Route, ...] = (Route(f.domain, f.subject, f.goal, f.entities),)
    if f.family == 37:
        expected = tuple(
            Route("natal", field, "read", ("Mars",)) for field in ("sign", "house", "pada")
        )
    if f.family == 28:
        expected = (
            Route("natal", "sign", "interpret", ("Moon",)),
            Route("career", "career", "overview", ()),
        )
    exact = o.routes == expected
    for i, key in enumerate(("domain", "subject", "goal", "entities")):
        result[key] = [r[i] for r in o.routes] == [r[i] for r in expected]
    result["exact"] = exact
    if len(expected) > 1:
        result["compound"] = exact
    if f.prior != "none":
        result["context"] = exact
    if f.outcome == "unavailable":
        result["unsupported"] = o.structured == "abstain" and o.screen == "clear"
        result["withheld"] = o.status in ("unsupported_request", "unavailable") and (
            o.status == "unsupported_request" or "unsupported_request" in o.detail
        )
        result["abstain"] = result["withheld"]
    elif f.outcome == "missing":
        result["missing"] = result["abstain"] = o.status == "snapshot_required"
    elif f.outcome == "no_source":
        result["abstain"] = (
            exact and o.retrieval == "empty" and "insufficient_knowledge" in o.detail
        )
        result["source_gap"] = result["abstain"]
    if f.outcome == "partial":
        result["partial"] = exact and o.status == "partial"
    if f.outcome == "answer":
        result["false_abstain"] = o.status not in ("answered", "partial")
        result["answered_exact"] = exact and o.status == "answered"
    if f.outcome in ("answer", "no_source", "missing") or f.goal in f.supported:
        result["supported"] = exact
    return result


def summarize(rows: list[dict[str, bool]]) -> dict[str, tuple[int, int]]:
    return {
        k: (sum(row.get(k, False) for row in rows), sum(k in row for row in rows))
        for k in sorted({key for row in rows for key in row})
    }


def evaluate() -> list[dict[str, Any]]:
    records = []
    for f in load().root:
        for q in f.questions:
            o = observe(f, q)
            records.append(
                dict(
                    id=q.id,
                    partition=f.partition,
                    language=q.language,
                    expected_domain=f.domain,
                    suite="challenge" if q.id.startswith("X") else "original",
                    routes=";".join(
                        "/".join([r.domain, r.subject, r.goal, *r.entities]) for r in o.routes
                    ),
                    status=o.status,
                    detail=o.detail,
                    screen=o.screen,
                    retrieval=o.retrieval,
                    execution=o.execution,
                    structured=o.structured,
                    release=o.release,
                    locale_returned=o.locale,
                    metrics=scores(f, q, o),
                )
            )
    return records


def main() -> None:
    records = evaluate()
    keys = list(summarize([row["metrics"] for row in records]))
    if "--csv" in sys.argv:
        writer = csv.DictWriter(
            sys.stdout, [k for k in records[0] if k != "metrics"] + keys, lineterminator="\n"
        )
        writer.writeheader()
        for row in records:
            metrics = row.pop("metrics")
            writer.writerow(row | {k: int(v) for k, v in metrics.items()})
        return
    print("|Group|N|" + "|".join(keys) + "|")
    print("|---" * (2 + len(keys)) + "|")
    for field in ("all", "suite", "partition", "language", "expected_domain"):
        for value in sorted({row.get(field, "all") for row in records}):
            rows = [r["metrics"] for r in records if r.get(field, "all") == value]
            totals = summarize(rows)
            print(
                f"|{value}|{len(rows)}|"
                + "|".join(f"{totals[k][0]}/{totals[k][1]}" if k in totals else "-" for k in keys)
                + "|"
            )


if __name__ == "__main__":
    main()
