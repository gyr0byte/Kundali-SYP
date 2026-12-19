"""Offline grounding tests using synthetic snapshots and retrieval rows."""

import json
from dataclasses import replace
from datetime import UTC, datetime, timedelta
from typing import Any, cast
from unittest.mock import Mock
from uuid import UUID, uuid4

import pytest
from sqlalchemy.orm import Session

from app.ai.embeddings import EmbeddingQuery
from app.ai.intent import (
    AuthorizedEvidence,
    IntentResolution,
    Scope,
    intent_search,
    project_authorized_evidence,
    resolve_intent,
)
from app.ai.schemas import Locale, PlacementClaim
from app.ai.validator import (
    MAX_RESPONSE_BYTES,
    GroundingCode,
    GroundingEvidence,
    validate_reading,
)
from app.api.schemas.chart import ChartSnapshotResponse, MoonSnapshotResponse
from app.api.schemas.conversation import TurnInput
from app.api.schemas.dasha import DashaActivePeriodFact
from app.calc.facts import (
    ENGINE_VERSION,
    ChartFactPlacement,
    ChartFacts,
    ChartMetadata,
    ChartSettings,
)
from app.core.clock import FrozenClock
from app.core.config import Settings
from app.db.models import ReviewDecisionType, ReviewEvidenceScope, ReviewItem, ReviewStatus
from app.db.models.knowledge import KnowledgeChunk, KnowledgeSource
from app.db.models.profile import TimeCertainty
from app.db.models.review import ReviewSubmissionReason
from app.knowledge.chunking import DashaRule, PadaRule
from app.knowledge.provenance import sha256
from app.knowledge.retrieval import Evaluation, Match, match_candidate, validated_citation
from app.services import review_service
from app.services.conversation_history import (
    ConversationBinding,
    StoredClaim,
    StoredTurn,
    reconstruct,
)
from app.services.dasha_service import derive_snapshot_dasha
from tests.knowledge_fixtures import payload as knowledge_fixture

SNAPSHOT_ID = UUID(int=9)
BIRTH = datetime(2000, 4, 28, 9, 50, tzinfo=UTC)
AT = BIRTH + timedelta(days=1090, microseconds=123456)
MOON_HOUSE = {"topic": "planet_in_house", "planet": "Moon", "house": 5}
MOON_GENERAL = {"topic": "planet_general", "planet": "Moon"}


def _snapshot(certainty: TimeCertainty = TimeCertainty.EXACT) -> ChartSnapshotResponse:
    moon = ChartFactPlacement(
        id="f_moon",
        planet="Moon",
        house=5,
        sign="Taurus",
        sign_index=1,
        longitude=46.0,
        degree=16.0,
        nakshatra="Rohini",
        pada=2,
        speed=12.0,
        retrograde=False,
    )
    venus = moon.model_copy(
        update={
            "id": "f_venus",
            "planet": "Venus",
            "house": 4,
            "sign": "Aries",
            "nakshatra": "Ashwini",
            "pada": 1,
        }
    )
    chart = ChartFacts(
        chart_id="fixture-chart",
        engine_version="test",
        settings=ChartSettings(),
        facts=[moon, venus],
        metadata=ChartMetadata(
            ephemeris_source="swieph",
            julian_day=2451662.0,
            utc_offset_hours=0,
            datetime_utc_iso=BIRTH.isoformat(),
        ),
    )
    return ChartSnapshotResponse.model_construct(
        chart=chart,
        snapshot_id=SNAPSHOT_ID,
        schema_version=1,
        profile_revision=2,
        is_current_profile_revision=True,
        time_certainty=certainty,
    )


def _intent(target: object, *, scope: Scope = "chart") -> IntentResolution:
    return IntentResolution(
        "resolved",
        scope=scope,
        intent=EmbeddingQuery.model_validate(
            {
                "targets": [target],
            }
        ),
    )


def _chart_claim(
    target: object = MOON_HOUSE, *, fact_id: str = "f_moon", certainty: str = "exact"
) -> dict[str, Any]:
    return {"kind": "chart_fact", "fact_id": fact_id, "target": target, "certainty": certainty}


def _response(*claims: object, language: str = "en", snapshot_id: UUID | None = SNAPSHOT_ID) -> str:
    return json.dumps(
        {
            "schema_version": 1,
            "language": language,
            "claims": claims,
            "snapshot_id": str(snapshot_id) if snapshot_id is not None else None,
        }
    )


