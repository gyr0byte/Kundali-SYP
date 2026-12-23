"""V2-I synthetic evidence. Only run connected checks on a fresh disposable cluster."""

import os
from datetime import UTC, date, datetime, timedelta
from uuid import uuid4

import pytest
from fastapi import HTTPException
from fastapi.testclient import TestClient
from sqlalchemy import make_url, text
from sqlalchemy.orm import Session

from app.core.config import Settings, get_settings
from app.core.permissions import UserRole
from app.core.security import hash_password
from app.db.models import (
    AstrologerProfile,
    AstrologerStatus,
    Order,
    PaymentEvent,
    Period,
    Subscription,
    User,
)
from app.db.models.conversation import Conversation, ConversationTurn
from app.db.models.marketplace import appointments, listings, notices, services, slots
from app.db.session import get_session_factory
from app.main import create_app
from app.services.analytics import Business, report, window
from tests.integration.test_charts_api import _auth_headers

DAY = timedelta(days=1)


def test_disabled(test_settings: Settings) -> None:
    for environment, enabled in (("prod", True), ("dev", True), ("test", False)):
        test_settings.ENVIRONMENT = environment
        test_settings.ANALYTICS_DEMO = enabled
        with TestClient(create_app(test_settings)) as api:
            for path in ("mine", "business"):
                assert api.get("/api/v1/analytics/" + path).status_code == 404


def test_window() -> None:
    now = datetime(2026, 12, 22, 18, 15, tzinfo=UTC)
    for n in (7, 30, 90):
        span = window(now, n)
        assert span.end == date(2026, 12, 23) and span.partial
        assert span.bounds() == (now - (n - 1) * DAY, now)
    yesterday = date(2026, 12, 22)
    assert window(now, start=yesterday, end=yesterday).bounds() == (now - DAY, now)
    for args in [
        (1, None, None),
        (None, yesterday, None),
        (7, yesterday, yesterday),
        (None, yesterday - 90 * DAY, yesterday),
        (None, yesterday, yesterday + 2 * DAY),
        (None, yesterday, yesterday - DAY),
    ]:
        with pytest.raises(HTTPException):
            window(now, *args)


