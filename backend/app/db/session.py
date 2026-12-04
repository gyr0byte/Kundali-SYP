"""Database session factory."""

from collections.abc import Generator
from typing import Any

from sqlalchemy import create_engine, event
from sqlalchemy.engine import Engine
from sqlalchemy.orm import Session, sessionmaker
from sqlalchemy.pool import StaticPool

from app.core.config import Settings, get_settings
from app.db.connection import (
    DatabaseConfigurationError,
    DatabaseConnectionError,
    EditorialDatabaseUnavailableError,
    database_url,
    editorial_postgres_url,
    postgres_engine,
    postgres_url,
)

_engine: Engine | None = None
_session_factory: sessionmaker[Session] | None = None
_editorial_engine: Engine | None = None
_editorial_session_factory: sessionmaker[Session] | None = None
_editorial_cache_key: tuple[str, str, str | None] | None = None


def _enable_sqlite_foreign_keys(dbapi_connection: Any, _connection_record: Any) -> None:
    """Enforce SQLite foreign key constraints (including ON DELETE CASCADE)."""
    cursor = dbapi_connection.cursor()
    cursor.execute("PRAGMA foreign_keys=ON")
    cursor.close()


def get_engine() -> Engine:
    """Return the global SQLAlchemy Engine, creating it if needed."""
    global _engine
    if _engine is None:
        settings = get_settings()
        url = settings.DATABASE_URL
        if database_url(url).get_backend_name() == "sqlite":
            _engine = create_engine(
                url, connect_args={"check_same_thread": False}, poolclass=StaticPool
            )
            event.listen(_engine, "connect", _enable_sqlite_foreign_keys)
        else:
            _engine = postgres_engine(postgres_url(url, settings.KUNDALI_DB_CA_FILE), pooled=True)
    return _engine


def get_session_factory() -> sessionmaker[Session]:
    """Return the global sessionmaker."""
    global _session_factory
    if _session_factory is None:
        _session_factory = sessionmaker(
            bind=get_engine(),
            autocommit=False,
            autoflush=False,
            expire_on_commit=False,
        )
    return _session_factory


def get_db() -> Generator[Session, None, None]:
    """FastAPI dependency yielding an isolated database session per request."""
    factory = get_session_factory()
    session = factory()
    try:
        yield session
    finally:
        session.close()


def reset_editorial_engine() -> None:
    """Dispose and clear any cached editorial database engine and session factory."""
    global _editorial_engine, _editorial_session_factory, _editorial_cache_key
    if _editorial_engine is not None:
        _editorial_engine.dispose()
    _editorial_engine = None
    _editorial_session_factory = None
    _editorial_cache_key = None


def get_editorial_engine(settings: Settings | None = None) -> Engine:
    """Return the dedicated editorial Engine, refusing runtime/owner fallback."""
    global _editorial_engine, _editorial_session_factory, _editorial_cache_key
    active = settings if settings is not None else get_settings()
    editorial_raw = active.KUNDALI_EDITORIAL_DATABASE_URL
    if not editorial_raw:
        raise EditorialDatabaseUnavailableError("Editorial administration is not configured.")
    if any(ord(ch) < 32 or ord(ch) == 127 for ch in editorial_raw):
        raise EditorialDatabaseUnavailableError(
            "Editorial administration is currently unavailable."
        )

    cache_key = (active.DATABASE_URL, editorial_raw, active.KUNDALI_DB_CA_FILE)
    if _editorial_engine is not None and _editorial_cache_key == cache_key:
        return _editorial_engine

    reset_editorial_engine()
    try:
        runtime_backend = database_url(active.DATABASE_URL).get_backend_name()
        if runtime_backend == "sqlite":
            if active.ENVIRONMENT != "test":
                raise EditorialDatabaseUnavailableError(
                    "Editorial administration is currently unavailable."
                )
            ed_parsed = database_url(editorial_raw)
            if ed_parsed.get_backend_name() != "sqlite":
                raise EditorialDatabaseUnavailableError(
                    "Editorial administration is currently unavailable."
                )
            engine = create_engine(
                editorial_raw,
                connect_args={"check_same_thread": False},
                poolclass=StaticPool,
            )
            event.listen(engine, "connect", _enable_sqlite_foreign_keys)
        else:
            url = editorial_postgres_url(
                active.DATABASE_URL, editorial_raw, active.KUNDALI_DB_CA_FILE
            )
            engine = postgres_engine(url, pooled=True)
    except EditorialDatabaseUnavailableError:
        raise
    except (DatabaseConfigurationError, DatabaseConnectionError):
        raise EditorialDatabaseUnavailableError(
            "Editorial administration is currently unavailable."
        ) from None

    _editorial_engine = engine
    _editorial_cache_key = cache_key
    return _editorial_engine


def get_editorial_session_factory(settings: Settings | None = None) -> sessionmaker[Session]:
    """Return the sessionmaker bound to the dedicated editorial Engine."""
    global _editorial_session_factory
    engine = get_editorial_engine(settings)
    if _editorial_session_factory is None:
        _editorial_session_factory = sessionmaker(
            bind=engine,
            autocommit=False,
            autoflush=False,
            expire_on_commit=False,
        )
    return _editorial_session_factory
