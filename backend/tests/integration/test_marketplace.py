"""Opt-in against an empty, explicitly authorized V2-H loopback fixture only."""

import os
from concurrent.futures import ThreadPoolExecutor
from datetime import timedelta
from typing import Any
from uuid import uuid4

import pytest
from fastapi.testclient import TestClient
from pydantic import ValidationError
from sqlalchemy import make_url

from app.api.v1.marketplace import Booking, Profile, Service, Slot
from app.core.clock import FrozenClock
from app.core.config import Settings, get_settings
from app.core.dependencies import get_clock
from app.core.permissions import UserRole
from app.core.security import hash_password
from app.db.models import AstrologerProfile, AstrologerStatus, User
from app.db.session import get_session_factory
from app.main import create_app
from tests.integration.test_privacy_export import profile


def test_production_disabled(test_settings: Settings) -> None:
    test_settings.MARKETPLACE_DEMO = True
    for env in ("prod", "dev"):
        test_settings.ENVIRONMENT = env
        with TestClient(create_app(test_settings)) as client:
            assert client.get("/api/v1/marketplace").status_code == 404


def test_input_boundaries() -> None:
    with pytest.raises(ValidationError):
        Booking(slot=uuid4(), revision=uuid4(), request_id=uuid4(), client=uuid4())  # type: ignore[call-arg]
    with pytest.raises(ValidationError):
        Profile.model_validate(
            dict(name="Guaranteed", bio="wealth", languages="both", revision=None)
        )
    with pytest.raises(ValidationError):
        Slot.model_validate(dict(service=uuid4(), revision=uuid4(), starts="2026-01-01T12:00"))
    for mins, price in [(0, 1), (181, 1), (20, -1), (20, 1.5)]:
        with pytest.raises(ValidationError):
            Service.model_validate(
                dict(
                    id=None,
                    revision=uuid4(),
                    topic="milan",
                    minutes=mins,
                    paisa=price,
                    enabled=True,
                )
            )


@pytest.mark.skipif(os.getenv("V2H_CONNECTED") != "yes", reason="isolated V2-H fixture only")
def test_connected() -> None:
    settings = get_settings()
    url = make_url(settings.DATABASE_URL)
    assert settings.ENVIRONMENT == "test" and settings.MARKETPLACE_DEMO
    assert url.host == "127.0.0.1" and url.database == "kundali_test_v2h"
    clock = FrozenClock()
    app = create_app(settings)
    app.dependency_overrides[get_clock] = lambda: clock
    with TestClient(app, base_url="http://127.0.0.1", client=("127.0.0.1", 50000)) as api:
        exercise(api, clock)