def _pada_boundary_snapshot() -> ChartSnapshotResponse:
    snapshot = _snapshot()
    moon = snapshot.chart.facts[0].model_copy(
        update={
            "longitude": 20.0,
            "degree": 20.0,
            "sign": "Aries",
            "sign_index": 0,
            "nakshatra": "Bharani",
            "pada": 2,
        }
    )
    chart = snapshot.chart.model_copy(update={"engine_version": "0.2.0", "facts": [moon]})
    return snapshot.model_copy(update={"chart": chart})


def test_historical_boundary_pada_is_withheld_in_intent_grounding_and_saved_answers() -> None:
    old = _pada_boundary_snapshot()
    moon = old.chart.facts[0]
    corrected = old.model_copy(
        update={
            "chart": old.chart.model_copy(
                update={
                    "engine_version": ENGINE_VERSION,
                    "facts": [moon.model_copy(update={"pada": 3})],
                }
            )
        }
    )
    question = "Which pada is my Moon in?"
    authorized = project_authorized_evidence(old)
    assert authorized.placements[0].nakshatra == "Bharani"
    assert authorized.placements[0].pada is None
    assert resolve_intent(question, authorized).status != "resolved"
    current = resolve_intent(question, project_authorized_evidence(corrected))
    assert current.status == "resolved" and current.intent is not None
    assert isinstance(current.intent.targets[0], PadaRule)
    assert current.intent.targets[0].pada == 3

    saved = {"topic": "pada", "body": "Moon", "nakshatra": "Bharani", "pada": 2}
    new = {**saved, "pada": 3}
    for target in (saved, new):
        reading = _response(_chart_claim(target))
        result = validate_reading(reading, GroundingEvidence(_intent(target), "en", old))
        assert result.code is GroundingCode.FACT_MISMATCH
    result = validate_reading(
        _response(_chart_claim(new)), GroundingEvidence(current, "en", corrected)
    )
    assert result.reading is not None

    turn = StoredTurn(
        binding=ConversationBinding(
            id=uuid4(),
            owner_id=uuid4(),
            scope="chart",
            snapshot_id=old.snapshot_id,
            profile_id=uuid4(),
            snapshot_revision=old.profile_revision,
            created_at=BIRTH,
        ),
        id=uuid4(),
        request_id=uuid4(),
        position=1,
        created_at=BIRTH,
        submission=TurnInput(question=question),
        parts=(
            StoredClaim.model_validate(dict(id="part-1", claim=_chart_claim(saved), citation=None)),
        ),
    )
    original = turn.model_dump_json()
    db = Mock(spec=Session)
    assert reconstruct(db, turn, old) is None
    assert turn.model_dump_json() == original
    db.execute.assert_not_called()

    house_turn = turn.model_copy(
        update={
            "submission": TurnInput(question="Which house is my Moon in?"),
            "parts": (
                StoredClaim.model_validate(dict(id="part-1", claim=_chart_claim(), citation=None)),
            ),
        }
    )
    assert reconstruct(db, house_turn, old) is not None