def seed(db: Session, now: datetime, password: str) -> None:
    assert db.scalar(
        text("""SELECT current_database()='kundali_test_v2i'
        AND inet_server_addr()=inet '127.0.0.1' AND NOT EXISTS(SELECT FROM users)""")
    )
    lo = window(now, 30).bounds()[0]
    hashed = hash_password(password)
    people = {}
    for i, name in enumerate(
        (
            "admin",
            "astrologer",
            "other",
            "user",
            "paid",
            "grant",
            "expired",
            "inactive",
            "pending",
            "deleted",
        )
    ):
        is_pro = name in ("astrologer", "other")
        role = (
            UserRole.ADMIN if name == "admin" else UserRole.ASTROLOGER if is_pro else UserRole.USER
        )
        u = User(
            id=uuid4(),
            email=f"demo-{name}@example.com",
            password_hash=hashed,
            role=role,
            is_active=name != "inactive",
            created_at=lo - DAY if i < 3 else lo + (i - 3) * DAY,
        )
        db.add(u)
        db.flush()
        people[name] = u.id
        if is_pro:
            db.add(
                AstrologerProfile(
                    user_id=u.id,
                    display_name="Synthetic",
                    credentials="Fixture",
                    tradition="Fixture",
                    status=AstrologerStatus.APPROVED,
                )
            )
        if name == "deleted":
            db.delete(u)
    db.flush()
    # Two old purchases end in-window. Only the first has a prepaid extension.
    receipt = uuid4()
    for i, state in enumerate(
        (
            "delivered",
            "delivered",
            "delivered",
            "delivered",
            "review",
            "pending",
            "failed",
            "cancelled",
            "expired",
            "refunded",
            "initiated",
        )
    ):
        owner = people[("paid", "expired", "paid", "user", "inactive")[i] if i < 5 else "user"]
        stamp = (
            [now - 32 * DAY, now - 31 * DAY, now - 4 * DAY, now - 3 * DAY][i]
            if i < 4
            else now - DAY
        )
        verified = i < 5
        order = Order(
            id=uuid4(),
            account_id=owner,
            request_id=uuid4(),
            provider=("mock", "esewa", "khalti")[i % 3],
            amount=29900,
            version=1,
            state=state,
            created_at=stamp,
            expires_at=stamp + DAY,
            verified_at=stamp if verified else None,
            transaction=str(uuid4()) if verified else None,
            review="inactive"
            if i == 4
            else "refund_requested"
            if i == 3
            else "refund"
            if i == 9
            else None,
        )
        db.add(order)
        db.flush()
        if i < 4:
            starts = now - 2 * DAY if i == 2 else stamp
            key = receipt if i == 2 else uuid4()
            db.add(
                Period(order_id=order.id, receipt=key, starts_at=starts, ends_at=starts + 30 * DAY)
            )
            if i != 0:
                db.add(
                    Subscription(
                        account_id=owner,
                        revision=key,
                        plan="plus",
                        version=1,
                        activated_at=now - 32 * DAY if i == 2 else stamp,
                        valid_until=starts + 30 * DAY,
                    )
                )
        for kind in {2: ["verified", "verified"], 3: ["refund_requested"], 9: ["refunded"]}.get(
            i, []
        ):
            db.add(PaymentEvent(order_id=order.id, at=stamp, kind=kind))
    for name, activated in (("grant", now), ("pending", now + DAY), ("inactive", now - 2 * DAY)):
        db.add(
            Subscription(
                account_id=people[name],
                revision=uuid4(),
                plan="plus",
                version=1,
                activated_at=activated,
                valid_until=now + 5 * DAY,
            )
        )
    pro = people["astrologer"]
    db.execute(
        listings.insert().values(
            practitioner=pro,
            name="Tara",
            bio="intro",
            languages="both",
            revision=uuid4(),
            photo=False,
            state="approved",
        )
    )
    service = uuid4()
    db.execute(
        services.insert().values(
            id=service, practitioner=pro, topic="career", minutes=30, paisa=50000, enabled=True
        )
    )
    for i in range(2):
        db.execute(
            slots.insert().values(
                id=uuid4(),
                practitioner=pro,
                service=service,
                starts=now + (10 + i) * DAY,
                ends=now + (10 + i) * DAY + timedelta(minutes=30),
                withdrawn=bool(i),
            )
        )
    for i, state in enumerate(
        (
            "completed",
            "confirmed",
            "requested",
            "declined",
            "cancelled",
            "requested",
            "completed",
            "declined",
        )
    ):
        who = people["other"] if i == 6 else pro
        starts = now + (i + 1) * DAY if i in (1, 2) else now - (i + 1) * DAY
        key = uuid4()
        db.execute(
            appointments.insert().values(
                id=key,
                practitioner=who,
                client=people["user"],
                name="Tara",
                topic="career" if i < 4 else "milan",
                minutes=30,
                paisa=50000,
                starts=starts,
                ends=starts + timedelta(minutes=30),
                expires=starts - DAY / 2,
                request_id=uuid4(),
                state=state,
            )
        )
        if i == 7:
            continue
        for recipient in (who, people["user"]):
            for status in ["requested", "confirmed"] if i in (0, 1, 4, 6) else ["requested"]:
                db.execute(
                    notices.insert().values(
                        recipient=recipient,
                        appointment=key,
                        state=status,
                        created=lo + (10 + i) * DAY,
                    )
                )
    cid = uuid4()
    db.add(
        Conversation(
            id=cid,
            owner_id=people["user"],
            scope="general",
            title_enc=b"opaque",
            revision=1,
            turn_count=1,
            created_at=lo,
            updated_at=lo,
            expires_at=now + DAY,
        )
    )
    db.flush()
    db.add(
        ConversationTurn(
            id=uuid4(),
            conversation_id=cid,
            request_id=uuid4(),
            position=1,
            payload_enc=b"opaque",
            created_at=lo,
        )
    )
    db.flush()


