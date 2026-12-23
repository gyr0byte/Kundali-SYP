"""Synthetic contracts, local atomicity, authorization and lifecycle."""

import base64
import json
from datetime import timedelta
from typing import Any
from uuid import uuid4

import httpx
import pytest
from fastapi import FastAPI, HTTPException
from fastapi.testclient import TestClient
from sqlalchemy import func, select
from sqlalchemy.orm import Session

from app.api.v1.billing import router
from app.core.clock import FrozenClock
from app.core.config import Settings
from app.core.permissions import UserRole
from app.db.models import Order, Period, Subscription
from app.services import billing
from app.services import payment_providers as pp
from app.services.entitlements import change, utc
from tests.integration.test_charts_api import _auth_headers


def test_esewa(monkeypatch: pytest.MonkeyPatch) -> None:
    q = pp.Quote(uuid4(), 29900)
    adapter = pp.Esewa(str(uuid4()))
    form = adapter.start(q)
    assert form.fields and form.fields["total_amount"] == "299" and form.url == pp.FORM
    fields = dict(
        transaction_uuid=str(q.order),
        product_code=pp.MERCHANT,
        total_amount="299.00",
        status="COMPLETE",
        transaction_code="TEST1",
        signed_field_names=pp.SIGNED,
    )
    fields["signature"] = adapter.signature(fields)

    def proof(**extra: str) -> str:
        return adapter.proof(q, base64.b64encode(json.dumps({**fields, **extra}).encode()).decode())

    assert proof() == "TEST1"
    for k, v in (
        ("signature", "fake"),
        ("transaction_code", "TEST2"),
        ("total_amount", "299.01"),
        ("currency", "USD"),
        ("signed_field_names", "status"),
        ("transaction_uuid", str(uuid4())),
        ("product_code", "other"),
    ):
        with pytest.raises(pp.InvalidPayment):
            proof(**{k: v})
    monkeypatch.setattr(pp, "exchange", lambda *_: {**fields, "ref_id": "TEST1"})
    with pytest.raises(pp.InvalidPayment):
        adapter.lookup(q, form.reference, "TEST2")
    assert adapter.lookup(q, form.reference, proof()).transaction == "TEST1"


def test_kpg(monkeypatch: pytest.MonkeyPatch) -> None:
    q = pp.Quote(uuid4(), 29900)
    adapter = pp.Khalti(str(uuid4()))
    response: dict[str, Any] = {"pidx": "pid", "payment_url": pp.PAY + "pid"}

    def exchange(url: str, payload: dict[str, Any], key: str) -> dict[str, Any]:
        assert url.startswith(pp.KPG)
        if "initiate" in url:
            assert payload["amount"] == 29900 and payload["purchase_order_id"] == str(q.order)
        return response

    monkeypatch.setattr(pp, "exchange", exchange)
    assert adapter.start(q).reference == "pid"
    response["payment_url"] = "https://example.org/"
    with pytest.raises(pp.InvalidPayment):
        adapter.start(q)
    response.update(total_amount=29900, transaction_id="t", refunded=False, status="Completed")
    assert adapter.lookup(q, "pid", None) == pp.Result("completed", "t")
    for k, v in (
        ("pidx", "other"),
        ("total_amount", 300),
        ("total_amount", "29900"),
        ("refunded", True),
        ("currency", "USD"),
        ("transaction_id", None),
    ):
        with pytest.raises(pp.InvalidPayment):
            monkeypatch.setattr(pp, "exchange", lambda *_: {**response, k: v})
            adapter.lookup(q, "pid", None)
    with pytest.raises(ValueError):
        pp.decode(b'{"status":"Pending","status":"Completed"}')


@pytest.fixture
def sandbox(test_settings: Settings) -> Settings:
    test_settings.SUBSCRIPTION_DEMO = True
    test_settings.BILLING_SANDBOX = True
    return test_settings


def test_renewals(
    db_session: Session, user_factory: Any, sandbox: Settings, test_clock: FrozenClock
) -> None:
    db = db_session
    owner = user_factory().id

    def pay() -> Order:
        key = uuid4()
        o, _ = billing.begin(db, sandbox, test_clock, owner, key, "mock", None)
        assert billing.begin(db, sandbox, test_clock, owner, key, "mock", None)[0].id == o.id
        sandbox.PLUS_DEMO_NPR += 1
        assert billing.verify(db, sandbox, test_clock, owner, o.id).state == "delivered"
        return billing.verify(db, sandbox, test_clock, owner, o.id)

    now = test_clock.now()
    assert pay().amount == 29900
    test_clock.advance(timedelta(days=2))
    second = pay()
    assert utc(db.get(Period, second.id).ends_at) == now + timedelta(days=60)
    test_clock.advance(timedelta(days=60))
    third = pay()
    assert utc(db.get(Period, third.id).starts_at) == test_clock.now()
    assert db.scalar(select(func.count()).select_from(Period)) == 3
    assert utc(db.get(Subscription, owner).valid_until) == now + timedelta(days=92)