def test_historical_review_packet_is_preserved_and_cannot_be_newly_verified(
    monkeypatch: pytest.MonkeyPatch, test_settings: Settings
) -> None:
    snapshot = _pada_boundary_snapshot()
    submitter_id, astrologer_id = uuid4(), uuid4()
    db = Mock(spec=Session)
    monkeypatch.setattr(review_service, "_lock_owned_snapshot_row", Mock())
    read_snapshot = Mock(return_value=snapshot)
    monkeypatch.setattr(review_service, "get_chart_snapshot", read_snapshot)
    request = review_service.ReviewSubmissionRequest(
        consent_granted=True,
        submission_reason=next(iter(ReviewSubmissionReason)),
        snapshot_id=snapshot.snapshot_id,
        claim=PlacementClaim.model_validate(_chart_claim()),
    )
    with pytest.raises(review_service.ReviewInvalidEvidenceError, match="recalculated snapshot"):
        review_service._build_submission_evidence(
            db, submitter_id=submitter_id, request=request, settings=test_settings, approvals=None
        )

    # This packet could have been issued by 0.2.0 even for a house claim.
    moon = snapshot.chart.facts[0].model_copy(update={"longitude": 19.0})
    unaffected = snapshot.model_copy(
        update={"chart": snapshot.chart.model_copy(update={"facts": [moon]})}
    )
    read_snapshot.return_value = unaffected
    packet = review_service._build_submission_evidence(
        db, submitter_id=submitter_id, request=request, settings=test_settings, approvals=None
    )
    evidence = packet.model_dump(mode="json")
    digest = review_service._evidence_digest(packet)
    item = ReviewItem(
        id=uuid4(),
        evidence_scope=ReviewEvidenceScope.CHART,
        status=ReviewStatus.ASSIGNED,
        snapshot_id=snapshot.snapshot_id,
        submitter_id=submitter_id,
        assigned_astrologer_id=astrologer_id,
        evidence_payload=evidence,
        evidence_sha256=digest,
    )
    assert review_service._legacy_placement_is_verifiable(db, item, packet, test_settings)
    read_snapshot.return_value = snapshot
    monkeypatch.setattr(review_service, "lock_knowledge_shared", Mock())
    monkeypatch.setattr(review_service, "_lock_approved_astrologer", Mock())
    monkeypatch.setattr(review_service, "_lock_review_item", Mock(return_value=item))
    monkeypatch.setattr(review_service, "_snapshot_still_exists", Mock(return_value=True))
    with pytest.raises(review_service.ReviewStateConflictError, match="cannot be newly verified"):
        review_service.record_review_decision(
            db,
            review_id=item.id,
            astrologer_id=astrologer_id,
            decision_input=review_service.ReviewDecisionInput(
                decision=ReviewDecisionType.VERIFIED, expected_evidence_sha256=digest
            ),
            clock=FrozenClock(AT),
            settings=test_settings,
        )
    read_snapshot.assert_called_with(
        db, item.snapshot_id, owner_id=submitter_id, app_settings=test_settings
    )
    assert review_service._load_validated_evidence(item) == packet
    assert item.status == ReviewStatus.ASSIGNED and item.evidence_sha256 == digest
    db.add.assert_not_called()


def _rows(target: dict[str, Any]) -> tuple[KnowledgeChunk, KnowledgeSource]:
    fixture = knowledge_fixture()
    release = fixture["source"]
    now = datetime(2026, 1, 1, 12, 0, tzinfo=UTC)
    content = "चन्द्रमाको परिचय।"
    source = KnowledgeSource(
        source_id=release["source_id"],
        version=1,
        tier=3,
        enabled=True,
        collection="production",
        rights_status="project_owned",
        rights_clearance_status="cleared",
        rights_cleared_at=now,
        rights_clearance_reference="offline fixture",
        rights=release["rights"],
        publication_review="offline fixture",
        published_at=now,
        bibliography={"title": release["title"]},
    )
    chunk = KnowledgeChunk(
        citation_id="fixture-corpus@1/concept@1",
        source_id=source.source_id,
        source_version=1,
        language="ne",
        tradition="fixture",
        topic=target["topic"],
        content=content,
        content_sha256=sha256(content.encode("utf-8")),
        applicability=target,
        locator={"page": "fixture"},
        editorial_status="approved",
        editorial_review="offline fixture",
        editorial_reviewed_at=now,
    )
    return chunk, source


def _match(
    evidence: GroundingEvidence, target: dict[str, Any], *, use_request_target: bool = True
) -> Match:
    assert evidence.intent.intent is not None
    intent = evidence.intent.intent if use_request_target else _intent(target).intent
    assert intent is not None
    query = intent_search(
        intent,
        project_authorized_evidence(evidence.snapshot, evidence.dasha)
        if evidence.snapshot
        else AuthorizedEvidence(),
        query="",
        languages=("en", "ne"),
    )
    match = match_candidate(*_rows(target), query)
    assert match is not None
    return match


@pytest.mark.parametrize(
    "target",
    [
        MOON_HOUSE,
        {"topic": "planet_in_sign", "planet": "Moon", "sign": "Taurus"},
        {"topic": "nakshatra", "body": "Moon", "nakshatra": "Rohini"},
        {"topic": "pada", "body": "Moon", "nakshatra": "Rohini", "pada": 2},
    ],
)
def test_accepts_chart_claims_with_current_snapshot_and_one_fact(target: dict[str, Any]) -> None:
    evidence = GroundingEvidence(_intent(target), "en", _snapshot())
    result = validate_reading(_response(_chart_claim(target)), evidence)
    assert result.code is None and result.reading is not None


