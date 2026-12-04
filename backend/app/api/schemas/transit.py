"""Query and response contracts for deterministic transits."""

import re
from datetime import UTC, datetime
from typing import Annotated, Literal
from uuid import UUID

from pydantic import BaseModel, BeforeValidator, ConfigDict, Field

from app.calc.ayanamsha import AyanamshaMode
from app.calc.ephemeris import BodyEphemerisSource, CelestialBody, EphemerisSource, NodeType
from app.calc.transits import INGRESS_METHOD, IngressDirection, Motion
from app.db.models.profile import TimeCertainty

_INSTANT_PATTERN = (
    r"^[0-9]{4}-[0-9]{2}-[0-9]{2}T[0-9]{2}:[0-9]{2}:[0-9]{2}"
    r"(\.[0-9]{1,6})?(Z|[+-]([01][0-9]|2[0-3]):[0-5][0-9])$"
)


def _parse_instant(value: object) -> datetime:
    if not isinstance(value, str) or not re.fullmatch(_INSTANT_PATTERN, value):
        raise ValueError("Use an ISO 8601 instant with an explicit UTC offset")
    try:
        return datetime.fromisoformat(value).astimezone(UTC)
    except (OverflowError, ValueError):
        raise ValueError("Invalid UTC instant") from None


_Instant = Annotated[
    datetime,
    BeforeValidator(
        _parse_instant,
        json_schema_input_type=Annotated[str, Field(pattern=_INSTANT_PATTERN, max_length=32)],
    ),
]


class _TransitQuery(BaseModel):
    model_config = ConfigDict(extra="forbid")

    ayanamsha: AyanamshaMode | None = None
    node_type: NodeType | None = None


class TransitPositionQuery(_TransitQuery):
    date: _Instant | None = Field(default=None, description="Evaluation instant. Defaults to now.")


class TransitIngressQuery(_TransitQuery):
    start: _Instant | None = Field(default=None, description="Inclusive start. Defaults to now.")
    end: _Instant | None = Field(
        default=None, description="Exclusive end. Defaults to start + 30 days."
    )
    planets: str | None = Field(
        default=None,
        max_length=128,
        description="Comma-separated body names, case-insensitive. Defaults to all nine bodies.",
    )


class TransitSettings(BaseModel):
    ayanamsha: AyanamshaMode = AyanamshaMode.LAHIRI
    node_type: NodeType = NodeType.MEAN


class TransitPositionResponse(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    body: CelestialBody
    longitude: float
    sign_index: int
    speed: float
    motion: Motion
    ephemeris_source: BodyEphemerisSource


class TransitPositionsResponse(BaseModel):
    at_utc: datetime
    julian_day: float
    engine_version: str
    settings: TransitSettings
    ephemeris_source: EphemerisSource
    positions: tuple[TransitPositionResponse, ...]


class TransitIngressEvent(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    event_id: str
    body: CelestialBody
    at_utc: datetime
    boundary_longitude: int
    from_sign_index: int
    to_sign_index: int
    direction: IngressDirection
    ephemeris_source: BodyEphemerisSource


class TransitIngressResponse(BaseModel):
    evaluated_at: datetime
    start_utc: datetime
    end_utc_exclusive: datetime
    engine_version: str
    method: Literal["ingress-v1"] = INGRESS_METHOD
    settings: TransitSettings
    ephemeris_sources: dict[CelestialBody, BodyEphemerisSource]
    events: tuple[TransitIngressEvent, ...]


class TransitSnapshotContext(BaseModel):
    snapshot_id: UUID
    schema_version: int
    profile_revision: int
    is_current_profile_revision: bool
    time_certainty: TimeCertainty
    ephemeris_source: EphemerisSource | None
    natal_engine_version: str | None
    moon_window_method: Literal["moon-civil-window-v1"] | None


class TransitHouse(BaseModel):
    body: CelestialBody
    house: int = Field(ge=1, le=12)


class TransitHousePossibility(BaseModel):
    reference_sign_index: int = Field(ge=0, le=11)
    houses: tuple[TransitHouse, ...]


class TransitHouseOverlay(BaseModel):
    status: Literal["established", "conditional", "unavailable"]
    possibilities: tuple[TransitHousePossibility, ...] = ()


class TransitOverlayResponse(TransitPositionsResponse):
    snapshot: TransitSnapshotContext
    house_system: Literal["whole_sign"] = "whole_sign"
    node_type_source: Literal["snapshot", "transit_default"]
    lagna_boundary_sensitive: bool | None
    lagna: TransitHouseOverlay
    natal_moon: TransitHouseOverlay
