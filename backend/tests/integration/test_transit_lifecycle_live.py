"""Actual HTTP and restricted PostgreSQL checks for the transit milestone."""

import asyncio
import os
import re
import secrets
import socket
import subprocess
import sys
from collections.abc import Iterator
from concurrent.futures import ThreadPoolExecutor
from contextlib import contextmanager, suppress
from datetime import UTC, datetime, timedelta
from threading import Event, Thread
from time import monotonic
from typing import Any
from uuid import UUID

import httpx
import pytest
import uvicorn
from sqlalchemy import Engine, select, text
from sqlalchemy.orm import Session

import app.api.v1.transits as routes
import app.calc.transits as engine_transits
import app.services.transit_service as transits
from app.calc.ephemeris import CelestialBody
from app.calc.transits import calculate_transit_positions, find_ingresses, find_stations
from app.core.clock import FrozenClock
from app.core.config import Settings
from app.core.dependencies import get_clock, get_db, get_rate_limiter, get_settings
from app.core.permissions import UserRole
from app.core.rate_limit import InMemoryRateLimiter
from app.db.models import AlertNotification, BirthProfile, TransitSchedulerProgress, User
from app.jobs import scheduler
from app.main import create_app
from app.services.alert_service import record_transit_notification
from app.services.profile_service import delete_profile
from app.services.user_service import deactivate_user
from tests.integration.test_postgresql import (
    BACKEND,
    MigratedDatabase,
    _grant_restricted_test_roles,
    _quote_pg_role,
)
from tests.integration.test_postgresql import (
    db_session as db_session,
)
from tests.integration.test_postgresql import (
    migrated_database as migrated_database,
)
from tests.integration.test_postgresql import (
    migrated_engine as migrated_engine,
)

_ROOT = "/api/v1"


@pytest.fixture(scope="module")
def transit_runtime(migrated_database: MigratedDatabase) -> Engine:
    roles = migrated_database.restricted_roles
    if roles is None:
        pytest.skip("Both restricted disposable PostgreSQL role URLs are required.")
    _grant_restricted_test_roles(
        migrated_database.engine,
        runtime_role=roles.runtime_role,
        editorial_role=roles.editorial_role,
    )
    names = {
        "kundali_dev_app": _quote_pg_role(roles.runtime_role),
        "kundali_dev_editorial": _quote_pg_role(roles.editorial_role),
    }
    with migrated_database.engine.begin() as conn:
        for filename in ("grant-transit-alerts.sql", "grant-transit-scheduler.sql"):
            script = (BACKEND.parent / "scripts" / filename).read_text(encoding="utf-8")
            script = re.sub(
                r"\b(kundali_dev_app|kundali_dev_editorial)\b", lambda m: names[m[0]], script
            )
            for statement in script.split(";"):
                if statement.strip():
                    conn.exec_driver_sql(statement)
        # Account revocation also clears email delivery eligibility.
        conn.exec_driver_sql(
            "GRANT UPDATE (email_effective_at) ON public.alert_subscriptions TO "
            + names["kundali_dev_app"]
        )
    return roles.runtime_engine


@contextmanager
def _serve(
    engine: Engine,
    settings: Settings,
    clock: FrozenClock,
    *,
    disconnected: Event | None = None,
    port: int = 0,
) -> Iterator[httpx.Client]:
    app = create_app(settings=settings)
    rate = InMemoryRateLimiter(clock=clock)

    def runtime_session() -> Iterator[Session]:
        with Session(engine) as db:
            yield db

    app.dependency_overrides.update(
        {
            get_db: runtime_session,
            get_clock: lambda: clock,
            get_settings: lambda: settings,
            get_rate_limiter: lambda: rate,
        }
    )

    async def observed(scope: Any, receive: Any, send: Any) -> None:
        if disconnected is None or (b"x-observe-disconnect", b"1") not in scope.get("headers", []):
            await app(scope, receive, send)
            return
        messages: asyncio.Queue[Any] = asyncio.Queue()

        async def observe() -> None:
            while True:
                msg = await receive()
                await messages.put(msg)
                if msg["type"] == "http.disconnect":
                    disconnected.set()
                    return

        observer = asyncio.create_task(observe())
        try:
            await app(scope, messages.get, send)
        finally:
            observer.cancel()
            with suppress(asyncio.CancelledError):
                await observer

    with socket.socket(socket.AF_INET, socket.SOCK_STREAM) as listener:
        listener.bind(("127.0.0.1", port))
        server = uvicorn.Server(
            uvicorn.Config(
                observed,
                host="127.0.0.1",
                port=listener.getsockname()[1],
                lifespan="on",
                access_log=False,
                log_config=None,
                timeout_graceful_shutdown=5,
            )
        )
        thread = Thread(target=server.run, kwargs={"sockets": [listener]}, daemon=True)
        thread.start()
        try:
            deadline = monotonic() + 12
            while not server.started:
                assert thread.is_alive() and monotonic() < deadline, "Uvicorn startup failed"
                Event().wait(0.02)
            with httpx.Client(
                base_url=f"http://127.0.0.1:{listener.getsockname()[1]}", timeout=15.0
            ) as http:
                yield http
        finally:
            server.should_exit = True
            thread.join(10)
            assert not thread.is_alive(), "Uvicorn failed to stop"