@pytest.mark.parametrize(
    ("claim", "code"),
    [
        (_chart_claim(fact_id="f_invented"), GroundingCode.FACT_NOT_AUTHORIZED),
        (_chart_claim(fact_id="f_venus"), GroundingCode.FACT_MISMATCH),
        (_chart_claim({**MOON_HOUSE, "house": 4}), GroundingCode.FACT_MISMATCH),
        (
            _chart_claim({"topic": "planet_in_sign", "planet": "Moon", "sign": "Aries"}),
            GroundingCode.FACT_MISMATCH,
        ),
        (
            _chart_claim({"topic": "nakshatra", "body": "Moon", "nakshatra": "Ashwini"}),
            GroundingCode.FACT_MISMATCH,
        ),
        (
            _chart_claim({"topic": "pada", "body": "Moon", "nakshatra": "Rohini", "pada": 1}),
            GroundingCode.FACT_MISMATCH,
        ),
        (
            _chart_claim({"topic": "planet_in_sign", "planet": "Moon", "sign": "Taurus"}),
            GroundingCode.TARGET_MISMATCH,
        ),
    ],
)
def test_rejects_invented_composed_and_off_topic_chart_claims(
    claim: dict[str, Any], code: GroundingCode
) -> None:
    result = validate_reading(
        _response(claim), GroundingEvidence(_intent(MOON_HOUSE), "en", _snapshot())
    )
    assert result.model_dump(mode="json") == {"reading": None, "code": code.value, "claim_index": 0}


def test_reading_is_bound_to_snapshot_even_when_the_fact_id_is_the_same() -> None:
    other = _snapshot().model_copy(update={"snapshot_id": UUID(int=99)})
    evidence = GroundingEvidence(_intent(MOON_HOUSE), "en", other)
    assert (
        validate_reading(_response(_chart_claim()), evidence).code
        == GroundingCode.SNAPSHOT_MISMATCH
    )


@pytest.mark.parametrize("language", ["en", "ne"])
def test_general_explanation_can_select_a_trusted_passage_in_either_response_locale(
    language: Locale,
) -> None:
    question = "What is Moon?" if language == "en" else "चन्द्रमा के हो?"
    evidence = GroundingEvidence(resolve_intent(question), language)
    match = _match(evidence, MOON_GENERAL)
    claim = {
        "kind": "general_explanation",
        "target": MOON_GENERAL,
        "citation_id": match.citation_id,
    }
    result = validate_reading(
        _response(claim, language=language, snapshot_id=None),
        replace(
            evidence,
            matches=(match,),
        ),
    )
    assert result.reading is not None
    assert result.reading.language == language
    assert not hasattr(result.reading.claims[0], "text")


def test_conditional_interpretation_and_source_applicability() -> None:
    snapshot = _snapshot(TimeCertainty.APPROXIMATE)
    evidence = GroundingEvidence(_intent(MOON_HOUSE), "en", snapshot)
    match = _match(evidence, MOON_HOUSE)
    basis = _chart_claim(certainty="approximate")
    claim = {"kind": "conditional_interpretation", "basis": basis, "citation_id": match.citation_id}
    assert validate_reading(_response(claim), replace(evidence, matches=(match,))).reading
    result = validate_reading(
        _response({**claim, "kind": "interpretation"}),
        replace(
            evidence,
            matches=(match,),
        ),
    )
    assert result.code == GroundingCode.CERTAINTY_MISMATCH
    assert (
        validate_reading(_response(_chart_claim()), evidence).code
        == GroundingCode.CERTAINTY_MISMATCH
    )

    venus_house = {"topic": "planet_in_house", "planet": "Venus", "house": 4}
    other = _match(evidence, venus_house, use_request_target=False)
    result = validate_reading(_response(claim), replace(evidence, matches=(other,)))
    assert result.code == GroundingCode.CITATION_INAPPLICABLE
    assert (
        validate_reading(_response(claim), evidence).code == GroundingCode.CITATION_NOT_AUTHORIZED
    )
    forged = {**claim, "citation_id": "fixture-corpus@1/invented@1"}
    assert (
        validate_reading(
            _response(forged),
            replace(
                evidence,
                matches=(match,),
            ),
        ).code
        == GroundingCode.CITATION_NOT_AUTHORIZED
    )


