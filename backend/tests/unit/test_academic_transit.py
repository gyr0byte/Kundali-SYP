"""Bounded academic scheduling and an actual sidereal sign crossing."""

from collections.abc import Callable
from datetime import UTC, datetime, timedelta
from threading import Event

import pytest
from sqlalchemy.engine import Engine
from sqlalchemy.orm import Session

from app.api.schemas.alert import AlertInboxQuery, AlertSubscriptionCreate
from app.calc.ephemeris import CelestialBody
from app.calc.transits import calculate_transit_positions, find_ingresses
from app.core.clock import FrozenClock
from app.core.config import Settings
from app.db.models import TransitSchedulerProgress, User
from app.jobs import scheduler
from app.services.alert_service import create_subscription, list_notifications


def test_real_ingress_recovers_and_replays_once(
    db_session: Session, user_factory: Callable[..., User], test_settings: Settings
) -> None:
    owner = user_factory(email="scheduled-ingress@example.com")
    db_session.add(TransitSchedulerProgress(id=1))
    db_session.commit()
    engine = db_session.get_bind()
    assert isinstance(engine, Engine)
    start = datetime(2026, 12, 19, tzinfo=UTC)
    (event,) = find_ingresses(CelestialBody.MOON, start, start + timedelta(days=1))
    for seconds, sign in ((-1, 11), (1, 0)):
        positions = calculate_transit_positions(event.at_utc + timedelta(seconds=seconds))
        moon = next(p for p in positions.positions if p.body == CelestialBody.MOON)
        assert moon.sign_index == sign
    subscription = create_subscription(
        db_session,
        owner.id,
        AlertSubscriptionCreate(bodies=[CelestialBody.MOON], opt_in=True),
        event.at_utc - timedelta(minutes=10),
        test_settings,
    )
    clock = FrozenClock(event.at_utc + timedelta(seconds=2))
    interrupted = Event()
    interrupted.set()
    scheduler.generate_due_notifications(engine, test_settings, clock, interrupted)
    assert list_notifications(db_session, owner.id, AlertInboxQuery()).total == 0
    db_session.commit()
    clock.advance(timedelta(hours=6))
    for _ in range(2):
        assert scheduler.generate_due_notifications(engine, test_settings, clock)
        page = list_notifications(db_session, owner.id, AlertInboxQuery())
        assert page.total == 1
        assert page.items[0].subscription_id == subscription.id
        assert page.items[0].event.event_id == event.event_id
        db_session.commit()


@pytest.mark.parametrize("outcome", ["success", "locked", "failed"])
def test_academic_pair_is_bounded_and_never_runs_retention(
    db_session: Session,
    test_settings: Settings,
    monkeypatch: pytest.MonkeyPatch,
    outcome: str,
) -> None:
    engine = db_session.get_bind()
    assert isinstance(engine, Engine)
    calls: list[str] = []

    class Interval:
        def __init__(self, **kwargs: object) -> None:
            assert kwargs["timezone"] == UTC

        def add_job(self, callback: Callable[[], None], trigger: str, **options: object) -> None:
            assert trigger == "interval" and options["seconds"] == 30
            assert options["coalesce"] and options["max_instances"] == 1
            self.callback = callback

        def start(self) -> None:
            for _ in range(3):
                self.callback()

        def shutdown(self, *, wait: bool) -> None:
            assert wait
            calls.append("shutdown")

    def generate(*args: object) -> bool:
        assert args[:2] == (engine, test_settings)
        calls.append("transit")
        if outcome == "failed":
            raise RuntimeError("interrupted")
        return outcome == "success"

    monkeypatch.setattr(scheduler, "BackgroundScheduler", Interval)
    monkeypatch.setattr(scheduler, "generate_due_notifications", generate)
    for name in ("purge_expired", "purge_expired_reports", "purge_quality"):
        monkeypatch.setattr(scheduler, name, lambda *_: pytest.fail("unexpected retention"))
    test_settings.TRANSIT_SCHEDULER_INTERVAL_SECONDS = 30
    test_settings.MAIL_PROVIDER = "disabled"
    with pytest.raises(ValueError):
        scheduler.run_in_app_pair(engine, test_settings)
    test_settings.TRANSIT_SCHEDULER_ENABLED = True
    test_settings.TRANSIT_EMAIL_ENABLED = True
    with pytest.raises(ValueError):
        scheduler.run_in_app_pair(engine, test_settings)
    test_settings.TRANSIT_EMAIL_ENABLED = False
    test_settings.MAIL_PROVIDER = "console"
    with pytest.raises(ValueError):
        scheduler.run_in_app_pair(engine, test_settings)
    test_settings.MAIL_PROVIDER = "disabled"
    if outcome == "success":
        scheduler.run_in_app_pair(engine, test_settings)
        assert calls == ["transit", "transit", "shutdown"]
    else:
        with pytest.raises(RuntimeError, match="Incomplete"):
            scheduler.run_in_app_pair(engine, test_settings)
        assert calls == ["transit", "shutdown"]
