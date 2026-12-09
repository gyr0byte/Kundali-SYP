"""Milan input qualification with synthetic, pre-verified snapshot views."""

from datetime import UTC, datetime, timedelta
from fractions import Fraction
from uuid import uuid4

import pytest

from app.api.schemas.chart import ChartFactUnits, ChartSnapshotResponse, MoonSnapshotResponse
from app.calc.ayanamsha import AyanamshaMode
from app.calc.facts import ChartFactPlacement, ChartFacts, ChartMetadata, ChartSettings
from app.calc.moon_window import CivilInterval, LunarPada, MoonValues, MoonWindow
from app.db.models.profile import InputCalendar, TimeCertainty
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


def test_window_preserves_joint_padas_and_rejects_empty_intersection():
    bride, groom = _window(), _window()
    result = prepare_milan_inputs(bride=bride, groom=groom)
    assert result.bride.possible_padas == (35, 36)
    assert result.bride.sign_nakshatra_pairs == ((3, 8), (4, 9))
    assert result.bride.longitude_interval is None
    assert result.bride.time_certainty == TimeCertainty.UNKNOWN
    window = bride.moon.model_copy(update={"signs": MoonValues(status="stable", possible=(3,))})
    narrowed = bride.model_copy(update={"moon": window})
    assert prepare_milan_inputs(bride=narrowed, groom=groom).bride.possible_padas == (35,)
    inconsistent = window.model_copy(
        update={
            "padas": MoonValues(status="stable", possible=(LunarPada(nakshatra="Magha", pada=1),))
        }
    )
    with pytest.raises(MilanInputUnavailable, match="invalid_moon_evidence"):
        prepare_milan_inputs(bride=bride.model_copy(update={"moon": inconsistent}), groom=groom)


def test_stable_window_without_padas_retains_full_feasible_arcs():
    bride = _window()
    window = bride.moon.model_copy(
        update={
            "signs": MoonValues(status="stable", possible=(9,)),
            "nakshatras": MoonValues(status="stable", possible=("Uttara Ashadha",)),
            "padas": MoonValues(status="unavailable", possible=()),
        }
    )
    result = prepare_milan_inputs(bride=bride.model_copy(update={"moon": window}), groom=_window())
    assert result.bride.possible_padas == (81, 82, 83)
    assert result.bride.sign_nakshatra_pairs == ((9, 20),)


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
    with pytest.raises(MilanInputUnavailable, match="incompatible_moon_methods"):
        prepare_milan_inputs(bride=bride, groom=_window())
    groom.chart.settings = ChartSettings(ayanamsha=AyanamshaMode.RAMAN)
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


def test_window_without_swiss_source_is_unavailable():
    bride = _window()
    unavailable = bride.moon.model_copy(update={"ephemeris_source": None})
    with pytest.raises(MilanInputUnavailable, match="unverified_moon_source"):
        prepare_milan_inputs(bride=bride.model_copy(update={"moon": unavailable}), groom=_window())
