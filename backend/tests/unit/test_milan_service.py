"""Local Milan HTTP and paired-read contract using synthetic encrypted rows."""

from datetime import date
from unittest.mock import MagicMock
from uuid import uuid4

import httpx
import pytest
from sqlalchemy.dialects import postgresql
from sqlalchemy.orm import Session

from app.api.schemas.chart import ChartCalculationResponse
from app.calc.ayanamsha import AyanamshaMode
from app.calc.moon_window import calculate_moon_window
from app.core.dependencies import get_current_user, get_db, get_settings
from app.core.permissions import UserRole
from app.core.security import encrypt_text
from app.db.models import ChartSnapshot, User
from app.db.models.profile import TimeCertainty
from app.main import create_app
from app.services import milan_service
from app.services.chart_service import _fingerprint_key, _StoredSnapshotV1, _StoredSnapshotV2
from app.services.milan_service import MilanRequest
from tests.unit.test_milan_eligibility import _timed, _window


def _stored(settings, longitude, certainty=TimeCertainty.EXACT):
    chart = _timed(longitude, certainty)
    result = ChartCalculationResponse.model_validate(
        chart.model_dump(
            exclude={
                "snapshot_id",
                "schema_version",
                "fact_units",
                "created_at",
                "profile_revision",
                "is_current_profile_revision",
            }
        )
    )
    envelope = _StoredSnapshotV1(
        snapshot_id=chart.snapshot_id,
        profile_revision=1,
        fact_units=chart.fact_units,
        result=result,
    )
    return ChartSnapshot(
        id=chart.snapshot_id,
        profile_id=chart.profile_id,
        profile_revision=1,
        schema_version=1,
        created_at=chart.created_at,
        fingerprint_key=_fingerprint_key(
            chart.profile_id, chart.chart.chart_id, settings.ENCRYPTION_KEY
        ),
        payload_enc=encrypt_text(envelope.model_dump_json(), settings.ENCRYPTION_KEY),
    )


@pytest.fixture
def pair(test_settings):
    bride, groom = _stored(test_settings, 164), _stored(test_settings, 20)
    request = MilanRequest(
        bride={"profile_id": bride.profile_id, "snapshot_id": bride.id},
        groom={"profile_id": groom.profile_id, "snapshot_id": groom.id},
    )
    return request, bride, groom


def _demo(test_settings):
    return create_app(
        settings=test_settings.model_copy(update={"MILAN_ACADEMIC_DEMO_ENABLED": True})
    )


@pytest.mark.parametrize(
    "race",
    [
        None,
        "bride_revision",
        "groom_revision",
        "bride_delete",
        "groom_delete",
        "account_deactivation",
        "replacement",
        "invalid_after_revocation",
    ],
)
@pytest.mark.anyio
async def test_private_milan_pair_recheck_and_minimal_response(
    race, pair, test_settings, monkeypatch
):
    request, bride, groom = pair
    owner = User(id=uuid4(), role=UserRole.USER, is_active=True)
    db = MagicMock(spec=Session)
    events = []
    install = _demo(test_settings)
    install.dependency_overrides.update(
        {
            get_db: lambda: db,
            get_settings: lambda: test_settings,
            get_current_user: lambda: owner,
        }
    )
    original = milan_service.serialize_chart_snapshot
    if race == "invalid_after_revocation":
        groom.payload_enc = bride.payload_enc

    def read(row, current_revision, *, app_settings):
        events.append(("decrypt", row.id))
        return original(row, current_revision, app_settings=app_settings)

    def query(statement):
        events.append(("select", None))
        query = statement.compile(dialect=postgresql.dialect())
        sql = str(query)
        assert "users.is_active IS true" in sql and "users.deleted_at IS NULL" in sql
        assert "birth_profiles_1.owner_id = users.id" in sql
        assert "birth_profiles_2.owner_id = users.id" in sql
        assert "chart_snapshots_1.profile_id = birth_profiles_1.id" in sql
        assert "chart_snapshots_2.profile_id = birth_profiles_2.id" in sql
        assert set(query.params.values()) == {
            owner.id,
            bride.id,
            groom.id,
            bride.profile_id,
            groom.profile_id,
        }
        result = MagicMock()
        row = (bride, groom, 1, 1, UserRole.USER)
        if len(events) > 1:
            assert db.rollback.called
            if race == "bride_revision":
                row = (bride, groom, 2, 1, UserRole.USER)
            elif race == "groom_revision":
                row = (bride, groom, 1, 2, UserRole.USER)
            elif race in (
                "bride_delete",
                "groom_delete",
                "account_deactivation",
                "invalid_after_revocation",
            ):
                row = None
            elif race == "replacement":
                groom.payload_enc = bride.payload_enc
        result.one_or_none.return_value = row
        return result

    db.execute.side_effect = query
    monkeypatch.setattr(milan_service, "serialize_chart_snapshot", read)
    async with httpx.AsyncClient(
        transport=httpx.ASGITransport(app=install), base_url="http://localhost"
    ) as client:
        result = await client.post("/api/v1/milan", json=request.model_dump(mode="json"))
    assert events == [
        ("select", None),
        ("decrypt", bride.id),
        ("decrypt", groom.id),
        ("select", None),
    ]
    assert result.headers["Cache-Control"] == "no-store"
    db.add.assert_not_called()
    db.commit.assert_not_called()
    if race is None:
        assert result.status_code == 200
        data = result.json()
        assert set(data) == {
            "methodology",
            "methodology_revision",
            "certainty",
            "components",
            "total_half_points",
        }
        assert [part["rule"] for part in data["components"]] == [
            "groom_rank",
            "ordered_vashya",
            "two_way_tara",
            "ordered_yoni_28",
            "natural_friendship",
            "ordered_gana",
            "sign_distance",
            "different_nadi",
        ]
        assert data["certainty"] == "established"
        assert [part["half_points"] for part in data["components"]] == [2, 2, 3, 6, 2, 12, 0, 16]
        assert data["total_half_points"] == 43
    elif race in ("bride_revision", "groom_revision"):
        assert result.status_code == 409
        assert result.json()["detail"]["code"] == "stale_snapshot"
    else:
        assert result.status_code == 404
        assert result.json() == {"detail": "Item not found"}


