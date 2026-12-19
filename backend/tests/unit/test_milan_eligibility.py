"""Milan input qualification with synthetic, pre-verified snapshot views."""

from datetime import UTC, date, datetime, time, timedelta
from fractions import Fraction
from uuid import uuid4

import pytest

from app.api.schemas.chart import ChartFactUnits, ChartSnapshotResponse, MoonSnapshotResponse
from app.calc.ashtakoota import score_milan
from app.calc.ayanamsha import AyanamshaMode
from app.calc.facts import (
    ChartFactPlacement,
    ChartFacts,
    ChartMetadata,
    ChartSettings,
    compute_chart_facts,
)
from app.calc.milan_geometry import classify_moon
from app.calc.moon_window import (
    CivilInterval,
    LunarPada,
    MoonValues,
    MoonWindow,
    calculate_moon_window,
)
from app.calc.timeconv import TimeInput
from app.core.config import Settings
from app.core.security import encrypt_text
from app.db.models.chart import ChartSnapshot
from app.db.models.profile import InputCalendar, TimeCertainty
from app.services.chart_service import (
    _fingerprint_key,
    _StoredSnapshotV2,
    serialize_chart_snapshot,
)
from app.services.milan_eligibility import MilanInputUnavailable, prepare_milan_inputs

NOW = datetime(2000, 1, 1, tzinfo=UTC)


def _timed(
    longitude: float, certainty: TimeCertainty = TimeCertainty.EXACT
) -> ChartSnapshotResponse:
    return ChartSnapshotResponse(
        profile_id=uuid4(),
        snapshot_id=uuid4(),
        profile_updated_at=NOW,
        created_at=NOW,
        is_current_profile_revision=True,
        input_calendar=InputCalendar.AD,
        time_certainty=certainty,
        schema_version=1,
        profile_revision=1,
        fact_units=ChartFactUnits(),
        chart=ChartFacts(
            chart_id="synthetic",
            engine_version="0.2.0",
            settings=ChartSettings(),
            metadata=ChartMetadata(
                ephemeris_source="swieph",
                julian_day=2451544.5,
                utc_offset_hours=0,
                datetime_utc_iso=NOW.isoformat(),
            ),
            facts=[
                ChartFactPlacement(
                    id="f_moon",
                    planet="Moon",
                    longitude=longitude,
                    # Rounded display labels are deliberately inadequate as evidence.
                    sign="Leo",
                    sign_index=4,
                    degree=0,
                    house=8,
                    nakshatra="Magha",
                    pada=1,
                    retrograde=False,
                    speed=13,
                )
            ],
        ),
    )


def _window() -> MoonSnapshotResponse:
    return MoonSnapshotResponse(
        profile_id=uuid4(),
        snapshot_id=uuid4(),
        profile_updated_at=NOW,
        created_at=NOW,
        is_current_profile_revision=True,
        input_calendar=InputCalendar.AD,
        time_certainty=TimeCertainty.UNKNOWN,
        schema_version=2,
        profile_revision=1,
        moon=MoonWindow(
            chart_id="synthetic-window",
            ayanamsha=AyanamshaMode.LAHIRI,
            utc_intervals=(
                CivilInterval(start_utc=NOW, end_utc_exclusive=NOW + timedelta(days=1)),
            ),
            duration_seconds=86_400,
            ephemeris_source="swieph",
            signs=MoonValues(status="uncertain", possible=(3, 4)),
            nakshatras=MoonValues(status="uncertain", possible=("Ashlesha", "Magha")),
            padas=MoonValues(
                status="uncertain",
                possible=(
                    LunarPada(nakshatra="Ashlesha", pada=4),
                    LunarPada(nakshatra="Magha", pada=1),
                ),
            ),
        ),
    )


@pytest.mark.parametrize(
    ("longitude", "expected"),
    [
        (0, ((0, 0), (11, 26))),
        (30, ((0, 2), (1, 2))),
        (120, ((3, 8), (4, 9))),
        (13.333332, ((0, 0),)),
        (13.333333, ((0, 0), (0, 1))),
        (13.333334, ((0, 1),)),
    ],
)
def test_timed_evidence_preserves_correlations_and_certainty(longitude, expected):
    bride, groom = _timed(longitude), _timed(280.5, TimeCertainty.APPROXIMATE)
    result = prepare_milan_inputs(bride=bride, groom=groom)
    assert result.bride.sign_nakshatra_pairs == expected
    assert result.groom.sign_nakshatra_pairs == ((9, 21),)
    assert result.groom.time_certainty == TimeCertainty.APPROXIMATE
    assert result.groom.longitude_interval == (
        Fraction("280.499999499999"),
        Fraction("280.500000500001"),
    )
    assert prepare_milan_inputs(bride=groom, groom=bride).bride == result.groom


