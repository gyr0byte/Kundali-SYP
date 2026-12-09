"""Read-only sign and house derivations from owned chart snapshots."""

from typing import Literal
from uuid import UUID

from pydantic import BaseModel

from app.calc.ayanamsha import AyanamshaMode
from app.calc.divisional import Division
from app.calc.ephemeris import CelestialBody, EphemerisSource, NodeType
from app.db.models.profile import TimeCertainty

PositionStatus = Literal["established", "conditional", "uncertain", "unavailable"]
PositionReason = Literal[
    "rounded_boundary",
    "unsupported_precision",
    "missing_geometry",
    "moon_window_uncertain",
    "moon_window_unavailable",
]


class DivisionalPosition(BaseModel):
    sign_index: int | None = None
    possible_signs: tuple[int, ...] = ()
    status: PositionStatus
    reason: PositionReason | None = None
    natal_boundary_distance_degrees: tuple[float, float] | None = None


class DivisionalPlacement(DivisionalPosition):
    body: CelestialBody
    house: int | None = None


class DivisionalResponse(BaseModel):
    snapshot_id: UUID
    chart_id: str
    profile_revision: int
    is_current_profile_revision: bool
    division: Division
    method: str
    mode: Literal["timed", "moon_only"]
    time_certainty: TimeCertainty
    ayanamsha: AyanamshaMode
    node_type: NodeType | None = None
    ephemeris_source: EphemerisSource | None
    source_version: str
    house_system: Literal["whole_sign"] = "whole_sign"
    lagna: DivisionalPosition | None
    placements: tuple[DivisionalPlacement, ...]
