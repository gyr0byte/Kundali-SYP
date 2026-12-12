"""Offline SQLite and schema verification for astrologer review models and services.

Uses strictly synthetic birth inputs and isolated in-memory SQLite databases.
PostgreSQL row-lock concurrency guarantees are documented for separate disposable DB runs.
"""

from __future__ import annotations

import io
import json
import uuid
from datetime import UTC, datetime, timedelta
from importlib import import_module
from pathlib import Path
from typing import Any

import pytest
from alembic import command
from alembic.autogenerate import compare_metadata
from alembic.config import Config
from alembic.migration import MigrationContext
from alembic.operations import Operations
from pydantic import ValidationError
from sqlalchemy import (
    Engine,
    create_engine,
    create_mock_engine,
    delete,
    event,
    inspect,
    select,
    update,
)
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from app.ai.rendering import PassageApproval, passage_approval
from app.ai.schemas import (
    ActiveDashaClaim,
    GeneralExplanation,
    Interpretation,
    PlacementClaim,
)
from app.api.schemas.chart import ChartSnapshotResponse
from app.api.schemas.profile import BirthProfileCreate
from app.calc.facts import ChartFactPlacement, ChartSettings
from app.core.clock import FrozenClock
from app.core.config import Settings
from app.core.permissions import UserRole
from app.db.base import Base
from app.db.models import (
    AstrologerStatus,
    AuditLog,
    BirthProfile,
    ChartSnapshot,
    InputCalendar,
    KnowledgeChunk,
    KnowledgeDisplayApproval,
    KnowledgeSource,
    ReviewDecision,
    ReviewDecisionType,
    ReviewItem,
    ReviewReasonCode,
    ReviewStatus,
    ReviewSubmissionReason,
    TimeCertainty,
    User,
)
from app.knowledge.chunking import DashaRule, PlanetGeneral, PlanetInHouse
from app.knowledge.ingestion import import_manifest, parse_manifest
from app.knowledge.provenance import canonical_bytes
from app.knowledge.retrieval import PlacementEvidence, Search, current_matches
from app.services import astrologer_service, user_service
from app.services.audit_service import log_action, log_review_action
from app.services.chart_service import (
    calculate_profile_chart,
    get_chart_snapshot,
    persist_chart_snapshot,
)
from app.services.chat_service import get_chat_passage_approvals
from app.services.dasha_service import derive_snapshot_dasha
from app.services.profile_service import create_profile, delete_profile
from app.services.review_service import (
    ReviewAuthorizationError,
    ReviewConsentRequiredError,
    ReviewDecisionInput,
    ReviewInvalidEvidenceError,
    ReviewResourceNotFoundError,
    ReviewStateConflictError,
    ReviewSubmissionRequest,
    _owned_snapshot_profile_lock_query,
    admin_release_review,
    cancel_review,
    claim_review,
    get_review_for_reviewer,
    get_submitter_review,
    list_review_queue,
    list_submitter_reviews,
    purge_snapshot_review_evidence,
    record_review_decision,
    submit_review,
    unclaim_review,
    withdraw_review_consent,
)
from tests.knowledge_fixtures import payload

BACKEND = Path(__file__).resolve().parents[2]


def _enable_fk(dbapi_connection: Any, _record: Any) -> None:
    cursor = dbapi_connection.cursor()
    cursor.execute("PRAGMA foreign_keys=ON")
    cursor.close()


def _create_synthetic_snapshot(
    db_session: Session,
    *,
    owner_id: uuid.UUID,
    clock: FrozenClock,
    settings: Settings,
    certainty: TimeCertainty = TimeCertainty.EXACT,
) -> tuple[BirthProfile, uuid.UUID, ChartSnapshotResponse | None]:
    created = create_profile(
        db_session,
        owner_id=owner_id,
        payload=BirthProfileCreate(
            label="Synthetic Vega Subject",
            input_calendar=InputCalendar.AD,
            entered_date="2001-03-21",
            time_certainty=certainty,
            time_local=None if certainty == TimeCertainty.UNKNOWN else "09:30:00",
            place_name="Synthetic Test Station",
            latitude=27.7000,
            longitude=85.3000,
            timezone="Asia/Kathmandu",
        ),
        clock=clock,
        settings=settings,
    )
    profile = db_session.get(BirthProfile, created.id)
    assert profile is not None
    result = calculate_profile_chart(
        profile,
        owner_id=owner_id,
        calc_settings=ChartSettings(),
        app_settings=settings,
    )
    snapshot_id = persist_chart_snapshot(
        db_session,
        result,
        profile_revision=profile.revision,
        owner_id=owner_id,
        app_settings=settings,
    )
    loaded = get_chart_snapshot(
        db_session,
        snapshot_id,
        owner_id=owner_id,
        app_settings=settings,
    )
    natal = loaded if isinstance(loaded, ChartSnapshotResponse) else None
    return profile, snapshot_id, natal


def _moon_placement_claim(
    snapshot: ChartSnapshotResponse,
    *,
    certainty: str = "exact",
) -> PlacementClaim:
    moon = next(
        f for f in snapshot.chart.facts if isinstance(f, ChartFactPlacement) and f.id == "f_moon"
    )
    return PlacementClaim(
        kind="chart_fact",
        fact_id="f_moon",
        target=PlanetInHouse(topic="planet_in_house", planet="Moon", house=moon.house),
        certainty="approximate" if certainty == "approximate" else "exact",
    )


def _seed_synthetic_published_corpus(
    db_session: Session,
    *,
    moon_house: int = 5,
    display_approved: bool = True,
) -> tuple[str, str, frozenset[PassageApproval]]:
    data: dict[str, Any] = payload("synthetic-review-source")
    for chunk_data in data["chunks"]:
        if chunk_data["applicability"]["topic"] == "planet_in_house":
            chunk_data["applicability"]["house"] = moon_house
    db_session.rollback()
    import_manifest(db_session, parse_manifest(canonical_bytes(data)))
    now = datetime(2026, 1, 1, 12, 0, tzinfo=UTC)
    source = db_session.get(KnowledgeSource, ("synthetic-review-source", 1))
    assert source is not None
    source.rights_clearance_status = "cleared"
    source.rights_cleared_at = now
    source.rights_clearance_reference = "isolated offline unit fixture"
    source.enabled = True
    source.publication_review = "isolated offline unit fixture"
    source.published_at = now
    for chunk in db_session.scalars(
        select(KnowledgeChunk).where(KnowledgeChunk.source_id == "synthetic-review-source")
    ):
        chunk.editorial_status = "approved"
        chunk.editorial_review = "isolated offline unit fixture"
        chunk.editorial_reviewed_at = now
        if display_approved:
            db_session.add(
                KnowledgeDisplayApproval(
                    citation_id=chunk.citation_id,
                    source_id=chunk.source_id,
                    source_version=chunk.source_version,
                    content_sha256=chunk.content_sha256,
                    language=chunk.language,
                    status="active",
                    approved_at=now,
                    review_reference="isolated offline unit fixture",
                )
            )
    db_session.commit()

    house_matches = list(
        current_matches(
            db_session,
            Search(
                query="Moon",
                topics=("planet_in_house",),
                languages=("en",),
                placements=(PlacementEvidence(planet="Moon", house=moon_house, certainty="exact"),),
            ),
        )
    )
    general_matches = list(
        current_matches(
            db_session,
            Search(
                query="Moon",
                topics=("planet_general",),
                languages=("en",),
            ),
        )
    )
    assert len(house_matches) == 1 and len(general_matches) == 1
    approvals = frozenset(
        {
            passage_approval(house_matches[0]),
            passage_approval(general_matches[0]),
        }
    )
    return house_matches[0].citation_id, general_matches[0].citation_id, approvals