def test_window_preserves_joint_padas():
    bride, groom = _window(), _window()
    result = prepare_milan_inputs(bride=bride, groom=groom)
    assert result.bride.possible_padas == (35, 36)
    assert result.bride.sign_nakshatra_pairs == ((3, 8), (4, 9))
    assert result.bride.longitude_interval is None
    assert result.bride.time_certainty == TimeCertainty.UNKNOWN


def test_verified_timed_enclosures_feed_the_internal_scoring_contract():
    # 270° straddles a sign boundary in a saved snapshot and can vary Bhakoot.
    groom = _timed(271)
    for longitude, expected in ((280.5, "conditional"), (280.888889, "unavailable")):
        inputs = prepare_milan_inputs(
            bride=_timed(longitude, TimeCertainty.APPROXIMATE), groom=groom
        )
        result = score_milan(
            bride=classify_moon(inputs.bride.possible_padas, inputs.bride.longitude_interval),
            groom=classify_moon(inputs.groom.possible_padas, inputs.groom.longitude_interval),
            approximate=inputs.bride.time_certainty == TimeCertainty.APPROXIMATE,
            tables=lambda component, _groom, bride: 2 * (bride % 2) if component == "yoni" else 2,
        )
        assert result.certainty == expected
        yoni = next(part for part in result.components if part.id == "yoni")
        if expected == "conditional":
            assert result.total_half_points is not None and yoni.half_points == 2
        else:
            assert result.total_half_points is None and yoni.reason == "ambiguous"


def test_groom_on_saved_sign_boundary_can_make_bhakoot_ambiguous():
    inputs = prepare_milan_inputs(bride=_timed(280.5), groom=_timed(270))
    result = score_milan(
        bride=classify_moon(inputs.bride.possible_padas, inputs.bride.longitude_interval),
        groom=classify_moon(inputs.groom.possible_padas, inputs.groom.longitude_interval),
        approximate=False,
        tables=lambda *_: 2,
    )
    assert next(part for part in result.components if part.id == "bhakoot").reason == "ambiguous"
    assert result.total_half_points is None


@pytest.mark.parametrize(
    "update",
    [
        {"signs": MoonValues(status="stable", possible=(3,))},
        {"signs": MoonValues(status="uncertain", possible=(3, 4, 5))},
        {"signs": MoonValues(status="uncertain", possible=(3, 3, 4))},
        {"nakshatras": MoonValues(status="stable", possible=("Ashlesha",))},
        {"nakshatras": MoonValues(status="uncertain", possible=("Ashlesha", "Magha", "Hasta"))},
        {
            "signs": MoonValues(status="stable", possible=(3,)),
            "nakshatras": MoonValues(status="stable", possible=("Ashlesha",)),
            "padas": MoonValues(status="stable", possible=(LunarPada(nakshatra="Magha", pada=1),)),
        },
        {
            "padas": MoonValues(
                status="uncertain",
                possible=(
                    LunarPada(nakshatra="Ashlesha", pada=0),
                    LunarPada(nakshatra="Magha", pada=1),
                ),
            )
        },
        {
            "signs": MoonValues(status="stable", possible=(9,)),
            "nakshatras": MoonValues(status="stable", possible=("Uttara Ashadha",)),
            "padas": MoonValues(status="unavailable", possible=()),
        },
    ],
)
def test_window_rejects_inconsistent_or_missing_correlations(update):
    bride = _window()
    window = bride.moon.model_copy(update=update)
    with pytest.raises(MilanInputUnavailable, match="invalid_moon_evidence"):
        prepare_milan_inputs(bride=bride.model_copy(update={"moon": window}), groom=_window())


def test_verified_snapshot_also_needs_a_consistent_moon_enclosure(test_settings: Settings):
    original = _window()
    key = test_settings.ENCRYPTION_KEY
    document = _StoredSnapshotV2(
        snapshot_id=original.snapshot_id,
        profile_revision=original.profile_revision,
        result=original,
    )
    row = ChartSnapshot(
        id=original.snapshot_id,
        profile_id=original.profile_id,
        profile_revision=original.profile_revision,
        schema_version=original.schema_version,
        fingerprint_key=_fingerprint_key(original.profile_id, original.moon.chart_id, key),
        payload_enc=encrypt_text(document.model_dump_json(), key),
        created_at=original.created_at,
    )

    verified = serialize_chart_snapshot(row, original.profile_revision, app_settings=test_settings)
    assert prepare_milan_inputs(bride=verified, groom=_window()).bride.possible_padas == (35, 36)

    # The envelope can authenticate even when its geometric assertions disagree.
    changed = original.moon.model_copy(update={"signs": MoonValues(status="stable", possible=(3,))})
    envelope = document.model_copy(update={"result": original.model_copy(update={"moon": changed})})
    row.payload_enc = encrypt_text(envelope.model_dump_json(), key)
    verified = serialize_chart_snapshot(row, original.profile_revision, app_settings=test_settings)
    with pytest.raises(MilanInputUnavailable, match="invalid_moon_evidence"):
        prepare_milan_inputs(bride=verified, groom=_window())

    row.schema_version = 3
    with pytest.raises(ValueError, match="Unsupported chart snapshot schema"):
        serialize_chart_snapshot(row, original.profile_revision, app_settings=test_settings)