@pytest.mark.parametrize(
    "case",
    [
        "failed",
        "pending",
        "cancelled",
        "expired",
        "refunded",
        "inactive",
        "grant",
        "late",
        "timeout",
        "malformed",
        "duplicate",
    ],
)
def test_non_delivery(
    case: str,
    db_session: Session,
    user_factory: Any,
    sandbox: Settings,
    test_clock: FrozenClock,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    db = db_session
    user = user_factory()
    owner = user.id
    scenario = case if case in ("failed", "pending", "cancelled", "expired", "refunded") else None
    order, _ = billing.begin(db, sandbox, test_clock, owner, uuid4(), "mock", scenario)
    with pytest.raises(HTTPException, match="Check existing"):
        billing.begin(db, sandbox, test_clock, owner, uuid4(), "mock", None)
    if case == "inactive":
        user.is_active = False
        db.commit()
    if case == "grant":
        change(db, user, owner, None, 7, test_clock.now(), administrative=True, billing=True)
    if case == "late":
        test_clock.advance(timedelta(minutes=30))
    if case in ("timeout", "malformed"):

        def broken(*args: Any) -> None:
            assert not db.in_transaction()
            if case == "timeout":
                raise httpx.ReadTimeout("offline")
            raise ValueError()

        monkeypatch.setattr(pp.Mock, "lookup", broken)
    if case == "duplicate":
        db.add(
            Order(
                account_id=owner,
                request_id=uuid4(),
                provider="mock",
                amount=29900,
                version=1,
                transaction=str(order.id),
                created_at=test_clock.now(),
                expires_at=test_clock.now() + timedelta(minutes=1),
                state="review",
            )
        )
        db.commit()
    result = billing.verify(db, sandbox, test_clock, owner, order.id)
    assert result.state == (
        scenario or ("pending" if case in ("timeout", "malformed") else "review")
    )
    assert db.get(Period, order.id) is None
    row = db.get(Subscription, owner)
    if case == "grant":
        assert row and utc(row.valid_until) == test_clock.now() + timedelta(days=7)
    else:
        assert row is None


def test_recovery(
    db_session: Session,
    user_factory: Any,
    sandbox: Settings,
    test_clock: FrozenClock,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    db = db_session
    owner = user_factory().id
    order, _ = billing.begin(db, sandbox, test_clock, owner, uuid4(), "mock", None)
    oid = order.id
    original = db.commit

    def fail() -> None:
        if any(isinstance(x, Period) for x in db.new):
            db.flush()
            raise RuntimeError("interrupted")
        original()

    with monkeypatch.context() as patch:
        patch.setattr(db, "commit", fail)
        with pytest.raises(RuntimeError, match="interrupted"):
            billing.verify(db, sandbox, test_clock, owner, oid)
    db.rollback()
    assert db.get(Period, oid) is None and db.get(Subscription, owner) is None
    assert billing.verify(db, sandbox, test_clock, owner, oid).state == "delivered"


def test_routes(client: TestClient, user_factory: Any, sandbox: Settings) -> None:
    assert isinstance(client.app, FastAPI)
    client.app.include_router(router, prefix="/api/v1")
    owner = user_factory()
    mine = _auth_headers(client, owner.email)
    other = _auth_headers(client, user_factory("other@example.com").email)
    astro = _auth_headers(client, user_factory("astro@example.com", role=UserRole.ASTROLOGER).email)
    admin = _auth_headers(client, user_factory("admin@example.com", role=UserRole.ADMIN).email)
    path = "/api/v1/billing"
    staff = "/api/v1/admin/billing"
    with TestClient(client.app, base_url="http://127.0.0.1", client=("127.0.0.1", 5040)) as local:
        body = {"request_id": str(uuid4()), "provider": "mock"}
        assert local.post(path, json={**body, "amount": 1}, headers=mine).status_code == 422
        assert local.get(path).status_code == 401
        for auth in (mine, astro):
            assert local.get(staff, headers=auth).status_code == 403
        result = local.post(path, json=body, headers=mine)
        assert result.status_code == 200
        oid = result.json()["order"]["id"]
        check = f"{path}/{oid}/verify"
        assert local.post(check, json={}, headers=other).status_code == 404
        assert local.post(check, json={"paid": True}, headers=mine).status_code == 422
        assert local.post(check, json={"pidx": "unknown"}, headers=mine).status_code == 422
        review = f"{staff}/{oid}/refund-review"
        assert local.post(review, headers=admin).status_code == 409
        assert local.post(check, json={}, headers=mine).json()["receipt"]
        assert local.get(path, headers=other).json()["orders"] == []
        assert local.post(review, headers=admin).json()["review"] == "refund_requested"
        assert local.get(staff + "?state=delivered", headers=admin).json()["total"] == 29900
        assert local.get("/api/v1/subscription", headers=mine).json()["purchased"]
        sandbox.ENVIRONMENT = "prod"
        assert not pp.providers(sandbox)
        assert local.post(path, json=body, headers=mine).status_code == 404


def test_verified_refund_is_review_only(
    db_session: Session,
    user_factory: Any,
    sandbox: Settings,
    test_clock: FrozenClock,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    db = db_session
    user = user_factory()
    owner = user.id
    order, _ = billing.begin(db, sandbox, test_clock, owner, uuid4(), "mock", None)
    oid = order.id
    billing.verify(db, sandbox, test_clock, owner, oid)
    subscription = db.get(Subscription, owner)
    assert subscription
    revision = subscription.revision
    with pytest.raises(HTTPException, match="protected"):
        change(db, user, owner, revision, None, test_clock.now(), administrative=True, billing=True)
    monkeypatch.setattr(pp.Mock, "lookup", lambda *_: pp.Result("refunded"))
    result = billing.verify(db, sandbox, test_clock, owner, oid, admin=True)
    assert result.state == "refunded" and result.review == "refund"
    db.refresh(subscription)
    assert subscription.revision == revision
    assert db.get(Period, oid)


def test_khalti_transport(
    db_session: Session,
    user_factory: Any,
    sandbox: Settings,
    test_clock: FrozenClock,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    db = db_session
    owner = user_factory().id
    sandbox.KHALTI_SANDBOX_KEY = str(uuid4())
    calls = []

    def transport(request: httpx.Request) -> httpx.Response:
        assert not db.in_transaction()
        calls.append(str(request.url))
        assert request.headers["Authorization"] == "Key " + sandbox.KHALTI_SANDBOX_KEY
        if request.url.path.endswith("initiate/"):
            return httpx.Response(200, json={"pidx": "sandbox", "payment_url": pp.PAY + "sandbox"})
        if len(calls) == 2:
            return httpx.Response(200, content=b"{")
        return httpx.Response(
            200,
            json={
                "pidx": "sandbox",
                "status": "Completed",
                "refunded": False,
                "total_amount": 29900,
                "transaction_id": "synthetic",
            },
        )

    client = httpx.Client
    monkeypatch.setattr(
        httpx, "Client", lambda **kw: client(**kw, transport=httpx.MockTransport(transport))
    )
    order, _ = billing.begin(db, sandbox, test_clock, owner, uuid4(), "khalti", None)
    oid = order.id
    with pytest.raises(HTTPException, match="Reference mismatch"):
        billing.verify(db, sandbox, test_clock, owner, oid, pidx="unknown")
    assert billing.verify(db, sandbox, test_clock, owner, oid).state == "pending"
    assert billing.verify(db, sandbox, test_clock, owner, oid).state == "delivered"
    assert calls == [pp.KPG + "initiate/", pp.KPG + "lookup/", pp.KPG + "lookup/"]


def test_esewa_signed_return_and_recheck(
    db_session: Session,
    user_factory: Any,
    sandbox: Settings,
    test_clock: FrozenClock,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    owner = user_factory().id
    sandbox.ESEWA_SANDBOX_KEY = str(uuid4())
    adapter = pp.Esewa(sandbox.ESEWA_SANDBOX_KEY)
    order, _ = billing.begin(db_session, sandbox, test_clock, owner, uuid4(), "esewa", None)
    oid = order.id
    fields = dict(
        transaction_uuid=str(oid),
        product_code=pp.MERCHANT,
        total_amount="299.00",
        status="COMPLETE",
        transaction_code="test",
        signed_field_names=pp.SIGNED,
    )
    fields["signature"] = adapter.signature(fields)
    proof = base64.b64encode(json.dumps(fields).encode()).decode()
    status = {**fields, "ref_id": "test"}
    monkeypatch.setattr(pp, "exchange", lambda *_: status)

    def verify(data: str | None = None) -> Order:
        return billing.verify(db_session, sandbox, test_clock, owner, oid, data=data)

    assert verify().state == "pending"
    with pytest.raises(HTTPException, match="Invalid proof"):
        verify("not-data")
    status["total_amount"] = "298"
    assert verify(proof).state == "pending"
    assert db_session.get(Period, oid) is None
    status["total_amount"] = "299"
    assert verify().state == "delivered"
    assert verify(proof).state == "delivered"
