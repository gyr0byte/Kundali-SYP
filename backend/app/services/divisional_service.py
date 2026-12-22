"""Derive divisional placements only after the standard snapshot verification."""

from app.api.schemas.chart import MoonSnapshotResponse, SnapshotResponse
from app.api.schemas.divisional import (
    DivisionalPlacement,
    DivisionalPosition,
    DivisionalResponse,
)
from app.calc.divisional import (
    Division,
    divide_stored_longitude,
    division_rule,
    saved_nodes_share_axis,
    signs_for_lunar_padas,
)
from app.calc.ephemeris import CelestialBody
from app.calc.facts import ChartFactLagna, ChartFactPlacement
from app.calc.nakshatra import NAKSHATRA_NAMES
from app.calc.stored_longitude import SIX_DECIMAL_ENGINE_VERSIONS
from app.db.models.profile import TimeCertainty


def _position(
    division: Division,
    longitude: float | None,
    known_precision: bool,
    certainty: TimeCertainty,
) -> DivisionalPosition:
    if not known_precision:
        return DivisionalPosition(status="unavailable", reason="unsupported_precision")
    if longitude is None:
        return DivisionalPosition(status="unavailable", reason="missing_geometry")
    saved = divide_stored_longitude(division, longitude)
    sign = saved.possible_signs[0] if len(saved.possible_signs) == 1 else None
    return DivisionalPosition(
        sign_index=sign,
        possible_signs=saved.possible_signs,
        status=(
            "uncertain"
            if sign is None
            else "conditional"
            if certainty == TimeCertainty.APPROXIMATE
            else "established"
        ),
        reason="rounded_boundary" if sign is None else None,
        natal_boundary_distance_degrees=saved.boundary_distance_degrees,
    )


def _moon_placement(snapshot: MoonSnapshotResponse, division: Division) -> DivisionalPlacement:
    window = snapshot.moon
    padas = window.padas.possible
    if window.ephemeris_source is None or not padas or window.padas.status == "unavailable":
        return DivisionalPlacement(
            body=CelestialBody.MOON, status="unavailable", reason="moon_window_unavailable"
        )
    if any(not 1 <= entry.pada <= 4 for entry in padas):
        raise ValueError("Invalid saved Moon pada")
    bins = tuple(4 * NAKSHATRA_NAMES.index(entry.nakshatra) + entry.pada - 1 for entry in padas)
    # All three summaries come from the same civil-window enclosure.
    spans = window.utc_intervals
    if (
        not spans
        or any(span.start_utc >= span.end_utc_exclusive for span in spans)
        or sum((span.end_utc_exclusive - span.start_utc).total_seconds() for span in spans)
        != window.duration_seconds
        or len(set(bins)) != len(bins)
        or set(window.signs.possible) != {index // 9 for index in bins}
        or set(window.nakshatras.possible) != {entry.nakshatra for entry in padas}
        or any(
            group.status != ("stable" if len(group.possible) == 1 else "uncertain")
            for group in (window.signs, window.nakshatras, window.padas)
        )
    ):
        return DivisionalPlacement(
            body=CelestialBody.MOON, status="unavailable", reason="moon_window_unavailable"
        )
    possible = signs_for_lunar_padas(division, bins)
    if len(possible) != 1:
        return DivisionalPlacement(
            body=CelestialBody.MOON,
            possible_signs=possible,
            status="uncertain",
            reason="moon_window_uncertain",
        )
    return DivisionalPlacement(
        body=CelestialBody.MOON,
        sign_index=possible[0],
        possible_signs=possible,
        status="conditional",
    )


def derive_snapshot_division(snapshot: SnapshotResponse, division: Division) -> DivisionalResponse:
    method = division_rule(division).method
    if isinstance(snapshot, MoonSnapshotResponse):
        return DivisionalResponse(
            snapshot_id=snapshot.snapshot_id,
            chart_id=snapshot.moon.chart_id,
            profile_revision=snapshot.profile_revision,
            is_current_profile_revision=snapshot.is_current_profile_revision,
            division=division,
            method=method,
            mode="moon_only",
            time_certainty=snapshot.time_certainty,
            ayanamsha=snapshot.moon.ayanamsha,
            ephemeris_source=snapshot.moon.ephemeris_source,
            source_version=snapshot.moon.method,
            lagna=None,
            placements=(_moon_placement(snapshot, division),),
        )

    chart = snapshot.chart
    saved_lagna = [fact for fact in chart.facts if isinstance(fact, ChartFactLagna)]
    saved_placements: dict[CelestialBody, float] = {}
    for fact in chart.facts:
        if isinstance(fact, ChartFactPlacement):
            body = CelestialBody(fact.planet.lower())
            if body in saved_placements:
                raise ValueError("Duplicate saved body")
            saved_placements[body] = fact.longitude
    if len(saved_lagna) > 1:
        raise ValueError("Duplicate saved lagna")

    known_precision = chart.engine_version in SIX_DECIMAL_ENGINE_VERSIONS
    rahu = saved_placements.get(CelestialBody.RAHU)
    ketu = saved_placements.get(CelestialBody.KETU)
    if known_precision and rahu is not None and ketu is not None:
        if not saved_nodes_share_axis(rahu, ketu):
            raise ValueError("Saved lunar nodes do not share a natal axis")
    lagna = _position(
        division,
        saved_lagna[0].longitude if saved_lagna else None,
        known_precision,
        snapshot.time_certainty,
    )
    placements = []
    for body in CelestialBody:
        position = _position(
            division, saved_placements.get(body), known_precision, snapshot.time_certainty
        )
        sign, asc = position.sign_index, lagna.sign_index
        placements.append(
            DivisionalPlacement(
                **position.model_dump(),
                body=body,
                house=((sign - asc) % 12) + 1 if sign is not None and asc is not None else None,
            )
        )

    return DivisionalResponse(
        snapshot_id=snapshot.snapshot_id,
        chart_id=chart.chart_id,
        profile_revision=snapshot.profile_revision,
        is_current_profile_revision=snapshot.is_current_profile_revision,
        division=division,
        method=method,
        mode="timed",
        time_certainty=snapshot.time_certainty,
        ayanamsha=chart.settings.ayanamsha,
        node_type=chart.settings.node_type,
        ephemeris_source=chart.metadata.ephemeris_source,
        source_version=chart.engine_version,
        lagna=lagna,
        placements=tuple(placements),
    )