@pytest.mark.anyio
async def test_isolated_http_rejects_bad_associations_requests_auth_and_integrity(
    pair, test_settings, monkeypatch
):
    request, bride, groom = pair
    owner = User(id=uuid4(), role=UserRole.USER, is_active=True)
    db = MagicMock(spec=Session)
    install = _demo(test_settings)
    install.dependency_overrides.update({get_db: lambda: db, get_settings: lambda: test_settings})
    spy = MagicMock(wraps=milan_service.serialize_chart_snapshot)
    monkeypatch.setattr(milan_service, "serialize_chart_snapshot", spy)
    data = request.model_dump(mode="json")
    async with httpx.AsyncClient(
        transport=httpx.ASGITransport(app=install), base_url="http://localhost"
    ) as client:

        async def check(body, status, detail=None):
            res = await client.post("/api/v1/milan", json=body)
            assert res.status_code == status
            assert res.headers["cache-control"] == "no-store"
            if detail is not None:
                assert res.json()["detail"] == detail
            return res

        await check(data, 401)
        install.dependency_overrides[get_current_user] = lambda: MagicMock(role="unknown")
        await check(data, 403)
        install.dependency_overrides[get_current_user] = lambda: owner
        db.execute.return_value.one_or_none.return_value = None
        for role in ("bride", "groom"):
            await check(
                {**data, role: {**data[role], "profile_id": str(uuid4())}}, 404, "Item not found"
            )
            await check(
                {
                    **data,
                    role: {
                        **data[role],
                        "snapshot_id": data["groom" if role == "bride" else "bride"]["snapshot_id"],
                    },
                },
                404,
                "Item not found",
            )
        await check({**data, "groom": data["bride"]}, 422)
        invalid = await check({**data, "birth_data": "private-placeholder"}, 422)
        assert "private-placeholder" not in invalid.text
        await check({**data, "birth_data": "x" * 2048}, 413)
        spy.assert_not_called()
        db.execute.return_value.one_or_none.return_value = (bride, groom, 1, 1, UserRole.USER)
        groom.payload_enc = bride.payload_enc  # Valid ciphertext, wrong snapshot binding.
        invalid = await check(data, 409)
        assert invalid.json()["detail"]["code"] == "snapshot_integrity"
        assert "payload" not in invalid.text and str(groom.id) not in invalid.text
    async with httpx.AsyncClient(
        transport=httpx.ASGITransport(app=create_app(settings=test_settings)),
        base_url="http://localhost",
    ) as client:
        assert (await client.post("/api/v1/milan", json=data)).status_code == 404


