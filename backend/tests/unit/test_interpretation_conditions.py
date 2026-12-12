"""Developer-authored Phase 2 controls. All rows are synthetic and disconnected."""

import asyncio
from collections.abc import Mapping
from datetime import UTC, datetime
from unittest.mock import Mock
from uuid import UUID

import pytest
from pydantic import TypeAdapter, ValidationError
from sqlalchemy.orm import Session

from app.ai.intent import intent_search, project_authorized_evidence, resolve_intent
from app.ai.rendering import FallbackCode, passage_approval
from app.ai.response_planning import PlannedClaim, UnavailablePart, plan_response
from app.ai.schemas import Interpretation, Locale
from app.api.schemas.chart import ChartSnapshotResponse
from app.api.schemas.chat import ChatSnapshotContext, SupportedChatPart
from app.calc.facts import (
    ENGINE_VERSION,
    ChartFactPlacement,
    ChartFacts,
    ChartMetadata,
    ChartSettings,
)
from app.calc.nakshatra import nakshatra_of_stored
from app.db.models.knowledge import KnowledgeChunk, KnowledgeDisplayApproval, KnowledgeSource
from app.db.models.profile import TimeCertainty
from app.knowledge.chunking import Applicability
from app.knowledge.conditions import ConditionStatus
from app.knowledge.evidence_purpose import explains_rule, explanation_reference
from app.knowledge.provenance import canonical_bytes, sha256
from app.knowledge.retrieval import (
    Search,
    applicability_condition,
    condition_status,
    match_candidate,
)
from app.services.chat_service import _release_part, _retrieve_approved
from tests.knowledge_fixtures import payload

RULE: TypeAdapter[Applicability] = TypeAdapter(Applicability)
Target = Mapping[str, object]
SIGN = {"topic": "planet_in_sign", "planet": "Mercury", "sign": "Virgo"}
DIGNITY = {**SIGN, "dignity": "exalted"}
STAR = {"topic": "nakshatra", "body": "Moon", "nakshatra": "Rohini"}
HOUSE = {"topic": "planet_in_house", "planet": "Mercury", "house": 9}


def chart(
    degree: float = 15.0, certainty: TimeCertainty = TimeCertainty.EXACT
) -> ChartSnapshotResponse:
    moon = ChartFactPlacement(
        id="f_moon",
        planet="Moon",
        sign="Taurus",
        sign_index=1,
        degree=16.0,
        longitude=46.0,
        house=5,
        nakshatra="Rohini",
        pada=2,
        retrograde=False,
        speed=12.0,
    )
    lon = round(150 + degree, 6)
    _, star, pada = nakshatra_of_stored(lon)
    mercury = moon.model_copy(
        update={
            "id": "f_mercury",
            "planet": "Mercury",
            "sign": "Virgo",
            "sign_index": 5,
            "degree": degree,
            "longitude": lon,
            "house": 9,
            "nakshatra": star,
            "pada": pada,
        }
    )
    return ChartSnapshotResponse.model_construct(
        snapshot_id=UUID(int=901),
        schema_version=1,
        time_certainty=certainty,
        chart=ChartFacts(
            chart_id="synthetic-conditions",
            settings=ChartSettings(),
            engine_version=ENGINE_VERSION,
            facts=[moon, mercury],
            metadata=ChartMetadata(
                ephemeris_source="swieph",
                julian_day=2451545.0,
                utc_offset_hours=0,
                datetime_utc_iso="2000-01-01T12:00:00Z",
            ),
        ),
    )


@pytest.mark.parametrize(
    "old,qualified", [(SIGN, DIGNITY), (STAR, {**STAR, "lunar_strength": "strong"})]
)
def test_legacy_approval_excludes_new_qualifiers(old: Target, qualified: Target) -> None:
    rule = RULE.validate_python(old)
    assert rule.model_dump() == old
    reference = explanation_reference(rule, "synthetic")
    assert sha256(canonical_bytes(old)) in reference
    assert not explains_rule(RULE.validate_python(qualified), reference)
    with pytest.raises(ValidationError):
        RULE.validate_python({**old, "requires": "custom expression"})


