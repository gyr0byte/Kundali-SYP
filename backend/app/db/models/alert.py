"""Opted-in transit subscriptions, global crossings, and private inbox entries."""

from datetime import datetime
from typing import Literal
from uuid import UUID, uuid4

from sqlalchemy import (
    Boolean,
    CheckConstraint,
    DateTime,
    ForeignKey,
    Index,
    SmallInteger,
    String,
    UniqueConstraint,
    text,
)
from sqlalchemy.orm import Mapped, mapped_column

from app.calc.ayanamsha import AyanamshaMode
from app.calc.ephemeris import BodyEphemerisSource, CelestialBody, NodeType
from app.calc.transits import IngressDirection
from app.db.base import Base

type AlertEventType = Literal["ingress"]

# Persisted bit assignments. Keep these stable if the supported list expands.
BODY_BITS = {
    CelestialBody.SUN: 1,
    CelestialBody.MOON: 2,
    CelestialBody.MARS: 4,
    CelestialBody.MERCURY: 8,
    CelestialBody.JUPITER: 16,
    CelestialBody.VENUS: 32,
    CelestialBody.SATURN: 64,
    CelestialBody.RAHU: 128,
    CelestialBody.KETU: 256,
}


class AlertSubscription(Base):
    __tablename__ = "alert_subscriptions"
    __table_args__ = (
        CheckConstraint("body_mask BETWEEN 1 AND 511", name="ck_alert_subscription_bodies"),
        CheckConstraint("event_type = 'ingress'", name="ck_alert_subscription_event_type"),
        Index(
            "uq_alert_subscription_general",
            "owner_id",
            unique=True,
            postgresql_where=text("snapshot_id IS NULL"),
            sqlite_where=text("snapshot_id IS NULL"),
        ),
        Index(
            "uq_alert_subscription_snapshot",
            "owner_id",
            "snapshot_id",
            unique=True,
            postgresql_where=text("snapshot_id IS NOT NULL"),
            sqlite_where=text("snapshot_id IS NOT NULL"),
        ),
        Index("ix_alert_subscription_snapshot", "snapshot_id"),
        Index("ix_alert_subscription_owner", "owner_id", "id"),
        Index(
            "ix_alert_subscription_enabled",
            "event_type",
            "id",
            postgresql_where=text("enabled"),
            sqlite_where=text("enabled"),
        ),
    )

    id: Mapped[UUID] = mapped_column(primary_key=True, default=uuid4)
    owner_id: Mapped[UUID] = mapped_column(ForeignKey("users.id", ondelete="CASCADE"))
    snapshot_id: Mapped[UUID | None] = mapped_column(
        ForeignKey("chart_snapshots.id", ondelete="CASCADE")
    )
    event_type: Mapped[AlertEventType] = mapped_column(String(16))
    body_mask: Mapped[int] = mapped_column(SmallInteger)
    enabled: Mapped[bool] = mapped_column(Boolean)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True))
    effective_at: Mapped[datetime] = mapped_column(DateTime(timezone=True))


class TransitEvent(Base):
    __tablename__ = "transit_events"
    __table_args__ = (
        CheckConstraint("event_type = 'ingress'", name="ck_transit_event_type"),
        CheckConstraint(
            "body IN ('sun','moon','mars','mercury','jupiter','venus','saturn','rahu','ketu')",
            name="ck_transit_event_body",
        ),
        CheckConstraint(
            "ayanamsha IN ('lahiri','lahiri_1940','raman','krishnamurti') "
            "AND node_type IN ('mean','true') AND ephemeris_source IN ('swieph','moshier')",
            name="ck_transit_event_conventions",
        ),
        CheckConstraint(
            "from_sign_index BETWEEN 0 AND 11 AND to_sign_index BETWEEN 0 AND 11 AND "
            "((direction = 'direct' AND to_sign_index = (from_sign_index + 1) % 12) OR "
            "(direction = 'retrograde' AND from_sign_index = (to_sign_index + 1) % 12))",
            name="ck_transit_event_crossing",
        ),
        UniqueConstraint(
            "event_type",
            "body",
            "ayanamsha",
            "node_type",
            "at_utc",
            "direction",
            "to_sign_index",
            name="uq_transit_event_crossing",
        ),
    )

    id: Mapped[str] = mapped_column(String(120), primary_key=True)
    event_type: Mapped[AlertEventType] = mapped_column(String(16))
    body: Mapped[CelestialBody] = mapped_column(String(8))
    at_utc: Mapped[datetime] = mapped_column(DateTime(timezone=True))
    from_sign_index: Mapped[int] = mapped_column(SmallInteger)
    to_sign_index: Mapped[int] = mapped_column(SmallInteger)
    direction: Mapped[IngressDirection] = mapped_column(String(10))
    ayanamsha: Mapped[AyanamshaMode] = mapped_column(String(16))
    node_type: Mapped[NodeType] = mapped_column(String(4))
    ephemeris_source: Mapped[BodyEphemerisSource] = mapped_column(String(8))


class AlertNotification(Base):
    __tablename__ = "alert_notifications"
    __table_args__ = (
        UniqueConstraint("subscription_id", "event_id", name="uq_alert_notification_delivery"),
        CheckConstraint("lagna_house BETWEEN 1 AND 12", name="ck_alert_notification_lagna"),
        CheckConstraint("moon_house BETWEEN 1 AND 12", name="ck_alert_notification_moon"),
        Index("ix_alert_notification_subscription", "subscription_id", "created_at", "id"),
    )

    id: Mapped[UUID] = mapped_column(primary_key=True, default=uuid4)
    subscription_id: Mapped[UUID] = mapped_column(
        ForeignKey("alert_subscriptions.id", ondelete="CASCADE")
    )
    event_id: Mapped[str] = mapped_column(ForeignKey("transit_events.id"))
    lagna_house: Mapped[int | None] = mapped_column(SmallInteger)
    moon_house: Mapped[int | None] = mapped_column(SmallInteger)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True))
    read_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
