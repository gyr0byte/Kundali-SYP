"""Support transit stations and durable scheduler progress."""

import sqlalchemy as sa
from alembic import op

revision = "0011_transit_scheduler"
down_revision = "0010_transit_alerts"
branch_labels = None
depends_on = None

_INGRESS = "event_type = 'ingress'"
_TYPES = "event_type IN ('ingress', 'station_retro', 'station_direct')"
_SIGNS = "from_sign_index BETWEEN 0 AND 11 AND to_sign_index BETWEEN 0 AND 11"
_ADJACENT = (
    "((direction = 'direct' AND to_sign_index = (from_sign_index + 1) % 12) OR "
    "(direction = 'retrograde' AND from_sign_index = (to_sign_index + 1) % 12))"
)
_STATION = (
    "(from_sign_index = to_sign_index AND "
    "((event_type = 'station_direct' AND direction = 'direct') OR "
    "(event_type = 'station_retro' AND direction = 'retrograde')))"
)


def _replace_alert_rules(*, stations: bool) -> None:
    for name in ("uq_alert_subscription_general", "uq_alert_subscription_snapshot"):
        op.drop_index(name, table_name="alert_subscriptions")
    op.drop_index("ix_alert_subscription_enabled", table_name="alert_subscriptions")
    for name, columns, predicate in (
        ("uq_alert_subscription_general", ["owner_id"], "snapshot_id IS NULL"),
        ("uq_alert_subscription_snapshot", ["owner_id", "snapshot_id"], "snapshot_id IS NOT NULL"),
        ("ix_alert_subscription_enabled", ["id"] if stations else ["event_type", "id"], "enabled"),
    ):
        unique = name.startswith("uq_")
        if unique and stations:
            columns.append("event_type")
        op.create_index(
            name, "alert_subscriptions", columns, unique=unique, postgresql_where=sa.text(predicate)
        )
    for table, name, definition in (
        (
            "alert_subscriptions",
            "ck_alert_subscription_event_type",
            _TYPES if stations else _INGRESS,
        ),
        ("transit_events", "ck_transit_event_type", _TYPES if stations else _INGRESS),
        (
            "transit_events",
            "ck_transit_event_crossing",
            f"{_SIGNS} AND (({_INGRESS} AND {_ADJACENT}) OR {_STATION})"
            if stations
            else f"{_SIGNS} AND {_ADJACENT}",
        ),
    ):
        op.drop_constraint(name, table, type_="check")
        op.create_check_constraint(name, table, definition)


def upgrade() -> None:
    _replace_alert_rules(stations=True)
    progress = op.create_table(
        "transit_scheduler_progress",
        sa.Column("id", sa.SmallInteger(), primary_key=True, autoincrement=False),
        sa.Column("window_start", sa.DateTime(timezone=True)),
        sa.Column("window_end", sa.DateTime(timezone=True)),
        sa.Column("after_subscription_id", sa.Uuid()),
        sa.CheckConstraint("id = 1", name="ck_transit_scheduler_singleton"),
        sa.CheckConstraint(
            "(window_end IS NULL AND after_subscription_id IS NULL) OR "
            "(window_start IS NOT NULL AND window_end IS NOT NULL AND window_end > window_start)",
            name="ck_transit_scheduler_window",
        ),
    )
    op.bulk_insert(progress, [{"id": 1}])


def downgrade() -> None:
    op.execute("""DO $$ BEGIN
        IF EXISTS (SELECT FROM alert_subscriptions WHERE event_type <> 'ingress')
           OR EXISTS (SELECT FROM transit_events WHERE event_type <> 'ingress') THEN
            RAISE EXCEPTION 'Station subscriptions and events prevent downgrade to 0010';
        END IF;
    END $$""")
    _replace_alert_rules(stations=False)
    op.drop_table("transit_scheduler_progress")