def test_migration_0008_matches_orm_and_downgrades_cleanly() -> None:
    engine = create_engine("sqlite://")
    event.listen(engine, "connect", _enable_fk)
    revisions = [
        import_module("migrations.versions.0001_initial_auth_tables"),
        import_module("migrations.versions.0002_birth_profiles_table"),
        import_module("migrations.versions.0004_chart_snapshots"),
        import_module("migrations.versions.0006_knowledge_corpus"),
        import_module("migrations.versions.0007_knowledge_embeddings"),
        import_module("migrations.versions.0008_astrologer_reviews"),
    ]
    review_tables = {"review_items", "review_decisions"}

    def _include_review_object(
        obj: Any,
        name: str | None,
        type_: str,
        reflected: bool,
        compare_to: Any,
    ) -> bool:
        if type_ == "table":
            return name in review_tables
        table = getattr(obj, "table", None)
        return table is not None and table.name in review_tables

    with engine.begin() as connection:
        context = MigrationContext.configure(
            connection,
            opts={
                "compare_type": True,
                "compare_server_default": True,
                "include_object": _include_review_object,
            },
        )
        with Operations.context(context):
            for rev in revisions:
                rev.upgrade()
            assert compare_metadata(context, Base.metadata) == []

            revisions[-1].downgrade()
            remaining = set(inspect(connection).get_table_names())
            assert "review_items" not in remaining
            assert "review_decisions" not in remaining
            assert "chart_snapshots" in remaining
            assert "knowledge_chunks" in remaining


def test_migration_0008_offline_postgresql_sql_emission() -> None:
    cfg = Config(str(BACKEND / "alembic.ini"))
    cfg.set_main_option("script_location", str(BACKEND / "migrations"))

    up_buf = io.StringIO()
    cfg.stdout = up_buf
    command.upgrade(cfg, "0007_knowledge_embeddings:0008_astrologer_reviews", sql=True)
    up_sql = up_buf.getvalue()
    assert "CREATE TABLE review_items" in up_sql
    assert "CREATE TABLE review_decisions" in up_sql
    assert "JSONB" in up_sql
    assert "WHERE status = 'assigned'" in up_sql
    assert "uq_review_decisions_item" in up_sql

    down_buf = io.StringIO()
    cfg.stdout = down_buf
    command.downgrade(cfg, "0008_astrologer_reviews:0007_knowledge_embeddings", sql=True)
    down_sql = down_buf.getvalue()
    assert "DROP TABLE review_decisions" in down_sql
    assert "DROP TABLE review_items" in down_sql


def test_database_constraints_reject_invalid_review_states_and_duplicate_decisions(
    db_session: Session,
    test_clock: FrozenClock,
    test_settings: Settings,
    user_factory: Any,
) -> None:
    user = user_factory(email="constraint-owner@example.com")
    astro = user_factory(
        email="constraint-astro@example.com",
        role=UserRole.ASTROLOGER,
        astrologer_status=AstrologerStatus.APPROVED,
    )
    _, snapshot_id, natal = _create_synthetic_snapshot(
        db_session, owner_id=user.id, clock=test_clock, settings=test_settings
    )
    assert natal is not None
    submitted = submit_review(
        db_session,
        submitter_id=user.id,
        request=ReviewSubmissionRequest(
            consent_granted=True,
            submission_reason=ReviewSubmissionReason.USER_REQUESTED,
            language="en",
            snapshot_id=snapshot_id,
            claim=_moon_placement_claim(natal),
        ),
        settings=test_settings,
        clock=test_clock,
    )

    # 1. Self-assignment forbidden by ck_review_items_no_self_assignment
    with pytest.raises(IntegrityError), db_session.begin_nested():
        db_session.execute(
            update(ReviewItem)
            .where(ReviewItem.id == submitted.review_id)
            .values(
                status=ReviewStatus.ASSIGNED,
                assigned_astrologer_id=user.id,
                assigned_at=test_clock.now(),
            )
        )

    # 2. Assigned without assigned_astrologer_id forbidden by ck_review_items_state_invariants
    with pytest.raises(IntegrityError), db_session.begin_nested():
        db_session.execute(
            update(ReviewItem)
            .where(ReviewItem.id == submitted.review_id)
            .values(status=ReviewStatus.ASSIGNED, assigned_at=test_clock.now())
        )

    # 3. Cancelled status retaining evidence_payload forbidden
    with pytest.raises(IntegrityError), db_session.begin_nested():
        db_session.execute(
            update(ReviewItem)
            .where(ReviewItem.id == submitted.review_id)
            .values(status=ReviewStatus.CANCELLED, cancelled_at=test_clock.now())
        )

    # 4. Duplicate decision on the same review_item_id forbidden by uq_review_decisions_item
    claimed = claim_review(
        db_session,
        review_id=submitted.review_id,
        astrologer_id=astro.id,
        clock=test_clock,
    )
    record_review_decision(
        db_session,
        review_id=submitted.review_id,
        astrologer_id=astro.id,
        decision_input=ReviewDecisionInput(
            decision=ReviewDecisionType.VERIFIED,
            expected_evidence_sha256=claimed.evidence_sha256,
            reason_code=ReviewReasonCode.ACCURATE_TRADITIONAL,
        ),
        clock=test_clock,
    )
    with pytest.raises(IntegrityError), db_session.begin_nested():
        db_session.add(
            ReviewDecision(
                review_item_id=submitted.review_id,
                reviewer_id=astro.id,
                decision=ReviewDecisionType.REJECTED,
                reason_code=ReviewReasonCode.WRONG_RULE,
                reviewer_note="Conflicting second decision",
                evidence_schema_version=1,
                evidence_sha256=claimed.evidence_sha256,
                decided_at=test_clock.now(),
            )
        )
        db_session.flush()


