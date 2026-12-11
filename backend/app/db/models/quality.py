"""Bounded anonymous daily operational totals and short-lived replay protection."""

from datetime import date

from sqlalchemy import BigInteger, CheckConstraint, String
from sqlalchemy.orm import Mapped, mapped_column

from app.db.base import Base

LATENCY_BOUNDS = (25, 50, 100, 200, 400, 800, 1600, 3200, 6400, 12800, 30000, 120000)
METRICS = (
    "requests",
    "supported",
    "partial",
    "unavailable",
    "citations_checked",
    "citations_valid",
    "validator_checks",
    "validator_rejections",
    "safety",
    "validator_signal",
    "latency_ms",
    "sampling_eligible",
    "sampling_invited",
    "sampling_submitted",
) + tuple(f"latency_le_{bound}" for bound in LATENCY_BOUNDS)
SIGNALS = ("safety", "validator_signal")


class QualityDaily(Base):
    __tablename__ = "quality_daily"
    __table_args__ = (
        CheckConstraint("language IN ('en','ne')", name="ck_quality_language"),
        CheckConstraint(f"metric IN {METRICS!r}", name="ck_quality_metric"),
        CheckConstraint(
            "value >= 0 AND triaged >= 0 AND triaged <= value AND "
            "((triaged = 0 AND disposition IS NULL) OR (triaged > 0 AND disposition IS NOT NULL "
            "AND metric IN ('safety','validator_signal') "
            "AND disposition IN ('dismissed','escalated')))",
            name="ck_quality_triage",
        ),
    )

    day: Mapped[date] = mapped_column(primary_key=True)
    language: Mapped[str] = mapped_column(String(2), primary_key=True)
    metric: Mapped[str] = mapped_column(String(24), primary_key=True)
    value: Mapped[int] = mapped_column(BigInteger)
    triaged: Mapped[int] = mapped_column(BigInteger, server_default="0")
    disposition: Mapped[str | None] = mapped_column(String(12))


class QualityReplayKey(Base):
    __tablename__ = "quality_replay_keys"

    day: Mapped[date] = mapped_column(primary_key=True)
    key: Mapped[str] = mapped_column(String(64), primary_key=True)
