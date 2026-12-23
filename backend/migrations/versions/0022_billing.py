"""Sandbox checkout, payment evidence and receipts."""

import sqlalchemy as sa
from alembic import op

revision = "0022_billing"
down_revision = "0021_subscriptions"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.create_table(
        "payment_orders",
        sa.Column("id", sa.Uuid(), primary_key=True),
        sa.Column(
            "account_id",
            sa.Uuid(),
            sa.ForeignKey("users.id", ondelete="CASCADE"),
            nullable=False,
            index=True,
        ),
        sa.Column("request_id", sa.Uuid(), nullable=False),
        sa.Column("provider", sa.String(10), nullable=False),
        sa.Column("scenario", sa.String(16)),
        sa.Column("reference", sa.String(100)),
        sa.Column("proof", sa.String(100)),
        sa.Column("transaction", sa.String(100)),
        sa.Column("amount", sa.Integer(), nullable=False),
        sa.Column("currency", sa.String(3), nullable=False),
        sa.Column("plan", sa.String(16), nullable=False),
        sa.Column("version", sa.Integer(), nullable=False),
        sa.Column("days", sa.Integer(), nullable=False),
        sa.Column("state", sa.String(16), nullable=False),
        sa.Column("review", sa.String(32)),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("expires_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("verified_at", sa.DateTime(timezone=True)),
        sa.UniqueConstraint("account_id", "request_id"),
        sa.UniqueConstraint("provider", "reference"),
        sa.UniqueConstraint("provider", "transaction"),
        sa.CheckConstraint(
            "amount > 0 AND currency='NPR' AND plan='plus' AND version=1 AND days=30"
        ),
        sa.CheckConstraint("provider IN ('mock','esewa','khalti')"),
        sa.CheckConstraint(
            "state IN ('initiated','pending','delivered','failed',"
            "'expired','cancelled','review','refunded')"
        ),
        sa.CheckConstraint("expires_at > created_at"),
        sa.CheckConstraint("state != 'delivered' OR verified_at IS NOT NULL"),
    )
    op.create_table(
        "payment_periods",
        sa.Column(
            "order_id",
            sa.Uuid(),
            sa.ForeignKey("payment_orders.id", ondelete="CASCADE"),
            primary_key=True,
        ),
        sa.Column("receipt", sa.Uuid(), nullable=False, unique=True),
        sa.Column("starts_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("ends_at", sa.DateTime(timezone=True), nullable=False),
        sa.CheckConstraint("ends_at > starts_at"),
    )
    op.create_table(
        "payment_events",
        sa.Column("id", sa.Uuid(), primary_key=True),
        sa.Column(
            "order_id",
            sa.Uuid(),
            sa.ForeignKey("payment_orders.id", ondelete="CASCADE"),
            nullable=False,
            index=True,
        ),
        sa.Column("kind", sa.String(32), nullable=False),
        sa.Column("at", sa.DateTime(timezone=True), nullable=False),
    )


def downgrade() -> None:
    op.drop_table("payment_events")
    op.drop_table("payment_periods")
    op.drop_table("payment_orders")
