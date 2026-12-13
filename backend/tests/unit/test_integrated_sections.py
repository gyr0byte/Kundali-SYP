"""Hermetic section qualification. No saved generation, network, or database."""

import json
from datetime import timedelta
from types import SimpleNamespace
from typing import Any
from unittest.mock import Mock
from uuid import uuid4

import pytest
from langchain_core.messages import AIMessage
from langsmith import tracing_context

from app.ai.chart_tools import ToolSelectionModel
from app.ai.conversation_context import references
from app.ai.personalized import Proof, Unit
from app.ai.personalized_study import release
from app.ai.reading_model import personalized
from app.ai.reading_semantics import PLACEMENTS, PROPOSITIONS, supported
from app.api.schemas.chat import ChatRequest, MultipartChatResponse, PersonalizedResponse
from app.core.clock import FrozenClock
from app.core.config import Settings
from app.knowledge.provenance import sha256
from app.services.conversation_history import seal_turn
from app.services.section_qualification import bind_sections
from app.services.tool_chat import TurnContext, respond_with_tools
from tests.unit.test_chart_tools import MEANING, model
from tests.unit.test_grounding import AT
from tests.unit.test_overview import chart as chart
from tests.unit.test_overview import reading as reading
from tests.unit.test_overview import run as run
from tests.unit.test_overview import synthetic as synthetic
from tests.unit.test_overview import thread as thread


@pytest.mark.parametrize("lang", ["en", "ne"])
@pytest.mark.parametrize(
    "scenario",
    ["overview", "context", "withdraw", "approval", "chart", "partial", "clock", "approximate"],
)
def test_sections(
    reading: SimpleNamespace, test_settings: Settings, lang: str, scenario: str
) -> None:
    s = reading
    s.lang = lang
    if scenario == "approximate":
        s.snapshot.time_certainty = "approximate"
        for key, match in s.matches.items():
            s.matches[key] = match.model_copy(update={"conditional": True})
    previous = scenario == "context"
    question = "Birth chart overview" if lang == "en" else "मेरो जन्म कुण्डलीको सारांश"
    if previous:
        s.ask(question, lang)
        question = "Explain the second part"
    req = ChatRequest.model_validate(
        dict(
            language=lang,
            question=question,
            snapshot_id=s.snapshot.snapshot_id,
            context_token=s.token,
        )
    )
    clock = FrozenClock(AT)
    seen = []

    def propose(query: str, schemas: list[dict[str, Any]]) -> AIMessage:
        seen.append(query)
        # Reverse the permitted order so baseline substitution is observable.
        calls = MEANING[1:] if previous else MEANING[::-1]
        return model(calls).dispatch(query, schemas)

    def resolve() -> Any:
        turn = TurnContext()
        turn.restore(req, s.session, s.owner, test_settings, clock)
        proofs: dict[str, Proof] = {}
        result = respond_with_tools(
            Mock(),
            req,
            owner_id=s.owner,
            settings=test_settings,
            clock=clock,
            turn=turn,
            offline_model=ToolSelectionModel(dispatch=propose),
            proofs=proofs,
        )
        assert type(result) is MultipartChatResponse
        assert turn.inherited == previous
        return result, bind_sections(req, result, proofs, turn.stamps, s.owner)

    result, original = resolve()
    if scenario == "approximate":
        assert result.overview and original is None and not s.calls
        return
    assert original and len(seen) == 1
    if previous:
        assert json.loads(seen[0])["resolved"] == [MEANING[1][1]]
        assert not result.overview
    else:
        assert result.overview and len(result.parts) == 2
    plan = original.plan
    assert plan.units["k1"].citation == s.matches["15-" + lang].citation_id
    assert len(plan.units) == (1 if previous else 2)
    assert question.encode() not in plan.payload and str(s.owner).encode() not in plan.payload
    if scenario == "partial":
        s.action = "synthesis"
    with tracing_context(enabled=False):
        draft = personalized(s.mock_gateway, plan.payload, lambda: True, [], [])
    assert len(s.calls) == 1
    if scenario == "withdraw":
        s.active = False
    if scenario == "approval":
        key = "15-" + lang
        s.matches[key] = s.matches[key].model_copy(update={"display_approval_id": uuid4()})
    if scenario == "chart":
        s.stamp.ciphertext_sha256 = b"z" * 32
    if scenario == "clock":
        clock = FrozenClock(AT + timedelta(minutes=1))
    fresh_result, fresh = resolve()
    checked = original.assess(draft, fresh)
    if scenario in ("withdraw", "approval", "chart", "clock"):
        assert not checked and fresh != original
        return
    assert len(checked) == (1 if previous or scenario == "partial" else 2)
    assert checked[0].part_id == "part-1"
    assert checked == release(plan, draft)
    assert "clever" not in str(checked) and fresh_result == result
    assert references(result) and "clever" not in str(references(result))
    if previous:
        generated = PersonalizedResponse(
            **dict(result), generation="personalized", explanations=checked
        )
        assert not references(generated)
        with pytest.raises(ValueError, match="deterministic"):
            seal_turn(Mock(), Mock(), Mock(), question, generated, {}, test_settings.ENCRYPTION_KEY)


@pytest.mark.parametrize("lang", ["en", "ne"])
def test_bound_conditions(synthetic: SimpleNamespace, lang: str) -> None:
    """Mutate accepted controls, so an unrelated grammar mismatch cannot mask a defect."""
    matches = synthetic.matches
    ne = lang == "ne"
    moon = matches["aries-" + lang]
    placement = PLACEMENTS[sha256(moon.content.encode())]
    assert placement.binds(lang, moon.applicability)
    assert not placement.binds("en" if ne else "ne", moon.applicability)
    assert not placement.binds(lang, matches["sign-" + lang].applicability)
    edits = [
        ("17", "पहिलो" if ne else "opening", "हालको" if ne else "active"),
        ("17", "सात" if ne else "seven", "आठ" if ne else "eight"),
        ("period", "6", "7"),
        (
            "period",
            "पूरा अवधि" if ne else "full Sun period",
            "बाँकी अवधि" if ne else "remaining period",
        ),
        ("15", "चन्द्रबलको" if ne else "lunar strength", "सूर्यबलको" if ne else "solar strength"),
        ("house", " र भावेश" if ne else " and lord", ""),
        ("house", " र अस्तता" if ne else " and combustion", ""),
        ("aries", " र राशिस्वामी" if ne else " and sign lord", ""),
        ("aries", "ग्रह, " if ne else "planet, ", ""),
        ("dignity", "27°", "26°"),
    ]
    for key, before, after in edits:
        m = matches[key + "-" + lang]
        digest = sha256(m.content.encode())
        unit = Unit("part-1", m.citation_id, m.display_approval_id, digest, m.scope, "", "")
        prop = PROPOSITIONS[digest]
        text = prop.attributed_relation + " " + prop.qualification
        assert before in text and supported(unit, text)
        assert not supported(unit, text.replace(before, after))