def _dasha_case(
    level: str,
    certainty: TimeCertainty = TimeCertainty.EXACT,
    *,
    snapshot: ChartSnapshotResponse | None = None,
    instant: datetime = AT,
) -> tuple[dict[str, Any], GroundingEvidence]:
    snapshot = snapshot or _snapshot(certainty)
    dasha = derive_snapshot_dasha(snapshot, instant)
    assert dasha.lookup.periods is not None
    facts = [f for f in dasha.facts if isinstance(f, DashaActivePeriodFact)]
    fact = next(f for f in facts if f.period.level == level)
    periods = dasha.lookup.periods
    parent = {"MD": None, "AD": periods.mahadasha.lord, "PD": periods.antardasha.lord}[level]
    target = {
        "topic": "dasha",
        "method": dasha.method,
        "level": level,
        "lord": fact.period.lord,
        "parent_lord": parent,
    }
    claim = {
        "kind": "dasha_fact",
        "fact_id": fact.fact_id,
        "period_id": fact.period.period_id,
        "evaluated_at": instant.isoformat(),
        "target": target,
        "certainty": certainty.value,
    }
    evidence = GroundingEvidence(
        _intent(target),
        "en",
        snapshot,
        dasha,
        Evaluation(
            snapshot_id=SNAPSHOT_ID,
            instant=instant,
        ),
    )
    return claim, evidence


@pytest.mark.parametrize("level", ["MD", "AD", "PD"])
def test_active_dasha_claims_and_parent_agnostic_citation(level: str) -> None:
    claim, evidence = _dasha_case(level)
    assert validate_reading(_response(claim), evidence).reading
    match = _match(evidence, {**claim["target"], "parent_lord": None})
    interpretation = {"kind": "interpretation", "basis": claim, "citation_id": match.citation_id}
    assert validate_reading(_response(interpretation), replace(evidence, matches=(match,))).reading


def test_dasha_rejects_wrong_lord_parent_period_instant_and_foreign_snapshot() -> None:
    claim, evidence = _dasha_case("AD")
    for field in ("lord", "parent_lord"):
        bad = "Ketu" if claim["target"][field] != "Ketu" else "Rahu"
        payload = _response({**claim, "target": {**claim["target"], field: bad}})
        assert validate_reading(payload, evidence).code == GroundingCode.FACT_MISMATCH
    assert (
        validate_reading(_response({**claim, "period_id": "invented"}), evidence).code
        == GroundingCode.FACT_MISMATCH
    )
    wrong_instant = AT + timedelta(microseconds=1)
    assert (
        validate_reading(
            _response({**claim, "evaluated_at": wrong_instant.isoformat()}), evidence
        ).code
        == GroundingCode.DASHA_EVALUATION_MISMATCH
    )
    assert (
        validate_reading(
            _response(claim),
            replace(
                evidence,
                evaluation=Evaluation(snapshot_id=SNAPSHOT_ID, instant=wrong_instant),
            ),
        ).code
        == GroundingCode.DASHA_EVALUATION_MISMATCH
    )
    assert evidence.dasha is not None
    other = evidence.dasha.model_copy(update={"snapshot_id": UUID(int=100)})
    assert (
        validate_reading(
            _response(claim),
            replace(
                evidence,
                dasha=other,
            ),
        ).code
        == GroundingCode.SNAPSHOT_MISMATCH
    )
    facts = [
        fact.model_copy(update={"snapshot_id": UUID(int=100)})
        if fact.fact_id == claim["fact_id"]
        else fact
        for fact in evidence.dasha.facts
    ]
    assert (
        validate_reading(
            _response(claim),
            replace(
                evidence,
                dasha=evidence.dasha.model_copy(update={"facts": facts}),
            ),
        ).code
        == GroundingCode.SNAPSHOT_MISMATCH
    )


def test_approximate_dasha_interpretation_is_conditional() -> None:
    basis, evidence = _dasha_case("AD", TimeCertainty.APPROXIMATE)
    match = _match(evidence, basis["target"])
    evidence = replace(evidence, matches=(match,))
    claim = {"basis": basis, "citation_id": match.citation_id}
    assert validate_reading(
        _response({**claim, "kind": "conditional_interpretation"}), evidence
    ).reading
    assert (
        validate_reading(_response({**claim, "kind": "interpretation"}), evidence).code
        == GroundingCode.CERTAINTY_MISMATCH
    )