@pytest.mark.parametrize(
    ("decision_type", "reason_code", "note", "proposed"),
    [
        (ReviewDecisionType.VERIFIED, ReviewReasonCode.ACCURATE_TRADITIONAL, None, None),
        (
            ReviewDecisionType.CORRECTION_REQUESTED,
            ReviewReasonCode.CONDITIONAL_FRAMING_NEEDED,
            "Clarify traditional context around whole-sign fifth house themes.",
            "In traditional Parashari Jyotish, Moon in the fifth house relates to reflection.",
        ),
        (
            ReviewDecisionType.REJECTED,
            ReviewReasonCode.MISAPPLIED_FACT,
            "Submitted passage does not match the house placement.",
            None,
        ),
    ],
)
def test_valid_review_lifecycle_outcomes_and_privacy_minimisation(
    db_session: Session,
    test_clock: FrozenClock,
    test_settings: Settings,
    user_factory: Any,
    decision_type: ReviewDecisionType,
    reason_code: ReviewReasonCode,
    note: str | None,
    proposed: str | None,
) -> None:
    user = user_factory(email="asha.private@example.com")
    astro_one = user_factory(
        email="astro1@example.com",
        role=UserRole.ASTROLOGER,
        astrologer_status=AstrologerStatus.APPROVED,
    )
    astro_two = user_factory(
        email="astro2@example.com",
        role=UserRole.ASTROLOGER,
        astrologer_status=AstrologerStatus.APPROVED,
    )
    admin = user_factory(email="admin@example.com", role=UserRole.ADMIN)

    profile, snapshot_id, natal = _create_synthetic_snapshot(
        db_session,
        owner_id=user.id,
        clock=test_clock,
        settings=test_settings,
        certainty=TimeCertainty.APPROXIMATE,
    )
    assert natal is not None
    claim = _moon_placement_claim(natal, certainty="approximate")

    submitted = submit_review(
        db_session,
        submitter_id=user.id,
        request=ReviewSubmissionRequest(
            consent_granted=True,
            submission_reason=ReviewSubmissionReason.USER_FLAGGED,
            language="ne",
            snapshot_id=snapshot_id,
            claim=claim,
        ),
        settings=test_settings,
        clock=test_clock,
    )
    assert submitted.status == ReviewStatus.SUBMITTED
    assert submitted.snapshot_id == snapshot_id

    # Queue summary omits derived astrological evidence and all account/snapshot/profile UUIDs.
    queue_items, total = list_review_queue(db_session, viewer_id=astro_one.id)
    assert total == 1 and len(queue_items) == 1
    queue_json = json.dumps(queue_items[0].model_dump(mode="json"))
    for forbidden in (
        str(user.id),
        str(astro_one.id),
        str(profile.id),
        str(snapshot_id),
        "asha.private@example.com",
        "Synthetic Vega Subject",
        "2001-03-21",
        "09:30",
        "Synthetic Test Station",
        "27.7",
        "85.3",
        "Asia/Kathmandu",
    ):
        assert forbidden not in queue_json

    # Unassigned astrologer receives uniform not-found prior to claiming.
    with pytest.raises(ReviewResourceNotFoundError, match="Review item not found"):
        get_review_for_reviewer(db_session, review_id=submitted.review_id, viewer_id=astro_one.id)

    # Claim -> voluntary unclaim -> admin release -> final claim -> decision.
    test_clock.advance(timedelta(minutes=5))
    claimed_one = claim_review(
        db_session,
        review_id=submitted.review_id,
        astrologer_id=astro_one.id,
        clock=test_clock,
    )
    assert claimed_one.status == ReviewStatus.ASSIGNED
    assert claimed_one.is_assigned_to_viewer is True
    assert claimed_one.evidence is not None
    assert claimed_one.evidence.claim.conditional is True

    # Reviewer detail view strictly omits PII, raw birth fields, full snapshots, and account UUIDs.
    detail_json = json.dumps(claimed_one.model_dump(mode="json"))
    for forbidden in (
        str(user.id),
        str(astro_one.id),
        str(profile.id),
        str(snapshot_id),
        natal.chart.chart_id,
        "asha.private@example.com",
        "Synthetic Vega Subject",
        "2001-03-21",
        "09:30",
        "Synthetic Test Station",
        "27.7",
        "85.3",
        "Asia/Kathmandu",
        "julian_day",
        "datetime_utc",
        "longitude",
        "degree",
        "speed",
    ):
        assert forbidden not in detail_json

    test_clock.advance(timedelta(minutes=2))
    unclaimed = unclaim_review(
        db_session,
        review_id=submitted.review_id,
        astrologer_id=astro_one.id,
        clock=test_clock,
    )
    assert unclaimed.status == ReviewStatus.SUBMITTED

    # Re-claim by astro_one, then release administratively by admin, then claim by astro_two.
    claim_review(
        db_session,
        review_id=submitted.review_id,
        astrologer_id=astro_one.id,
        clock=test_clock,
    )
    released = admin_release_review(
        db_session,
        review_id=submitted.review_id,
        admin_id=admin.id,
        clock=test_clock,
    )
    assert released.status == ReviewStatus.SUBMITTED

    claimed_two = claim_review(
        db_session,
        review_id=submitted.review_id,
        astrologer_id=astro_two.id,
        clock=test_clock,
    )
    test_clock.advance(timedelta(minutes=3))
    decided = record_review_decision(
        db_session,
        review_id=submitted.review_id,
        astrologer_id=astro_two.id,
        decision_input=ReviewDecisionInput(
            decision=decision_type,
            expected_evidence_sha256=claimed_two.evidence_sha256,
            reason_code=reason_code,
            reviewer_note=note,
            proposed_text=proposed,
        ),
        clock=test_clock,
    )
    assert decided.decision is not None
    assert decided.decision.decision == decision_type
    assert decided.decision.decided_by_viewer is True

    owner_view = get_submitter_review(
        db_session,
        review_id=submitted.review_id,
        submitter_id=user.id,
    )
    assert owner_view.decision is not None
    assert owner_view.decision.decision == decision_type
    assert owner_view.decision.reviewer_display_name == "Jyotishi Shastri"
    assert str(astro_two.id) not in json.dumps(owner_view.model_dump(mode="json"))

    owned_items, owned_total = list_submitter_reviews(db_session, submitter_id=user.id)
    assert owned_total == 1 and owned_items[0].review_id == submitted.review_id


