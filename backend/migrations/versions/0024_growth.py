"""Synthetic referrals, reservations and support."""

from alembic import op

revision = "0024_growth"
down_revision = "0023_marketplace"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.execute("""CREATE TABLE invite_codes (
    owner UUID NOT NULL,
    code VARCHAR NOT NULL,
    PRIMARY KEY (owner),
    FOREIGN KEY(owner) REFERENCES users (id) ON DELETE CASCADE,
    UNIQUE (code)
)""")
    op.execute("""CREATE TABLE referrals (
    recipient UUID NOT NULL,
    sender UUID NOT NULL,
    registered TIMESTAMP WITH TIME ZONE NOT NULL,
    PRIMARY KEY (recipient),
    CHECK (sender <> recipient),
    FOREIGN KEY(recipient) REFERENCES users (id) ON DELETE CASCADE,
    FOREIGN KEY(sender) REFERENCES users (id) ON DELETE CASCADE
)""")
    op.execute("""CREATE INDEX ix_referrals_sender ON referrals (sender)""")
    op.execute("""CREATE TABLE campaigns (
    id UUID NOT NULL,
    name VARCHAR NOT NULL,
    en VARCHAR NOT NULL,
    ne VARCHAR NOT NULL,
    code VARCHAR NOT NULL,
    state VARCHAR NOT NULL,
    starts TIMESTAMP WITH TIME ZONE NOT NULL,
    ends TIMESTAMP WITH TIME ZONE NOT NULL,
    kind VARCHAR NOT NULL,
    value INTEGER NOT NULL,
    redeemed INTEGER NOT NULL,
    capacity INTEGER NOT NULL,
    per_user INTEGER NOT NULL,
    product VARCHAR NOT NULL,
    version INTEGER NOT NULL,
    revision UUID NOT NULL,
    PRIMARY KEY (id),
    CHECK (ends > starts AND product='plus' AND version=1 AND per_user BETWEEN 1 AND capacity),
    CHECK (redeemed BETWEEN 0 AND capacity),
    CHECK (value>0 AND (kind='fixed' OR (kind='percent' AND value<100))),
    CHECK (state IN ('draft','active','paused','archived')),
    UNIQUE (code)
)""")
    op.execute("""CREATE TABLE promotion_quotes (
    order_id UUID NOT NULL,
    campaign UUID NOT NULL,
    code VARCHAR NOT NULL,
    revision UUID NOT NULL,
    policy INTEGER NOT NULL,
    original INTEGER NOT NULL,
    discount INTEGER NOT NULL,
    payable INTEGER NOT NULL,
    PRIMARY KEY (order_id),
    CHECK (original > discount AND discount>0 AND payable=original-discount),
    FOREIGN KEY(order_id) REFERENCES payment_orders (id) ON DELETE CASCADE,
    FOREIGN KEY(campaign) REFERENCES campaigns (id)
)""")
    op.execute("""CREATE INDEX ix_promotion_quotes_campaign ON promotion_quotes (campaign)""")
    op.execute("""CREATE TABLE support_tickets (
    id UUID NOT NULL,
    owner UUID NOT NULL,
    subject VARCHAR NOT NULL,
    category VARCHAR NOT NULL,
    state VARCHAR NOT NULL,
    created TIMESTAMP WITH TIME ZONE NOT NULL,
    updated TIMESTAMP WITH TIME ZONE NOT NULL,
    resolved TIMESTAMP WITH TIME ZONE,
    sequence INTEGER NOT NULL,
    PRIMARY KEY (id),
    CHECK (state in ('open','in_progress','resolved','closed')),
    FOREIGN KEY(owner) REFERENCES users (id) ON DELETE CASCADE
)""")
    op.execute("""CREATE INDEX ix_support_tickets_owner ON support_tickets (owner)""")
    op.execute("""CREATE TABLE support_entries (
    id UUID NOT NULL,
    ticket UUID NOT NULL,
    sequence INTEGER NOT NULL,
    staff BOOLEAN NOT NULL,
    message VARCHAR NOT NULL,
    state VARCHAR NOT NULL,
    at TIMESTAMP WITH TIME ZONE NOT NULL,
    seen BOOLEAN NOT NULL,
    PRIMARY KEY (id),
    UNIQUE (ticket, sequence),
    FOREIGN KEY(ticket) REFERENCES support_tickets (id) ON DELETE CASCADE
)""")
    op.execute("""CREATE INDEX ix_support_entries_ticket ON support_entries (ticket)""")


def downgrade() -> None:
    op.drop_table("support_entries")
    op.drop_table("support_tickets")
    op.drop_table("promotion_quotes")
    op.drop_table("campaigns")
    op.drop_table("referrals")
    op.drop_table("invite_codes")
