"""Colour lessons are tested with synthetic passages only."""

import asyncio
from unittest.mock import Mock

import pytest
from sqlalchemy.orm import Session

from app.ai.intent import AuthorizedEvidence, colour_planet, general_question, resolve_intent
from app.ai.rendering import FallbackCode, passage_approval
from app.ai.response_planning import (
    PlannedClaim,
    UnavailablePart,
    plan_response,
    resolve_clauses,
    screen_question,
)
from app.ai.schemas import Locale
from app.api.schemas.chat import SupportedChatPart
from app.knowledge.chunking import PlanetGeneral
from app.knowledge.evidence_purpose import explains_rule, explanation_reference
from app.services.chat_service import _release_part, _retrieve_approved
from tests.unit.test_interpretation_conditions import fixture_row

GENERAL = {"topic": "planet_general", "planet": "Mercury"}
COLOUR = {**GENERAL, "association": "colour"}


@pytest.mark.parametrize(
    "q",
    [
        "What colour is traditionally associated with Mercury?",
        "Which color represents Mercury?",
        "What is Mercury’s colour?",
        "बुधको परम्परागत रङ के हो?",
        "बुधसँग कुन रंग जोडिएको छ?",
        "Budh ko rang ke ho?",
        "Mercury को रङ के हो?",
        "बुध ko color kun ho?",
    ],
)
def test_question(q: str) -> None:
    result = resolve_intent(q)
    assert result.scope == "general" and result.intent
    assert result.intent.targets[0].model_dump() == COLOUR
    assert resolve_intent(general_question(PlanetGeneral.model_validate(COLOUR))) == result


@pytest.mark.parametrize(
    "q",
    [
        "my Mercury colour",
        "What is my lucky color?",
        "मेरो शुभ रङ के हो?",
        "mero lucky rang ke ho",
        "What colour is associated with Mercury for wealth?",
        "Mercury and Venus colour",
        "Mercury house colour",
        "Mercury colour tomorrow",
    ],
)
def test_no_personal_assignment(q: str) -> None:
    assert colour_planet(q) is None
    assert not resolve_intent(q).intent


@pytest.mark.parametrize("language", ["en", "ne"])
@pytest.mark.parametrize("specialized", [True, False])
def test_isolated_release(language: Locale, specialized: bool) -> None:
    q = "What is Mercury’s colour?" if specialized else "What does Mercury represent?"
    target = COLOUR if specialized else GENERAL
    rule = PlanetGeneral.model_validate(target)
    other = PlanetGeneral.model_validate(GENERAL if specialized else COLOUR)
    assert rule.model_dump() == target
    assert not explains_rule(rule, explanation_reference(other, "fixture"))
    clauses = screen_question(q)
    assert isinstance(clauses, tuple)
    (resolved,) = resolve_clauses(clauses, AuthorizedEvidence(), candidate_limit=5)
    search = resolved.search
    assert search and search.targets == (rule,) and not search.placements
    db = Mock(spec=Session)
    selected = fixture_row(target, language, 1)
    neighbour = fixture_row(other.model_dump(), language, 2)
    db.execute.return_value = [neighbour]
    assert not _retrieve_approved(db, search)
    db.execute.return_value = [neighbour, selected]
    pool = _retrieve_approved(db, search)
    assert len(pool) == 1
    plan = asyncio.run(
        plan_response(q, language, matches=pool, approvals=frozenset(map(passage_approval, pool)))
    )
    (part,) = plan.parts
    assert isinstance(part, PlannedClaim)
    db.execute.return_value = [selected]
    released = _release_part(db, part, "part-1", None, language)
    assert isinstance(released, SupportedChatPart)
    assert released.citation and released.citation.applicability == rule
    assert released.approved_passage == selected[0].content
    assert released.snapshot is None
    selected[2].status = "revoked"
    assert _release_part(db, part, "part-1", None, language) == FallbackCode.INSUFFICIENT_KNOWLEDGE
    (missing,) = asyncio.run(plan_response(q, language, matches=pool)).parts
    assert (
        isinstance(missing, UnavailablePart)
        and missing.reason == FallbackCode.INSUFFICIENT_KNOWLEDGE
    )