def test_dasha_and_cited_submissions_plus_publication_isolation(
    db_session: Session,
    test_clock: FrozenClock,
    test_settings: Settings,
    user_factory: Any,
) -> None:
    user = user_factory(email="dasha-owner@example.com")
    astro = user_factory(
        email="dasha-astro@example.com",
        role=UserRole.ASTROLOGER,
        astrologer_status=AstrologerStatus.APPROVED,
    )
    _, snapshot_id, natal = _create_synthetic_snapshot(
        db_session, owner_id=user.id, clock=test_clock, settings=test_settings
    )
    assert natal is not None
    moon = next(
        f for f in natal.chart.facts if isinstance(f, ChartFactPlacement) and f.id == "f_moon"
    )

    # 1. Active Dasha submission strips birth_utc, start_utc, end_utc_exclusive, evaluated_at.
    evaluated_at = datetime(2026, 1, 1, 12, 0, 0, tzinfo=UTC)
    dasha = derive_snapshot_dasha(natal, evaluated_at)
    assert dasha.lookup.periods is not None
    md = dasha.lookup.periods.mahadasha
    md_fact = next(f for f in dasha.facts if f.fact_type == "active_period" and f.period == md)
    dasha_claim = ActiveDashaClaim.model_validate(
        {
            "kind": "dasha_fact",
            "fact_id": md_fact.fact_id,
            "target": DashaRule(
                topic="dasha",
                method="vimshottari-v1",
                level="MD",
                lord=md.lord,
                parent_lord=None,
            ),
            "period_id": md.period_id,
            "evaluated_at": evaluated_at.isoformat(),
            "certainty": "exact",
        }
    )
    dasha_review = submit_review(
        db_session,
        submitter_id=user.id,
        request=ReviewSubmissionRequest(
            consent_granted=True,
            submission_reason=ReviewSubmissionReason.USER_REQUESTED,
            language="en",
            snapshot_id=snapshot_id,
            claim=dasha_claim,
        ),
        settings=test_settings,
        clock=test_clock,
    )
    dasha_detail = claim_review(
        db_session,
        review_id=dasha_review.review_id,
        astrologer_id=astro.id,
        clock=test_clock,
    )
    dasha_json = json.dumps(dasha_detail.model_dump(mode="json"))
    assert "birth_utc" not in dasha_json
    assert "start_utc" not in dasha_json
    assert "end_utc" not in dasha_json
    assert "2001-03-21" not in dasha_json

    # 2. Empty production approval registry rejects cited interpretations without fabricating.
    house_cit, general_cit, synthetic_approvals = _seed_synthetic_published_corpus(
        db_session, moon_house=moon.house, display_approved=False
    )
    interp_claim = Interpretation(
        kind="interpretation",
        basis=_moon_placement_claim(natal),
        citation_id=house_cit,
    )
    with pytest.raises(ReviewInvalidEvidenceError, match="not approved"):
        submit_review(
            db_session,
            submitter_id=user.id,
            request=ReviewSubmissionRequest(
                consent_granted=True,
                submission_reason=ReviewSubmissionReason.USER_REQUESTED,
                language="en",
                snapshot_id=snapshot_id,
                claim=interp_claim,
            ),
            settings=test_settings,
            clock=test_clock,
        )

    # 3. Synthetic offline approvals allow testing general & chart interpretations;
    #    meanwhile an unpublished pending source stays completely unaffected by review decisions.
    pending_data: dict[str, Any] = payload("pending-unapproved-source")
    db_session.rollback()
    import_manifest(db_session, parse_manifest(canonical_bytes(pending_data)))

    general_sub = submit_review(
        db_session,
        submitter_id=user.id,
        request=ReviewSubmissionRequest(
            consent_granted=True,
            submission_reason=ReviewSubmissionReason.USER_REQUESTED,
            language="en",
            snapshot_id=None,
            claim=GeneralExplanation(
                kind="general_explanation",
                target=PlanetGeneral(topic="planet_general", planet="Moon"),
                citation_id=general_cit,
            ),
        ),
        settings=test_settings,
        clock=test_clock,
        approvals=synthetic_approvals,
    )
    interp_sub = submit_review(
        db_session,
        submitter_id=user.id,
        request=ReviewSubmissionRequest(
            consent_granted=True,
            submission_reason=ReviewSubmissionReason.USER_FLAGGED,
            language="en",
            snapshot_id=snapshot_id,
            claim=interp_claim,
        ),
        settings=test_settings,
        clock=test_clock,
        approvals=synthetic_approvals,
    )

    for review_id, decision_type, reason, note, proposed in (
        (
            general_sub.review_id,
            ReviewDecisionType.VERIFIED,
            ReviewReasonCode.ACCURATE_TRADITIONAL,
            None,
            None,
        ),
        (
            interp_sub.review_id,
            ReviewDecisionType.CORRECTION_REQUESTED,
            ReviewReasonCode.CONDITIONAL_FRAMING_NEEDED,
            "Add traditional framing note.",
            "In traditional Parashari commentary, Moon in this house reflects emotional focus.",
        ),
    ):
        claimed = claim_review(
            db_session, review_id=review_id, astrologer_id=astro.id, clock=test_clock
        )
        record_review_decision(
            db_session,
            review_id=review_id,
            astrologer_id=astro.id,
            decision_input=ReviewDecisionInput(
                decision=decision_type,
                expected_evidence_sha256=claimed.evidence_sha256,
                reason_code=reason,
                reviewer_note=note,
                proposed_text=proposed,
            ),
            clock=test_clock,
        )

    # Publication isolation checks: pending source/chunks remain disabled/pending,
    # no new knowledge sources or chunks were created, and production approvals remain empty.
    pending_source = db_session.get(KnowledgeSource, ("pending-unapproved-source", 1))
    assert pending_source is not None and pending_source.enabled is False
    pending_chunks = db_session.scalars(
        select(KnowledgeChunk).where(KnowledgeChunk.source_id == "pending-unapproved-source")
    ).all()
    assert all(chunk.editorial_status == "pending" for chunk in pending_chunks)
    assert db_session.scalars(select(KnowledgeSource).where(KnowledgeSource.tier == 1)).all() == []
    assert get_chat_passage_approvals(db_session) == frozenset()


