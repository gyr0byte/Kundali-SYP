"""Add transit subscriptions, stable ingress events, and in-app notifications."""

import sqlalchemy as sa
from alembic import op

revision = "0010_transit_alerts"
down_revision = "0009_knowledge_publication"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.create_table(
        "alert_subscriptions",
        sa.Column("id", sa.Uuid(), primary_key=True),
        sa.Column(
            "owner_id", sa.Uuid(), sa.ForeignKey("users.id", ondelete="CASCADE"), nullable=False
        ),
        sa.Column(
            "snapshot_id", sa.Uuid(), sa.ForeignKey("chart_snapshots.id", ondelete="CASCADE")
        ),
        sa.Column("event_type", sa.String(16), nullable=False),
        sa.Column("body_mask", sa.SmallInteger(), nullable=False),
        sa.Column("enabled", sa.Boolean(), nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("effective_at", sa.DateTime(timezone=True), nullable=False),
        sa.CheckConstraint("body_mask BETWEEN 1 AND 511", name="ck_alert_subscription_bodies"),
        sa.CheckConstraint("event_type = 'ingress'", name="ck_alert_subscription_event_type"),
    )
    for name, columns, predicate, unique in (
        ("uq_alert_subscription_general", ["owner_id"], "snapshot_id IS NULL", True),
        (
            "uq_alert_subscription_snapshot",
            ["owner_id", "snapshot_id"],
            "snapshot_id IS NOT NULL",
            True,
        ),
        ("ix_alert_subscription_enabled", ["event_type", "id"], "enabled", False),
    ):
        op.create_index(
            name,
            "alert_subscriptions",
            columns,
            unique=unique,
            postgresql_where=sa.text(predicate),
            sqlite_where=sa.text(predicate),
        )
    op.create_index("ix_alert_subscription_snapshot", "alert_subscriptions", ["snapshot_id"])
    op.create_index("ix_alert_subscription_owner", "alert_subscriptions", ["owner_id", "id"])
    op.create_table(
        "transit_events",
        sa.Column("id", sa.String(120), primary_key=True),
        sa.Column("event_type", sa.String(16), nullable=False),
        sa.Column("body", sa.String(8), nullable=False),
        sa.Column("at_utc", sa.DateTime(timezone=True), nullable=False),
        sa.Column("from_sign_index", sa.SmallInteger(), nullable=False),
        sa.Column("to_sign_index", sa.SmallInteger(), nullable=False),
        sa.Column("direction", sa.String(10), nullable=False),
        sa.Column("ayanamsha", sa.String(16), nullable=False),
        sa.Column("node_type", sa.String(4), nullable=False),
        sa.Column("ephemeris_source", sa.String(8), nullable=False),
        sa.CheckConstraint("event_type = 'ingress'", name="ck_transit_event_type"),
        sa.CheckConstraint(
            "body IN ('sun','moon','mars','mercury','jupiter','venus','saturn','rahu','ketu')",
            name="ck_transit_event_body",
        ),
        sa.CheckConstraint(
            "ayanamsha IN ('lahiri','lahiri_1940','raman','krishnamurti') "
            "AND node_type IN ('mean','true') AND ephemeris_source IN ('swieph','moshier')",
            name="ck_transit_event_conventions",
        ),
        sa.CheckConstraint(
            "from_sign_index BETWEEN 0 AND 11 AND to_sign_index BETWEEN 0 AND 11 AND "
            "((direction = 'direct' AND to_sign_index = (from_sign_index + 1) % 12) OR "
            "(direction = 'retrograde' AND from_sign_index = (to_sign_index + 1) % 12))",
            name="ck_transit_event_crossing",
        ),
        sa.UniqueConstraint(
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
    op.create_table(
        "alert_notifications",
        sa.Column("id", sa.Uuid(), primary_key=True),
        sa.Column(
            "subscription_id",
            sa.Uuid(),
            sa.ForeignKey("alert_subscriptions.id", ondelete="CASCADE"),
            nullable=False,
        ),
        sa.Column("event_id", sa.String(120), sa.ForeignKey("transit_events.id"), nullable=False),
        sa.Column("lagna_house", sa.SmallInteger()),
        sa.Column("moon_house", sa.SmallInteger()),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("read_at", sa.DateTime(timezone=True)),
        sa.UniqueConstraint("subscription_id", "event_id", name="uq_alert_notification_delivery"),
        sa.CheckConstraint("lagna_house BETWEEN 1 AND 12", name="ck_alert_notification_lagna"),
        sa.CheckConstraint("moon_house BETWEEN 1 AND 12", name="ck_alert_notification_moon"),
    )
    op.create_index(
        "ix_alert_notification_subscription",
        "alert_notifications",
        ["subscription_id", "created_at", "id"],
    )


def downgrade() -> None:
    op.drop_table("alert_notifications")
    op.drop_table("transit_events")
    op.drop_table("alert_subscriptions")
