"""Frozen-clock checks for bounded alert generation and restart behavior."""

from datetime import timedelta

import pytest
from sqlalchemy import select
from sqlalchemy.engine import Engine

from app.api.schemas.alert import AlertSubscriptionCreate
from app.calc.ayanamsha import AyanamshaMode
from app.calc.ephemeris import CelestialBody, NodeType
from app.calc.transits import IngressDirection, StationEvent, TransitEventType, station_event_id
from app.db.models import AlertNotification, TransitEvent, TransitSchedulerProgress
from app.jobs import scheduler
from app.services.alert_service import create_subscription
from tests.integration.test_alerts_api import sample_ingress


def sample_station(at, direction=IngressDirection.RETROGRADE):
    body, ayanamsha, node = CelestialBody.SATURN, AyanamshaMode.LAHIRI, NodeType.MEAN
    return StationEvent(
        station_event_id(body, ayanamsha, node, direction, at),
        body,
        at,
        11,
        direction,
        ayanamsha,
        node,
        "swieph",
    )


@pytest.fixture
def engine(db_session):
    db_session.add(TransitSchedulerProgress(id=1))
    db_session.commit()
    engine = db_session.get_bind()
    assert isinstance(engine, Engine)
    return engine


def subscribe(db, user, clock, settings, event_type=TransitEventType.INGRESS):
    return create_subscription(
        db,
        user.id,
        AlertSubscriptionCreate(bodies=[CelestialBody.SATURN], opt_in=True, event_type=event_type),
        clock.now(),
        settings,
    ).id


def test_due_cutoff_subscription_time_station_type_and_shared_search(
    engine, db_session, user_factory, test_clock, test_settings, monkeypatch
):
    owner = user_factory(email="worker-one@example.com")
    other = user_factory(email="worker-two@example.com")
    base = test_clock.now()
    expected = {
        subscribe(db_session, owner, test_clock, test_settings),
        subscribe(db_session, other, test_clock, test_settings),
        subscribe(db_session, owner, test_clock, test_settings, TransitEventType.STATION_RETRO),
    }
    subscribe(db_session, owner, test_clock, test_settings, TransitEventType.STATION_DIRECT)
    historical = sample_ingress(base - timedelta(seconds=1))
    occurrence = sample_ingress(base + timedelta(seconds=1))
    station = sample_station(occurrence.at_utc)
    calls = []

    def finder(*events):
        def find(body, start, end, **_):
            calls.append((body, start, end))
            return tuple(event for event in events if start <= event.at_utc < end)

        return find

    monkeypatch.setattr(scheduler, "find_ingresses", finder(historical, occurrence))
    monkeypatch.setattr(scheduler, "find_stations", finder(station))
    test_clock.set_time(occurrence.at_utc)
    scheduler.generate_due_notifications(engine, test_settings, test_clock)
    assert not db_session.scalars(select(AlertNotification)).all()
    db_session.rollback()
    calls.clear()
    test_clock.advance(timedelta(seconds=10))
    scheduler.generate_due_notifications(engine, test_settings, test_clock)
    assert len(calls) == 2
    assert set(db_session.scalars(select(AlertNotification.subscription_id))) == expected
    assert set(db_session.scalars(select(TransitEvent.id))) == {
        occurrence.event_id,
        station.event_id,
    }
    db_session.rollback()
    test_clock.advance(timedelta(seconds=10))
    scheduler.generate_due_notifications(engine, test_settings, test_clock)
    assert len(db_session.scalars(select(AlertNotification)).all()) == 3


def test_pending_page_survives_failure_and_nominal_catchup_limit(
    engine, db_session, user_factory, test_clock, test_settings, monkeypatch
):
    for index in range(3):
        subscribe(
            db_session, user_factory(email=f"retry-{index}@example.com"), test_clock, test_settings
        )
    event = sample_ingress(test_clock.now())
    test_clock.advance(timedelta(minutes=1))
    test_settings.TRANSIT_SCHEDULER_CATCH_UP_HOURS = 1
    monkeypatch.setattr(scheduler, "_BATCH_SIZE", 2)
    monkeypatch.setattr(scheduler, "_MAX_BATCHES", 1)
    windows = []

    def find(_, start, end, **_settings):
        windows.append((start, end))
        return (event,) if start <= event.at_utc < end else ()

    record = scheduler.record_transit_notification
    attempts = 0

    def fail_second(*args, **kwargs):
        nonlocal attempts
        attempts += 1
        if attempts == 2:
            raise RuntimeError("transient fixture failure")
        return record(*args, **kwargs)

    monkeypatch.setattr(scheduler, "find_ingresses", find)
    monkeypatch.setattr(scheduler, "record_transit_notification", fail_second)
    with pytest.raises(RuntimeError, match="transient"):
        scheduler.generate_due_notifications(engine, test_settings, test_clock)
    assert len(db_session.scalars(select(AlertNotification)).all()) == 1
    db_session.rollback()
    assert windows[0][1] - windows[0][0] == timedelta(hours=1)
    test_clock.advance(timedelta(days=5))
    for _ in range(2):
        scheduler.generate_due_notifications(engine, test_settings, test_clock)
    assert windows[0] == windows[1] == windows[2]
    assert len(db_session.scalars(select(AlertNotification)).all()) == 3
    db_session.rollback()
    scheduler.generate_due_notifications(engine, test_settings, test_clock)
    assert windows[-1] == (test_clock.now() - timedelta(hours=1), test_clock.now())


def test_worker_opt_in_and_shutdown(monkeypatch, test_settings):
    calls = []

    class FakeScheduler:
        running = True

        def __init__(self, **_):
            calls.append("scheduler")

        def add_job(self, _, trigger, **options):
            assert trigger == "interval" and options["coalesce"]

        def start(self):
            raise KeyboardInterrupt

        def shutdown(self, *, wait):
            assert wait
            calls.append("shutdown")

    class FakeEngine:
        def dispose(self):
            calls.append("dispose")

    monkeypatch.setattr(scheduler, "BlockingScheduler", FakeScheduler)
    monkeypatch.setattr(scheduler, "postgres_url", lambda *_: type("Url", (), {"host": "direct"})())
    monkeypatch.setattr(scheduler, "postgres_engine", lambda _: FakeEngine())
    assert scheduler.run_worker(test_settings) == 0 and not calls
    test_settings.TRANSIT_SCHEDULER_ENABLED = True
    assert scheduler.run_worker(test_settings) == 0
    assert calls == ["scheduler", "shutdown", "dispose"]
