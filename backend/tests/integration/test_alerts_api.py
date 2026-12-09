"""Offline transit alert API, deterministic matching, and privacy lifecycle."""

from dataclasses import replace
from datetime import datetime, timedelta
from uuid import UUID, uuid4

import pytest
from sqlalchemy import func, select, update
from sqlalchemy.exc import IntegrityError

from app.calc.ayanamsha import AyanamshaMode
from app.calc.ephemeris import CelestialBody, NodeType
from app.calc.transits import IngressDirection, IngressEvent, ingress_event_id
from app.core.permissions import UserRole
from app.db.models import (
    AlertNotification,
    AlertSubscription,
    AuditLog,
    ChartSnapshot,
    EmailOutbox,
    TransitEvent,
)
from app.services.alert_service import record_transit_notification
from app.services.chart_service import get_chart_snapshot
from app.services.transit_service import event_overlays, natal_transit_references
from tests.integration.test_charts_api import _auth_headers
from tests.integration.test_transits_api import _assert_no_store, _snapshot

ALERTS = "/api/v1/alerts"
SUBSCRIPTIONS = ALERTS + "/subscriptions"
INBOX = ALERTS + "/notifications"
CONSENT = {"opt_in": True, "bodies": ["saturn", "moon"]}


def sample_ingress(
    at: datetime,
    *,
    body: CelestialBody = CelestialBody.SATURN,
    ayanamsha: AyanamshaMode = AyanamshaMode.LAHIRI,
    node_type: NodeType = NodeType.MEAN,
) -> IngressEvent:
    direction = IngressDirection.RETROGRADE
    return IngressEvent(
        ingress_event_id(body, ayanamsha, node_type, 0, direction, at),
        body,
        at,
        0,
        0,
        11,
        direction,
        ayanamsha,
        node_type,
        "swieph",
    )


@pytest.fixture
def owner(client, user_factory):
    user = user_factory(email="alert-owner@example.com")
    return user.id, _auth_headers(client, user.email)


def _subscribe(client, headers, **overrides):
    response = client.post(ALERTS + "/subscribe", headers=headers, json=CONSENT | overrides)
    _assert_no_store(response, 201)
    return UUID(response.json()["id"])


def _saved_snapshot(client, headers, **fields):
    profile_id, path, _ = _snapshot(client, headers, **fields)
    return profile_id, path.split("/")[-2]


def _record(db, owner_id, sub_id, event, clock, settings):
    notification = record_transit_notification(
        db,
        owner_id=owner_id,
        subscription_id=sub_id,
        event=event,
        now=clock.now(),
        settings=settings,
    )
    db.commit()
    return notification


def test_consent_validation_and_owner_visibility(client, owner, user_factory):
    _, headers = owner
    other = _auth_headers(client, user_factory(email="alert-other@example.com").email)
    _, snapshot_id = _saved_snapshot(client, headers)
    _assert_no_store(client.get(INBOX), 401)
    for body in (
        {"bodies": ["saturn"]},
        CONSENT | {"opt_in": False},
        CONSENT | {"opt_in": 1},
        CONSENT | {"bodies": ["moon", "moon"]},
        CONSENT | {"bodies": []},
        CONSENT | {"bodies": ["private-submitted-value"]},
        CONSENT | {"event_type": "station_unknown"},
        CONSENT | {"natal_facts": "private-submitted-value"},
    ):
        denied = client.post(ALERTS + "/subscribe", headers=headers, json=body)
        _assert_no_store(denied, 422)
        assert "private-submitted-value" not in denied.text
    assert client.get(SUBSCRIPTIONS, headers=headers).json()["items"] == []

    foreign = client.post(
        ALERTS + "/subscribe",
        headers=other,
        json=CONSENT | {"snapshot_id": snapshot_id},
    )
    missing = client.post(
        ALERTS + "/subscribe", headers=other, json=CONSENT | {"snapshot_id": str(uuid4())}
    )
    _assert_no_store(foreign, 404)
    assert foreign.content == missing.content
    sub_id = _subscribe(client, headers)
    _subscribe(client, headers, snapshot_id=snapshot_id)
    _assert_no_store(client.post(ALERTS + "/subscribe", headers=headers, json=CONSENT), 409)
    assert client.get(SUBSCRIPTIONS, headers=other).json()["total"] == 0
    page = client.get(SUBSCRIPTIONS, headers=headers, params={"limit": 1, "offset": 1})
    _assert_no_store(page, 200)
    assert page.json()["total"] == 2 and len(page.json()["items"]) == 1
    for params in ({"limit": 101}, {"unknown": 1}, [("limit", 1), ("limit", 2)]):
        _assert_no_store(client.get(SUBSCRIPTIONS, headers=headers, params=params), 422)
    for action in (client.patch, client.delete):
        params = {"json": {"enabled": False}} if action == client.patch else {}
        foreign = action(f"{SUBSCRIPTIONS}/{sub_id}", headers=other, **params)
        missing = action(f"{SUBSCRIPTIONS}/{uuid4()}", headers=other, **params)
        _assert_no_store(foreign, 404)
        assert foreign.content == missing.content
    for body in ({}, {"enabled": None}, {"enabled": "true"}, {"snapshot_id": None}):
        _assert_no_store(client.patch(f"{SUBSCRIPTIONS}/{sub_id}", headers=headers, json=body), 422)