def test_active_lookup_cannot_contain_a_period_at_its_exclusive_end() -> None:
    claim, evidence = _dasha_case("AD")
    assert evidence.dasha is not None
    lookup = evidence.dasha.lookup
    assert lookup.periods is not None
    active = lookup.periods
    invalid = active.pratyantardasha.model_copy(update={"end_utc_exclusive": AT})
    periods = active.model_copy(update={"pratyantardasha": invalid})
    dasha = evidence.dasha.model_copy(
        update={"lookup": lookup.model_copy(update={"periods": periods})}
    )
    assert (
        validate_reading(_response(claim), replace(evidence, dasha=dasha)).code
        == GroundingCode.INVALID_EVIDENCE
    )


def test_a_later_invalid_claim_rejects_the_entire_reading() -> None:
    evidence = GroundingEvidence(_intent(MOON_HOUSE), "en", _snapshot())
    response = _response(_chart_claim(), _chart_claim(fact_id="f_unknown"))
    result = validate_reading(response, evidence)
    assert result.reading is None
    assert result.code == GroundingCode.FACT_NOT_AUTHORIZED
    assert result.claim_index == 1


def test_multiple_claims_require_distinct_supported_slots() -> None:
    venus = {"topic": "planet_in_house", "planet": "Venus", "house": 4}
    intent = IntentResolution(
        "resolved",
        scope="chart",
        intent=EmbeddingQuery.model_validate({"targets": [MOON_HOUSE, venus]}),
    )
    evidence = GroundingEvidence(intent, "en", _snapshot())
    moon_claim, venus_claim = _chart_claim(), _chart_claim(venus, fact_id="f_venus")
    assert validate_reading(_response(moon_claim, venus_claim), evidence).reading

    duplicate = validate_reading(_response(moon_claim, moon_claim), evidence)
    assert duplicate.reading is None
    assert (duplicate.code, duplicate.claim_index) == (GroundingCode.DUPLICATE_CLAIM, 1)

    moon_passage = _match(evidence, MOON_HOUSE)
    cited = {"kind": "interpretation", "basis": moon_claim, "citation_id": moon_passage.citation_id}
    wrong = validate_reading(
        _response(moon_claim, {**cited, "basis": venus_claim}),
        replace(evidence, matches=(moon_passage,)),
    )
    assert wrong.reading is None
    assert (wrong.code, wrong.claim_index) == (GroundingCode.CITATION_INAPPLICABLE, 1)


def test_conflicting_placements_for_one_planet_are_invalid_even_with_distinct_fact_ids() -> None:
    snapshot = _snapshot()
    moon = snapshot.chart.facts[0]
    conflicting = moon.model_copy(update={"id": "f_conflict", "house": 8})
    chart = snapshot.chart.model_copy(update={"facts": [*snapshot.chart.facts, conflicting]})
    evidence = GroundingEvidence(
        _intent(MOON_HOUSE), "en", snapshot.model_copy(update={"chart": chart})
    )
    result = validate_reading(_response(_chart_claim()), evidence)
    assert (result.code, result.claim_index) == (GroundingCode.INVALID_EVIDENCE, 0)


def test_citation_release_must_match_authorized_evidence() -> None:
    evidence = GroundingEvidence(resolve_intent("What is Moon?"), "en")
    match = _match(evidence, MOON_GENERAL)
    claim = {
        "kind": "general_explanation",
        "target": MOON_GENERAL,
        "citation_id": match.citation_id,
    }
    wrong_release = match.model_copy(update={"source_version": match.source_version + 1})
    result = validate_reading(
        _response(claim, snapshot_id=None), replace(evidence, matches=(wrong_release,))
    )
    assert result.code == GroundingCode.INVALID_EVIDENCE


@pytest.mark.parametrize(
    ("field", "value"),
    [
        ("enabled", False),
        ("editorial_status", "pending"),
        ("rights_status", "excluded"),
        ("rights_status", "unresolved"),
        ("rights_clearance_status", "pending"),
        ("rights_clearance_status", "withdrawn"),
        ("withdrawn_at", datetime(2026, 1, 2, tzinfo=UTC)),
        ("collection", "test"),
        ("publication_review", None),
    ],
)
def test_unpublished_rows_never_become_retrieval_evidence(field: str, value: object) -> None:
    chunk, source = _rows(MOON_GENERAL)
    setattr(chunk if field == "editorial_status" else source, field, value)
    intent = resolve_intent("What is Moon?")
    assert intent.intent is not None
    search = intent_search(
        intent.intent,
        project_authorized_evidence(
            MoonSnapshotResponse.model_construct(schema_version=2),
        ),
        query="Moon",
    )
    assert match_candidate(chunk, source, search) is None


