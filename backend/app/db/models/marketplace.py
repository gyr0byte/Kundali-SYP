"""Metadata for the PostgreSQL marketplace queries and Alembic drift checks."""

import sqlalchemy as sa
from sqlalchemy.dialects.postgresql import ExcludeConstraint

from app.db.base import Base

listings = sa.Table(
    "market_listings",
    Base.metadata,
    sa.Column(
        "practitioner", sa.Uuid, sa.ForeignKey("users.id", ondelete="CASCADE"), primary_key=True
    ),
    sa.Column("name", sa.Text, nullable=False, unique=True),
    sa.Column("bio", sa.Text, nullable=False),
    sa.Column("languages", sa.Text, nullable=False),
    sa.Column("photo", sa.Boolean, nullable=False),
    sa.Column("revision", sa.Uuid, nullable=False),
    sa.Column("state", sa.Text, nullable=False),
    sa.CheckConstraint("state IN ('draft','pending','approved','rejected','unpublished')"),
)

services = sa.Table(
    "market_services",
    Base.metadata,
    sa.Column("id", sa.Uuid, primary_key=True),
    sa.Column(
        "practitioner",
        sa.Uuid,
        sa.ForeignKey("market_listings.practitioner", ondelete="CASCADE"),
        nullable=False,
    ),
    sa.Column("topic", sa.Text, nullable=False),
    sa.Column("minutes", sa.Integer, nullable=False),
    sa.Column("paisa", sa.Integer, nullable=False),
    sa.Column("enabled", sa.Boolean, nullable=False),
    sa.CheckConstraint("minutes BETWEEN 10 AND 180"),
    sa.CheckConstraint("paisa BETWEEN 0 AND 10000000"),
    sa.UniqueConstraint("id", "practitioner"),
)


def no_overlap(predicate: str) -> ExcludeConstraint:
    return ExcludeConstraint(
        ("practitioner", "="),
        (sa.text("tstzrange(starts,ends,'[)')"), "&&"),
        using="gist",
        where=sa.text(predicate),
    ).ddl_if(dialect="postgresql")


slots = sa.Table(
    "market_slots",
    Base.metadata,
    sa.Column("id", sa.Uuid, primary_key=True),
    sa.Column("practitioner", sa.Uuid, nullable=False),
    sa.Column("service", sa.Uuid, nullable=False),
    sa.Column("starts", sa.DateTime(timezone=True), nullable=False),
    sa.Column("ends", sa.DateTime(timezone=True), nullable=False),
    sa.Column("withdrawn", sa.Boolean, nullable=False, server_default=sa.false()),
    sa.ForeignKeyConstraint(
        ["service", "practitioner"],
        ["market_services.id", "market_services.practitioner"],
        ondelete="CASCADE",
    ),
    sa.CheckConstraint("ends>starts"),
    no_overlap("NOT withdrawn"),
)

RESERVED = "state IN ('requested','confirmed','completed')"
appointments = sa.Table(
    "appointments",
    Base.metadata,
    sa.Column("id", sa.Uuid, primary_key=True),
    sa.Column("client", sa.Uuid, sa.ForeignKey("users.id", ondelete="SET NULL")),
    sa.Column("practitioner", sa.Uuid, sa.ForeignKey("users.id", ondelete="SET NULL")),
    sa.Column("slot", sa.Uuid, sa.ForeignKey("market_slots.id", ondelete="SET NULL")),
    sa.Column("request_id", sa.Uuid, nullable=False),
    sa.Column("name", sa.Text, nullable=False),
    sa.Column("topic", sa.Text, nullable=False),
    sa.Column("minutes", sa.Integer, nullable=False),
    sa.Column("paisa", sa.Integer, nullable=False),
    sa.Column("starts", sa.DateTime(timezone=True), nullable=False),
    sa.Column("ends", sa.DateTime(timezone=True), nullable=False),
    sa.Column("expires", sa.DateTime(timezone=True), nullable=False),
    sa.Column("snapshot", sa.Uuid, sa.ForeignKey("chart_snapshots.id", ondelete="SET NULL")),
    sa.Column("state", sa.Text, nullable=False),
    sa.UniqueConstraint("client", "request_id"),
    sa.CheckConstraint("minutes>0"),
    sa.CheckConstraint("paisa>=0"),
    sa.CheckConstraint("expires<=starts"),
    sa.CheckConstraint("ends=starts+minutes*interval '1 minute'").ddl_if(dialect="postgresql"),
    sa.CheckConstraint(
        "state IN ('requested','confirmed','declined','cancelled','completed','expired')"
    ),
    sa.CheckConstraint("snapshot IS NULL OR state IN ('requested','confirmed')"),
    no_overlap(RESERVED),
    sa.Index(
        "market_reserved",
        "slot",
        unique=True,
        postgresql_where=sa.text(RESERVED),
        sqlite_where=sa.text(RESERVED),
    ),
)

notices = sa.Table(
    "appointment_notices",
    Base.metadata,
    sa.Column(
        "recipient", sa.Uuid, sa.ForeignKey("users.id", ondelete="CASCADE"), primary_key=True
    ),
    sa.Column("appointment", sa.Uuid, sa.ForeignKey("appointments.id"), primary_key=True),
    sa.Column("state", sa.Text, primary_key=True),
    sa.Column("created", sa.DateTime(timezone=True), nullable=False),
)