def test_inbox_read_state_preferences_dedup_and_withdrawal(
    client, owner, user_factory, db_session, test_clock, test_settings
):
    owner_id, headers = owner
    other = _auth_headers(client, user_factory(email="inbox-other@example.com").email)
    sub_id = _subscribe(client, headers)
    at = test_clock.now() + timedelta(days=1)
    saturn = sample_ingress(at)
    moon = sample_ingress(at, body=CelestialBody.MOON)
    pre_consent = sample_ingress(test_clock.now() - timedelta(seconds=1))
    assert _record(db_session, owner_id, sub_id, pre_consent, test_clock, test_settings) is None
    notification_id = _record(db_session, owner_id, sub_id, saturn, test_clock, test_settings)
    assert notification_id is not None
    assert _record(db_session, owner_id, sub_id, saturn, test_clock, test_settings) is None
    assert _record(db_session, owner_id, sub_id, moon, test_clock, test_settings) is not None
    path = f"{INBOX}/{notification_id}"
    foreign = client.patch(path, headers=other, json={"read": True})
    missing = client.patch(f"{INBOX}/{uuid4()}", headers=other, json={"read": True})
    _assert_no_store(foreign, 404)
    assert foreign.content == missing.content
    _assert_no_store(client.patch(path, headers=headers, json={"read": 1}), 422)
    read = client.patch(path, headers=headers, json={"read": True})
    _assert_no_store(read, 200)
    assert read.json()["read_at"] is not None
    assert read.json()["lagna_house"] is None and read.json()["moon_house"] is None
    assert client.patch(path, headers=headers, json={"read": True}).content == read.content
    assert client.get(INBOX, headers=headers, params={"state": "read"}).json()["total"] == 1
    assert client.patch(path, headers=headers, json={"read": False}).json()["read_at"] is None
    page = client.get(INBOX, headers=headers, params={"state": "unread", "limit": 1})
    assert page.json()["total"] == 2 and len(page.json()["items"]) == 1

    sub_path = f"{SUBSCRIPTIONS}/{sub_id}"
    _assert_no_store(client.patch(sub_path, headers=headers, json={"bodies": ["saturn"]}), 200)
    assert [row["event"]["body"] for row in client.get(INBOX, headers=headers).json()["items"]] == [
        "saturn"
    ]
    assert _record(db_session, owner_id, sub_id, moon, test_clock, test_settings) is None
    _assert_no_store(client.patch(sub_path, headers=headers, json={"enabled": False}), 200)
    assert _record(db_session, owner_id, sub_id, saturn, test_clock, test_settings) is None
    assert db_session.scalar(select(func.count()).select_from(AlertNotification)) == 0
    _assert_no_store(client.patch(sub_path, headers=headers, json={"enabled": True}), 200)
    assert _record(db_session, owner_id, sub_id, saturn, test_clock, test_settings) is not None
    _assert_no_store(client.delete(sub_path, headers=headers), 204)
    assert db_session.scalar(select(func.count()).select_from(AlertNotification)) == 0
    assert db_session.scalar(select(func.count()).select_from(TransitEvent)) == 2
    audit = db_session.scalars(select(AuditLog).where(AuditLog.action.like("alert:%"))).all()
    assert [entry.action for entry in audit].count("alert:withdraw") == 1
    assert all(not entry.event_metadata for entry in audit)


@pytest.mark.parametrize(
    ("certainty", "date", "expected_lagna", "expected_moons"),
    [
        ("exact", "2000-01-05", "established", 1),
        ("approximate", "2000-01-05", "conditional", 1),
        ("unknown", "2000-01-05", "unavailable", 1),
        ("unknown", "2000-01-04", "unavailable", 2),
    ],
)
def test_saved_reference_matching_uses_destination_and_preserves_uncertainty(
    client,
    owner,
    db_session,
    test_clock,
    test_settings,
    certainty,
    date,
    expected_lagna,
    expected_moons,
):
    owner_id, headers = owner
    _, saved_id = _saved_snapshot(
        client,
        headers,
        settings={"preset": "hamro_patro_compat"},
        time_certainty=certainty,
        time_local=None if certainty == "unknown" else "12:00",
        timezone="UTC",
        entered_date=date,
    )
    snapshot_id = UUID(saved_id)
    sub_id = _subscribe(client, headers, snapshot_id=saved_id)
    snapshot = get_chart_snapshot(
        db_session, snapshot_id, owner_id=owner_id, app_settings=test_settings
    )
    assert snapshot is not None
    refs = natal_transit_references(snapshot)
    at = test_clock.now() + timedelta(days=1)
    event = sample_ingress(at, ayanamsha=refs.settings.ayanamsha, node_type=refs.settings.node_type)
    lagna, moon = event_overlays(event, refs)
    assert lagna.status == expected_lagna
    assert len(moon.possibilities) == expected_moons
    assert [p.reference_sign_index for p in moon.possibilities] == list(refs.moon_signs)
    for overlay in (lagna, moon):
        assert all(
            p.houses[0].house == (11 - p.reference_sign_index) % 12 + 1
            for p in overlay.possibilities
        )
    assert (
        _record(db_session, owner_id, sub_id, sample_ingress(at), test_clock, test_settings) is None
    )
    notification_id = _record(db_session, owner_id, sub_id, event, test_clock, test_settings)
    if moon.status == "established":
        assert notification_id is not None
        row = db_session.get(AlertNotification, notification_id)
        assert row is not None
        assert row.moon_house == moon.possibilities[0].houses[0].house
        assert row.lagna_house == (
            lagna.possibilities[0].houses[0].house if lagna.possibilities else None
        )
    else:
        assert notification_id is None