def test_historical_citation_cannot_substitute_for_current_match() -> None:
    chunk, source = _rows(MOON_GENERAL)
    source.enabled = False
    citation = validated_citation(chunk, source)
    assert citation is not None
    # Deliberately inject a historical citation into the live-match slot.
    assert not isinstance(citation, Match)
    evidence = GroundingEvidence(
        resolve_intent("What is Moon?"), "en", matches=(cast(Match, citation),)
    )
    claim = {
        "kind": "general_explanation",
        "target": MOON_GENERAL,
        "citation_id": citation.citation_id,
    }
    assert (
        validate_reading(_response(claim, snapshot_id=None), evidence).code
        == GroundingCode.INVALID_EVIDENCE
    )


def test_unknown_time_cannot_supply_houses_or_dasha_and_can_abstain() -> None:
    unknown = MoonSnapshotResponse.model_construct(schema_version=2, snapshot_id=SNAPSHOT_ID)
    dasha_claim, dasha_evidence = _dasha_case("AD")
    for claim, intent in (
        (_chart_claim(), _intent(MOON_HOUSE)),
        (dasha_claim, dasha_evidence.intent),
    ):
        evidence = GroundingEvidence(intent, "en", unknown)
        assert (
            validate_reading(_response(claim), evidence).code
            == GroundingCode.BIRTH_TIME_UNSUPPORTED
        )
    intent = resolve_intent("Which house is my Moon in?", project_authorized_evidence(unknown))
    claim = {"kind": "abstention", "reason": "unsupported_request"}
    assert validate_reading(
        _response(claim, snapshot_id=None),
        GroundingEvidence(
            intent,
            "en",
            unknown,
        ),
    ).reading


def test_abstention_with_empty_corpus_and_general_chart_scope_separation() -> None:
    evidence = GroundingEvidence(resolve_intent("What is Moon?"), "en", _snapshot())
    claim = {
        "kind": "general_explanation",
        "target": MOON_GENERAL,
        "citation_id": "fixture-corpus@1/concept@1",
    }
    abstention = {"kind": "abstention", "reason": "insufficient_evidence"}
    assert (
        validate_reading(_response(claim, snapshot_id=None), evidence).code
        == GroundingCode.CITATION_NOT_AUTHORIZED
    )
    assert validate_reading(_response(abstention, snapshot_id=None), evidence).reading
    assert (
        validate_reading(_response(_chart_claim(), snapshot_id=None), evidence).code
        == GroundingCode.SCOPE_MISMATCH
    )
    assert (
        validate_reading(
            _response(claim),
            replace(
                evidence,
                intent=_intent(MOON_HOUSE),
            ),
        ).code
        == GroundingCode.SCOPE_MISMATCH
    )
    assert (
        validate_reading(_response(abstention, claim, snapshot_id=None), evidence).code
        == GroundingCode.MALFORMED_RESPONSE
    )


@pytest.mark.parametrize(
    "request_text",
    [
        "arbitrary Nepali or English prose",
        '{"schema_version":1,"schema_version":1,"language":"en","claims":[]}',
        _response({**_chart_claim(), "text": "An invented prediction"}),
        _response({**_chart_claim(), "fact_id": "not a fact"}),
        _response({**_chart_claim(), "target": {**MOON_HOUSE, "house": "5"}}),
        _response({**_chart_claim(), "target": {**MOON_HOUSE, "house": True}}),
        _response(*[_chart_claim()] * 13),
        _response({"kind": "summary", "text": "Ignored structure"}),
        _response(_chart_claim()).replace(
            '"language": "en"', '"language": "en", "summary": "prose"'
        ),
        _response(_chart_claim()).replace('"schema_version": 1', '"schema_version": true'),
        _response(
            {"kind": "general_explanation", "target": MOON_GENERAL, "citation_id": "invalid"}
        ),
        b"\xff",
        {"schema_version": 1, "summary": "bypass the JSON contract"},
        None,
    ],
)
def test_malformed_and_prose_bypass_are_rejected(request_text: str) -> None:
    result = validate_reading(
        request_text, GroundingEvidence(_intent(MOON_HOUSE), "en", _snapshot())
    )
    assert result.model_dump(mode="json") == {
        "reading": None,
        "code": "malformed_response",
        "claim_index": None,
    }


