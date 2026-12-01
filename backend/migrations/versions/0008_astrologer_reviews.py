"""Add astrologer review items and decision traceability tables."""

import sqlalchemy as sa
from alembic import op
from sqlalchemy.dialects import postgresql

revision = "0008_astrologer_reviews"
down_revision = "0007_knowledge_embeddings"
branch_labels = None
depends_on = None


def upgrade() -> None:
    document = sa.JSON().with_variant(postgresql.JSONB(), "postgresql")
    op.create_table(
        "review_items",
        sa.Column("id", sa.Uuid(), nullable=False),
        sa.Column("submitter_id", sa.Uuid(), nullable=True),
        sa.Column("snapshot_id", sa.Uuid(), nullable=True),
        sa.Column(
            "submission_reason",
            sa.Enum(
                "user_flagged",
                "user_requested",
                name="review_submission_reason",
                native_enum=False,
                create_constraint=False,
            ),
            nullable=False,
        ),
        sa.Column(
            "status",
            sa.Enum(
                "submitted",
                "assigned",
                "verified",
                "correction_requested",
                "rejected",
                "cancelled",
                name="review_status",
                native_enum=False,
                create_constraint=False,
            ),
            server_default=sa.text("'submitted'"),
            nullable=False,
        ),
        sa.Column("language", sa.String(10), nullable=False),
        sa.Column(
            "evidence_scope",
            sa.Enum(
                "general",
                "chart",
                name="review_evidence_scope",
                native_enum=False,
                create_constraint=False,
            ),
            nullable=False,
        ),
        sa.Column("evidence_schema_version", sa.Integer(), nullable=False),
        sa.Column("evidence_sha256", sa.String(64), nullable=False),
        sa.Column("evidence_payload", document, nullable=True),
        sa.Column("consent_granted_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("consent_withdrawn_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("evidence_purged_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("assigned_astrologer_id", sa.Uuid(), nullable=True),
        sa.Column("assigned_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("completed_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("cancelled_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("updated_at", sa.DateTime(timezone=True), nullable=False),
        sa.ForeignKeyConstraint(["submitter_id"], ["users.id"], ondelete="SET NULL"),
        sa.ForeignKeyConstraint(["snapshot_id"], ["chart_snapshots.id"], ondelete="SET NULL"),
        sa.ForeignKeyConstraint(["assigned_astrologer_id"], ["users.id"], ondelete="SET NULL"),
        sa.CheckConstraint(
            "submission_reason IN ('user_flagged', 'user_requested')",
            name="ck_review_items_reason",
        ),
        sa.CheckConstraint(
            "status IN ('submitted', 'assigned', 'verified', "
            "'correction_requested', 'rejected', 'cancelled')",
            name="ck_review_items_status",
        ),
        sa.CheckConstraint(
            "language IN ('en', 'ne')",
            name="ck_review_items_language",
        ),
        sa.CheckConstraint(
            "evidence_scope IN ('general', 'chart') "
            "AND (evidence_scope = 'chart' OR snapshot_id IS NULL)",
            name="ck_review_items_evidence_scope",
        ),
        sa.CheckConstraint(
            "evidence_schema_version = 1 AND length(evidence_sha256) = 64",
            name="ck_review_items_evidence_version",
        ),
        sa.CheckConstraint(
            "submitter_id IS NULL OR assigned_astrologer_id IS NULL "
            "OR submitter_id <> assigned_astrologer_id",
            name="ck_review_items_no_self_assignment",
        ),
        sa.CheckConstraint(
            "(evidence_payload IS NULL AND evidence_purged_at IS NOT NULL) "
            "OR (evidence_payload IS NOT NULL AND evidence_purged_at IS NULL)",
            name="ck_review_items_evidence_purge_pair",
        ),
        sa.CheckConstraint(
            "consent_withdrawn_at IS NULL "
            "OR (evidence_payload IS NULL AND evidence_purged_at IS NOT NULL "
            "AND snapshot_id IS NULL)",
            name="ck_review_items_consent_withdrawal",
        ),
        sa.CheckConstraint(
            "(status = 'submitted' "
            "AND assigned_astrologer_id IS NULL AND assigned_at IS NULL "
            "AND completed_at IS NULL AND cancelled_at IS NULL "
            "AND consent_withdrawn_at IS NULL "
            "AND evidence_payload IS NOT NULL AND evidence_purged_at IS NULL) "
            "OR (status = 'assigned' "
            "AND assigned_astrologer_id IS NOT NULL AND assigned_at IS NOT NULL "
            "AND completed_at IS NULL AND cancelled_at IS NULL "
            "AND consent_withdrawn_at IS NULL "
            "AND evidence_payload IS NOT NULL AND evidence_purged_at IS NULL) "
            "OR (status IN ('verified', 'correction_requested', 'rejected') "
            "AND assigned_at IS NOT NULL AND completed_at IS NOT NULL "
            "AND cancelled_at IS NULL) "
            "OR (status = 'cancelled' "
            "AND assigned_astrologer_id IS NULL AND assigned_at IS NULL "
            "AND completed_at IS NULL AND cancelled_at IS NOT NULL "
            "AND snapshot_id IS NULL "
            "AND evidence_payload IS NULL AND evidence_purged_at IS NOT NULL)",
            name="ck_review_items_state_invariants",
        ),
        sa.PrimaryKeyConstraint("id"),
    )
    op.create_index(
        "ix_review_items_queue_status_created",
        "review_items",
        ["status", "created_at"],
    )
    op.create_index(
        "ix_review_items_active_assignee",
        "review_items",
        ["assigned_astrologer_id", "created_at"],
        postgresql_where=sa.text("status = 'assigned'"),
        sqlite_where=sa.text("status = 'assigned'"),
    )
    op.create_index(
        "ix_review_items_submitter_created",
        "review_items",
        ["submitter_id", "created_at"],
    )
    op.create_index(
        "ix_review_items_snapshot_id",
        "review_items",
        ["snapshot_id"],
    )

    op.create_table(
        "review_decisions",
        sa.Column("id", sa.Uuid(), nullable=False),
        sa.Column("review_item_id", sa.Uuid(), nullable=False),
        sa.Column("reviewer_id", sa.Uuid(), nullable=True),
        sa.Column(
            "decision",
            sa.Enum(
                "verified",
                "correction_requested",
                "rejected",
                name="review_decision_type",
                native_enum=False,
                create_constraint=False,
            ),
            nullable=False,
        ),
        sa.Column(
            "reason_code",
            sa.Enum(
                "accurate_traditional",
                "conditional_framing_needed",
                "wrong_rule",
                "misapplied_fact",
                "tone_or_safety",
                "unsupported_claim",
                "citation_mismatch",
                name="review_reason_code",
                native_enum=False,
                create_constraint=False,
            ),
            nullable=True,
        ),
        sa.Column("reviewer_note", sa.Text(), nullable=True),
        sa.Column("proposed_text", sa.Text(), nullable=True),
        sa.Column("evidence_schema_version", sa.Integer(), nullable=False),
        sa.Column("evidence_sha256", sa.String(64), nullable=False),
        sa.Column("decided_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("notes_redacted_at", sa.DateTime(timezone=True), nullable=True),
        sa.ForeignKeyConstraint(["review_item_id"], ["review_items.id"], ondelete="CASCADE"),
        sa.ForeignKeyConstraint(["reviewer_id"], ["users.id"], ondelete="SET NULL"),
        sa.UniqueConstraint("review_item_id", name="uq_review_decisions_item"),
        sa.CheckConstraint(
            "decision IN ('verified', 'correction_requested', 'rejected')",
            name="ck_review_decisions_outcome",
        ),
        sa.CheckConstraint(
            "reason_code IS NULL OR reason_code IN ("
            "'accurate_traditional', 'conditional_framing_needed', 'wrong_rule', "
            "'misapplied_fact', 'tone_or_safety', 'unsupported_claim', 'citation_mismatch')",
            name="ck_review_decisions_reason_code",
        ),
        sa.CheckConstraint(
            "evidence_schema_version = 1 AND length(evidence_sha256) = 64",
            name="ck_review_decisions_evidence_digest",
        ),
        sa.CheckConstraint(
            "(notes_redacted_at IS NULL "
            "AND (decision = 'verified' "
            "OR (reason_code IS NOT NULL AND reviewer_note IS NOT NULL)) "
            "AND (decision = 'correction_requested' OR proposed_text IS NULL)) "
            "OR (notes_redacted_at IS NOT NULL "
            "AND reviewer_note IS NULL AND proposed_text IS NULL)",
            name="ck_review_decisions_rationale_and_redaction",
        ),
        sa.PrimaryKeyConstraint("id"),
    )
    op.create_index(
        "ix_review_decisions_reviewer_decided",
        "review_decisions",
        ["reviewer_id", "decided_at"],
    )


def downgrade() -> None:
    op.drop_index("ix_review_decisions_reviewer_decided", table_name="review_decisions")
    op.drop_table("review_decisions")
    op.drop_index("ix_review_items_snapshot_id", table_name="review_items")
    op.drop_index("ix_review_items_submitter_created", table_name="review_items")
    op.drop_index("ix_review_items_active_assignee", table_name="review_items")
    op.drop_index("ix_review_items_queue_status_created", table_name="review_items")
    op.drop_table("review_items")