@pytest.mark.skipif(os.getenv("V2I_CONNECTED") != "yes", reason="disposable V2-I fixture only")
def test_connected() -> None:
    settings = get_settings()
    url = make_url(settings.DATABASE_URL)
    assert settings.ENVIRONMENT == "test" and settings.ANALYTICS_DEMO
    assert url.host == "127.0.0.1" and url.database == "kundali_test_v2i"
    now = datetime.now(UTC)
    password = os.environ["V2I_PASSWORD"]
    with get_session_factory()() as db:
        empty = report(db, window(now), None)
        assert isinstance(empty, Business) and not any(empty.summary.model_dump().values())
        assert empty.appointments.total == 0 and not empty.providers
        seed(db, now, password)
        span = window(now)
        data = report(db, span, None)
        assert isinstance(data, Business)
        assert data.summary.model_dump() == dict(
            registered=9,
            active=8,
            deactivated=1,
            free=5,
            plus=3,
            purchased=2,
            granted=1,
            expired_memberships=1,
            practitioners=2,
            published=1,
            services=1,
            available=1,
            registrations=6,
            activity=1,
            snapshots=0,
            turns=1,
            notifications=0,
            attempts=9,
            converted=3,
            verified=3,
            gross_paisa=89700,
            delivered=2,
            new_periods=1,
            renewals=1,
            endings=2,
            extended=1,
            open_reviews=1,
            refund_flags=1,
            refund_requests=1,
            refund_reports=1,
        )
        assert data.daily[0].registrations == 1 and data.daily[0].day == span.start
        assert sum(day.gross_paisa for day in data.daily) == 89700
        assert data.daily[-5].renewals == 1 and data.daily[-4].new_periods == 1
        assert data.appointments.model_dump() == dict(
            total=7,
            requested=1,
            confirmed=1,
            completed=2,
            declined=1,
            cancelled=1,
            expired=1,
            ever_confirmed=4,
            due=3,
            career=4,
            milan=3,
            kundali=0,
            dasha=0,
        )
        assert data.missing_dates == 1 and len(data.providers) == 3
        assert sum(p.review for p in data.providers) == 1
        assert sum(p.failed + p.pending + p.expired + p.cancelled for p in data.providers) == 4
        day = report(db, window(now, start=span.start, end=span.start), None)
        assert isinstance(day, Business)
        assert day.summary.registrations == 1 and day.summary.registered == 9
        assert day.summary.attempts == day.summary.verified == day.appointments.total == 0
        assert day.summary.activity == 1 and day.summary.turns == 1
        later = report(db, window(now + 5 * DAY), None)
        assert isinstance(later, Business) and later.summary.expired_memberships == 3
        db.commit()
    with TestClient(
        create_app(settings), base_url="http://127.0.0.1", client=("127.0.0.1", 50000)
    ) as api:
        root = "/api/v1/analytics/"
        assert api.get(root + "business").status_code == 401
        for role in ("admin", "user", "astrologer", "other"):
            auth = _auth_headers(api, f"demo-{role}@example.com", password)
            result = api.get(root + "business", headers=auth)
            personal = api.get(root + "mine", headers=auth)
            assert result.status_code == (200 if role == "admin" else 403)
            if role == "admin":
                assert result.json()["summary"] == data.summary.model_dump()
                for path in ("/api/v1/marketplace", "/api/v1/admin/billing"):
                    assert api.get(path, headers=auth).status_code == 404
                for query in ("?days=7&days=30", "?days=7&start=2026-01-01", "?start=2026-01-01"):
                    assert api.get(root + "business" + query, headers=auth).status_code == 422
                assert result.headers["cache-control"] == "no-store"
                assert api.get(root + "business?days=91", headers=auth).status_code == 422
                assert (
                    api.get(
                        root + "business", headers={**auth, "X-Forwarded-For": "127.0.0.1"}
                    ).status_code
                    == 404
                )
            if role in ("admin", "user"):
                assert personal.status_code == 403
            else:
                assert personal.status_code == 200
                assert personal.json()["appointments"]["total"] == (
                    6 if role == "astrologer" else 1
                )
                assert "summary" not in personal.json() and "paisa" not in personal.text
                assert api.get(root + "mine?practitioner=other", headers=auth).status_code == 422
            assert "@example" not in result.text + personal.text
