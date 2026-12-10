"""Add private practitioner knowledge contributions and immutable submissions."""

import sqlalchemy as sa
from alembic import op

revision = "0017_knowledge_contributions"
down_revision = "0016_assistant_moderation"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.create_table(
        "knowledge_contributions",
        sa.Column("id", sa.Uuid(), primary_key=True),
        sa.Column(
            "owner_id", sa.Uuid(), sa.ForeignKey("users.id", ondelete="CASCADE"), nullable=False
        ),
        sa.Column("status", sa.String(20), nullable=False),
        sa.Column("version", sa.Integer(), nullable=False),
        sa.Column("current_revision", sa.Integer(), nullable=False),
        sa.Column("draft", sa.JSON()),
        sa.Column("updated_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("attribution_withdrawn_at", sa.DateTime(timezone=True)),
        sa.CheckConstraint(
            "status IN ('draft','submitted','accepted','changes_requested','rejected','withdrawn')"
            " AND version > 0 AND current_revision >= 0"
            " AND (status = 'draft') = (draft IS NOT NULL)"
            " AND (status = 'withdrawn') = (attribution_withdrawn_at IS NOT NULL)"
            " AND (status = 'draft' OR current_revision > 0)",
            name="ck_knowledge_contribution_state",
        ),
    )
    op.create_index(
        "ix_knowledge_contribution_owner",
        "knowledge_contributions",
        ["owner_id", "updated_at", "id"],
    )
    op.create_index(
        "ix_knowledge_contribution_queue", "knowledge_contributions", ["status", "updated_at", "id"]
    )
    op.create_table(
        "knowledge_contribution_revisions",
        sa.Column(
            "contribution_id",
            sa.Uuid(),
            sa.ForeignKey("knowledge_contributions.id", ondelete="CASCADE"),
            primary_key=True,
        ),
        sa.Column("revision", sa.Integer(), primary_key=True),
        sa.Column("content", sa.JSON(), nullable=False),
        sa.Column("rights", sa.JSON(), nullable=False),
        sa.Column("credential_approved_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("decision", sa.String(20)),
        sa.Column("reason", sa.String(1000)),
        sa.Column("decided_at", sa.DateTime(timezone=True)),
        sa.Column("decided_by", sa.Uuid(), sa.ForeignKey("users.id", ondelete="SET NULL")),
        sa.CheckConstraint("revision > 0", name="ck_knowledge_contribution_revision"),
        sa.CheckConstraint(
            "(decision IS NULL AND decided_at IS NULL AND reason IS NULL AND decided_by IS NULL)"
            " OR (decision IS NOT NULL AND decision IN ('accepted','changes_requested','rejected')"
            " AND decided_at IS NOT NULL AND (decision = 'accepted' OR reason IS NOT NULL))",
            name="ck_knowledge_contribution_decision",
        ),
    )
    op.create_index(
        "ix_knowledge_contribution_decider", "knowledge_contribution_revisions", ["decided_by"]
    )


def downgrade() -> None:
    op.drop_table("knowledge_contribution_revisions")
    op.drop_table("knowledge_contributions")
