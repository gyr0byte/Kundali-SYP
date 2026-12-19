"""Isolated scheduler process and bounded, durable transit reconciliation."""

import logging
import signal
from collections.abc import Callable
from datetime import UTC, timedelta
from threading import Event

from apscheduler.schedulers.background import BackgroundScheduler  # type: ignore[import-untyped]
from apscheduler.schedulers.blocking import BlockingScheduler  # type: ignore[import-untyped]
from sqlalchemy import Connection, Engine, and_, literal, or_, select, text
from sqlalchemy.orm import Session

from app.calc.ephemeris import CelestialBody
from app.calc.transits import (
    IngressEvent,
    StationEvent,
    TransitEventType,
    find_ingresses,
    find_stations,
)
from app.core.clock import Clock, SystemClock, ensure_utc
from app.core.config import Settings, get_settings
from app.db.connection import postgres_engine, postgres_url
from app.db.models import AlertSubscription, TransitSchedulerProgress, User
from app.db.models.alert import BODY_BITS
from app.services.account_locks import ADVISORY_LOCK_NAMESPACE
from app.services.alert_service import record_transit_notification, subscription_transit_settings
from app.services.conversation_service import purge_expired
from app.services.moderation_service import purge_expired_reports
from app.services.quality_capture import purge_quality

_LOCK_ID = 3
_BATCH_SIZE = 32
_MAX_BATCHES = 4
_OVERLAP = timedelta(minutes=5)
logger = logging.getLogger(__name__)


def _configure_transaction(conn: Connection) -> None:
    if conn.dialect.name == "postgresql":
        conn.exec_driver_sql("SET LOCAL lock_timeout = '5s'")
        conn.exec_driver_sql("SET LOCAL statement_timeout = '15s'")


def _reconcile(
    conn: Connection, settings: Settings, clock: Clock, stopping: Callable[[], bool]
) -> None:
    now = clock.now().astimezone(UTC)
    floor = now - timedelta(hours=settings.TRANSIT_SCHEDULER_CATCH_UP_HOURS)
    with Session(conn, expire_on_commit=False) as db, db.begin():
        _configure_transaction(db.connection())
        state = db.get(TransitSchedulerProgress, 1)
        if state is None:
            raise RuntimeError("Transit scheduler checkpoint is missing")
        if state.window_end is None:
            completed = ensure_utc(state.window_start)
            if completed is not None and completed >= now:
                return
            if completed is not None and completed < floor:
                logger.warning("Transit scheduler catch-up limit excluded an older interval")
            state.window_start = max(floor, completed - _OVERLAP) if completed else floor
            state.window_end = now
    start, end = ensure_utc(state.window_start), ensure_utc(state.window_end)
    assert start is not None and end is not None
    if end > now:
        return
    after = state.after_subscription_id
    tracks: dict[tuple[str, CelestialBody, str, str], tuple[IngressEvent | StationEvent, ...]] = {}

    for _ in range(_MAX_BATCHES):
        if stopping():
            return
        # Copy only candidate metadata. Search afterward without a database transaction.
        with Session(conn) as db, db.begin():
            _configure_transaction(db.connection())
            stmt = (
                select(
                    AlertSubscription.id,
                    AlertSubscription.owner_id,
                    AlertSubscription.snapshot_id,
                    AlertSubscription.event_type,
                    AlertSubscription.body_mask,
                )
                .join(User, AlertSubscription.owner_id == User.id)
                .where(
                    or_(
                        AlertSubscription.enabled.is_(True)
                        & (AlertSubscription.effective_at < end),
                        and_(
                            literal(settings.transit_email_simulation),
                            AlertSubscription.email_effective_at < end,
                        ),
                    ),
                    User.is_active.is_(True),
                    User.deleted_at.is_(None),
                )
                .order_by(AlertSubscription.id)
                .limit(_BATCH_SIZE)
            )
            if after is not None:
                stmt = stmt.where(AlertSubscription.id > after)
            batch = db.execute(stmt).all()

        for subscription_id, owner_id, snapshot_id, event_type, body_mask in batch:
            if stopping():
                return
            with Session(conn) as db, db.begin():
                _configure_transaction(db.connection())
                conventions = subscription_transit_settings(
                    db, owner_id, subscription_id, snapshot_id, settings
                )
            if conventions is None:
                continue
            ingress = event_type == TransitEventType.INGRESS
            for body, bit in BODY_BITS.items():
                if not body_mask & bit:
                    continue
                if stopping():
                    return
                key = (
                    "ingress" if ingress else "station",
                    body,
                    conventions.ayanamsha,
                    conventions.node_type,
                )
                if key not in tracks:
                    find = find_ingresses if ingress else find_stations
                    tracks[key] = find(
                        body,
                        start,
                        end,
                        ayanamsha=conventions.ayanamsha,
                        node_type=conventions.node_type,
                    )
                for event in tracks[key]:
                    if stopping():
                        return
                    if event.event_type != event_type:
                        continue
                    with Session(conn) as db, db.begin():
                        _configure_transaction(db.connection())
                        record_transit_notification(
                            db,
                            owner_id=owner_id,
                            subscription_id=subscription_id,
                            event=event,
                            now=now,
                            settings=settings,
                        )

        with Session(conn) as db, db.begin():
            _configure_transaction(db.connection())
            progress = db.get(TransitSchedulerProgress, 1)
            assert progress is not None
            if len(batch) < _BATCH_SIZE:
                progress.window_start = end
                progress.window_end = None
                progress.after_subscription_id = None
                return
            after = batch[-1][0]
            progress.after_subscription_id = after


