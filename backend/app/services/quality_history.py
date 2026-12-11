"""Bounded UTC cohorts over anonymous telemetry and retained human decisions."""

from datetime import UTC, date, datetime, timedelta
from typing import Any, Literal

from fastapi import HTTPException
from pydantic import Field
from sqlalchemy import DateTime, case, func, select, update
from sqlalchemy.orm import InstrumentedAttribute, Session
from sqlalchemy.sql.elements import ColumnElement

from app.db.models.moderation import ModerationReport
from app.db.models.quality import SIGNALS, QualityDaily
from app.db.models.review import ReviewDecision, ReviewItem
from app.db.models.review_agreement import ReviewAgreement
from app.knowledge.provenance import Record
from app.services.review_agreement import _visible

Signal = Literal["safety", "validator_signal"]


class Day(Record):
    day: date
    language: Literal["en", "ne", "unknown"]
    counts: dict[str, int]


class History(Record):
    synthetic: bool
    start: date
    end: date
    days: list[Day]


class Bucket(Record):
    day: date
    language: Literal["en", "ne"]
    metric: Signal
    value: int
    triaged: int
    disposition: Literal["dismissed", "escalated"] | None


class SignalQueue(Record):
    synthetic: bool
    items: list[Bucket]


class Triage(Record):
    day: date
    language: Literal["en", "ne"]
    metric: Signal
    expected_count: int = Field(gt=0, strict=True)
    disposition: Literal["dismissed", "escalated"]


def _day(
    db: Session,
    timestamp: InstrumentedAttribute[datetime]
    | InstrumentedAttribute[datetime | None]
    | ColumnElement[Any],
) -> Any:
    if db.get_bind().dialect.name == "postgresql":
        return func.date(func.timezone("UTC", timestamp, type_=DateTime))
    return func.date(timestamp)


