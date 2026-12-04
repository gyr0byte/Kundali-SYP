"""Offline transit API checks using real snapshots and Swiss Ephemeris."""

import asyncio
import gc
from datetime import datetime, timedelta
from threading import Event
from uuid import UUID, uuid4

import httpx
import pytest
from sqlalchemy import event as sqlalchemy_event

import app.calc.moon_window as moon_window
import app.services.chart_service as charts
import app.services.transit_service as transits
from app.calc.ayanamsha import CalculationError
from app.calc.ephemeris import CelestialBody, EphemerisDateRangeError
from app.calc.facts import ENGINE_VERSION
from app.calc.transits import IngressSearch, calculate_transit_positions
from app.db.models import BirthProfile, User
from tests.integration.test_charts_api import _auth_headers, _create_profile

POSITIONS = "/api/v1/transits/positions"
UPCOMING = "/api/v1/transits/upcoming"


@pytest.fixture
def headers(client, user_factory):
    user = user_factory(email="transit-owner@example.com")
    return _auth_headers(client, user.email)


def _snapshot(client, headers, *, settings=None, **fields):
    profile = _create_profile(client, headers, **fields)
    result = client.post(f"/api/v1/profiles/{profile['id']}/chart", json=settings, headers=headers)
    assert result.status_code == 200
    return UUID(profile["id"]), result.headers["location"] + "/transits", result.json()


def _assert_no_store(response, status):
    assert response.status_code == status, response.text
    assert response.headers["Cache-Control"] == "no-store"


def test_positions_match_native_calculation_at_default_and_explicit_instant(
    client, headers, test_clock, db_session, monkeypatch
):
    def transaction_free(*args, **kwargs):
        assert not db_session.in_transaction()
        return calculate_transit_positions(*args, **kwargs)

    monkeypatch.setattr(transits, "calculate_transit_positions", transaction_free)
    response = client.get(POSITIONS, headers=headers)
    _assert_no_store(response, 200)
    data = response.json()
    offset = client.get(POSITIONS, params={"date": "2026-01-01T17:45:00+05:45"}, headers=headers)
    assert offset.content == response.content
    direct = calculate_transit_positions(test_clock.now())
    assert datetime.fromisoformat(data["at_utc"]) == test_clock.now()
    assert data["julian_day"] == direct.julian_day
    assert data["settings"] == {"ayanamsha": "lahiri", "node_type": "mean"}
    assert data["engine_version"] == ENGINE_VERSION
    assert data["ephemeris_source"] == direct.ephemeris_source
    assert {position["body"] for position in data["positions"]} == set(CelestialBody)
    for payload, native in zip(data["positions"], direct.positions, strict=True):
        assert payload == vars(native)
    sun = next(p for p in data["positions"] if p["body"] == "sun")
    assert 255 < sun["longitude"] < 260 and sun["motion"] == "direct" and sun["sign_index"] == 8


def test_native_ingresses_and_empty_track_provenance(client, headers, test_clock):
    response = client.get(UPCOMING, params={"planets": "Moon, Saturn, MOON"}, headers=headers)
    _assert_no_store(response, 200)
    result = response.json()
    assert result["method"] == "ingress-v1" and result["engine_version"] == ENGINE_VERSION
    assert set(result["ephemeris_sources"]) == {"moon", "saturn"}
    assert set(result["ephemeris_sources"].values()) <= {"swieph", "moshier"}
    start = datetime.fromisoformat(result["start_utc"])
    end = datetime.fromisoformat(result["end_utc_exclusive"])
    assert start == datetime.fromisoformat(result["evaluated_at"]) == test_clock.now()
    assert end - start == timedelta(days=30)
    events = result["events"]
    assert len(events) >= 12
    assert {event["body"] for event in events} == {"moon"}
    assert [event["at_utc"] for event in events] == sorted(event["at_utc"] for event in events)
    for event in events:
        at = datetime.fromisoformat(event["at_utc"])
        assert start <= at < end
        assert event["event_id"].startswith("ingress-v1:moon:")
        assert event["ephemeris_source"] == result["ephemeris_sources"]["moon"]
        assert event["direction"] == "direct"
        for side, sign in [(-1, "from_sign_index"), (1, "to_sign_index")]:
            instant = at + timedelta(seconds=side)
            moon = next(
                p for p in calculate_transit_positions(instant).positions if p.body == "moon"
            )
            assert moon.sign_index == event[sign]