def test_pair_requires_distinct_current_compatible_snapshots():
    bride, groom = _timed(2), _timed(3)
    with pytest.raises(MilanInputUnavailable, match="same_profile"):
        prepare_milan_inputs(
            bride=bride, groom=groom.model_copy(update={"profile_id": bride.profile_id})
        )
    with pytest.raises(MilanInputUnavailable, match="stale_snapshot"):
        prepare_milan_inputs(
            bride=bride, groom=groom.model_copy(update={"is_current_profile_revision": False})
        )
    window = _window()
    assert prepare_milan_inputs(bride=bride, groom=window).groom.possible_padas == (35, 36)
    with pytest.raises(MilanInputUnavailable, match="incompatible_moon_methods"):
        prepare_milan_inputs(
            bride=bride,
            groom=window.model_copy(
                update={"moon": window.moon.model_copy(update={"method": "future"})}
            ),
        )
    groom.chart.settings = ChartSettings(ayanamsha=AyanamshaMode.RAMAN)
    with pytest.raises(MilanInputUnavailable, match="ayanamsha_mismatch"):
        prepare_milan_inputs(bride=window, groom=groom)
    with pytest.raises(MilanInputUnavailable, match="ayanamsha_mismatch"):
        prepare_milan_inputs(bride=bride, groom=groom)


@pytest.mark.parametrize("source", ["mixed", "moshier"])
def test_legacy_aggregate_source_must_establish_moon(source):
    bride = _timed(2)
    bride.chart.metadata.ephemeris_source = source
    with pytest.raises(MilanInputUnavailable, match="unverified_moon_source"):
        prepare_milan_inputs(bride=bride, groom=_timed(3))


def test_bad_saved_geometry_and_unknown_precision_are_unavailable():
    bride, groom = _timed(13.3333333), _timed(3)
    with pytest.raises(MilanInputUnavailable, match="invalid_moon_evidence"):
        prepare_milan_inputs(bride=bride, groom=groom)
    bride = _timed(2)
    bride.chart.facts *= 2
    with pytest.raises(MilanInputUnavailable, match="invalid_moon_evidence"):
        prepare_milan_inputs(bride=bride, groom=groom)
    bride.chart.engine_version = "0.3.0"
    with pytest.raises(MilanInputUnavailable, match="unsupported_snapshot"):
        prepare_milan_inputs(bride=bride, groom=groom)
    with pytest.raises(MilanInputUnavailable, match="unsupported_snapshot"):
        prepare_milan_inputs(bride=_timed(2).model_copy(update={"schema_version": 3}), groom=groom)


def test_window_without_swiss_source_is_unavailable():
    bride = _window()
    unavailable = bride.moon.model_copy(update={"ephemeris_source": None})
    with pytest.raises(MilanInputUnavailable, match="unverified_moon_source"):
        prepare_milan_inputs(bride=bride.model_copy(update={"moon": unavailable}), groom=_window())


@pytest.mark.parametrize("mode", list(AyanamshaMode))
@pytest.mark.parametrize(
    ("day", "zone"),
    [
        (date(2000, 1, 5), "UTC"),
        (date(1986, 1, 1), "Asia/Kathmandu"),
        (date(2024, 3, 10), "America/New_York"),
        (date(2024, 11, 3), "America/New_York"),
        (date(2024, 4, 8), "Asia/Kathmandu"),
    ],
)
def test_swiss_timed_envelopes_inside_civil_window(day, zone, mode):
    window = _window().model_copy(update={"moon": calculate_moon_window(day, zone, mode)})
    arcs = prepare_milan_inputs(
        bride=window, groom=window.model_copy(update={"profile_id": uuid4()})
    ).bride
    feasible = classify_moon(arcs.possible_padas, None)
    for clock in (time(0, 15), time(6), time(12), time(18), time(23, 59, 59)):
        chart = compute_chart_facts(
            TimeInput(date=day, time=clock, timezone=zone, latitude=27, longitude=85),
            ChartSettings(ayanamsha=mode),
        )
        timed = _timed(0).model_copy(update={"chart": chart})
        point = prepare_milan_inputs(bride=timed, groom=window).bride
        assert classify_moon(point.possible_padas, point.longitude_interval) <= feasible