@pytest.mark.parametrize(
    "degree,expected", [(15.0, "exalted"), (15.000001, "moolatrikona"), (20.0, "own_sign")]
)
def test_dignity_depends_on_verified_subdivision(degree: float, expected: str) -> None:
    snapshot = chart(degree)
    evidence = project_authorized_evidence(snapshot)
    sign = resolve_intent("What does my Mercury in Virgo mean?", evidence)
    assert sign.intent and sign.intent.targets[0].model_dump() == SIGN
    for question in ("What is my Mercury dignity?", "मेरो बुधको राशि स्थिति के हो?"):
        resolved = resolve_intent(question, evidence)
        assert resolved.intent and resolved.intent.targets[0].model_dump() == {
            **SIGN,
            "dignity": expected,
        }
        search = intent_search(resolved.intent, evidence, query="Mercury")
        assert match_candidate(*fixture_row(SIGN)[:2], search) is None
        assert match_candidate(*fixture_row({**SIGN, "dignity": expected})[:2], search) is not None
    assert isinstance(snapshot.chart.facts[1], ChartFactPlacement)
    snapshot.chart.facts[1].degree = 12.0
    assert (
        resolve_intent("What is my Mercury dignity?", project_authorized_evidence(snapshot)).intent
        is None
    )


def test_unknown_unsupported_and_contradicted_premises_never_match() -> None:
    facts = project_authorized_evidence(chart()).placements
    for target, placements, expected in (
        (DIGNITY, facts, ConditionStatus.SATISFIED),
        (DIGNITY, facts[:1], ConditionStatus.UNKNOWN),
        (DIGNITY, facts * 2, ConditionStatus.UNKNOWN),
        (DIGNITY, (facts[1].model_copy(update={"dignity": None}),), ConditionStatus.UNKNOWN),
        ({**DIGNITY, "dignity": "own_sign"}, facts, ConditionStatus.CONTRADICTED),
        ({**DIGNITY, "planet": "Rahu"}, facts, ConditionStatus.UNSUPPORTED),
        ({**STAR, "lunar_strength": "strong"}, facts, ConditionStatus.UNSUPPORTED),
        ({**HOUSE, "house": 8}, facts, ConditionStatus.CONTRADICTED),
        ({**STAR, "nakshatra": "Ashwini"}, facts, ConditionStatus.CONTRADICTED),
    ):
        rule = RULE.validate_python(target)
        search = Search(query="", topics=(rule.topic,), languages=("ne",), placements=placements)
        assert condition_status(rule, search) == expected
        assert (applicability_condition(rule, search) is not None) == (expected == "satisfied")
        assert (match_candidate(*fixture_row(target)[:2], search) is not None) == (
            expected == "satisfied"
        )


@pytest.mark.parametrize(
    "question",
    [
        "Is my Mercury debilitated?",
        "मेरो बुध नीच छ?",
        "Is my Mercury in the eighth house?",
        "Is my Mercury in Libra?",
        "Is my Moon in Ashwini?",
        "Is Mercury my friend?",
        "Will my exalted Mercury guarantee wealth?",
        "What is the meaning of exalted Mercury?",
    ],
)
def test_false_or_unsupported_requests(question: str) -> None:
    assert resolve_intent(question, project_authorized_evidence(chart())).intent is None


def fixture_row(
    target: Target, language: str = "ne", index: int = 1
) -> tuple[KnowledgeChunk, KnowledgeSource, KnowledgeDisplayApproval]:
    now = datetime(2026, 1, 1, tzinfo=UTC)
    source = KnowledgeSource(
        source_id="synthetic",
        version=1,
        tier=3,
        enabled=True,
        collection="production",
        rights_status="project_owned",
        rights_clearance_status="cleared",
        rights_cleared_at=now,
        rights_clearance_reference="fixture",
        rights=payload()["source"]["rights"],
        publication_review="fixture",
        published_at=now,
        bibliography={"title": "Synthetic fixture"},
    )
    chunk = KnowledgeChunk(
        source_id=source.source_id,
        source_version=1,
        language=language,
        tradition=f"Fixture school {index}",
        citation_id=f"{source.source_id}@1/fixture-{index}@1",
        topic=target["topic"],
        applicability=dict(target),
        locator={"page": "fixture"},
        editorial_status="approved",
        editorial_review="fixture",
        editorial_reviewed_at=now,
    )
    chunk.content = (
        f"Synthetic account from school {index}."
        if language == "en"
        else f"परीक्षणका लागि परम्परा {index} को विवरण।"
    )
    chunk.content_sha256 = sha256(chunk.content.encode())
    approval = KnowledgeDisplayApproval(
        id=UUID(int=index),
        source_id=source.source_id,
        source_version=1,
        citation_id=chunk.citation_id,
        language=language,
        status="active",
        approved_at=source.published_at,
        content_sha256=chunk.content_sha256,
        review_reference=explanation_reference(RULE.validate_python(target), "synthetic"),
    )
    return chunk, source, approval


