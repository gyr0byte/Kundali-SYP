"""Bounded transit calculations and Whole Sign overlays from saved evidence."""

import asyncio
from collections.abc import Callable
from concurrent.futures import ThreadPoolExecutor
from datetime import datetime, timedelta
from threading import BoundedSemaphore
from typing import Literal

from app.api.schemas.chart import ChartSnapshotResponse, SnapshotResponse
from app.api.schemas.transit import (
    TransitHouse,
    TransitHouseOverlay,
    TransitHousePossibility,
    TransitIngressEvent,
    TransitIngressQuery,
    TransitIngressResponse,
    TransitOverlayResponse,
    TransitPositionQuery,
    TransitPositionResponse,
    TransitPositionsResponse,
    TransitSettings,
    TransitSnapshotContext,
)
from app.calc.ephemeris import BodyEphemerisSource, CelestialBody, EphemerisSource, NodeType
from app.calc.facts import (
    ENGINE_VERSION,
    ChartFactLagna,
    ChartFactPlacement,
    ChartFactSensitivity,
)
from app.calc.houses import house_of
from app.calc.transits import IngressEvent, calculate_transit_positions, search_ingresses
from app.db.models.profile import TimeCertainty

DEFAULT_INGRESS_SPAN = timedelta(days=30)
MAX_INGRESS_SPAN = timedelta(days=90)
MAX_INGRESS_COST = timedelta(days=270)

# Admission is process-wide and occurs before submitting to the transit worker.
_transit_slot = BoundedSemaphore(1)
_transit_executor = ThreadPoolExecutor(max_workers=1, thread_name_prefix="transit")


class TransitBusyError(RuntimeError):
    """The process already has an active transit calculation."""


class TransitSettingsConflictError(ValueError):
    """Requested conventions conflict with those available for the snapshot."""


def _observe_worker_result[T](result: asyncio.Future[T]) -> None:
    # If the request was cancelled, retrieve any later worker exception without logging it.
    if not result.cancelled():
        result.exception()


async def run_transit_calculation[T](calculate: Callable[[], T]) -> T:
    if not _transit_slot.acquire(blocking=False):
        raise TransitBusyError
    try:
        worker = _transit_executor.submit(calculate)
    except BaseException:
        _transit_slot.release()
        raise
    worker.add_done_callback(lambda _: _transit_slot.release())
    result = asyncio.wrap_future(worker)
    result.add_done_callback(_observe_worker_result)
    return await asyncio.shield(result)


def ingress_parameters(
    query: TransitIngressQuery, now: datetime
) -> tuple[tuple[CelestialBody, ...], datetime, datetime]:
    if query.planets is None:
        bodies = tuple(CelestialBody)
    else:
        try:
            if not query.planets.isascii():
                raise ValueError
            bodies = tuple(
                dict.fromkeys(
                    CelestialBody(name.strip().lower()) for name in query.planets.split(",")
                )
            )
        except ValueError:
            raise ValueError("Select supported comma-separated transit bodies") from None

    start = query.start if query.start is not None else now
    try:
        end = query.end if query.end is not None else start + DEFAULT_INGRESS_SPAN
    except OverflowError:
        raise ValueError("Ingress search end is outside the UTC datetime range") from None
    span = end - start
    if not timedelta(0) < span <= MAX_INGRESS_SPAN:
        raise ValueError("Ingress search must span more than zero and at most 90 days")
    if span * len(bodies) > MAX_INGRESS_COST:
        raise ValueError("Ingress search exceeds 270 body-days")
    return bodies, start, end


def transit_positions(at: datetime, settings: TransitSettings) -> TransitPositionsResponse:
    result = calculate_transit_positions(
        at, ayanamsha=settings.ayanamsha, node_type=settings.node_type
    )
    return TransitPositionsResponse(
        at_utc=result.at_utc,
        julian_day=result.julian_day,
        engine_version=ENGINE_VERSION,
        settings=settings,
        ephemeris_source=result.ephemeris_source,
        positions=tuple(TransitPositionResponse.model_validate(pos) for pos in result.positions),
    )


