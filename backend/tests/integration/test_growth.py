"""Synthetic V2-J contracts. Connected cases need a fresh isolated fixture."""

import os
from concurrent.futures import ThreadPoolExecutor
from datetime import UTC, datetime, timedelta
from uuid import UUID, uuid4

import pytest
from fastapi import HTTPException
from fastapi.testclient import TestClient
from sqlalchemy import make_url, text

from app.core.clock import FrozenClock
from app.core.config import Settings, get_settings
from app.db.models import Order
from app.db.models.growth import Campaign
from app.db.session import get_session_factory
from app.main import create_app
from app.services import billing, growth
from app.services.growth import enabled, savings
from app.services.payment_providers import providers


def test_money() -> None:
    assert savings(29900, "fixed", 150) == 150
    assert savings(101, "percent", 50) == 51
    for kind, value in [
        ("fixed", 0),
        ("fixed", 101),
        ("fixed", 102),
        ("percent", 100),
        ("percent", -1),
        ("bad", 5),
    ]:
        with pytest.raises(HTTPException):
            savings(101, kind, value)


def test_activation(test_settings: Settings) -> None:
    s = test_settings
    s.GROWTH_DEMO = s.BILLING_SANDBOX = s.SUBSCRIPTION_DEMO = True
    s.ESEWA_SANDBOX_KEY = str(uuid4())
    assert list(providers(s)) == ["mock"]
    for env in ["prod", "dev"]:
        s.ENVIRONMENT = env
        assert not providers(s)
        with TestClient(create_app(s)) as api:
            assert api.get("/api/v1/growth").status_code == 404