def test_ingress_limits_apply_to_exact_span_and_unique_bodies(client, headers, monkeypatch):
    searched = []

    def search(body, start, end, **settings):
        searched.append((body, end - start, settings))
        return IngressSearch((), "moshier")

    monkeypatch.setattr(transits, "search_ingresses", search)
    default = client.get(UPCOMING, headers=headers)
    _assert_no_store(default, 200)
    assert len(searched) == 9 and {span for _, span, _ in searched} == {timedelta(days=30)}
    assert default.json()["events"] == []
    searched.clear()

    params = {
        "start": "2026-01-01T01:00:00+01:00",
        "end": "2026-04-01T00:00:00Z",
        "planets": "Ketu,Mars,mars,Saturn",
        "node_type": "true",
    }
    bounded = client.get(UPCOMING, params=params, headers=headers)
    _assert_no_store(bounded, 200)
    assert [call[0] for call in searched] == ["ketu", "mars", "saturn"]
    assert all(
        call[1] == timedelta(days=90) and call[2]["node_type"] == "true" for call in searched
    )
    searched.clear()

    fractional = params | {"planets": "moon,mars,saturn,sun", "end": "2026-03-09T12:00:00Z"}
    _assert_no_store(client.get(UPCOMING, params=fractional, headers=headers), 200)
    assert len(searched) == 4 and all(call[1] == timedelta(days=67.5) for call in searched)
    searched.clear()

    for overrides, detail in [
        ({"end": "2026-04-01T00:00:00.000001Z"}, "90 days"),
        ({"planets": "moon,mars,saturn,sun"}, "270 body-days"),
        (fractional | {"end": "2026-03-09T12:00:00.000001Z"}, "270 body-days"),
        ({"planets": "mercury", "end": "2025-12-31T00:00:00Z"}, "more than zero"),
        ({"end": "2026-01-01T02:00:00+02:00"}, "more than zero"),
        ({"start": "9999-12-31T00:00:00Z", "end": None}, "datetime range"),
    ]:
        query = {key: value for key, value in (params | overrides).items() if value is not None}
        rejected = client.get(UPCOMING, params=query, headers=headers)
        _assert_no_store(rejected, 422)
        assert detail in rejected.json()["detail"]
    assert not searched


@pytest.mark.parametrize(
    ("path", "params"),
    [
        (POSITIONS, {"date": "2026-01-01"}),
        (POSITIONS, {"date": "2026-02-31T00:00:00Z"}),
        (POSITIONS, {"date": "2026-01-01T00:00:00.1234567Z"}),
        (POSITIONS, {"date": "0001-01-01T00:00:00+01:00"}),
        (POSITIONS, {"date": "2026-01-01T00:00:00+00:99"}),
        (POSITIONS, {"date": "1767268800"}),
        (POSITIONS, {"node_type": "invalid-private-input"}),
        (POSITIONS, {"ayanamsha": "unknown"}),
        (POSITIONS, [("date", "2026-01-01T00:00:00Z"), ("date", "2026-01-02T00:00:00Z")]),
        (UPCOMING, {"planets": "moon,pluto"}),
        (UPCOMING, {"planets": "moon,,saturn"}),
        (UPCOMING, {"planets": " "}),
        (UPCOMING, {"planets": "Ketu"}),
        (UPCOMING, {"planets": "moon," * 30}),
        (UPCOMING, {"start": "2026-01-01T00:00:00"}),
        (UPCOMING, {"natal_moon": "invalid-private-input"}),
        ("/api/v1/charts/invalid-private-input/transits", {}),
    ],
)
def test_strict_and_sanitized_input(client, headers, path, params, monkeypatch):
    monkeypatch.setattr(transits, "calculate_transit_positions", _unexpected_calculation)
    monkeypatch.setattr(transits, "search_ingresses", _unexpected_calculation)
    response = client.get(path, params=params, headers=headers)
    _assert_no_store(response, 422)
    assert "invalid-private-input" not in response.text


