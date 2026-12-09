"""Enforce one current reset token and add the encrypted email outbox."""

import sqlalchemy as sa
from alembic import op

revision = "0013_transactional_email"
down_revision = "0012_account_erasure"
branch_labels = None
depends_on = None


def upgrade() -> None:
    # Legacy links were issued without canonical-origin and current-token guarantees.
    op.execute("UPDATE password_reset_tokens SET used_at = CURRENT_TIMESTAMP WHERE used_at IS NULL")
    op.create_index(
        "uq_password_reset_current_user",
        "password_reset_tokens",
        ["user_id"],
        unique=True,
        postgresql_where=sa.text("used_at IS NULL"),
        sqlite_where=sa.text("used_at IS NULL"),
    )
    op.create_table(
        "email_outbox",
        sa.Column("id", sa.Uuid(), primary_key=True),
        sa.Column(
            "user_id", sa.Uuid(), sa.ForeignKey("users.id", ondelete="CASCADE"), nullable=False
        ),
        sa.Column(
            "reset_token_id",
            sa.Uuid(),
            sa.ForeignKey("password_reset_tokens.id", ondelete="CASCADE"),
            unique=True,
        ),
        sa.Column("payload_enc", sa.LargeBinary(), nullable=False),
        sa.Column("priority", sa.SmallInteger(), nullable=False),
        sa.Column("attempts", sa.SmallInteger(), nullable=False),
        sa.Column("available_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("expires_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("claim_id", sa.Uuid()),
        sa.CheckConstraint(
            "(priority = 0 AND reset_token_id IS NOT NULL) OR "
            "(priority = 1 AND reset_token_id IS NULL)",
            name="ck_email_outbox_purpose",
        ),
        sa.CheckConstraint("attempts BETWEEN 0 AND 5", name="ck_email_outbox_attempts"),
    )
    op.create_index("ix_email_outbox_due", "email_outbox", ["available_at", "priority"])
    op.create_index("ix_email_outbox_expiry", "email_outbox", ["expires_at"])
    op.create_index("ix_email_outbox_user_id", "email_outbox", ["user_id"])


def downgrade() -> None:
    op.drop_table("email_outbox")
    op.drop_index("uq_password_reset_current_user", table_name="password_reset_tokens")