@pytest.mark.parametrize("action", ["edit", "delete", "corrupt", "deactivate"])
def test_profile_and_account_lifecycle_clears_inbox(
    client, owner, user_factory, db_session, test_clock, test_settings, action
):
    owner_id, headers = owner
    profile_id, snapshot_id = _saved_snapshot(client, headers)
    sub_id = _subscribe(client, headers, snapshot_id=snapshot_id)
    event = sample_ingress(test_clock.now() + timedelta(days=1))
    test_settings.TRANSIT_EMAIL_ENABLED = True
    test_clock.set_time(event.at_utc)
    response = client.patch(
        f"{SUBSCRIPTIONS}/{sub_id}", headers=headers, json={"email_enabled": True}
    )
    assert response.status_code == 200
    assert _record(db_session, owner_id, sub_id, event, test_clock, test_settings) is not None
    assert db_session.scalar(select(func.count()).select_from(EmailOutbox)) == 1
    path = f"/api/v1/profiles/{profile_id}"
    if action == "edit":
        assert (
            client.patch(path, headers=headers, json={"label": "Changed fixture"}).status_code
            == 200
        )
        response = client.post(
            ALERTS + "/subscribe",
            headers=headers,
            json=CONSENT | {"snapshot_id": snapshot_id},
        )
        _assert_no_store(response, 409)
        snapshot = client.post(path + "/chart", headers=headers)
        assert snapshot.status_code == 200
        _subscribe(client, headers, snapshot_id=snapshot.headers["location"].split("/")[-1])
    elif action == "delete":
        assert client.delete(path, headers=headers).status_code == 204
    elif action == "corrupt":
        db_session.execute(
            update(ChartSnapshot)
            .where(ChartSnapshot.id == UUID(snapshot_id))
            .values(payload_enc=b"invalid fixture")
        )
        db_session.commit()
    else:
        admin = user_factory(email="alert-admin@example.com", role=UserRole.ADMIN)
        admin_headers = _auth_headers(client, admin.email)
        admin_path = f"/api/v1/admin/users/{owner_id}"
        assert client.post(admin_path + "/deactivate", headers=admin_headers).status_code == 204
        _assert_no_store(client.get(INBOX, headers=headers), 401)
        assert _record(db_session, owner_id, sub_id, event, test_clock, test_settings) is None
        assert client.post(admin_path + "/reactivate", headers=admin_headers).status_code == 204
        headers = _auth_headers(client, "alert-owner@example.com")
    assert _record(db_session, owner_id, sub_id, event, test_clock, test_settings) is None
    assert client.get(INBOX, headers=headers).json()["total"] == 0
    assert db_session.scalar(select(func.count()).select_from(AlertNotification)) == 0
    assert db_session.scalar(select(func.count()).select_from(EmailOutbox)) == 0
    subscription = db_session.get(AlertSubscription, sub_id)
    if action in {"edit", "delete"}:
        assert subscription is None
    else:
        assert subscription is not None and not subscription.enabled
        assert subscription.email_effective_at is None


def test_sqlite_schema_rejects_direct_duplicate_and_invalid_evidence(
    client, owner, db_session, test_clock, test_settings
):
    owner_id, headers = owner
    sub_id = _subscribe(client, headers)
    event = sample_ingress(test_clock.now() + timedelta(days=1))
    assert _record(db_session, owner_id, sub_id, event, test_clock, test_settings) is not None
    for values in ({}, {"lagna_house": 13, "event_id": "absent"}):
        fields = {
            "subscription_id": sub_id,
            "event_id": event.event_id,
            "created_at": test_clock.now(),
        } | values
        with pytest.raises(IntegrityError), db_session.begin_nested():
            db_session.add(AlertNotification(**fields))
            db_session.flush()
    invalid = replace(event, event_id="bad-id")
    with pytest.raises(ValueError, match="Invalid ingress identity"):
        _record(db_session, owner_id, sub_id, invalid, test_clock, test_settings)