def _unexpected_calculation(*_args, **_kwargs):
    pytest.fail("Unexpected native calculation or birth profile access")


@pytest.mark.parametrize(
    ("certainty", "status"), [("exact", "established"), ("approximate", "conditional")]
)
def test_natal_overlays_use_saved_facts_and_conventions(
    client, headers, db_session, monkeypatch, certainty, status
):
    _, path, saved = _snapshot(
        client, headers, settings={"preset": "hamro_patro_compat"}, time_certainty=certainty
    )
    monkeypatch.setattr(charts, "decrypt_profile_calc_inputs", _unexpected_calculation)
    monkeypatch.setattr(charts, "compute_chart_facts", _unexpected_calculation)

    def transaction_free(*args, **kwargs):
        assert not db_session.in_transaction()
        return calculate_transit_positions(*args, **kwargs)

    monkeypatch.setattr(transits, "calculate_transit_positions", transaction_free)
    response = client.get(
        path, params={"ayanamsha": "lahiri_1940", "node_type": "true"}, headers=headers
    )
    _assert_no_store(response, 200)
    data = response.json()
    assert data["settings"] == {"ayanamsha": "lahiri_1940", "node_type": "true"}
    assert data["house_system"] == "whole_sign" and data["node_type_source"] == "snapshot"
    context = data["snapshot"]
    assert context["time_certainty"] == certainty and context["is_current_profile_revision"]
    assert context["schema_version"] == 1 and context["natal_engine_version"] == ENGINE_VERSION
    facts = {fact["id"]: fact for fact in saved["chart"]["facts"]}
    assert data["lagna_boundary_sensitive"] == ("f_lagna_sensitivity" in facts)
    for key, fact_id in [("lagna", "f_lagna"), ("natal_moon", "f_moon")]:
        assert data[key]["status"] == status
        (possibility,) = data[key]["possibilities"]
        assert possibility["reference_sign_index"] == facts[fact_id]["sign_index"]
        _assert_houses(data["positions"], possibility)
    for private_key in (
        "profile_id",
        "profile_updated_at",
        "datetime_utc_iso",
        "utc_intervals",
        "place_name",
    ):
        assert f'"{private_key}"' not in response.text
    for override in ({"ayanamsha": "lahiri"}, {"node_type": "mean"}):
        _assert_no_store(client.get(path, params=override, headers=headers), 409)
    _assert_no_store(client.get(path, params={"lagna": "0"}, headers=headers), 422)


def _assert_houses(positions, possibility):
    assert len(possibility["houses"]) == len(positions)
    signs = {position["body"]: position["sign_index"] for position in positions}
    anchor = possibility["reference_sign_index"]
    for placement in possibility["houses"]:
        assert placement["house"] == (signs[placement["body"]] - anchor) % 12 + 1


