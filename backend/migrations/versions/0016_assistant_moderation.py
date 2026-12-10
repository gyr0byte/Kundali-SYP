"""Consent-based Assistant reporting and independently erasable evidence."""

import sqlalchemy as sa
from alembic import op

revision = "0016_assistant_moderation"
down_revision = "0015_assistant_conversations"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.create_table(
        "moderation_reports",
        sa.Column("id", sa.Uuid(), primary_key=True),
        sa.Column(
            "owner_id", sa.Uuid(), sa.ForeignKey("users.id", ondelete="CASCADE"), nullable=False
        ),
        sa.Column("request_id", sa.Uuid(), nullable=False),
        sa.Column("selection_key", sa.String(64)),
        sa.Column("submission_key", sa.String(64), nullable=False),
        sa.Column("scope", sa.String(8), nullable=False),
        sa.Column("reason", sa.String(32), nullable=False),
        sa.Column("status", sa.String(12), nullable=False),
        sa.Column("had_evidence", sa.Boolean(), nullable=False),
        sa.Column("revision", sa.Integer(), nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("expires_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("withdrawn_at", sa.DateTime(timezone=True)),
        sa.Column("confirmed_at", sa.DateTime(timezone=True)),
        sa.Column("decided_at", sa.DateTime(timezone=True)),
        sa.Column("decision_reason", sa.String(24)),
        sa.Column("decided_by", sa.Uuid(), sa.ForeignKey("users.id", ondelete="SET NULL")),
        sa.UniqueConstraint("owner_id", "request_id", name="uq_moderation_request"),
        sa.UniqueConstraint("owner_id", "selection_key", name="uq_moderation_selection"),
        sa.CheckConstraint(
            "status IN ('submitted','confirmed','dismissed','resolved','withdrawn')",
            name="ck_moderation_status",
        ),
        sa.CheckConstraint("scope IN ('answer','citation')", name="ck_moderation_scope"),
        sa.CheckConstraint(
            "reason IN ('incorrect_calculation','incorrect_interpretation','irrelevant_citation',"
            "'unsupported_claim','unsafe_content','privacy_concern','other')",
            name="ck_moderation_reason",
        ),
        sa.CheckConstraint(
            "revision >= 1 AND expires_at > created_at", name="ck_moderation_lifetime"
        ),
        sa.CheckConstraint(
            "(status = 'withdrawn') = (withdrawn_at IS NOT NULL)"
            " AND (decision_reason IS NULL) = (decided_at IS NULL)"
            " AND (status NOT IN ('confirmed','resolved') OR confirmed_at IS NOT NULL)"
            " AND (status NOT IN ('confirmed','resolved','dismissed') OR decided_at IS NOT NULL)",
            name="ck_moderation_decision",
        ),
    )
    for name, columns in (
        ("owner", ["owner_id", "created_at", "id"]),
        ("queue", ["status", "created_at", "id"]),
        ("expiry", ["expires_at", "id"]),
        ("deciding_admin", ["decided_by"]),
    ):
        op.create_index(f"ix_moderation_{name}", "moderation_reports", columns)
    op.create_table(
        "moderation_report_evidence",
        sa.Column(
            "report_id",
            sa.Uuid(),
            sa.ForeignKey("moderation_reports.id", ondelete="CASCADE"),
            primary_key=True,
        ),
        sa.Column(
            "snapshot_id", sa.Uuid(), sa.ForeignKey("chart_snapshots.id", ondelete="CASCADE")
        ),
        sa.Column(
            "turn_id",
            sa.Uuid(),
            sa.ForeignKey("assistant_conversation_turns.id", ondelete="CASCADE"),
        ),
        sa.Column(
            "approval_id",
            sa.Uuid(),
            sa.ForeignKey("knowledge_display_approvals.id", ondelete="CASCADE"),
        ),
        sa.Column("payload_enc", sa.LargeBinary(), nullable=False),
        sa.CheckConstraint(
            "length(payload_enc) BETWEEN 1 AND 12288", name="ck_moderation_evidence_size"
        ),
    )
    for name in ("snapshot", "turn", "approval"):
        op.create_index(
            f"ix_moderation_evidence_{name}", "moderation_report_evidence", [f"{name}_id"]
        )


def downgrade() -> None:
    op.drop_table("moderation_report_evidence")
    op.drop_table("moderation_reports")
