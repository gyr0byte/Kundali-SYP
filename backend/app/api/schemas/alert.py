"""Owned transit alert preferences and in-app inbox contracts."""

from datetime import datetime
from typing import Annotated, Literal, Self
from uuid import UUID

from pydantic import (
    AfterValidator,
    BaseModel,
    BeforeValidator,
    ConfigDict,
    Field,
    StrictBool,
    model_validator,
)

from app.api.schemas.transit import TransitSettings
from app.calc.ephemeris import BodyEphemerisSource, CelestialBody
from app.calc.transits import IngressDirection, TransitEventType


def _unique_bodies(value: list[CelestialBody]) -> list[CelestialBody]:
    if len(set(value)) != len(value):
        raise ValueError("Select each body only once")
    return value


def _explicit_opt_in(value: object) -> Literal[True]:
    if value is not True:
        raise ValueError("Explicit opt-in is required")
    return True


type AlertBodies = Annotated[
    list[CelestialBody], Field(min_length=1, max_length=9), AfterValidator(_unique_bodies)
]


class AlertSubscriptionCreate(BaseModel):
    model_config = ConfigDict(extra="forbid")

    bodies: AlertBodies
    event_type: TransitEventType = TransitEventType.INGRESS
    snapshot_id: UUID | None = None
    opt_in: Annotated[Literal[True], BeforeValidator(_explicit_opt_in)]


class AlertSubscriptionUpdate(BaseModel):
    model_config = ConfigDict(extra="forbid")

    bodies: AlertBodies | None = None
    enabled: StrictBool | None = None
    email_enabled: StrictBool | None = None

    @model_validator(mode="after")
    def validate_update(self) -> Self:
        if not self.model_fields_set or any(
            getattr(self, name) is None for name in self.model_fields_set
        ):
            raise ValueError("Provide at least one preference and omit fields you are keeping")
        return self


class AlertNotificationUpdate(BaseModel):
    model_config = ConfigDict(extra="forbid")

    read: StrictBool


class AlertSubscriptionResponse(BaseModel):
    id: UUID
    snapshot_id: UUID | None
    event_type: TransitEventType
    bodies: tuple[CelestialBody, ...]
    enabled: bool
    email_enabled: bool = False
    email_availability: Literal["simulation", "unavailable"] = "unavailable"
    created_at: datetime
    effective_at: datetime


class AlertEventResponse(BaseModel):
    event_id: str
    event_type: TransitEventType
    body: CelestialBody
    at_utc: datetime
    from_sign_index: int
    to_sign_index: int
    direction: IngressDirection
    ephemeris_source: BodyEphemerisSource
    settings: TransitSettings


class AlertNotificationResponse(BaseModel):
    id: UUID
    subscription_id: UUID
    event: AlertEventResponse
    lagna_house: int | None
    moon_house: int | None
    created_at: datetime
    read_at: datetime | None


class AlertPageQuery(BaseModel):
    model_config = ConfigDict(extra="forbid")

    limit: int = Field(default=20, ge=1, le=100)
    offset: int = Field(default=0, ge=0, le=2_147_483_647)


class AlertInboxQuery(AlertPageQuery):
    state: Literal["read", "unread"] | None = None


class AlertReadUpdate(BaseModel):
    model_config = ConfigDict(extra="forbid")

    read: StrictBool


class AlertPage[T](BaseModel):
    items: list[T]
    total: int
    limit: int
    offset: int