def transit_ingresses(
    bodies: tuple[CelestialBody, ...],
    start: datetime,
    end: datetime,
    evaluated_at: datetime,
    settings: TransitSettings,
) -> TransitIngressResponse:
    sources: dict[CelestialBody, BodyEphemerisSource] = {}
    events: list[IngressEvent] = []
    for body in bodies:
        result = search_ingresses(
            body, start, end, ayanamsha=settings.ayanamsha, node_type=settings.node_type
        )
        sources[body] = result.ephemeris_source
        events.extend(result.events)
    events.sort(key=lambda event: (event.at_utc, event.body))
    return TransitIngressResponse(
        evaluated_at=evaluated_at,
        start_utc=start,
        end_utc_exclusive=end,
        engine_version=ENGINE_VERSION,
        settings=settings,
        ephemeris_sources=sources,
        events=tuple(TransitIngressEvent.model_validate(event) for event in events),
    )


def _house_overlay(
    positions: tuple[TransitPositionResponse, ...],
    reference_signs: tuple[int, ...],
    *,
    conditional: bool,
) -> TransitHouseOverlay:
    if not reference_signs:
        return TransitHouseOverlay(status="unavailable")
    return TransitHouseOverlay(
        status="conditional" if conditional else "established",
        possibilities=tuple(
            TransitHousePossibility(
                reference_sign_index=sign,
                houses=tuple(
                    TransitHouse(body=position.body, house=house_of(position.longitude, sign * 30))
                    for position in positions
                ),
            )
            for sign in reference_signs
        ),
    )


def transit_overlay(
    snapshot: SnapshotResponse,
    query: TransitPositionQuery,
    at: datetime,
) -> TransitOverlayResponse:
    lagna_signs: tuple[int, ...] = ()
    boundary_sensitive = None
    natal_engine_version = None
    natal_source: EphemerisSource | None
    moon_window_method: Literal["moon-civil-window-v1"] | None = None
    moon_signs: tuple[int, ...]
    node_source: Literal["snapshot", "transit_default"]
    if isinstance(snapshot, ChartSnapshotResponse):
        chart = snapshot.chart
        settings = TransitSettings(
            ayanamsha=chart.settings.ayanamsha, node_type=chart.settings.node_type
        )
        node_source = "snapshot"
        natal_source = chart.metadata.ephemeris_source
        natal_engine_version = chart.engine_version
        lagna = next(fact for fact in chart.facts if isinstance(fact, ChartFactLagna))
        moon = next(
            fact
            for fact in chart.facts
            if isinstance(fact, ChartFactPlacement) and fact.planet == "Moon"
        )
        lagna_signs = (lagna.sign_index,)
        moon_signs = (moon.sign_index,)
        conditional = snapshot.time_certainty == TimeCertainty.APPROXIMATE
        boundary_sensitive = any(isinstance(fact, ChartFactSensitivity) for fact in chart.facts)
    else:
        # Moon-only v2 stores ayanamsha. It has no node convention or ascendant.
        settings = TransitSettings(ayanamsha=snapshot.moon.ayanamsha, node_type=NodeType.MEAN)
        node_source = "transit_default"
        natal_source = snapshot.moon.ephemeris_source
        moon_window_method = snapshot.moon.method
        evidence = snapshot.moon.signs
        moon_signs = evidence.possible if evidence.status != "unavailable" else ()
        conditional = evidence.status != "stable" or len(moon_signs) != 1

    if (query.ayanamsha is not None and query.ayanamsha != settings.ayanamsha) or (
        query.node_type is not None and query.node_type != settings.node_type
    ):
        raise TransitSettingsConflictError

    positions = transit_positions(at, settings)
    return TransitOverlayResponse(
        **positions.model_dump(),
        snapshot=TransitSnapshotContext(
            snapshot_id=snapshot.snapshot_id,
            schema_version=snapshot.schema_version,
            profile_revision=snapshot.profile_revision,
            is_current_profile_revision=snapshot.is_current_profile_revision,
            time_certainty=snapshot.time_certainty,
            ephemeris_source=natal_source,
            natal_engine_version=natal_engine_version,
            moon_window_method=moon_window_method,
        ),
        node_type_source=node_source,
        lagna_boundary_sensitive=boundary_sensitive,
        lagna=_house_overlay(positions.positions, lagna_signs, conditional=conditional),
        natal_moon=_house_overlay(positions.positions, moon_signs, conditional=conditional),
    )