def history(db: Session, today: date, window: int, synthetic: bool) -> History:
    start = today - timedelta(days=window - 1)
    floor = datetime.combine(start, datetime.min.time(), UTC)
    ceiling = datetime.combine(today + timedelta(days=1), datetime.min.time(), UTC)
    cells: dict[tuple[date, str], dict[str, int]] = {}

    def store(day: date | str, language: str, counts: dict[str, int]) -> None:
        stamp = date.fromisoformat(day) if isinstance(day, str) else day
        cells.setdefault((stamp, language), {}).update(counts)

    for day, language, metric, value, triaged in db.execute(
        select(
            QualityDaily.day,
            QualityDaily.language,
            QualityDaily.metric,
            QualityDaily.value,
            QualityDaily.triaged,
        ).where(QualityDaily.day.between(start, today)),
    ):
        store(day, language, {metric: value})
        if metric in SIGNALS:
            store(day, language, {f"{metric}_reviewed": triaged})

    day = _day(db, ReviewDecision.decided_at)
    for timestamp, language, total, verified, corrections, rejected, unsupported in db.execute(
        select(
            day,
            ReviewItem.language,
            func.count(),
            func.count().filter(ReviewDecision.decision == "verified"),
            func.count().filter(ReviewDecision.decision == "correction_requested"),
            func.count().filter(ReviewDecision.decision == "rejected"),
            func.count().filter(
                ReviewDecision.reason_code == "unsupported_claim",
                ReviewDecision.decision != "verified",
            ),
        )
        .join(ReviewDecision, ReviewDecision.review_item_id == ReviewItem.id)
        .where(_visible(), ReviewDecision.decided_at >= floor, ReviewDecision.decided_at < ceiling)
        .group_by(day, ReviewItem.language),
    ):
        store(
            timestamp,
            language,
            {
                "primary_reviews": total,
                "verified": verified,
                "corrections": corrections,
                "rejected": rejected,
                "reviewer_unsupported": unsupported,
            },
        )

    day = _day(db, ReviewAgreement.decided_at)
    for timestamp, language, total, agreements, unresolved in db.execute(
        select(
            day,
            ReviewItem.language,
            func.count(),
            func.count().filter(ReviewAgreement.outcome == "agreement"),
            func.count().filter(
                ReviewAgreement.outcome == "disagreement", ReviewAgreement.resolved_at.is_(None)
            ),
        )
        .join(ReviewDecision, ReviewDecision.review_item_id == ReviewItem.id)
        .join(ReviewAgreement, ReviewAgreement.review_item_id == ReviewItem.id)
        .where(
            _visible(),
            ReviewAgreement.reviewer_id.is_not(None),
            ReviewAgreement.evidence_sha256 == ReviewItem.evidence_sha256,
            ReviewAgreement.decided_at >= floor,
            ReviewAgreement.decided_at < ceiling,
        )
        .group_by(day, ReviewItem.language),
    ):
        store(
            timestamp,
            language,
            {
                "paired": total,
                "agreements": agreements,
                "disagreements": total - agreements,
                "unresolved": unresolved,
            },
        )

    day = _day(db, ReviewAgreement.resolved_at)
    for timestamp, language, first, second, inconclusive in db.execute(
        select(
            day,
            ReviewItem.language,
            func.count().filter(ReviewAgreement.resolution == "first"),
            func.count().filter(ReviewAgreement.resolution == "second"),
            func.count().filter(ReviewAgreement.resolution == "inconclusive"),
        )
        .join(ReviewDecision, ReviewDecision.review_item_id == ReviewItem.id)
        .join(ReviewAgreement, ReviewAgreement.review_item_id == ReviewItem.id)
        .where(
            _visible(),
            ReviewAgreement.reviewer_id.is_not(None),
            ReviewAgreement.evidence_sha256 == ReviewItem.evidence_sha256,
            ReviewAgreement.resolved_at >= floor,
            ReviewAgreement.resolved_at < ceiling,
        )
        .group_by(day, ReviewItem.language),
    ):
        store(
            timestamp,
            language,
            {
                "resolution_first": first,
                "resolution_second": second,
                "resolution_inconclusive": inconclusive,
            },
        )

    for timestamp, category in (
        (ModerationReport.created_at, "reports_submitted"),
        (ModerationReport.confirmed_at, "reports_confirmed"),
        (ModerationReport.withdrawn_at, "reports_withdrawn"),
        (
            case((ModerationReport.status == "resolved", ModerationReport.decided_at)),
            "reports_resolved",
        ),
        (
            case((ModerationReport.status == "dismissed", ModerationReport.decided_at)),
            "reports_dismissed",
        ),
    ):
        day = _day(db, timestamp)
        for stamp, total, unsupported in db.execute(
            select(
                day,
                func.count(),
                func.count().filter(ModerationReport.reason == "unsupported_claim"),
            )
            .where(timestamp >= floor, timestamp < ceiling)
            .group_by(day),
        ):
            counts = {category: total}
            if category == "reports_confirmed":
                counts["report_unsupported"] = unsupported
            store(stamp, "unknown", counts)

    return History(
        synthetic=synthetic,
        start=start,
        end=today,
        days=[
            Day.model_validate({"day": day, "language": language, "counts": counts})
            for (day, language), counts in sorted(cells.items())
        ],
    )


def buckets(db: Session, today: date) -> list[Bucket]:
    rows = db.scalars(
        select(QualityDaily)
        .where(
            QualityDaily.day.between(today - timedelta(days=6), today),
            QualityDaily.metric.in_(SIGNALS),
            QualityDaily.value > 0,
        )
        .order_by(QualityDaily.day.desc(), QualityDaily.metric, QualityDaily.language)
    ).all()
    return [Bucket.model_validate(row, from_attributes=True) for row in rows]


def triage(db: Session, today: date, request: Triage) -> None:
    if not today - timedelta(days=6) <= request.day <= today:
        raise HTTPException(409, "quality_signal_unavailable")
    updated = db.scalar(
        update(QualityDaily)
        .where(
            QualityDaily.day == request.day,
            QualityDaily.language == request.language,
            QualityDaily.metric == request.metric,
            QualityDaily.value == request.expected_count,
            QualityDaily.triaged < QualityDaily.value,
        )
        .values(triaged=request.expected_count, disposition=request.disposition)
        .returning(QualityDaily.day)
    )
    if updated is None:
        raise HTTPException(409, "quality_signal_stale")
