"""Request-local opt-in and independent database identity binding for the Tier 1 demo."""

from contextvars import ContextVar
from typing import NamedTuple

from sqlalchemy import text
from sqlalchemy.orm import Session


class DemoDatabase(NamedTuple):
    name: str
    oid: int


demo_database: ContextVar[DemoDatabase | None] = ContextVar("tier1_demo_database", default=None)


def retrieval_enabled(db: Session) -> bool:
    """The unified viva permits promotion exercises but serves only editorial evidence."""
    scope = demo_database.get()
    return scope is not None and scope.name != "kundali_tier1_unified" and enabled(db)


def enabled(db: Session) -> bool:
    scope = demo_database.get()
    if scope is None or db.get_bind().dialect.name != "postgresql":
        return False
    actual = db.execute(
        text("""
        SELECT datname, oid::bigint FROM pg_catalog.pg_database
        WHERE datname = current_database() AND inet_server_addr() = inet '127.0.0.1'
    """)
    ).one_or_none()
    return actual is not None and tuple(actual) == scope