@pytest.mark.anyio
async def test_local_gate_role_reversal_and_deterministic_replay(pair, test_settings):
    request, bride, groom = pair
    owner = User(id=uuid4(), role=UserRole.USER, is_active=True)
    db = MagicMock(spec=Session)

    def query(statement):
        ids = list(statement.compile().params.values())
        selected = (bride, groom) if ids.index(bride.id) < ids.index(groom.id) else (groom, bride)
        result = MagicMock()
        result.one_or_none.return_value = (*selected, 1, 1, UserRole.USER)
        return result

    db.execute.side_effect = query
    app = _demo(test_settings)
    app.dependency_overrides.update(
        {get_db: lambda: db, get_settings: lambda: test_settings, get_current_user: lambda: owner}
    )
    path = "/api/v1/milan"
    data = request.model_dump(mode="json")
    async with httpx.AsyncClient(
        transport=httpx.ASGITransport(app=app), base_url="http://127.0.0.1"
    ) as client:
        availability = await client.get(path, headers={"Origin": "http://localhost:3000"})
        assert (availability.status_code, availability.headers["cache-control"]) == (
            204,
            "no-store",
        )
        for headers in (
            {"Origin": "https://example.org"},
            {"Host": "example.org"},
            {"Forwarded": "for=127.0.0.1"},
            {"X-Forwarded-For": "127.0.0.1"},
        ):
            assert (await client.post(path, headers=headers, json=data)).status_code == 404
        db.execute.assert_not_called()
        original = await client.post(path, json=data)
        reversed_pair = await client.post(
            path, json={"bride": data["groom"], "groom": data["bride"]}
        )
        repeated = await client.post(path, json=data)
        assert [response.status_code for response in (original, reversed_pair, repeated)] == [
            200
        ] * 3
        assert original.json() == repeated.json()
        reverse = reversed_pair.json()
        assert [part["half_points"] for part in reverse["components"]] == [0, 0, 3, 4, 2, 10, 0, 16]
        assert reverse["total_half_points"] == 35

    prod = create_app(
        settings=test_settings.model_copy(
            update={
                "ENVIRONMENT": "prod",
                "MILAN_ACADEMIC_DEMO_ENABLED": True,
            }
        )
    )
    for transport in (
        httpx.ASGITransport(app=prod),
        httpx.ASGITransport(app=app, client=("192.0.2.1", 8080)),
    ):
        async with httpx.AsyncClient(transport=transport, base_url="http://127.0.0.1") as client:
            assert (await client.get(path)).status_code == 404
            assert (await client.post(path, json=data)).status_code == 404


@pytest.fixture
def anyio_backend():
    return "asyncio"


def _civil_row(settings, day):
    moon = calculate_moon_window(date(2000, 1, day), "UTC", AyanamshaMode.LAHIRI)
    view = _window().model_copy(update={"moon": moon})
    key = settings.ENCRYPTION_KEY
    payload = _StoredSnapshotV2(snapshot_id=view.snapshot_id, profile_revision=1, result=view)
    return ChartSnapshot(
        id=view.snapshot_id,
        profile_id=view.profile_id,
        profile_revision=1,
        schema_version=2,
        created_at=view.created_at,
        fingerprint_key=_fingerprint_key(view.profile_id, moon.chart_id, key),
        payload_enc=encrypt_text(payload.model_dump_json(), key),
    )


@pytest.mark.anyio
async def test_time_combinations_and_invariant_arcs(test_settings):
    db = MagicMock(spec=Session)
    owner = User(id=uuid4(), role=UserRole.USER, is_active=True)
    app = _demo(test_settings)
    app.dependency_overrides.update(
        {get_db: lambda: db, get_settings: lambda: test_settings, get_current_user: lambda: owner}
    )
    exact = _stored(test_settings, 20)
    approximate = _stored(test_settings, 20, TimeCertainty.APPROXIMATE)
    stable = _civil_row(test_settings, 5)
    crossing = _civil_row(test_settings, 1)
    async with httpx.AsyncClient(
        transport=httpx.ASGITransport(app=app), base_url="http://localhost"
    ) as client:
        for left, right, forward, reverse in (
            (approximate, _stored(test_settings, 20, TimeCertainty.APPROXIMATE), 56, 56),
            (stable, exact, 40, 38),
            (stable, approximate, 40, 38),
            (crossing, approximate, None, None),
            (stable, _civil_row(test_settings, 5), None, None),
            (
                _stored(test_settings, 59),
                _stored(test_settings, 53, TimeCertainty.APPROXIMATE),
                72,
                70,
            ),
        ):
            for bride, groom, total in ((left, right, forward), (right, left, reverse)):
                db.execute.return_value.one_or_none.return_value = (
                    bride,
                    groom,
                    1,
                    1,
                    UserRole.USER,
                )
                response = await client.post(
                    "/api/v1/milan",
                    json={
                        role: {"profile_id": str(row.profile_id), "snapshot_id": str(row.id)}
                        for role, row in (("bride", bride), ("groom", groom))
                    },
                )
                assert response.status_code == 200
                data = response.json()
                assert data["total_half_points"] == total
                assert data["certainty"] == ("conditional" if total is not None else "unavailable")
                if total is None:
                    assert data["components"][3]["reason"] == "ambiguous"
                    assert data["components"][2]["half_points"] is not None
                elif total == 72:
                    assert [x["half_points"] for x in data["components"]] == list(range(2, 18, 2))