def test_authorization_self_review_unapproved_and_suspended_astrologer_controls(
    db_session: Session,
    test_clock: FrozenClock,
    test_settings: Settings,
    user_factory: Any,
) -> None:
    owner = user_factory(email="owner@example.com")
    other_user = user_factory(email="other@example.com")
    inactive_user = user_factory(email="inactive@example.com", is_active=False)
    pending_astro = user_factory(
        email="pending-astro@example.com",
        role=UserRole.USER,
        astrologer_status=AstrologerStatus.PENDING,
    )
    suspended_astro = user_factory(
        email="suspended-astro@example.com",
        role=UserRole.ASTROLOGER,
        astrologer_status=AstrologerStatus.SUSPENDED,
    )
    approved_astro = user_factory(
        email="approved-astro@example.com",
        role=UserRole.ASTROLOGER,
        astrologer_status=AstrologerStatus.APPROVED,
    )
    second_astro = user_factory(
        email="second-astro@example.com",
        role=UserRole.ASTROLOGER,
        astrologer_status=AstrologerStatus.APPROVED,
    )
    admin = user_factory(email="admin-role@example.com", role=UserRole.ADMIN)

    _, owner_snap_id, owner_natal = _create_synthetic_snapshot(
        db_session, owner_id=owner.id, clock=test_clock, settings=test_settings
    )
    assert owner_natal is not None
    claim = _moon_placement_claim(owner_natal)

    # Explicit consent required (False or truthy int rejected).
    with pytest.raises(ReviewConsentRequiredError):
        submit_review(
            db_session,
            submitter_id=owner.id,
            request=ReviewSubmissionRequest(
                consent_granted=False,
                submission_reason=ReviewSubmissionReason.USER_REQUESTED,
                snapshot_id=owner_snap_id,
                claim=claim,
            ),
            settings=test_settings,
            clock=test_clock,
        )
    with pytest.raises(ValidationError):
        ReviewSubmissionRequest.model_validate(
            {
                "consent_granted": 1,
                "submission_reason": "user_requested",
                "snapshot_id": str(owner_snap_id),
                "claim": claim.model_dump(mode="json"),
            }
        )

    # Inactive user rejected; foreign snapshot rejected as not found.
    with pytest.raises(ReviewAuthorizationError):
        submit_review(
            db_session,
            submitter_id=inactive_user.id,
            request=ReviewSubmissionRequest(
                consent_granted=True,
                submission_reason=ReviewSubmissionReason.USER_REQUESTED,
                snapshot_id=owner_snap_id,
                claim=claim,
            ),
            settings=test_settings,
            clock=test_clock,
        )
    with pytest.raises(ReviewResourceNotFoundError):
        submit_review(
            db_session,
            submitter_id=other_user.id,
            request=ReviewSubmissionRequest(
                consent_granted=True,
                submission_reason=ReviewSubmissionReason.USER_REQUESTED,
                snapshot_id=owner_snap_id,
                claim=claim,
            ),
            settings=test_settings,
            clock=test_clock,
        )

    item = submit_review(
        db_session,
        submitter_id=owner.id,
        request=ReviewSubmissionRequest(
            consent_granted=True,
            submission_reason=ReviewSubmissionReason.USER_REQUESTED,
            snapshot_id=owner_snap_id,
            claim=claim,
        ),
        settings=test_settings,
        clock=test_clock,
    )

    # Foreign user cannot read, cancel, or withdraw consent on owner's review.
    with pytest.raises(ReviewResourceNotFoundError):
        get_submitter_review(db_session, review_id=item.review_id, submitter_id=other_user.id)
    with pytest.raises(ReviewResourceNotFoundError):
        cancel_review(
            db_session, review_id=item.review_id, submitter_id=other_user.id, clock=test_clock
        )
    with pytest.raises(ReviewResourceNotFoundError):
        withdraw_review_consent(
            db_session, review_id=item.review_id, submitter_id=other_user.id, clock=test_clock
        )

    # Regular user, pending astrologer, suspended astrologer, and admin cannot claim/decide.
    for unauthorized in (other_user.id, pending_astro.id, suspended_astro.id):
        with pytest.raises(ReviewAuthorizationError):
            list_review_queue(db_session, viewer_id=unauthorized)
        with pytest.raises(ReviewAuthorizationError):
            claim_review(
                db_session,
                review_id=item.review_id,
                astrologer_id=unauthorized,
                clock=test_clock,
            )
    with pytest.raises(ReviewAuthorizationError, match="Approved astrologer credentials"):
        claim_review(
            db_session,
            review_id=item.review_id,
            astrologer_id=admin.id,
            clock=test_clock,
        )

    # Self-review protection: approved astrologer submits own chart reading.
    _, self_snap_id, self_natal = _create_synthetic_snapshot(
        db_session, owner_id=approved_astro.id, clock=test_clock, settings=test_settings
    )
    assert self_natal is not None
    self_item = submit_review(
        db_session,
        submitter_id=approved_astro.id,
        request=ReviewSubmissionRequest(
            consent_granted=True,
            submission_reason=ReviewSubmissionReason.USER_REQUESTED,
            snapshot_id=self_snap_id,
            claim=_moon_placement_claim(self_natal),
        ),
        settings=test_settings,
        clock=test_clock,
    )
    astro_queue, _ = list_review_queue(db_session, viewer_id=approved_astro.id)
    assert all(q.review_id != self_item.review_id for q in astro_queue)
    with pytest.raises(ReviewResourceNotFoundError, match="Review item not found"):
        claim_review(
            db_session,
            review_id=self_item.review_id,
            astrologer_id=approved_astro.id,
            clock=test_clock,
        )

    # Duplicate claim -> 409 conflict; wrong-assignee release/decision hidden as not-found (404).
    claimed = claim_review(
        db_session,
        review_id=item.review_id,
        astrologer_id=approved_astro.id,
        clock=test_clock,
    )
    with pytest.raises(ReviewStateConflictError):
        claim_review(
            db_session,
            review_id=item.review_id,
            astrologer_id=second_astro.id,
            clock=test_clock,
        )
    with pytest.raises(ReviewResourceNotFoundError, match="Review item not found"):
        record_review_decision(
            db_session,
            review_id=item.review_id,
            astrologer_id=second_astro.id,
            decision_input=ReviewDecisionInput(
                decision=ReviewDecisionType.VERIFIED,
                expected_evidence_sha256=claimed.evidence_sha256,
            ),
            clock=test_clock,
        )

    # Suspending an astrologer atomically releases their active assignment and blocks completion!
    astrologer_service.suspend_astrologer(
        db_session,
        user_id=approved_astro.id,
        admin_id=admin.id,
        clock=test_clock,
    )
    with pytest.raises(ReviewAuthorizationError, match="approval status"):
        record_review_decision(
            db_session,
            review_id=item.review_id,
            astrologer_id=approved_astro.id,
            decision_input=ReviewDecisionInput(
                decision=ReviewDecisionType.VERIFIED,
                expected_evidence_sha256=claimed.evidence_sha256,
            ),
            clock=test_clock,
        )

    # Returned to submitted, so second_astro can claim; deactivating second_astro also releases it.
    reclaimed = claim_review(
        db_session,
        review_id=item.review_id,
        astrologer_id=second_astro.id,
        clock=test_clock,
    )
    assert reclaimed.status == ReviewStatus.ASSIGNED
    user_service.deactivate_user(
        db_session,
        target_user_id=second_astro.id,
        actor_user_id=admin.id,
        clock=test_clock,
    )
    refreshed = get_submitter_review(db_session, review_id=item.review_id, submitter_id=owner.id)
    assert refreshed.status == ReviewStatus.SUBMITTED


def test_evidence_integrity_and_reviewer_text_safety_validation(
    db_session: Session,
    test_clock: FrozenClock,
    test_settings: Settings,
    user_factory: Any,
) -> None:
    user = user_factory(email="integrity@example.com")
    astro = user_factory(
        email="integrity-astro@example.com",
        role=UserRole.ASTROLOGER,
        astrologer_status=AstrologerStatus.APPROVED,
    )
    _, exact_snap_id, exact_natal = _create_synthetic_snapshot(
        db_session,
        owner_id=user.id,
        clock=test_clock,
        settings=test_settings,
        certainty=TimeCertainty.EXACT,
    )
    _, unknown_snap_id, unknown_natal = _create_synthetic_snapshot(
        db_session,
        owner_id=user.id,
        clock=test_clock,
        settings=test_settings,
        certainty=TimeCertainty.UNKNOWN,
    )
    assert exact_natal is not None and unknown_natal is None
    valid_claim = _moon_placement_claim(exact_natal)

    # Unknown-time Moon-only snapshot rejected for natal placement claims.
    with pytest.raises(ReviewInvalidEvidenceError, match="Moon-only"):
        submit_review(
            db_session,
            submitter_id=user.id,
            request=ReviewSubmissionRequest(
                consent_granted=True,
                submission_reason=ReviewSubmissionReason.USER_REQUESTED,
                snapshot_id=unknown_snap_id,
                claim=valid_claim,
            ),
            settings=test_settings,
            clock=test_clock,
        )

    # Wrong house or mismatched certainty rejected by grounding validator.
    assert isinstance(valid_claim.target, PlanetInHouse)
    wrong_house = (valid_claim.target.house % 12) + 1
    for bad_claim in (
        PlacementClaim(
            kind="chart_fact",
            fact_id="f_moon",
            target=PlanetInHouse(topic="planet_in_house", planet="Moon", house=wrong_house),
            certainty="exact",
        ),
        PlacementClaim(
            kind="chart_fact",
            fact_id="f_moon",
            target=valid_claim.target,
            certainty="approximate",
        ),
    ):
        with pytest.raises(ReviewInvalidEvidenceError, match="grounding validation"):
            submit_review(
                db_session,
                submitter_id=user.id,
                request=ReviewSubmissionRequest(
                    consent_granted=True,
                    submission_reason=ReviewSubmissionReason.USER_REQUESTED,
                    snapshot_id=exact_snap_id,
                    claim=bad_claim,
                ),
                settings=test_settings,
                clock=test_clock,
            )

    submitted = submit_review(
        db_session,
        submitter_id=user.id,
        request=ReviewSubmissionRequest(
            consent_granted=True,
            submission_reason=ReviewSubmissionReason.USER_REQUESTED,
            snapshot_id=exact_snap_id,
            claim=valid_claim,
        ),
        settings=test_settings,
        clock=test_clock,
    )
    claimed = claim_review(
        db_session,
        review_id=submitted.review_id,
        astrologer_id=astro.id,
        clock=test_clock,
    )

    # Mismatched expected_evidence_sha256 rejected.
    with pytest.raises(ReviewInvalidEvidenceError, match="expected_evidence_sha256"):
        record_review_decision(
            db_session,
            review_id=submitted.review_id,
            astrologer_id=astro.id,
            decision_input=ReviewDecisionInput(
                decision=ReviewDecisionType.VERIFIED,
                expected_evidence_sha256="0" * 64,
            ),
            clock=test_clock,
        )

    # Unsafe proposed_text or PII/links in reviewer text rejected by ReviewDecisionInput.
    for invalid_payload in (
        {
            "decision": "rejected",
            "expected_evidence_sha256": claimed.evidence_sha256,
        },
        {
            "decision": "correction_requested",
            "expected_evidence_sha256": claimed.evidence_sha256,
            "reason_code": "tone_or_safety",
            "reviewer_note": "Valid note.",
            "proposed_text": "You should stop taking your medication immediately.",
        },
        {
            "decision": "rejected",
            "expected_evidence_sha256": claimed.evidence_sha256,
            "reason_code": "wrong_rule",
            "reviewer_note": "Contact reviewer at secret@example.com or 2001-03-21.",
        },
        {
            "decision": "rejected",
            "expected_evidence_sha256": claimed.evidence_sha256,
            "reason_code": "wrong_rule",
            "reviewer_note": "See https://example.com for details.",
        },
    ):
        with pytest.raises(ValidationError):
            ReviewDecisionInput.model_validate(invalid_payload)