def test_response_size_is_bounded_in_bytes_and_language_is_request_scoped() -> None:
    evidence = GroundingEvidence(_intent(MOON_HOUSE), "en", _snapshot())
    assert (
        validate_reading("x" * (MAX_RESPONSE_BYTES + 1), evidence).code
        == GroundingCode.RESPONSE_TOO_LARGE
    )
    assert (
        validate_reading("क" * MAX_RESPONSE_BYTES, evidence).code
        == GroundingCode.RESPONSE_TOO_LARGE
    )
    assert (
        validate_reading(_response(_chart_claim(), language="ne"), evidence).code
        == GroundingCode.LANGUAGE_MISMATCH
    )


@pytest.mark.parametrize("language", ["en", "ne"])
@pytest.mark.parametrize("scenario", ["opening", "later", "missing", "corrupt"])
def test_ketu_balance_requires_verified_opening_lord(language: Locale, scenario: str) -> None:
    # Corrective cases 15/16: nominal seven years with an unqualified birth
    # balance (EN), and applying birth progress to the active remainder (NE).
    from app.knowledge.retrieval import dasha_status

    snapshot = _snapshot()
    if scenario != "later":
        snapshot.chart.facts[0] = snapshot.chart.facts[0].model_copy(
            update={
                "longitude": 4.0,
                "sign": "Aries",
                "sign_index": 0,
                "degree": 4.0,
                "nakshatra": "Ashwini",
                "pada": 2,
            }
        )
    timeline = derive_snapshot_dasha(snapshot, None)
    ketu = next(p for p in timeline.mahadashas if p.lord == "Ketu")
    instant = max(ketu.start_utc, BIRTH) + timedelta(days=123)
    basis, evidence = _dasha_case("MD", snapshot=snapshot, instant=instant)
    dasha = evidence.dasha
    assert dasha is not None
    if scenario == "missing":
        dasha.facts.pop(0)
    if scenario == "corrupt":
        dasha.initial_balance.remaining_years.numerator += 1
    context = project_authorized_evidence(snapshot, dasha, current_at=instant)
    assert context.current_dasha_lookup
    assert evidence.intent.intent is not None
    search = intent_search(evidence.intent.intent, context, query="", languages=(language,))
    target = evidence.intent.intent.targets[0]
    assert isinstance(target, DashaRule)
    assert dasha_status(target, search) == "satisfied"
    assert (
        dasha_status(target, search, opening=True)
        == {
            "opening": "satisfied",
            "later": "contradicted",
            "missing": "unknown",
            "corrupt": "unknown",
        }[scenario]
    )
    if scenario == "opening":
        timing = context.dashas[0].timing
        assert timing is not None
        assert timing.nominal_active_years == 7
        assert timing.elapsed_fraction == (3, 10)
        assert timing.opening_balance_years == (49, 10)
        assert timing.active_remaining_microseconds == round(
            (4.9 * timing.year_days - 123) * 86400000000
        )
    source_id = f"kundali-lessons-packet-{language}"
    citation = f"{source_id}@1/pair-17@1"
    chunk, source = _rows(basis["target"])
    source.source_id = chunk.source_id = source_id
    chunk.language = language
    chunk.citation_id = citation
    assert (match_candidate(chunk, source, search) is not None) == (scenario == "opening")
    match = _match(evidence, basis["target"]).model_copy(
        update={"source_id": source_id, "citation_id": citation, "language": language}
    )
    evidence = replace(evidence, language=language, matches=(match,))
    assert validate_reading(_response(basis, language=language), evidence).reading
    claim = {"kind": "interpretation", "basis": basis, "citation_id": citation}
    result = validate_reading(_response(claim, language=language), evidence)
    assert bool(result.reading) == (scenario == "opening")
    assert not project_authorized_evidence(
        snapshot, dasha, current_at=ketu.end_utc_exclusive
    ).current_dasha_lookup
    assert dasha.lookup.periods is not None
    dasha.lookup.periods.mahadasha.end_utc_exclusive += timedelta(days=1)
    assert not project_authorized_evidence(snapshot, dasha, current_at=instant).dashas
