"""Add independent transit email consent and durable deduplication."""

import sqlalchemy as sa
from alembic import op

revision = "0014_transit_email"
down_revision = "0013_transactional_email"
branch_labels = None
depends_on = None

_ACCOUNT_PURPOSE = (
    "(priority = 0 AND reset_token_id IS NOT NULL) OR "
    + "(priority = 1 AND reset_token_id IS NULL)"
)
_PURPOSE = (
    "(priority = 0 AND reset_token_id IS NOT NULL AND notification_id IS NULL) OR "
    "(priority = 1 AND reset_token_id IS NULL AND notification_id IS NULL) OR "
    "(priority = 2 AND reset_token_id IS NULL AND notification_id IS NOT NULL)"
)


def upgrade() -> None:
    op.add_column(
        "alert_subscriptions", sa.Column("email_effective_at", sa.DateTime(timezone=True))
    )
    op.add_column(
        "alert_notifications",
        sa.Column("in_app", sa.Boolean(), server_default=sa.true(), nullable=False),
    )
    op.create_index(
        "ix_alert_subscription_email",
        "alert_subscriptions",
        ["id"],
        postgresql_where=sa.text("email_effective_at IS NOT NULL"),
        sqlite_where=sa.text("email_effective_at IS NOT NULL"),
    )
    op.create_table(
        "transit_email_deliveries",
        sa.Column(
            "user_id", sa.Uuid(), sa.ForeignKey("users.id", ondelete="CASCADE"), primary_key=True
        ),
        sa.Column("event_id", sa.String(120), sa.ForeignKey("transit_events.id"), primary_key=True),
        sa.Column("queued_at", sa.DateTime(timezone=True), nullable=False),
    )
    op.create_index("ix_transit_email_deliveries_queued", "transit_email_deliveries", ["queued_at"])
    op.create_table(
        "email_provider_cooldowns",
        sa.Column("provider", sa.String(), primary_key=True),
        sa.Column("until", sa.DateTime(timezone=True), nullable=False),
    )
    with op.batch_alter_table("email_outbox") as batch:
        batch.add_column(sa.Column("notification_id", sa.Uuid()))
        batch.create_foreign_key(
            "fk_email_outbox_notification",
            "alert_notifications",
            ["notification_id"],
            ["id"],
            ondelete="CASCADE",
        )
        batch.create_unique_constraint("uq_email_outbox_notification", ["notification_id"])
        batch.drop_constraint("ck_email_outbox_purpose", type_="check")
        batch.create_check_constraint("ck_email_outbox_purpose", _PURPOSE)


def downgrade() -> None:
    op.execute("DELETE FROM email_outbox WHERE priority = 2")
    with op.batch_alter_table("email_outbox") as batch:
        batch.drop_constraint("ck_email_outbox_purpose", type_="check")
        batch.drop_constraint("uq_email_outbox_notification", type_="unique")
        batch.drop_constraint("fk_email_outbox_notification", type_="foreignkey")
        batch.drop_column("notification_id")
        batch.create_check_constraint("ck_email_outbox_purpose", _ACCOUNT_PURPOSE)
    op.execute("DELETE FROM alert_notifications WHERE NOT in_app")
    op.drop_table("email_provider_cooldowns")
    op.drop_table("transit_email_deliveries")
    op.drop_column("alert_notifications", "in_app")
    op.drop_index("ix_alert_subscription_email", table_name="alert_subscriptions")
    op.drop_column("alert_subscriptions", "email_effective_at")