@pytest.mark.parametrize(
    ("date", "signs", "status"),
    [
        ("2000-01-05", [8], "established"),
        ("2000-01-04", [7, 8], "conditional"),
        ("2000-01-05", [], "unavailable"),
    ],
)
def test_moon_only_overlays_preserve_conservative_evidence(
    client, headers, monkeypatch, date, signs, status
):
    if not signs:
        monkeypatch.setattr(moon_window, "_enclose", lambda *_: (None, set(), set()))
    _, path, saved = _snapshot(
        client,
        headers,
        settings={"preset": "hamro_patro_compat"},
        entered_date=date,
        time_certainty="unknown",
        time_local=None,
        timezone="UTC",
    )
    assert saved["moon"]["signs"]["possible"] == signs
    monkeypatch.setattr(charts, "decrypt_profile_calc_inputs", _unexpected_calculation)
    response = client.get(path, headers=headers)
    _assert_no_store(response, 200)
    data = response.json()
    assert (
        data["snapshot"]["time_certainty"] == "unknown" and data["snapshot"]["schema_version"] == 2
    )
    assert data["snapshot"]["moon_window_method"] == saved["moon"]["method"]
    assert data["snapshot"]["natal_engine_version"] is None
    assert data["node_type_source"] == "transit_default"
    assert data["settings"] == {"ayanamsha": "lahiri_1940", "node_type": "mean"}
    assert data["lagna_boundary_sensitive"] is None
    assert data["lagna"] == {"status": "unavailable", "possibilities": []}
    assert data["natal_moon"]["status"] == status
    assert [entry["reference_sign_index"] for entry in data["natal_moon"]["possibilities"]] == signs
    for possibility in data["natal_moon"]["possibilities"]:
        _assert_houses(data["positions"], possibility)
    _assert_no_store(client.get(path, params={"node_type": "true"}, headers=headers), 409)
    _assert_no_store(client.get(path, params={"ayanamsha": "lahiri"}, headers=headers), 409)


def test_foreign_missing_unauthenticated_and_inactive_cannot_compute(
    client, headers, user_factory, db_session, monkeypatch
):
    _, path, _ = _snapshot(client, headers)
    other = user_factory(email="transit-admin@example.com", role="admin")
    other_headers = _auth_headers(client, other.email)
    monkeypatch.setattr(charts, "decrypt_text", _unexpected_calculation)
    monkeypatch.setattr(transits, "calculate_transit_positions", _unexpected_calculation)
    monkeypatch.setattr(transits, "search_ingresses", _unexpected_calculation)
    foreign = client.get(path, headers=other_headers)
    missing = client.get(f"/api/v1/charts/{uuid4()}/transits", headers=headers)
    _assert_no_store(foreign, 404)
    _assert_no_store(missing, 404)
    assert foreign.json() == missing.json() == {"detail": "Item not found"}
    other.is_active = False
    db_session.commit()
    for endpoint in (POSITIONS, UPCOMING, path):
        _assert_no_store(client.get(endpoint), 401)
        _assert_no_store(client.get(endpoint, headers=other_headers), 401)


@pytest.mark.parametrize(
    ("change", "status"), [("edit", 200), ("delete", 404), ("deactivate", 401)]
)
def test_overlay_rechecks_snapshot_and_account_after_calculation(
    client, headers, db_session, monkeypatch, change, status
):
    profile_id, path, _ = _snapshot(client, headers)
    initial = client.get(path, headers=headers).json()
    final_statements = []

    def record_recheck(orm_execute_state):
        final_statements.append(str(orm_execute_state.statement))

    def change_after_calculation(*args, **kwargs):
        assert not db_session.in_transaction()
        result = calculate_transit_positions(*args, **kwargs)
        with db_session.begin():
            profile = db_session.get_one(BirthProfile, profile_id)
            if change == "edit":
                profile.revision += 1
            elif change == "delete":
                db_session.delete(profile)
            else:
                db_session.get_one(User, profile.owner_id).is_active = False
        sqlalchemy_event.listen(db_session, "do_orm_execute", record_recheck)
        return result

    monkeypatch.setattr(transits, "calculate_transit_positions", change_after_calculation)
    response = client.get(path, headers=headers)
    _assert_no_store(response, status)
    (recheck,) = final_statements
    assert "users.is_active" in recheck and "chart_snapshots.profile_revision" in recheck
    assert "payload_enc" not in recheck and "FOR UPDATE" not in recheck.upper()
    if change == "edit":
        initial["snapshot"]["is_current_profile_revision"] = False
        assert response.json() == initial


