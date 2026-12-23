"""Versioned demonstration grants. Free is implicit for all accounts."""

import sqlalchemy as sa
from alembic import op

revision = "0021_subscriptions"
down_revision = "0020_quality_observations"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.create_table(
        "subscriptions",
        sa.Column(
            "account_id", sa.Uuid(), sa.ForeignKey("users.id", ondelete="CASCADE"), primary_key=True
        ),
        sa.Column("revision", sa.Uuid(), nullable=False, unique=True),
        sa.Column("plan", sa.String(16), nullable=False),
        sa.Column("version", sa.Integer(), nullable=False),
        sa.Column("activated_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("valid_until", sa.DateTime(timezone=True), nullable=False),
        sa.Column("ended_at", sa.DateTime(timezone=True)),
        sa.CheckConstraint("plan = 'plus' AND version = 1", name="subscription_plan"),
        sa.CheckConstraint("valid_until > activated_at", name="subscription_period"),
        sa.CheckConstraint(
            "ended_at IS NULL OR (ended_at >= activated_at AND ended_at < valid_until)",
            name="subscription_end",
        ),
    )


def downgrade() -> None:
    op.drop_table("subscriptions")