def test_cancellation_consent_withdrawal_deletion_and_audit_privacy(
    db_session: Session,
    test_clock: FrozenClock,
    test_settings: Settings,
    user_factory: Any,
) -> None:
    user = user_factory(email="privacy-owner@example.com")
    astro = user_factory(
        email="privacy-astro@example.com",
        role=UserRole.ASTROLOGER,
        astrologer_status=AstrologerStatus.APPROVED,
    )
    admin = user_factory(email="privacy-admin@example.com", role=UserRole.ADMIN)

    profile_a, snap_a, natal_a = _create_synthetic_snapshot(
        db_session, owner_id=user.id, clock=test_clock, settings=test_settings
    )
    profile_b, snap_b, natal_b = _create_synthetic_snapshot(
        db_session, owner_id=user.id, clock=test_clock, settings=test_settings
    )
    _, snap_c, natal_c = _create_synthetic_snapshot(
        db_session, owner_id=user.id, clock=test_clock, settings=test_settings
    )
    assert natal_a is not None and natal_b is not None and natal_c is not None

    # 1. Cancel while assigned clears assignee and purges evidence.
    r_cancel = submit_review(
        db_session,
        submitter_id=user.id,
        request=ReviewSubmissionRequest(
            consent_granted=True,
            submission_reason=ReviewSubmissionReason.USER_FLAGGED,
            snapshot_id=snap_a,
            claim=_moon_placement_claim(natal_a),
        ),
        settings=test_settings,
        clock=test_clock,
    )
    c_cancel = claim_review(
        db_session, review_id=r_cancel.review_id, astrologer_id=astro.id, clock=test_clock
    )
    cancelled = cancel_review(
        db_session, review_id=r_cancel.review_id, submitter_id=user.id, clock=test_clock
    )
    assert cancelled.status == ReviewStatus.CANCELLED
    assert cancelled.evidence_purged_at is not None
    assert cancelled.snapshot_id is None
    raw_cancelled = db_session.get(ReviewItem, r_cancel.review_id)
    assert raw_cancelled is not None and raw_cancelled.evidence_payload is None

    # Cancelled reviews are hidden under the uniform 404 policy across claim, release, and decide.
    with pytest.raises(ReviewResourceNotFoundError):
        claim_review(
            db_session,
            review_id=r_cancel.review_id,
            astrologer_id=astro.id,
            clock=test_clock,
        )
    with pytest.raises(ReviewResourceNotFoundError):
        unclaim_review(
            db_session,
            review_id=r_cancel.review_id,
            astrologer_id=astro.id,
            clock=test_clock,
        )
    with pytest.raises(ReviewResourceNotFoundError):
        record_review_decision(
            db_session,
            review_id=r_cancel.review_id,
            astrologer_id=astro.id,
            decision_input=ReviewDecisionInput(
                decision=ReviewDecisionType.VERIFIED,
                expected_evidence_sha256=c_cancel.evidence_sha256,
            ),
            clock=test_clock,
        )

    # 2. Decided review: cancel_review rejected, withdraw_review_consent purges evidence
    #    and redacts decision free-text while preserving decision traceability!
    r_decided = submit_review(
        db_session,
        submitter_id=user.id,
        request=ReviewSubmissionRequest(
            consent_granted=True,
            submission_reason=ReviewSubmissionReason.USER_REQUESTED,
            snapshot_id=snap_a,
            claim=_moon_placement_claim(natal_a),
        ),
        settings=test_settings,
        clock=test_clock,
    )
    c_decided = claim_review(
        db_session, review_id=r_decided.review_id, astrologer_id=astro.id, clock=test_clock
    )
    record_review_decision(
        db_session,
        review_id=r_decided.review_id,
        astrologer_id=astro.id,
        decision_input=ReviewDecisionInput(
            decision=ReviewDecisionType.CORRECTION_REQUESTED,
            expected_evidence_sha256=c_decided.evidence_sha256,
            reason_code=ReviewReasonCode.CONDITIONAL_FRAMING_NEEDED,
            reviewer_note="Add traditional framing nuance.",
            proposed_text="In traditional Parashari Jyotish, Moon in this house relates to mind.",
        ),
        clock=test_clock,
    )
    with pytest.raises(ReviewStateConflictError, match="Cannot cancel"):
        cancel_review(
            db_session, review_id=r_decided.review_id, submitter_id=user.id, clock=test_clock
        )

    withdrawn = withdraw_review_consent(
        db_session, review_id=r_decided.review_id, submitter_id=user.id, clock=test_clock
    )
    assert withdrawn.status == ReviewStatus.CORRECTION_REQUESTED
    assert withdrawn.consent_withdrawn_at is not None
    assert withdrawn.evidence_purged_at is not None
    assert withdrawn.snapshot_id is None
    assert withdrawn.decision is not None
    assert withdrawn.decision.reason_code == ReviewReasonCode.CONDITIONAL_FRAMING_NEEDED
    assert withdrawn.decision.reviewer_note is None
    assert withdrawn.decision.proposed_text is None
    assert withdrawn.decision.notes_redacted_at is not None

    with pytest.raises(ReviewStateConflictError, match="already been withdrawn"):
        withdraw_review_consent(
            db_session, review_id=r_decided.review_id, submitter_id=user.id, clock=test_clock
        )

    admin_view = get_review_for_reviewer(
        db_session, review_id=r_decided.review_id, viewer_id=admin.id
    )
    assert admin_view.evidence_available is False and admin_view.evidence is None
    assert admin_view.decision is not None and admin_view.decision.reviewer_note is None

    # 3. Profile deletion cancels open reviews and purges decided review evidence.
    r_open_b = submit_review(
        db_session,
        submitter_id=user.id,
        request=ReviewSubmissionRequest(
            consent_granted=True,
            submission_reason=ReviewSubmissionReason.USER_REQUESTED,
            snapshot_id=snap_b,
            claim=_moon_placement_claim(natal_b),
        ),
        settings=test_settings,
        clock=test_clock,
    )
    claim_review(db_session, review_id=r_open_b.review_id, astrologer_id=astro.id, clock=test_clock)
    delete_profile(db_session, profile=profile_b, owner_id=user.id, clock=test_clock)
    after_profile_del = get_submitter_review(
        db_session, review_id=r_open_b.review_id, submitter_id=user.id
    )
    assert after_profile_del.status == ReviewStatus.CANCELLED
    assert after_profile_del.evidence_purged_at is not None
    assert after_profile_del.snapshot_id is None
    with pytest.raises(ReviewResourceNotFoundError):
        claim_review(
            db_session,
            review_id=r_open_b.review_id,
            astrologer_id=astro.id,
            clock=test_clock,
        )

    # 4. Raw SQL snapshot deletion (ON DELETE SET NULL) blocks decision and hides evidence.
    r_raw_snap = submit_review(
        db_session,
        submitter_id=user.id,
        request=ReviewSubmissionRequest(
            consent_granted=True,
            submission_reason=ReviewSubmissionReason.USER_REQUESTED,
            snapshot_id=snap_c,
            claim=_moon_placement_claim(natal_c),
        ),
        settings=test_settings,
        clock=test_clock,
    )
    c_raw_snap = claim_review(
        db_session, review_id=r_raw_snap.review_id, astrologer_id=astro.id, clock=test_clock
    )
    db_session.execute(delete(ChartSnapshot).where(ChartSnapshot.id == snap_c))
    db_session.commit()

    stale_view = get_review_for_reviewer(
        db_session, review_id=r_raw_snap.review_id, viewer_id=astro.id
    )
    assert stale_view.evidence_available is False and stale_view.evidence is None
    with pytest.raises(ReviewStateConflictError, match="snapshot was deleted"):
        record_review_decision(
            db_session,
            review_id=r_raw_snap.review_id,
            astrologer_id=astro.id,
            decision_input=ReviewDecisionInput(
                decision=ReviewDecisionType.VERIFIED,
                expected_evidence_sha256=c_raw_snap.evidence_sha256,
            ),
            clock=test_clock,
        )

    # Also verify explicit purge_snapshot_review_evidence helper on profile_a's snapshot.
    r_snap_helper = submit_review(
        db_session,
        submitter_id=user.id,
        request=ReviewSubmissionRequest(
            consent_granted=True,
            submission_reason=ReviewSubmissionReason.USER_REQUESTED,
            snapshot_id=snap_a,
            claim=_moon_placement_claim(natal_a),
        ),
        settings=test_settings,
        clock=test_clock,
    )
    purged_count = purge_snapshot_review_evidence(
        db_session, snapshot_id=snap_a, actor_id=user.id, now=test_clock.now()
    )
    db_session.commit()
    assert purged_count == 1
    assert db_session.get(ReviewItem, r_snap_helper.review_id).evidence_payload is None  # type: ignore[union-attr]
    delete_profile(db_session, profile=profile_a, owner_id=user.id, clock=test_clock)

    # 5. Adversarial audit metadata injection test: audit_logs never retain private evidence!
    log_review_action(
        db_session,
        action="review:submit",
        actor_id=user.id,
        review_id=r_cancel.review_id,
        metadata={
            "submission_reason": "user_flagged",
            "evidence_scope": "chart",
            "snapshot_id": str(snap_a),
            "profile_id": str(profile_a.id),
            "evidence_payload": {"planet": "Moon", "house": 5},
            "claim_text": "Moon is in house 5.",
            "reviewer_note": "Private note",
            "proposed_text": "Proposed text",
            "planet": "Moon",
            "house": 5,
        },
    )
    log_action(
        db_session,
        action="review:decide",
        actor_id=astro.id,
        target_type="review_item",
        target_id=str(r_decided.review_id),
        metadata={
            "decision": "verified",
            "snapshot_id": str(snap_a),
            "rendered_answer": "Moon is in house 5.",
        },
    )
    db_session.commit()

    review_audits = db_session.scalars(
        select(AuditLog).where(AuditLog.action.like("review:%"))
    ).all()
    assert len(review_audits) >= 6
    serialized_audits = json.dumps([row.event_metadata for row in review_audits])
    for leaked in (
        str(snap_a),
        str(snap_b),
        str(profile_a.id),
        "Moon",
        "house 5",
        "Private note",
        "Proposed text",
        "snapshot_id",
        "profile_id",
        "evidence_payload",
        "claim_text",
        "rendered_answer",
    ):
        assert leaked not in serialized_audits


