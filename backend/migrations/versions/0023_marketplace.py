"""Synthetic consultation schedules. PostgreSQL btree_gist is shared infrastructure."""

from alembic import op

revision = "0023_marketplace"
down_revision = "0022_billing"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.execute("CREATE EXTENSION IF NOT EXISTS btree_gist")
    op.execute("""
    CREATE TABLE market_listings (
        practitioner uuid PRIMARY KEY REFERENCES users ON DELETE CASCADE,
        name text NOT NULL UNIQUE, bio text NOT NULL, languages text NOT NULL,
        photo boolean NOT NULL,
        revision uuid NOT NULL,
        state text NOT NULL CHECK(state IN ('draft','pending','approved','rejected','unpublished'))
    )""")
    op.execute("""
    CREATE TABLE market_services (
        id uuid PRIMARY KEY,
        practitioner uuid NOT NULL REFERENCES market_listings ON DELETE CASCADE,
        topic text NOT NULL, minutes integer NOT NULL CHECK(minutes BETWEEN 10 AND 180),
        paisa integer NOT NULL CHECK(paisa BETWEEN 0 AND 10000000),
        enabled boolean NOT NULL, UNIQUE(id,practitioner)
    )""")
    op.execute("""
    CREATE TABLE market_slots (
        id uuid PRIMARY KEY, practitioner uuid NOT NULL, service uuid NOT NULL,
        starts timestamptz NOT NULL, ends timestamptz NOT NULL CHECK(ends>starts),
        withdrawn boolean NOT NULL DEFAULT false,
        FOREIGN KEY(service,practitioner) REFERENCES market_services(id,practitioner)
            ON DELETE CASCADE,
        EXCLUDE USING gist (practitioner WITH =, tstzrange(starts,ends,'[)') WITH &&)
            WHERE (NOT withdrawn)
    )""")
    op.execute("""
    CREATE TABLE appointments (
        id uuid PRIMARY KEY, client uuid REFERENCES users ON DELETE SET NULL,
        practitioner uuid REFERENCES users ON DELETE SET NULL,
        slot uuid REFERENCES market_slots ON DELETE SET NULL,
        request_id uuid NOT NULL, UNIQUE(client,request_id),
        name text NOT NULL, topic text NOT NULL, minutes integer NOT NULL CHECK(minutes>0),
        paisa integer NOT NULL CHECK(paisa>=0),
        starts timestamptz NOT NULL, ends timestamptz NOT NULL,
        expires timestamptz NOT NULL CHECK(expires<=starts),
        CHECK(ends=starts+minutes*interval '1 minute'),
        snapshot uuid REFERENCES chart_snapshots ON DELETE SET NULL,
        state text NOT NULL CHECK(state IN
            ('requested','confirmed','declined','cancelled','completed','expired')),
        CHECK(snapshot IS NULL OR state IN ('requested','confirmed')),
        EXCLUDE USING gist (practitioner WITH =, tstzrange(starts,ends,'[)') WITH &&)
            WHERE (state IN ('requested','confirmed','completed'))
    )""")
    op.execute("""CREATE UNIQUE INDEX market_reserved ON appointments(slot)
        WHERE state IN ('requested','confirmed','completed')""")
    op.execute("""
    CREATE TABLE appointment_notices (
        recipient uuid REFERENCES users ON DELETE CASCADE,
        appointment uuid REFERENCES appointments,
        state text NOT NULL, created timestamptz NOT NULL,
        PRIMARY KEY(recipient,appointment,state)
    )""")


def downgrade() -> None:
    for table in (
        "appointment_notices",
        "appointments",
        "market_slots",
        "market_services",
        "market_listings",
    ):
        op.drop_table(table)