def _register(http: httpx.Client, prefix: str) -> tuple[dict[str, str], str, str]:
    email = f"166-disposable-{prefix}-{secrets.token_hex(4)}@example.com"
    password = f"Fixture!{secrets.token_urlsafe(18)}"
    payload = {"email": email, "password": password}
    assert http.post(f"{_ROOT}/auth/register", json=payload).status_code == 201
    result = http.post(f"{_ROOT}/auth/login", json=payload)
    assert result.status_code == 200
    return {"Authorization": f"Bearer {result.json()['access_token']}"}, email, password


def _chart(http: httpx.Client, headers: dict[str, str], certainty: str) -> tuple[str, str]:
    response = http.post(
        f"{_ROOT}/profiles",
        headers=headers,
        json={
            "label": f"16.6 Disposable {certainty}",
            "input_calendar": "AD",
            "entered_date": "2000-01-10",
            "time_certainty": certainty,
            "time_local": "12:00" if certainty != "unknown" else None,
            "latitude": 27.7,
            "longitude": 85.3,
            "place_name": "Synthetic place",
            "timezone": "Asia/Kathmandu",
        },
    )
    assert response.status_code == 201
    profile = response.json()["id"]
    result = http.post(f"{_ROOT}/profiles/{profile}/chart", headers=headers, json={})
    assert result.status_code == 200
    return profile, result.headers["Location"].rsplit("/", 1)[-1]


def _subscribe(
    http: httpx.Client,
    headers: dict[str, str],
    *,
    body: str,
    event: str = "ingress",
    snapshot: str | None = None,
) -> str:
    response = http.post(
        f"{_ROOT}/alerts/subscribe",
        headers=headers,
        json={
            "opt_in": True,
            "event_type": event,
            "snapshot_id": snapshot,
            "bodies": [body],
        },
    )
    assert response.status_code == 201
    return str(UUID(response.json()["id"]))