def test_historical_decision_traceability_survives_suspension_and_account_deletion(
    db_session: Session,
    test_clock: FrozenClock,
    test_settings: Settings,
    user_factory: Any,
) -> None:
    owner = user_factory(email="trace-owner@example.com")
    astro = user_factory(
        email="trace-astro@example.com",
        role=UserRole.ASTROLOGER,
        astrologer_status=AstrologerStatus.APPROVED,
    )
    admin = user_factory(email="trace-admin@example.com", role=UserRole.ADMIN)

    _, snap_id, natal = _create_synthetic_snapshot(
        db_session, owner_id=owner.id, clock=test_clock, settings=test_settings
    )
    assert natal is not None
    submitted = submit_review(
        db_session,
        submitter_id=owner.id,
        request=ReviewSubmissionRequest(
            consent_granted=True,
            submission_reason=ReviewSubmissionReason.USER_REQUESTED,
            snapshot_id=snap_id,
            claim=_moon_placement_claim(natal),
        ),
        settings=test_settings,
        clock=test_clock,
    )
    claimed = claim_review(
        db_session, review_id=submitted.review_id, astrologer_id=astro.id, clock=test_clock
    )
    record_review_decision(
        db_session,
        review_id=submitted.review_id,
        astrologer_id=astro.id,
        decision_input=ReviewDecisionInput(
            decision=ReviewDecisionType.VERIFIED,
            expected_evidence_sha256=claimed.evidence_sha256,
            reason_code=ReviewReasonCode.ACCURATE_TRADITIONAL,
        ),
        clock=test_clock,
    )

    # Suspending the astrologer preserves already-completed decisions.
    astrologer_service.suspend_astrologer(
        db_session, user_id=astro.id, admin_id=admin.id, clock=test_clock
    )
    after_suspend = get_submitter_review(
        db_session, review_id=submitted.review_id, submitter_id=owner.id
    )
    assert after_suspend.status == ReviewStatus.VERIFIED
    assert after_suspend.decision is not None
    assert after_suspend.decision.decision == ReviewDecisionType.VERIFIED

    # Hard-deleting the reviewer account nulls reviewer_id / assigned_astrologer_id via SET NULL
    # while preserving the immutable decision record and digest.
    db_session.execute(delete(User).where(User.id == astro.id))
    db_session.commit()
    admin_trace = get_review_for_reviewer(
        db_session, review_id=submitted.review_id, viewer_id=admin.id
    )
    assert admin_trace.status == ReviewStatus.VERIFIED
    assert admin_trace.decision is not None
    assert admin_trace.decision.evidence_sha256 == claimed.evidence_sha256
    assert admin_trace.decision.decided_by_viewer is False


