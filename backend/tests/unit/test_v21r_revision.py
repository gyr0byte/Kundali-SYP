"""Development-only checks. Never load the prospective confirmation questions."""

import pytest
from pydantic import ValidationError

from app.ai.tool_scope import Operation, operation
from tests.v21_packets import schema
from tests.v21r_cases import KEYS
from tests.v21r_revision import Goal, Proposal, analytical, compare, compile_shadow


def plan(action: str, terms: str, **changes: str) -> Proposal:
    fields = dict(
        goal=action,
        terms=tuple(terms.split()),
        scope="own",
        time="unspecified",
        body="unspecified",
        depth="unspecified",
    )
    return Proposal(goals=(Goal.model_validate(fields | changes),))


def test_presentation() -> None:
    base = plan("overview", "career")
    brief = plan("overview", "career", depth="brief")
    detailed = plan("overview", "career", depth="detailed")
    assert compare(brief, base) == dict(
        structural=False,
        analytical_match=True,
        inferred_depth=True,
        explicit_depth_preserved=True,
        request_fidelity=True,
    )
    assert compile_shadow(base) == compile_shadow(brief) == compile_shadow(detailed)
    for proposed in (brief, base):
        assert not compare(proposed, detailed)["request_fidelity"]
    assert not compare(detailed, brief)["explicit_depth_preserved"]
    assert not compare(plan("overview", "relationships", depth="brief"), base)["request_fidelity"]
    assert compile_shadow(Proposal(goals=brief.goals + detailed.goals)).status == "invalid"


@pytest.mark.parametrize(("time", "status"), [("current", "clarify"), ("future", "unavailable")])
def test_temporal_career(time: str, status: str) -> None:
    base = plan("overview", "career")
    birth = plan("overview", "career", time="birth")
    timed = plan("overview", "career", time=time)
    assert analytical(base) == analytical(birth)
    assert compile_shadow(birth) == KEYS["14-MX"].expected
    assert not compare(timed, birth)["analytical_match"]
    assert compile_shadow(timed).status == status
    for qualifier in ("transit", "dasha", "mahadasha", "antardasha", "pratyantardasha"):
        dynamic = plan("overview", "career " + qualifier, time=time)
        assert compile_shadow(dynamic).status == "unavailable"
        assert not compare(dynamic, base)["request_fidelity"]


@pytest.mark.parametrize(
    ("term", "level"), [("mahadasha", "MD"), ("antardasha", "AD"), ("pratyantardasha", "PD")]
)
@pytest.mark.parametrize(
    ("action", "tool"), [("active", "get_active_dasha"), ("end", "get_dasha_timeline")]
)
def test_period(action: str, tool: str, term: str, level: str) -> None:
    single = plan(action, term, time="current")
    for terms in ("dasha " + term, term + " dasha", term):
        qualified = plan(action, terms)
        assert analytical(qualified) == analytical(single)
        assert compile_shadow(qualified).steps == (operation(tool, level=level),)
    for time in ("birth", "future"):
        assert compile_shadow(plan(action, term, time=time)).status == "unavailable"
    assert compile_shadow(plan(action, "dasha")).status == "clarify"
    assert compile_shadow(plan(action, term, scope="general")).status == "invalid"


def test_multiple_and_ambiguous() -> None:
    multi = plan("end", "pratyantardasha mahadasha antardasha")
    steps = compile_shadow(multi).steps
    assert [s.level for s in steps if isinstance(s, Operation)] == ["PD", "MD", "AD"]
    assert not compare(multi, plan("end", "antardasha"))["analytical_match"]
    assert compile_shadow(plan("end", "dasha dasha")).status == "invalid"
    assert compile_shadow(plan("end", "career antardasha")).status == "invalid"
    extra = plan("active", "mahadasha")
    assert compile_shadow(Proposal(goals=multi.goals + extra.goals)).status == "unavailable"
    ambiguous = plan("read", "sign", body="prior")
    assert compile_shadow(ambiguous, ("Moon", "Mars")).status == "clarify"
    for scope, status in (("general", "invalid"), ("other", "forbidden")):
        bad = plan("end", "antardasha", scope=scope)
        blocked = compile_shadow(Proposal(goals=extra.goals + bad.goals))
        assert blocked.status == status and not blocked.steps


@pytest.mark.parametrize("name", KEYS)
def test_existing_development_operations(name: str) -> None:
    key = KEYS[name]
    converted = Proposal.model_validate_json(key.plan.model_dump_json())
    assert compile_shadow(converted, key.focus) == key.expected


def test_closed_contract() -> None:
    spec = schema(Proposal)["properties"]["goals"]["items"]
    assert not spec["additionalProperties"] and len(spec["required"]) == 6
    assert set(spec["properties"]["terms"]["items"]["enum"]) >= {
        "mahadasha",
        "pratyantardasha",
        "transit",
    }
    with pytest.raises(ValidationError):
        plan("active", "dasha", authorization="allow")
    with pytest.raises(ValidationError):
        plan("overview", "career", time="tomorrow")
