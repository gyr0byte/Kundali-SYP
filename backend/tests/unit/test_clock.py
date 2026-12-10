"""Unit tests for injectable Clock protocol."""

from datetime import UTC, datetime, timedelta, timezone

from app.core.clock import FrozenClock, SystemClock, ensure_utc


def test_system_clock_returns_utc() -> None:
    """SystemClock must return timezone-aware UTC datetime."""
    clock = SystemClock()
    now = clock.now()
    assert now.tzinfo == UTC
    diff = abs((datetime.now(UTC) - now).total_seconds())
    assert diff < 2.0


def test_frozen_clock_and_advance() -> None:
    """FrozenClock provides deterministic time and allows advancing."""
    fixed = datetime(2026, 1, 1, 12, 0, 0, tzinfo=UTC)
    clock = FrozenClock(fixed)
    assert clock.now() == fixed

    clock.advance(timedelta(days=7))
    assert clock.now() == fixed + timedelta(days=7)


def test_ensure_utc_normalizes_postgresql_session_offset() -> None:
    stored = datetime(2026, 12, 10, 20, 12, tzinfo=timezone(timedelta(hours=5, minutes=45)))
    normalized = ensure_utc(stored)
    assert normalized is not None
    assert normalized == stored
    assert normalized.isoformat() == "2026-12-10T14:27:00+00:00"