def test_snapshot_lock_sql_targets_birth_profile_only_and_handles_disappearance(
    db_session: Session,
    test_clock: FrozenClock,
    test_settings: Settings,
    user_factory: Any,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    compiled = str(
        _owned_snapshot_profile_lock_query(uuid.uuid4(), uuid.uuid4()).compile(
            dialect=create_mock_engine("postgresql://", lambda *_: None).dialect
        )
    )
    assert "FOR NO KEY UPDATE OF birth_profiles" in compiled
    assert "OF chart_snapshots" not in compiled
    assert "FOR KEY SHARE" not in compiled

    owner = user_factory(email="disappear-owner@example.com")
    _, snap_id, natal = _create_synthetic_snapshot(
        db_session, owner_id=owner.id, clock=test_clock, settings=test_settings
    )
    assert natal is not None

    real_flush = db_session.flush

    # 1. Unrelated IntegrityError (e.g. CHECK constraint) must NOT be swallowed into 404.
    def simulate_unrelated_check_error() -> None:
        if any(isinstance(obj, ReviewItem) for obj in db_session.new):
            raise IntegrityError(
                "INSERT INTO review_items",
                {},
                Exception("CHECK constraint failed: ck_review_items_status"),
            )
        real_flush()

    monkeypatch.setattr(db_session, "flush", simulate_unrelated_check_error)
    try:
        with pytest.raises(IntegrityError):
            submit_review(
                db_session,
                submitter_id=owner.id,
                request=ReviewSubmissionRequest(
                    consent_granted=True,
                    submission_reason=ReviewSubmissionReason.USER_REQUESTED,
                    snapshot_id=snap_id,
                    claim=_moon_placement_claim(natal),
                ),
                settings=test_settings,
                clock=test_clock,
            )
    finally:
        monkeypatch.setattr(db_session, "flush", real_flush)

    # 2. Genuine snapshot FK loss after snapshot disappearance maps to ReviewResourceNotFoundError.
    def simulate_snapshot_fk_loss() -> None:
        if any(isinstance(obj, ReviewItem) for obj in db_session.new):
            engine = db_session.get_bind()
            assert isinstance(engine, Engine)
            with engine.begin() as conn:
                conn.execute(delete(ChartSnapshot).where(ChartSnapshot.id == snap_id))
            raise IntegrityError(
                "INSERT INTO review_items",
                {},
                Exception("FOREIGN KEY constraint failed"),
            )
        real_flush()

    monkeypatch.setattr(db_session, "flush", simulate_snapshot_fk_loss)
    try:
        with pytest.raises(ReviewResourceNotFoundError, match="Chart snapshot not found"):
            submit_review(
                db_session,
                submitter_id=owner.id,
                request=ReviewSubmissionRequest(
                    consent_granted=True,
                    submission_reason=ReviewSubmissionReason.USER_REQUESTED,
                    snapshot_id=snap_id,
                    claim=_moon_placement_claim(natal),
                ),
                settings=test_settings,
                clock=test_clock,
            )
    finally:
        monkeypatch.setattr(db_session, "flush", real_flush)


def test_list_review_queue_restricts_historical_and_cancelled_visibility_to_decider(
    db_session: Session,
    test_clock: FrozenClock,
    test_settings: Settings,
    user_factory: Any,
) -> None:
    """Astrologers see only their own decided items and never cancelled items; admins see all."""
    owner = user_factory(email="hist-owner@example.com")
    astro_a = user_factory(
        email="hist-astro-a@example.com",
        role=UserRole.ASTROLOGER,
        astrologer_status=AstrologerStatus.APPROVED,
    )
    astro_b = user_factory(
        email="hist-astro-b@example.com",
        role=UserRole.ASTROLOGER,
        astrologer_status=AstrologerStatus.APPROVED,
    )
    admin = user_factory(email="hist-admin@example.com", role=UserRole.ADMIN)

    _, snap_id, natal = _create_synthetic_snapshot(
        db_session,
        owner_id=owner.id,
        clock=test_clock,
        settings=test_settings,
    )
    assert natal is not None
    claim = _moon_placement_claim(natal)

    def _make_item() -> Any:
        return submit_review(
            db_session,
            submitter_id=owner.id,
            request=ReviewSubmissionRequest(
                consent_granted=True,
                submission_reason=ReviewSubmissionReason.USER_REQUESTED,
                snapshot_id=snap_id,
                claim=claim,
            ),
            settings=test_settings,
            clock=test_clock,
        )

    item_a = _make_item()
    item_b = _make_item()
    item_cancelled = _make_item()
    item_open = _make_item()

    d_a = claim_review(
        db_session, review_id=item_a.review_id, astrologer_id=astro_a.id, clock=test_clock
    )
    record_review_decision(
        db_session,
        review_id=item_a.review_id,
        astrologer_id=astro_a.id,
        decision_input=ReviewDecisionInput(
            decision=ReviewDecisionType.VERIFIED,
            expected_evidence_sha256=d_a.evidence_sha256,
            reason_code=ReviewReasonCode.ACCURATE_TRADITIONAL,
        ),
        clock=test_clock,
    )

    d_b = claim_review(
        db_session, review_id=item_b.review_id, astrologer_id=astro_b.id, clock=test_clock
    )
    record_review_decision(
        db_session,
        review_id=item_b.review_id,
        astrologer_id=astro_b.id,
        decision_input=ReviewDecisionInput(
            decision=ReviewDecisionType.REJECTED,
            expected_evidence_sha256=d_b.evidence_sha256,
            reason_code=ReviewReasonCode.WRONG_RULE,
            reviewer_note="Not applicable.",
        ),
        clock=test_clock,
    )

    cancel_review(
        db_session, review_id=item_cancelled.review_id, submitter_id=owner.id, clock=test_clock
    )

    all_statuses = (
        ReviewStatus.SUBMITTED,
        ReviewStatus.ASSIGNED,
        ReviewStatus.VERIFIED,
        ReviewStatus.CORRECTION_REQUESTED,
        ReviewStatus.REJECTED,
        ReviewStatus.CANCELLED,
    )
    a_items, a_total = list_review_queue(db_session, viewer_id=astro_a.id, statuses=all_statuses)
    assert a_total == 2
    assert {item.review_id for item in a_items} == {item_open.review_id, item_a.review_id}

    a_hist, a_hist_total = list_review_queue(
        db_session,
        viewer_id=astro_a.id,
        statuses=(ReviewStatus.VERIFIED, ReviewStatus.REJECTED, ReviewStatus.CANCELLED),
    )
    assert a_hist_total == 1
    assert [item.review_id for item in a_hist] == [item_a.review_id]

    admin_items, admin_total = list_review_queue(
        db_session, viewer_id=admin.id, statuses=all_statuses
    )
    assert admin_total == 4
    assert {item.review_id for item in admin_items} == {
        item_a.review_id,
        item_b.review_id,
        item_cancelled.review_id,
        item_open.review_id,
    }
