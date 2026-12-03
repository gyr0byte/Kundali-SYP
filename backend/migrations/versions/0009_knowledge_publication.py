"""Add accountable knowledge publication lifecycle and persistent exact-text display approvals.

Upgrade preservation guarantees for populated 0008 databases:
- Existing immutable source and chunk content, digests, bibliography, rights, and citation IDs
  are preserved untouched.
- Any previously enabled legacy source release is fail-closed disabled (`enabled = FALSE`) and
  starts with `rights_clearance_status = 'pending'` (zero automatic human rights clearance).
- Any legacy `editorial_status = 'approved'` chunk (which lacks accountable `editorial_reviewed_at`)
  is fail-closed reset to `'pending'`; legacy `'rejected'` chunks remain `'rejected'`.
- Zero rows are auto-inserted into `knowledge_display_approvals`.

Downgrade limitations (`0009 -> 0008`):
- Drops `knowledge_display_approvals` and all accountable clearance/editorial/publication/withdrawal
  audit columns, permanently erasing approval and revocation history stored in those objects.
- Previously disabled legacy releases are NOT automatically re-enabled on downgrade (fail-closed).
- Withdrawn sources retain `enabled = FALSE` and `rights_status = 'excluded'`.
"""

import sqlalchemy as sa
from alembic import op

revision = "0009_knowledge_publication"
down_revision = "0008_astrologer_reviews"
branch_labels = None
depends_on = None