@pytest.mark.parametrize(
    ("failure", "status"), [(CalculationError, 500), (EphemerisDateRangeError, 422)]
)
def test_ephemeris_failure_is_redacted_and_releases_capacity(
    client, headers, monkeypatch, caplog, failure, status
):
    def fail(*_args, **_kwargs):
        raise failure("internal-ephemeris-details")

    with monkeypatch.context() as patch:
        patch.setattr(transits, "search_ingresses", fail)
        response = client.get(UPCOMING, headers=headers)
        _assert_no_store(response, status)
    assert "internal-ephemeris-details" not in response.text + caplog.text
    _assert_no_store(client.get(POSITIONS, headers=headers), 200)


def test_rate_limits_apply_per_account_and_keep_separate_budgets(
    client, headers, user_factory, monkeypatch, test_clock
):
    second = user_factory(email="transit-second@example.com")
    second_headers = _auth_headers(client, second.email)
    monkeypatch.setattr(transits, "search_ingresses", lambda *_, **__: IngressSearch((), "swieph"))
    for _ in range(6):
        _assert_no_store(client.get(UPCOMING, headers=headers), 200)
    over = client.get(UPCOMING, headers=headers)
    _assert_no_store(over, 429)
    assert over.headers["Retry-After"] == "60"
    _assert_no_store(client.get(UPCOMING, headers=second_headers), 200)

    _, path, _ = _snapshot(client, headers)
    for _ in range(30):
        _assert_no_store(client.get(POSITIONS, headers=headers), 200)
    _assert_no_store(client.get(path, headers=headers), 429)
    test_clock.advance(timedelta(seconds=60))
    _assert_no_store(client.get(UPCOMING, headers=headers), 200)
    _assert_no_store(client.get(path, headers=headers), 200)


@pytest.mark.parametrize("worker_fails", [False, True])
def test_cancelled_http_request_keeps_capacity_until_native_work_ends(
    client, headers, user_factory, monkeypatch, worker_fails
):
    other = user_factory(email="overlapping-transit@example.com")
    other_headers = _auth_headers(client, other.email)
    entered, finish = Event(), Event()
    submissions = []
    submit = transits._transit_executor.submit

    def block(*_args, **_kwargs):
        entered.set()
        assert finish.wait(timeout=10)
        if worker_fails:
            raise CalculationError("private-native-failure-after-cancellation")
        return IngressSearch((), "swieph")

    def record_submit(operation):
        submitted = submit(operation)
        submissions.append(submitted)
        return submitted

    monkeypatch.setattr(transits, "search_ingresses", block)
    monkeypatch.setattr(transits._transit_executor, "submit", record_submit)

    async def check():
        loop_errors = []
        asyncio.get_running_loop().set_exception_handler(
            lambda _loop, error: loop_errors.append(error)
        )
        async with httpx.AsyncClient(
            transport=httpx.ASGITransport(app=client.app), base_url="http://offline.test"
        ) as http:
            pending = asyncio.create_task(
                http.get(UPCOMING, params={"planets": "moon"}, headers=headers)
            )
            try:
                assert await asyncio.to_thread(entered.wait, 5)
                pending.cancel()
                with pytest.raises(asyncio.CancelledError):
                    await pending
                overloaded = await asyncio.wait_for(http.get(POSITIONS, headers=other_headers), 5)
                _assert_no_store(overloaded, 503)
                assert overloaded.headers["Retry-After"] == "1"
                assert len(submissions) == 1
            finally:
                finish.set()
                if not pending.done():
                    pending.cancel()
                if submissions:
                    # The marker runs after the calculation and its callbacks.
                    await asyncio.wait_for(asyncio.wrap_future(submit(lambda: None)), 5)
            _assert_no_store(await http.get(POSITIONS, headers=other_headers), 200)
            gc.collect()
            await asyncio.sleep(0)
            assert loop_errors == []

    asyncio.run(check())