def test_real_http_disconnect_holds_admission_until_native_search_returns(
    transit_runtime: Engine,
    test_settings: Settings,
    test_clock: FrozenClock,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    halfway, disconnected, release = Event(), Event(), Event()
    sample = engine_transits._Track.sample

    def gated_native_sample(track: Any, tick: int) -> Any:
        value = sample(track, tick)  # Enter and complete a real Swiss Ephemeris evaluation first.
        if not halfway.is_set():
            halfway.set()
            assert release.wait(15), "Test failed to release the native search"
        return value

    monkeypatch.setattr(engine_transits._Track, "sample", gated_native_sample)
    with _serve(transit_runtime, test_settings, test_clock, disconnected=disconnected) as http:
        headers, _, _ = _register(http, "disconnect")
        raw_http = (
            f"GET {_ROOT}/transits/upcoming?planets=mercury HTTP/1.1\r\n"
            f"Host: 127.0.0.1:{http.base_url.port}\r\nAuthorization: {headers['Authorization']}\r\n"
            "X-Observe-Disconnect: 1\r\nConnection: close\r\n\r\n"
        )
        try:
            with socket.create_connection(
                ("127.0.0.1", http.base_url.port or 80), timeout=5
            ) as wire:
                wire.sendall(raw_http.encode("ascii"))
                assert halfway.wait(8), "The genuine track search never began"
                wire.shutdown(socket.SHUT_RDWR)
            assert disconnected.wait(8), "Uvicorn did not report http.disconnect"
            busy = http.get(f"{_ROOT}/transits/positions", headers=headers)
            assert busy.status_code == 503 and busy.headers["Retry-After"] == "1"
        finally:
            release.set()

        for _ in range(20):
            recovered = http.get(f"{_ROOT}/transits/positions", headers=headers)
            if recovered.status_code == 200:
                assert len(recovered.json()["positions"]) == 9
                return
            assert recovered.status_code == 503
            Event().wait(0.15)
        pytest.fail("The transit permit remained occupied after native completion")


@pytest.mark.parametrize("revocation", ["profile", "account"])
def test_final_metadata_query_sees_committed_revocation_from_independent_pg_session(
    transit_runtime: Engine,
    test_settings: Settings,
    test_clock: FrozenClock,
    monkeypatch: pytest.MonkeyPatch,
    user_factory: Any,
    revocation: str,
) -> None:
    calculated, proceed = Event(), Event()
    recheck = routes._recheck_access
    final_pids: list[int] = []

    def block_after_native(*args: Any, **kwargs: Any) -> Any:
        result = calculate_transit_positions(*args, **kwargs)
        calculated.set()
        assert proceed.wait(15)
        return result

    def record_final_pid(db: Session, owner_id: UUID, snapshot_id: UUID | None) -> Any:
        assert proceed.is_set() and snapshot_id is not None
        pid = db.scalar(text("SELECT pg_backend_pid()"))
        assert pid is not None
        final_pids.append(pid)
        return recheck(db, owner_id, snapshot_id)

    monkeypatch.setattr(transits, "calculate_transit_positions", block_after_native)
    monkeypatch.setattr(routes, "_recheck_access", record_final_pid)
    admin_id = user_factory(
        email=f"disposable-166-admin-{revocation}@example.com", role=UserRole.ADMIN
    ).id
    with _serve(transit_runtime, test_settings, test_clock) as http:
        headers, email, _ = _register(http, revocation)
        profile, snap = _chart(http, headers, "exact")
        peer, _, _ = _register(http, "peer")
        path = f"{_ROOT}/charts/{snap}/transits"
        foreign = http.get(path, headers=peer)
        missing = http.get(
            f"{_ROOT}/charts/11111111-1111-4111-8111-111111111111/transits", headers=peer
        )
        assert (
            foreign.status_code == missing.status_code == 404 and foreign.content == missing.content
        )
        with ThreadPoolExecutor(max_workers=1) as executor, transit_runtime.connect() as conn:
            pending = executor.submit(http.get, path, headers=headers)
            try:
                assert calculated.wait(8), (
                    "Owned chart did not reach the final authorization barrier"
                )
                with Session(conn) as db, db.begin():
                    revoker_pid = db.scalar(text("SELECT pg_backend_pid()"))
                    owner_id = db.scalar(select(User.id).where(User.email == email))
                assert owner_id is not None
                with Session(conn) as db:
                    if revocation == "profile":
                        row = db.get(
                            BirthProfile, UUID(profile), with_for_update={"key_share": True}
                        )
                        assert row is not None
                        delete_profile(db, profile=row, owner_id=owner_id, clock=test_clock)
                    else:
                        deactivate_user(db, owner_id, admin_id, test_clock)
                assert not conn.in_transaction(), "Revocation did not commit before the final query"
                assert not final_pids
            finally:
                proceed.set()
            response = pending.result(timeout=15)
        assert len(final_pids) == 1 and final_pids[0] != revoker_pid
        assert response.status_code == (404 if revocation == "profile" else 401)
        assert response.headers["Cache-Control"] == "no-store" and "snapshot" not in response.json()


def _restart_worker_process(settings: Settings, clock: FrozenClock) -> None:
    env = dict(
        os.environ,
        KUNDALI_166_CLOCK=clock.now().isoformat(),
        KUNDALI_166_FIXTURE_ENCRYPTION=settings.ENCRYPTION_KEY,
        KUNDALI_166_FIXTURE_JWT=settings.JWT_SECRET,
    )
    restart = """
import os
from datetime import datetime
from app.core.clock import FrozenClock
from app.core.config import Settings
from app.db.connection import postgres_engine
from app.jobs.scheduler import generate_due_notifications
from tests.integration.test_postgresql import disposable_url
ca = os.environ['KUNDALI_DB_CA_FILE']
raw = os.environ['KUNDALI_TEST_RUNTIME_DATABASE_URL']
url = disposable_url(raw, ca, os.environ['KUNDALI_TEST_DATABASE_TARGET'])
settings = Settings(ENVIRONMENT='test', DATABASE_URL=raw, KUNDALI_DB_CA_FILE=ca,
                    ENCRYPTION_KEY=os.environ['KUNDALI_166_FIXTURE_ENCRYPTION'],
                    JWT_SECRET=os.environ['KUNDALI_166_FIXTURE_JWT'])
assert generate_due_notifications(postgres_engine(url), settings,
                                  FrozenClock(datetime.fromisoformat(os.environ['KUNDALI_166_CLOCK'])))
"""
    result = subprocess.run(
        [sys.executable, "-B", "-c", restart],
        cwd=BACKEND,
        env=env,
        capture_output=True,
        timeout=45,
        check=False,
    )
    assert result.returncode == 0, "Fresh scheduler process failed on the disposable checkpoint"


def test_native_event_delivery_restart_and_http_inbox_lifecycle(
    transit_runtime: Engine,
    test_settings: Settings,
    test_clock: FrozenClock,
    monkeypatch: pytest.MonkeyPatch,
    user_factory: Any,
) -> None:
    start = datetime(2026, 2, 1, tzinfo=UTC)
    station = find_stations(CelestialBody.MERCURY, start, start + timedelta(days=60))[0]
    moon = find_ingresses(CelestialBody.MOON, station.at_utc, station.at_utc + timedelta(days=3))[0]
    assert moon.at_utc > station.at_utc
    test_clock.set_time(station.at_utc - timedelta(milliseconds=2))
    browser = os.environ.get("KUNDALI_166_BROWSER_SCRIPT")
    if browser:
        test_settings.CORS_ALLOWED_ORIGINS = ["http://127.0.0.1:3166"]
    with _serve(transit_runtime, test_settings, test_clock, port=8166 if browser else 0) as http:
        owner, email, password = _register(http, "arrival")
        exact_id, exact = _chart(http, owner, "exact")
        _, approximate = _chart(http, owner, "approximate")
        general = _subscribe(http, owner, body="moon")
        personal = _subscribe(http, owner, body="moon", snapshot=exact)
        conditional = _subscribe(http, owner, body="moon", snapshot=approximate)
        station_sub = _subscribe(http, owner, body="mercury", event=station.event_type.value)
        deletion_owner, _, _ = _register(http, "deletion")
        deletion_profile, deletion_chart = _chart(http, deletion_owner, "exact")
        _subscribe(http, deletion_owner, body="moon", snapshot=deletion_chart)
        inbox = f"{_ROOT}/alerts/notifications"

        test_clock.set_time(station.at_utc)
        assert scheduler.generate_due_notifications(transit_runtime, test_settings, test_clock)
        assert http.get(inbox, headers=owner).json()["total"] == 0
        test_clock.set_time(station.at_utc + timedelta(seconds=1))
        assert scheduler.generate_due_notifications(transit_runtime, test_settings, test_clock)
        first = http.get(inbox, headers=owner).json()["items"]
        assert len(first) == 1 and first[0]["subscription_id"] == station_sub
        assert first[0]["event"]["event_id"] == station.event_id

        test_clock.set_time(moon.at_utc + timedelta(seconds=1))
        late, _, _ = _register(http, "late-opt-in")
        _subscribe(http, late, body="moon")
        # Include the late subscription in the scan so its effective time is checked.
        test_clock.advance(timedelta(seconds=1))
        delivered = 0

        def fail_second_moon(*args: Any, **kwargs: Any) -> Any:
            nonlocal delivered
            notification = record_transit_notification(*args, **kwargs)
            if notification is not None and kwargs["event"].event_id == moon.event_id:
                delivered += 1
                if delivered == 2:
                    raise RuntimeError("Synthetic worker interruption")
            return notification

        with monkeypatch.context() as patch:
            patch.setattr(scheduler, "record_transit_notification", fail_second_moon)
            with pytest.raises(RuntimeError, match="Synthetic worker interruption"):
                scheduler.generate_due_notifications(transit_runtime, test_settings, test_clock)
        with Session(transit_runtime) as db:
            progress = db.get(TransitSchedulerProgress, 1)
            assert progress is not None and progress.window_end == test_clock.now()
            assert (
                len(
                    db.scalars(
                        select(AlertNotification.id).where(
                            AlertNotification.event_id == moon.event_id
                        )
                    ).all()
                )
                == 1
            )

        _restart_worker_process(test_settings, test_clock)
        test_clock.advance(timedelta(minutes=1))
        _restart_worker_process(test_settings, test_clock)
        rows = http.get(inbox, headers=owner).json()["items"]
        assert len(rows) == 3 and {row["subscription_id"] for row in rows} == {
            general,
            personal,
            station_sub,
        }
        assert not any(row["subscription_id"] == conditional for row in rows)
        personal_row = next(row for row in rows if row["subscription_id"] == personal)
        reference = http.get(
            f"{_ROOT}/charts/{exact}/transits",
            headers=owner,
            params={"date": (moon.at_utc + timedelta(seconds=2)).isoformat()},
        ).json()
        assert personal_row["event"]["event_id"] == moon.event_id
        for basis, field in (("lagna", "lagna_house"), ("natal_moon", "moon_house")):
            possible = reference[basis]["possibilities"]
            assert reference[basis]["status"] == "established" and len(possible) == 1
            assert personal_row[field] == next(
                p["house"] for p in possible[0]["houses"] if p["body"] == "moon"
            )
        assert http.get(inbox, headers=late).json()["total"] == 0
        if browser:
            env = dict(
                os.environ,
                KUNDALI_166_BROWSER_MODE="disposable",
                KUNDALI_166_BROWSER_EMAIL=email,
                KUNDALI_166_BROWSER_PASSWORD=password,
            )
            subprocess.run(["node", browser], cwd=BACKEND, env=env, timeout=240, check=True)

        pages = [
            http.get(inbox, headers=owner, params={"limit": 1, "offset": i}).json()
            for i in range(3)
        ]
        assert all(page["total"] == 3 and len(page["items"]) == 1 for page in pages)
        assert len({page["items"][0]["id"] for page in pages}) == 3
        target = f"{inbox}/{personal_row['id']}"
        assert http.patch(target, headers=owner, json={"read": True}).json()["read_at"] is not None
        assert http.get(inbox, headers=owner, params={"state": "read"}).json()["total"] == 1
        assert http.patch(target, headers=owner, json={"read": False}).json()["read_at"] is None
        assert http.get(inbox, headers=owner, params={"state": "read"}).json()["total"] == 0

        assert (
            http.patch(
                f"{_ROOT}/profiles/{exact_id}", headers=owner, json={"label": "16.6 Revised"}
            ).status_code
            == 200
        )
        assert http.patch(target, headers=owner, json={"read": True}).status_code == 404
        assert http.get(inbox, headers=owner).json()["total"] == 2
        assert (
            http.delete(f"{_ROOT}/alerts/subscriptions/{general}", headers=owner).status_code == 204
        )
        assert http.get(inbox, headers=owner).json()["total"] == 1
        deletion_rows = http.get(inbox, headers=deletion_owner).json()["items"]
        assert len(deletion_rows) == 1
        assert (
            http.delete(f"{_ROOT}/profiles/{deletion_profile}", headers=deletion_owner).status_code
            == 204
        )
        assert http.get(inbox, headers=deletion_owner).json()["total"] == 0
        assert http.get(inbox, headers=owner).json()["total"] == 1

        admin = user_factory(email="disposable-166-admin-arrival@example.com", role=UserRole.ADMIN)
        login = http.post(
            f"{_ROOT}/auth/login", json={"email": admin.email, "password": "TestPassword2026!"}
        )
        assert login.status_code == 200
        admin_headers = {"Authorization": f"Bearer {login.json()['access_token']}"}
        with Session(transit_runtime) as db:
            owner_id = db.scalar(select(User.id).where(User.email == email))
        assert owner_id is not None
        assert (
            http.post(
                f"{_ROOT}/admin/users/{owner_id}/deactivate", headers=admin_headers
            ).status_code
            == 204
        )
        assert http.get(inbox, headers=owner).status_code == 401
        with Session(transit_runtime) as db:
            assert db.get(AlertNotification, UUID(first[0]["id"])) is None
            progress = db.get(TransitSchedulerProgress, 1)
            assert progress is not None and progress.window_start == test_clock.now()
            assert progress.window_end is None and progress.after_subscription_id is None
