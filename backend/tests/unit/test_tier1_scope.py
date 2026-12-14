"""Keep the synthetic release scope unavailable to ordinary deployments and stores."""

from unittest.mock import MagicMock

import pytest
from fastapi.testclient import TestClient

from app.core.config import Settings
from app.knowledge.tier1_scope import DemoDatabase, demo_database, enabled, retrieval_enabled
from app.main import _tier1_demo_scope, create_app

DATABASE = "kundali_tier1_feedback"


@pytest.fixture
def scoped_settings(test_settings: Settings) -> Settings:
    return test_settings.model_copy(
        update={
            "TIER1_ACADEMIC_DEMO_DATABASE": f"{DATABASE}:4321",
            "DATABASE_URL": f"postgresql+psycopg://runtime@127.0.0.1:5434/{DATABASE}",
            "KUNDALI_EDITORIAL_DATABASE_URL": f"postgresql+psycopg://editorial@127.0.0.1:5434/{DATABASE}",
        }
    )


@pytest.mark.parametrize(
    "override",
    [
        {"ENVIRONMENT": "prod"},
        {"TIER1_ACADEMIC_DEMO_DATABASE": None},
        {"DATABASE_URL": f"postgresql+psycopg://role@192.0.2.1:5434/{DATABASE}"},
        {
            "KUNDALI_EDITORIAL_DATABASE_URL": f"postgresql+psycopg://runtime@127.0.0.1:5434/{DATABASE}"
        },
        {
            "KUNDALI_EDITORIAL_DATABASE_URL": f"postgresql+psycopg://editorial@127.0.0.1:5435/{DATABASE}"
        },
        {"TIER1_ACADEMIC_DEMO_DATABASE": "kundali_academic_demo:4321"},
    ],
)
def test_scope_rejects_unqualified_settings(
    scoped_settings: Settings, override: dict[str, object]
) -> None:
    assert _tier1_demo_scope(scoped_settings) == DemoDatabase(DATABASE, 4321)
    settings = scoped_settings.model_copy(update=override)
    assert _tier1_demo_scope(settings) is None
    assert not any(
        path.endswith("/academic-release") for path in create_app(settings).openapi()["paths"]
    )


@pytest.mark.parametrize(
    ("peer", "headers"),
    [
        ("192.0.2.1", {}),
        ("127.0.0.1", {"X-Forwarded-For": "127.0.0.1"}),
        ("127.0.0.1", {"Origin": "https://example.org"}),
    ],
)
def test_gate_rejects_request_before_auth_or_database(
    scoped_settings: Settings, peer: str, headers: dict[str, str]
) -> None:
    path = (
        "/api/v1/astrologer/knowledge-contributions/"
        "0c490c11-09c3-4fb0-b2bf-2e4137f09e31/academic-release"
    )
    with TestClient(
        create_app(scoped_settings), base_url="http://127.0.0.1", client=(peer, 1234)
    ) as client:
        response = client.post(path, headers=headers, json={})
        assert response.status_code == 404
        assert response.headers["cache-control"] == "no-store"


def test_restored_database_with_new_oid_does_not_inherit_scope() -> None:
    session = MagicMock()
    session.get_bind.return_value.dialect.name = "postgresql"
    assert not enabled(session)
    session.execute.assert_not_called()
    token = demo_database.set(DemoDatabase(DATABASE, 4321))
    try:
        session.execute.return_value.one_or_none.return_value = (DATABASE, 4322)
        assert not enabled(session)
        assert not retrieval_enabled(session)
        session.execute.return_value.one_or_none.return_value = (DATABASE, 4321)
        assert enabled(session)
        assert retrieval_enabled(session)
    finally:
        demo_database.reset(token)


def test_unified_promotion_never_makes_synthetic_evidence_retrievable() -> None:
    scope = DemoDatabase("kundali_tier1_unified", 4321)
    session = MagicMock()
    session.get_bind.return_value.dialect.name = "postgresql"
    session.execute.return_value.one_or_none.return_value = tuple(scope)
    token = demo_database.set(scope)
    try:
        assert enabled(session)
        assert not retrieval_enabled(session)
    finally:
        demo_database.reset(token)