def upgrade() -> None:
    # Fail-closed normalize legacy pre-0009 publication/approval flags before adding stricter
    # constraints: never auto-grant human rights clearance, editorial approval, or display approval.
    op.execute(sa.text("UPDATE knowledge_sources SET enabled = FALSE WHERE enabled IS TRUE"))
    op.execute(
        sa.text(
            "UPDATE knowledge_chunks SET editorial_status = 'pending' "
            "WHERE editorial_status = 'approved'"
        )
    )

    with op.batch_alter_table("knowledge_sources", recreate="auto") as batch_op:
        batch_op.add_column(
            sa.Column(
                "rights_clearance_status",
                sa.String(16),
                nullable=False,
                server_default=sa.text("'pending'"),
            )
        )
        batch_op.add_column(sa.Column("rights_cleared_by", sa.Uuid(), nullable=True))
        batch_op.add_column(
            sa.Column("rights_cleared_at", sa.DateTime(timezone=True), nullable=True)
        )
        batch_op.add_column(sa.Column("rights_clearance_reference", sa.Text(), nullable=True))
        batch_op.add_column(sa.Column("published_by", sa.Uuid(), nullable=True))
        batch_op.add_column(sa.Column("published_at", sa.DateTime(timezone=True), nullable=True))
        batch_op.add_column(sa.Column("withdrawn_by", sa.Uuid(), nullable=True))
        batch_op.add_column(sa.Column("withdrawn_at", sa.DateTime(timezone=True), nullable=True))
        batch_op.add_column(sa.Column("withdrawal_reason", sa.Text(), nullable=True))
        batch_op.create_foreign_key(
            "fk_knowledge_sources_rights_cleared_by",
            "users",
            ["rights_cleared_by"],
            ["id"],
            ondelete="SET NULL",
        )
        batch_op.create_foreign_key(
            "fk_knowledge_sources_published_by",
            "users",
            ["published_by"],
            ["id"],
            ondelete="SET NULL",
        )
        batch_op.create_foreign_key(
            "fk_knowledge_sources_withdrawn_by",
            "users",
            ["withdrawn_by"],
            ["id"],
            ondelete="SET NULL",
        )
        batch_op.drop_constraint("ck_knowledge_source_publication", type_="check")
        batch_op.create_check_constraint(
            "ck_knowledge_source_rights_clearance",
            "rights_clearance_status IN ('pending', 'cleared', 'rejected', 'withdrawn') "
            "AND (rights_clearance_status = 'pending' OR "
            "(rights_cleared_at IS NOT NULL AND rights_clearance_reference IS NOT NULL)) "
            "AND (rights_clearance_status <> 'cleared' OR "
            "(collection = 'production' AND "
            "rights_status IN ('public_domain_mark', 'licensed', 'project_owned'))) "
            "AND (rights_clearance_status <> 'withdrawn' OR "
            "(rights_status = 'excluded' AND NOT enabled))",
        )
        batch_op.create_check_constraint(
            "ck_knowledge_source_withdrawal",
            "(withdrawn_at IS NULL AND withdrawal_reason IS NULL) "
            "OR (withdrawn_at IS NOT NULL AND withdrawal_reason IS NOT NULL AND NOT enabled)",
        )
        batch_op.create_check_constraint(
            "ck_knowledge_source_publication",
            "NOT enabled OR (collection = 'production' AND "
            "rights_status IN ('public_domain_mark', 'licensed', 'project_owned') AND "
            "rights_clearance_status = 'cleared' AND rights_cleared_at IS NOT NULL AND "
            "rights_clearance_reference IS NOT NULL AND publication_review IS NOT NULL AND "
            "published_at IS NOT NULL AND withdrawn_at IS NULL)",
        )

    with op.batch_alter_table("knowledge_chunks", recreate="auto") as batch_op:
        batch_op.add_column(sa.Column("editorial_reviewed_by", sa.Uuid(), nullable=True))
        batch_op.add_column(
            sa.Column("editorial_reviewed_at", sa.DateTime(timezone=True), nullable=True)
        )
        batch_op.create_foreign_key(
            "fk_knowledge_chunks_editorial_reviewed_by",
            "users",
            ["editorial_reviewed_by"],
            ["id"],
            ondelete="SET NULL",
        )
        batch_op.drop_constraint("ck_knowledge_chunk_review", type_="check")
        batch_op.create_check_constraint(
            "ck_knowledge_chunk_review",
            "editorial_status IN ('pending', 'approved', 'rejected') AND "
            "(editorial_status <> 'approved' OR "
            "(editorial_review IS NOT NULL AND editorial_reviewed_at IS NOT NULL))",
        )

    op.create_index(
        "uq_knowledge_chunk_approval_binding",
        "knowledge_chunks",
        ["citation_id", "source_id", "source_version", "content_sha256", "language"],
        unique=True,
    )

    op.create_table(
        "knowledge_display_approvals",
        sa.Column("id", sa.Uuid(), nullable=False),
        sa.Column("citation_id", sa.String(200), nullable=False),
        sa.Column("source_id", sa.String(80), nullable=False),
        sa.Column("source_version", sa.Integer(), nullable=False),
        sa.Column("content_sha256", sa.String(64), nullable=False),
        sa.Column("language", sa.String(35), nullable=False),
        sa.Column(
            "status",
            sa.String(16),
            nullable=False,
            server_default=sa.text("'active'"),
        ),
        sa.Column("approved_by", sa.Uuid(), nullable=True),
        sa.Column("approved_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("review_reference", sa.Text(), nullable=False),
        sa.Column("revoked_by", sa.Uuid(), nullable=True),
        sa.Column("revoked_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("revocation_reason", sa.Text(), nullable=True),
        sa.ForeignKeyConstraint(
            ["citation_id", "source_id", "source_version", "content_sha256", "language"],
            [
                "knowledge_chunks.citation_id",
                "knowledge_chunks.source_id",
                "knowledge_chunks.source_version",
                "knowledge_chunks.content_sha256",
                "knowledge_chunks.language",
            ],
            name="fk_knowledge_display_approvals_chunk",
            ondelete="RESTRICT",
        ),
        sa.ForeignKeyConstraint(
            ["source_id", "source_version"],
            ["knowledge_sources.source_id", "knowledge_sources.version"],
            name="fk_knowledge_display_approvals_source",
            ondelete="RESTRICT",
        ),
        sa.ForeignKeyConstraint(
            ["approved_by"],
            ["users.id"],
            name="fk_knowledge_display_approvals_approved_by",
            ondelete="SET NULL",
        ),
        sa.ForeignKeyConstraint(
            ["revoked_by"],
            ["users.id"],
            name="fk_knowledge_display_approvals_revoked_by",
            ondelete="SET NULL",
        ),
        sa.CheckConstraint(
            "source_version > 0 AND length(content_sha256) = 64",
            name="ck_knowledge_display_approval_binding",
        ),
        sa.CheckConstraint(
            "status IN ('active', 'revoked', 'superseded')",
            name="ck_knowledge_display_approval_status",
        ),
        sa.CheckConstraint(
            "(status = 'active' AND revoked_at IS NULL AND revocation_reason IS NULL) "
            "OR (status IN ('revoked', 'superseded') AND revoked_at IS NOT NULL "
            "AND revocation_reason IS NOT NULL)",
            name="ck_knowledge_display_approval_lifecycle",
        ),
        sa.PrimaryKeyConstraint("id"),
    )
    op.create_index(
        "uq_knowledge_active_display_approval",
        "knowledge_display_approvals",
        ["citation_id"],
        unique=True,
        postgresql_where=sa.text("status = 'active'"),
        sqlite_where=sa.text("status = 'active'"),
    )
    op.create_index(
        "ix_knowledge_display_approvals_source_status",
        "knowledge_display_approvals",
        ["source_id", "source_version", "status"],
    )


def downgrade() -> None:
    op.drop_index(
        "ix_knowledge_display_approvals_source_status",
        table_name="knowledge_display_approvals",
    )
    op.drop_index(
        "uq_knowledge_active_display_approval",
        table_name="knowledge_display_approvals",
    )
    op.drop_table("knowledge_display_approvals")
    op.drop_index("uq_knowledge_chunk_approval_binding", table_name="knowledge_chunks")

    with op.batch_alter_table("knowledge_chunks", recreate="auto") as batch_op:
        batch_op.drop_constraint("ck_knowledge_chunk_review", type_="check")
        batch_op.create_check_constraint(
            "ck_knowledge_chunk_review",
            "editorial_status IN ('pending', 'approved', 'rejected') AND "
            "(editorial_status <> 'approved' OR editorial_review IS NOT NULL)",
        )
        batch_op.drop_constraint(
            "fk_knowledge_chunks_editorial_reviewed_by", type_="foreignkey"
        )
        batch_op.drop_column("editorial_reviewed_at")
        batch_op.drop_column("editorial_reviewed_by")

    with op.batch_alter_table("knowledge_sources", recreate="auto") as batch_op:
        batch_op.drop_constraint("ck_knowledge_source_publication", type_="check")
        batch_op.drop_constraint("ck_knowledge_source_withdrawal", type_="check")
        batch_op.drop_constraint("ck_knowledge_source_rights_clearance", type_="check")
        batch_op.create_check_constraint(
            "ck_knowledge_source_publication",
            "NOT enabled OR (collection = 'production' AND "
            "rights_status IN ('public_domain_mark', 'licensed', 'project_owned') "
            "AND publication_review IS NOT NULL)",
        )
        batch_op.drop_constraint("fk_knowledge_sources_withdrawn_by", type_="foreignkey")
        batch_op.drop_constraint("fk_knowledge_sources_published_by", type_="foreignkey")
        batch_op.drop_constraint(
            "fk_knowledge_sources_rights_cleared_by", type_="foreignkey"
        )
        batch_op.drop_column("withdrawal_reason")
        batch_op.drop_column("withdrawn_at")
        batch_op.drop_column("withdrawn_by")
        batch_op.drop_column("published_at")
        batch_op.drop_column("published_by")
        batch_op.drop_column("rights_clearance_reference")
        batch_op.drop_column("rights_cleared_at")
        batch_op.drop_column("rights_cleared_by")
        batch_op.drop_column("rights_clearance_status")