@pytest.mark.skipif(os.getenv("V2J_CONNECTED") != "yes", reason="fresh V2-J fixture only")
def test_connected() -> None:
    s = get_settings()
    url = make_url(s.DATABASE_URL)
    assert (
        url.host == "127.0.0.1" and url.database == "kundali_test_v2j" and s.ENVIRONMENT == "test"
    )
    password = os.environ["V2J_PASSWORD"]
    with get_session_factory()() as db:
        assert enabled(db, s)
        assert not db.scalar(text("select count(*) from campaigns"))
    with TestClient(
        create_app(s), base_url="http://127.0.0.1/api/v1/", client=("127.0.0.1", 50000)
    ) as api:

        def login(name: str) -> dict[str, str]:
            result = api.post(
                "auth/login", json=dict(email="demo-" + name + "@example.com", password=password)
            )
            assert result.status_code == 200
            return {"Authorization": "Bearer " + result.json()["access_token"]}

        admin, user, other, astro = map(login, ["admin", "user", "other", "astrologer"])

        def home(actor: dict[str, str]) -> dict:
            return api.get("growth", headers=actor).json()

        code = home(user)["code"]
        assert len(code) == 32 and home(other)["code"] != code

        def register(name: str) -> int:
            return api.post(
                "auth/register",
                json=dict(email="demo-" + name + "@example.com", password=password, referral=code),
            ).status_code

        assert register("user") == 400 and register("other") == 400
        assert register("friend") == 201 and register("friend") == 400
        friend = login("friend")
        assert home(friend)["attributed"] and home(user)["registered"] == 1
        assert not home(other)["attributed"] and "friend" not in str(home(user))
        assert api.get("growth/report", headers=user).status_code == 403
        now = datetime.now(UTC)
        policy = dict(
            name="Demo",
            en="Example",
            ne="नमुना",
            product="plus",
            version=1,
            code="TEST",
            starts=(now - timedelta(hours=1)).isoformat(),
            ends=(now + timedelta(days=1)).isoformat(),
            capacity=2,
            per_user=1,
            kind="percent",
            value=15,
        )

        def create(**extra: object) -> int:
            return api.post("growth/campaigns", headers=admin, json={**policy, **extra}).status_code

        assert create(product="professional") == 422
        assert create(ends=policy["starts"]) == 422
        assert create() == 200 and create() == 409

        def publish(state: str) -> None:
            campaign = next(c for c in home(admin)["campaigns"] if c["code"] == "TEST")
            assert (
                api.post(
                    "growth/campaigns/" + campaign["id"],
                    headers=admin,
                    json=dict(state=state, revision=campaign["revision"]),
                ).status_code
                == 200
            )

        def offer(actor: dict[str, str]):
            return api.post("growth/quote", headers=actor, json=dict(code="TEST"))

        publish("active")

        def applied() -> dict:
            q = offer(friend).json()
            assert q["payable"] == 25415
            return {k: q[k] for k in ("code", "revision", "policy", "payable")}

        promo = applied()

        def start(actor: dict[str, str], scenario: str = "completed"):
            return api.post(
                "billing",
                headers=actor,
                json=dict(
                    request_id=str(uuid4()), provider="mock", scenario=scenario, promotion=promo
                ),
            )

        publish("paused")
        assert offer(friend).status_code == 409
        publish("active")
        assert start(friend).status_code == 409
        promo = applied()

        def verify(key: str):
            return api.post("billing/" + key + "/verify", headers=friend, json={}).json()

        for scenario in ["failed", "cancelled"]:
            key = start(friend, scenario).json()["order"]["id"]
            assert verify(key)["state"] == scenario
            assert not home(user)["qualified"]
            assert api.get("subscription", headers=friend).json()["plan"] == "free"
        key = start(friend).json()["order"]["id"]
        with ThreadPoolExecutor(3) as pool:
            assert len({o["receipt"] for o in pool.map(verify, [key] * 3)}) == 1
        assert home(user)["qualified"] == 1 and offer(friend).status_code == 409
        with ThreadPoolExecutor(2) as pool:
            results = list(pool.map(start, [user, other]))
        assert sorted(r.status_code for r in results) == [200, 409]
        assert offer(other).status_code == 409
        # An abandoned last reservation is reusable, and delayed verification
        # cannot revive it even if the provider reports completion.
        winner = next(r for r in results if r.status_code == 200).json()["order"]
        with get_session_factory()() as db:
            row = db.get(Order, UUID(winner["id"]))
            assert row
            c = db.get(
                Campaign,
                UUID(next(x for x in home(admin)["campaigns"] if x["code"] == "TEST")["id"]),
            )
            assert c
            assert growth.available(db, c, row.account_id, row.expires_at)
            assert not growth.available(db, c, row.account_id, c.ends)
            assert growth.state(c, c.ends) == "expired"
            late = billing.verify(db, s, FrozenClock(row.expires_at), row.account_id, row.id)
            assert late.review == "late" and not billing.describe(db, late)["receipt"]
        publish("archived")
        assert verify(key)["discount"] == 4485
        assert api.post("admin/billing/" + key + "/refund-review", headers=admin).status_code == 200
        assert api.post("growth/tickets", headers=user, json={"subject": " "}).status_code == 422
        path = "growth/tickets/"
        sample = "<script>alert(1)</script>"
        ticket = api.post(
            "growth/tickets",
            headers=friend,
            json=dict(subject="Demo", category="technical", message=sample),
        ).json()["id"]
        for who in [user, other, astro]:
            assert api.get(path + ticket, headers=who).status_code in (403, 404)
            assert api.post(
                path + ticket, headers=who, json=dict(sequence=1, message="No")
            ).status_code in (403, 404)

        def update(actor: dict[str, str], seq: int, state: str | None) -> int:
            return api.post(
                path + ticket,
                headers=actor,
                json=dict(sequence=seq, state=state, message="Example"),
            ).status_code

        assert update(friend, 1, "resolved") == 422
        assert update(admin, 1, "closed") == 409
        assert update(admin, 1, "in_progress") == 200
        assert update(admin, 1, "in_progress") == 409
        assert update(admin, 2, "resolved") == 200
        assert update(friend, 3, None) == 200
        assert update(admin, 4, "resolved") == 200
        assert update(admin, 5, "closed") == 200
        assert update(friend, 6, None) == 409
        assert len(home(friend)["notices"]) == 4 and not home(user)["notices"]
        assert "Example" not in str(home(friend)["notices"])
        assert api.get(path + ticket, headers=friend).json()["entries"][0]["message"] == sample
        assert api.post(path + ticket + "/seen?sequence=6", headers=friend).is_success
        assert not home(friend)["notices"]
        metrics = api.get("growth/report", headers=admin).json()["metrics"]
        assert float(metrics.pop("seconds")) >= 0
        assert metrics == dict(
            registrations=1,
            qualified=1,
            attempts=4,
            redemptions=1,
            savings=4485,
            refund_review=1,
            refunded=0,
            tickets=1,
            resolved=1,
            outstanding=0,
        )
        export = api.get("me/export", headers=friend)
        assert export.status_code == 200
        assert len(export.json()["growth"]["support"]) == 6
        assert (
            api.request(
                "DELETE", "me", headers=friend, json=dict(password=password, confirm=True)
            ).status_code
            == 204
        )
        assert api.get(path + ticket, headers=admin).status_code == 404
        assert not home(user)["registered"]
        assert home(admin)["campaigns"][0]["redeemed"] == 1
