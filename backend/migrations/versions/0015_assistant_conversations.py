"""Add owner-bound encrypted conversation history with cascading deletion."""

import sqlalchemy as sa
from alembic import op

revision = "0015_assistant_conversations"
down_revision = "0014_transit_email"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.create_index(
        "uq_conversation_profile_owner", "birth_profiles", ["id", "owner_id"], unique=True
    )
    op.create_index(
        "uq_conversation_snapshot_binding",
        "chart_snapshots",
        ["id", "profile_id", "profile_revision"],
        unique=True,
    )
    op.create_table(
        "assistant_conversations",
        sa.Column("id", sa.Uuid(), primary_key=True),
        sa.Column(
            "owner_id", sa.Uuid(), sa.ForeignKey("users.id", ondelete="CASCADE"), nullable=False
        ),
        sa.Column("scope", sa.String(12), nullable=False),
        sa.Column("snapshot_id", sa.Uuid()),
        sa.Column("profile_id", sa.Uuid()),
        sa.Column("snapshot_revision", sa.Integer()),
        sa.Column("title_enc", sa.LargeBinary(), nullable=False),
        sa.Column("revision", sa.Integer(), nullable=False),
        sa.Column("turn_count", sa.Integer(), nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("updated_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("expires_at", sa.DateTime(timezone=True), nullable=False),
        sa.ForeignKeyConstraint(
            ["profile_id", "owner_id"],
            ["birth_profiles.id", "birth_profiles.owner_id"],
            ondelete="CASCADE",
            name="fk_conversation_owned_profile",
        ),
        sa.ForeignKeyConstraint(
            ["snapshot_id", "profile_id", "snapshot_revision"],
            [
                "chart_snapshots.id",
                "chart_snapshots.profile_id",
                "chart_snapshots.profile_revision",
            ],
            ondelete="CASCADE",
            name="fk_conversation_snapshot",
        ),
        sa.CheckConstraint(
            "(scope = 'general' AND snapshot_id IS NULL AND profile_id IS NULL "
            "AND snapshot_revision IS NULL) OR "
            "(scope = 'chart' AND snapshot_id IS NOT NULL AND profile_id IS NOT NULL "
            "AND snapshot_revision > 0 AND snapshot_revision IS NOT NULL)",
            name="ck_conversation_scope",
        ),
        sa.CheckConstraint(
            "revision > 0 AND turn_count BETWEEN 0 AND 12", name="ck_conversation_revision"
        ),
        sa.CheckConstraint(
            "length(title_enc) BETWEEN 1 AND 2048", name="ck_conversation_title_size"
        ),
    )
    for name, columns in (
        ("owner_activity", ["owner_id", "updated_at", "id"]),
        ("expiration", ["expires_at", "id"]),
        ("snapshot", ["snapshot_id"]),
        ("profile", ["profile_id"]),
    ):
        op.create_index(f"ix_conversation_{name}", "assistant_conversations", columns)
    op.create_table(
        "assistant_conversation_turns",
        sa.Column("id", sa.Uuid(), primary_key=True),
        sa.Column(
            "conversation_id",
            sa.Uuid(),
            sa.ForeignKey("assistant_conversations.id", ondelete="CASCADE"),
            nullable=False,
        ),
        sa.Column("request_id", sa.Uuid(), nullable=False),
        sa.Column("position", sa.Integer(), nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("payload_enc", sa.LargeBinary(), nullable=False),
        sa.UniqueConstraint("conversation_id", "position", name="uq_conversation_turn_position"),
        sa.UniqueConstraint("conversation_id", "request_id", name="uq_conversation_turn_request"),
        sa.CheckConstraint("position BETWEEN 1 AND 12", name="ck_conversation_turn_position"),
        sa.CheckConstraint(
            "length(payload_enc) BETWEEN 1 AND 12288", name="ck_conversation_turn_size"
        ),
    )


def downgrade() -> None:
    op.drop_table("assistant_conversation_turns")
    op.drop_table("assistant_conversations")
    op.drop_index("uq_conversation_snapshot_binding", table_name="chart_snapshots")
    op.drop_index("uq_conversation_profile_owner", table_name="birth_profiles")