def exercise(api: TestClient, clock: FrozenClock) -> None:
    password = os.environ["V2H_PASSWORD"]
    accounts = {}
    headers = {}
    hashed = hash_password(password)
    for name in ("admin", "pro", "second", "pending", "one", "two"):
        role = (
            UserRole.ADMIN
            if name == "admin"
            else UserRole.ASTROLOGER
            if name in ("pro", "second", "pending")
            else UserRole.USER
        )
        email = f"{uuid4()}@example.com"
        with get_session_factory()() as db:
            user = User(email=email, role=role, password_hash=hashed)
            db.add(user)
            db.flush()
            if role == UserRole.ASTROLOGER:
                db.add(
                    AstrologerProfile(
                        user_id=user.id,
                        display_name="Synthetic",
                        credentials="Fixture only",
                        tradition="Synthetic",
                        status=AstrologerStatus.PENDING
                        if name == "pending"
                        else AstrologerStatus.APPROVED,
                    )
                )
            accounts[name] = str(user.id)
            db.commit()
        token = api.post("/api/v1/auth/login", json=dict(email=email, password=password)).json()
        headers[name] = {"Authorization": "Bearer " + token["access_token"]}
    path = "/api/v1/marketplace"

    def call(who: str, route: str = "", body: Any = None, status: int = 200) -> Any:
        response = api.request(
            "POST" if body is not None else "GET", path + route, headers=headers[who], json=body
        )
        assert response.status_code == status, (who, route, response.status_code)
        assert response.headers["cache-control"] == "no-store"
        return response.json()

    def listing() -> Any:
        return call("pro")["listings"][0]

    def review(action: str) -> None:
        call(
            "pro" if action == "pending" else "admin",
            "/review",
            dict(practitioner=accounts["pro"], revision=listing()["revision"], action=action),
        )

    def slot(hours: int, idx: int = 0, status: int = 200) -> None:
        row = listing()
        call(
            "pro",
            "/slots",
            dict(
                service=row["services"][idx]["id"],
                revision=row["revision"],
                starts=(clock.now() + timedelta(hours=hours)).isoformat(),
            ),
            status,
        )

    def request(snapshot: str | None = None) -> dict[str, Any]:
        row = listing()
        return dict(
            slot=row["slots"][0]["id"],
            revision=row["revision"],
            request_id=str(uuid4()),
            snapshot=snapshot,
        )

    def action(who: str, key: str, value: str, status: int = 200) -> None:
        call(who, "/appointments/" + key, dict(action=value), status)

    def view(who: str, key: str, status: int = 404) -> Any:
        return call(who, "/appointments/" + key + "/evidence", status=status)

    call("pending", status=403)
    taken = {r["name"] for r in call("admin")["listings"]}
    alias = next(n for n in ("Indu", "Arun", "Nisha", "Ravi", "Usha", "Asha") if n not in taken)
    call("pro", "/profile", dict(name=alias, bio="intro", languages="both", revision=None))
    assert not any(r["name"] == alias for r in call("one")["listings"])
    for topic in ("kundali", "milan"):
        call(
            "pro",
            "/service",
            dict(
                id=None,
                revision=listing()["revision"],
                topic=topic,
                minutes=30,
                paisa=62550,
                enabled=True,
            ),
        )
    review("pending")
    review("rejected")
    review("pending")
    review("approved")
    stale = listing()["revision"]
    review("unpublished")
    assert not any(r["name"] == alias for r in call("one")["listings"])
    call(
        "pro",
        "/slots",
        dict(
            service=listing()["services"][0]["id"],
            revision=stale,
            starts=(clock.now() + timedelta(hours=6)).isoformat(),
        ),
        409,
    )
    review("pending")
    review("approved")
    slot(-1, status=409)
    slot(2200, status=409)
    slot(3)
    slot(3, 1, 409)
    withdrawn = request()
    call("pro", "/slots/" + withdrawn["slot"] + "/withdraw", {})
    call("one", "/appointments", withdrawn, 409)
    slot(4)
    payload = request()

    def compete(who: str) -> Any:
        return api.post(path + "/appointments", headers=headers[who], json=payload)

    with ThreadPoolExecutor(2) as pool:
        responses = list(pool.map(compete, ("one", "two")))
    codes = [r.status_code for r in responses]
    assert sorted(codes) == [200, 409]
    winner, loser = ("one", "two") if codes[0] == 200 else ("two", "one")
    key = responses[codes.index(200)].json()["id"]
    assert call(winner, "/appointments", payload)["id"] == key
    assert len(call(winner)["notices"]) == len(call("pro")["notices"]) == 1
    assert not call(loser)["notices"]
    view("pro", key)
    call("pro", "/slots/" + payload["slot"] + "/withdraw", {}, 409)
    action("second", key, "confirmed", 404)
    action(loser, key, "cancelled", 404)
    action("pro", key, "declined")
    pid = profile(api, headers["one"], "Synthetic")
    chart = api.post(f"/api/v1/profiles/{pid}/chart", headers=headers["one"], json={})
    assert chart.status_code == 200
    snap = call("one")["charts"][0]["id"]
    call("two", "/appointments", request(snap), 404)
    call("one", "/appointments", request(str(uuid4())), 404)
    key = call("one", "/appointments", request(snap))["id"]
    for denied in ("second", "admin", "two"):
        view(denied, key)
    assert set(view("pro", key, 200)["placements"][0]) == {"planet", "sign", "house"}
    export = api.get("/api/v1/me/export", headers=headers["one"])
    assert export.status_code == 200
    assert export.json()["marketplace"]["bookings"]
    action("one", key, "revoke")
    action("one", key, "revoke")
    view("pro", key)
    action("one", key, "cancelled")
    key = call("one", "/appointments", request(snap))["id"]
    action("pro", key, "confirmed")
    action("pro", key, "confirmed")
    assert len([n for n in call("one")["notices"] if n["state"] == "confirmed"]) == 1
    action("admin", key, "completed", 404)
    action("pro", key, "completed", 409)
    row = listing()
    call(
        "pro",
        "/service",
        {
            **row["services"][0],
            "revision": row["revision"],
            "minutes": 45,
            "paisa": 99900,
            "enabled": False,
        },
    )
    booking = next(r for r in call("one")["bookings"] if r["id"] == key)
    assert (booking["minutes"], booking["paisa"]) == (30, 62550)
    clock.advance(timedelta(hours=5))
    action("pro", key, "completed")
    view("pro", key)
    review("pending")
    review("approved")
    slot(48, 1)
    key = call("one", "/appointments", request(snap))["id"]
    clock.advance(timedelta(hours=25))
    assert call("one")["notices"][0]["state"] == "expired"
    action("pro", key, "confirmed", 409)
    view("pro", key)
    key = call("one", "/appointments", request(snap))["id"]
    assert (
        api.post(
            "/api/v1/admin/users/" + accounts["one"] + "/deactivate", headers=headers["admin"]
        ).status_code
        == 204
    )
    view("pro", key)
    other = profile(api, headers["two"], "Synthetic")
    assert api.post(f"/api/v1/profiles/{other}/chart", headers=headers["two"], json={}).is_success
    second = call("two")["charts"][0]["id"]
    key = call("two", "/appointments", request(second))["id"]
    view("pro", key, 200)
    assert api.patch(
        f"/api/v1/profiles/{other}", headers=headers["two"], json={"time_local": "13:00"}
    ).is_success
    view("pro", key)
    action("two", key, "cancelled")
    call("two", "/appointments", request(second), 404)
    assert api.post(f"/api/v1/profiles/{other}/chart", headers=headers["two"], json={}).is_success
    second = call("two")["charts"][0]["id"]
    key = call("two", "/appointments", request(second))["id"]
    assert (
        api.post(
            "/api/v1/admin/astrologers/" + accounts["pro"] + "/suspend", headers=headers["admin"]
        ).status_code
        == 204
    )
    assert any(
        n["state"] == "cancelled" and n["appointment"] == key for n in call("two")["notices"]
    )
    assert any(
        b["id"] == key and b["state"] == "cancelled" and not b["shared"]
        for b in call("two")["bookings"]
    )
    assert not any(r["name"] == alias for r in call("two")["listings"])
    assert (
        api.request(
            "DELETE",
            "/api/v1/me",
            headers=headers["two"],
            json={"password": password, "confirm": True},
        ).status_code
        == 204
    )
    assert any(r["id"] == key for r in call("admin")["bookings"])