@pytest.mark.parametrize(
    "target,en,ne",
    [
        (DIGNITY, "What does my exalted Mercury mean?", "मेरो उच्च बुधको अर्थ के हो?"),
        (SIGN, "What does my Mercury in Virgo mean?", "मेरो कन्या राशिमा बुधको अर्थ के हो?"),
        (HOUSE, "What does my Mercury in house 9 mean?", "मेरो नवौँ भावमा बुधको अर्थ के हो?"),
        (STAR, "What does my Moon in Rohini mean?", "मेरो रोहिणी नक्षत्रमा चन्द्रमाको अर्थ के हो?"),
    ],
)
@pytest.mark.parametrize("language", ["en", "ne"])
def test_exact_local_release_and_revocation(
    target: Target, en: str, ne: str, language: Locale
) -> None:
    question = en if language == "en" else ne
    snapshot = chart(certainty=TimeCertainty.APPROXIMATE)
    evidence = project_authorized_evidence(snapshot)
    intent = resolve_intent(question, evidence).intent
    assert intent and intent.targets[0].model_dump() == target
    search = intent_search(intent, evidence, query="Moon Mercury")
    db = Mock(spec=Session)
    # Two distinct traditions, one bilingual. Never synthesize a consensus.
    rows = [fixture_row(target, locale, i) for i, locale in enumerate(("en", "ne", "en"), 1)]
    db.execute.return_value = rows
    pool = _retrieve_approved(db, search)
    assert len(pool) == 3
    plan = asyncio.run(
        plan_response(
            question,
            language,
            snapshot=snapshot,
            matches=pool,
            approvals=frozenset(map(passage_approval, pool)),
        )
    )
    (part,) = plan.parts
    assert isinstance(part, PlannedClaim)
    chosen = rows[language == "ne"]
    db.execute.return_value = [chosen]
    context = ChatSnapshotContext(
        snapshot_id=snapshot.snapshot_id,
        time_certainty=snapshot.time_certainty,
        is_current_profile_revision=True,
    )
    released = _release_part(db, part, "part-1", context, language)
    assert isinstance(released, SupportedChatPart)
    assert released.claim.conditional
    assert released.citation and released.citation.applicability.model_dump() == target
    assert released.citation.content_sha256 == chosen[0].content_sha256
    assert released.approved_passage == chosen[0].content
    assert isinstance(released.reviewable_claim, Interpretation)
    assert released.reviewable_claim.basis.fact_id == ("f_moon" if target == STAR else "f_mercury")
    if target == DIGNITY:
        assert ("exalted" if language == "en" else "उच्च") in released.claim.text
    chosen[2].status = "revoked"
    assert (
        _release_part(db, part, "part-1", context, language) == FallbackCode.INSUFFICIENT_KNOWLEDGE
    )


def test_missing_release_never_substitutes_general_knowledge() -> None:
    snapshot = chart()
    question = "What does my Mercury in Virgo mean?"
    evidence = project_authorized_evidence(snapshot)
    intent = resolve_intent(question, evidence).intent
    assert intent
    search = intent_search(intent, evidence, query="Mercury Virgo")
    db = Mock(spec=Session)
    rows = [fixture_row(SIGN, "en", i) for i in range(1, 6)]
    rows[0][0].editorial_status = "pending"
    rows[1][1].published_at = None
    rows[2][2].review_reference = "no explanation attestation"
    rows[3][1].rights_clearance_status = "pending"
    rows[4][0].content += " changed"
    db.execute.return_value = [
        *rows,
        fixture_row({"topic": "planet_general", "planet": "Mercury"}, "en", 6),
        fixture_row({"topic": "sign_general", "sign": "Virgo"}, "en", 7),
    ]
    assert not _retrieve_approved(db, search)
    (part,) = asyncio.run(plan_response(question, "en", snapshot=snapshot)).parts
    assert isinstance(part, UnavailablePart) and part.reason == FallbackCode.INSUFFICIENT_KNOWLEDGE