def generate_due_notifications(
    engine: Engine, settings: Settings, clock: Clock, stop: Event | None = None
) -> bool:
    """Run one bounded job, holding a PostgreSQL session lock across transactions."""
    stopping = (stop or Event()).is_set
    with engine.connect() as conn:
        if conn.dialect.name != "postgresql":  # Isolated offline tests use SQLite.
            _reconcile(conn, settings, clock, stopping)
            return True
        params = {"namespace": ADVISORY_LOCK_NAMESPACE, "key": _LOCK_ID}
        try:
            acquired = conn.scalar(text("SELECT pg_try_advisory_lock(:namespace, :key)"), params)
            conn.commit()
            if not acquired:
                return False
            _reconcile(conn, settings, clock, stopping)
            conn.execute(text("SELECT pg_advisory_unlock(:namespace, :key)"), params)
            conn.commit()
        except BaseException:
            # A disconnected worker cannot safely retain ownership or advance its checkpoint.
            conn.invalidate()
            raise
    return True


def _schedule(
    scheduler: BlockingScheduler, tick: Callable[[], None], settings: Settings, clock: Clock
) -> None:
    interval = settings.TRANSIT_SCHEDULER_INTERVAL_SECONDS
    scheduler.add_job(
        tick,
        "interval",
        seconds=interval,
        next_run_time=clock.now(),
        coalesce=True,
        max_instances=1,
        misfire_grace_time=interval,
    )


def run_in_app_pair(engine: Engine, settings: Settings) -> None:
    """Run two scheduled passes without the regular worker's retention jobs."""
    if (
        not settings.TRANSIT_SCHEDULER_ENABLED
        or settings.TRANSIT_EMAIL_ENABLED
        or settings.MAIL_PROVIDER != "disabled"
    ):
        raise ValueError("Expected explicit in-app-only scheduling")
    clock = SystemClock()
    scheduler = BackgroundScheduler(timezone=UTC)
    stop = Event()
    completed = 0

    def tick() -> None:
        nonlocal completed
        if stop.is_set():
            return
        try:
            if not generate_due_notifications(engine, settings, clock, stop):
                stop.set()
                return
        except Exception:
            stop.set()
            return
        completed += 1
        if completed == 2:
            stop.set()

    _schedule(scheduler, tick, settings, clock)
    scheduler.start()
    try:
        finished = stop.wait(settings.TRANSIT_SCHEDULER_INTERVAL_SECONDS + 120)
    finally:
        stop.set()
        scheduler.shutdown(wait=True)
    if not finished or completed != 2:
        raise RuntimeError("Incomplete transit processing. Check worker access and contention.")


def run_worker(settings: Settings) -> int:
    if not settings.TRANSIT_SCHEDULER_ENABLED:
        return 0
    url = postgres_url(settings.DATABASE_URL, settings.KUNDALI_DB_CA_FILE)
    if url.host is not None and "-pooler." in url.host.lower():
        raise ValueError("The scheduler requires a direct PostgreSQL endpoint")
    engine = postgres_engine(url)
    stop = Event()
    clock = SystemClock()
    scheduler = BlockingScheduler(timezone=UTC)

    def tick() -> None:
        try:
            generate_due_notifications(engine, settings, clock, stop)
        except Exception:
            logger.warning("Transit scheduler run failed; pending work will be retried")
        if stop.is_set():
            return
        try:
            with Session(engine) as db, db.begin():
                _configure_transaction(db.connection())
                purge_expired(db, clock.now())
        except Exception:
            logger.warning("Conversation cleanup failed; expired rows remain inaccessible")
        try:
            with Session(engine) as db, db.begin():
                _configure_transaction(db.connection())
                purge_expired_reports(db, clock.now())
        except Exception:
            logger.warning("Moderation cleanup failed; expired reports remain inaccessible")
        if settings.QUALITY_TELEMETRY_ENABLED:
            try:
                with Session(engine) as db, db.begin():
                    _configure_transaction(db.connection())
                    purge_quality(db, clock.now())
            except Exception:
                logger.warning("Quality observation cleanup failed")

    def interrupt(_signum: int, _frame: object) -> None:
        raise SystemExit(0)

    _schedule(scheduler, tick, settings, clock)
    previous_term = signal.signal(signal.SIGTERM, interrupt)
    try:
        scheduler.start()
    except (KeyboardInterrupt, SystemExit):
        pass
    finally:
        stop.set()
        if scheduler.running:
            scheduler.shutdown(wait=True)
        engine.dispose()
        signal.signal(signal.SIGTERM, previous_term)
    return 0


def main() -> int:
    try:
        return run_worker(get_settings())
    except Exception:
        logger.error("Transit scheduler startup or shutdown failed")
        return 1


if __name__ == "__main__":
    logging.basicConfig(level=logging.INFO)
    raise SystemExit(main())
