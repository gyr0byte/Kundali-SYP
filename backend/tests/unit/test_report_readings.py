"""The report route uses the local, owner-scoped publication release path."""

from unittest.mock import MagicMock
from uuid import uuid4

import httpx
import pytest
from sqlalchemy.orm import Session

from app.ai.rendering import FallbackCode
from app.api.v1 import chat
from app.core.config import Settings
from app.core.dependencies import get_current_user, get_db, get_settings
from app.core.permissions import UserRole
from app.db.models import User
from app.main import create_app
from app.services.chat_service import multipart_fallback


@pytest.fixture
def anyio_backend() -> str:
    return "asyncio"


@pytest.mark.anyio
async def test_readings_fail_closed_and_preserve_language(
    test_settings: Settings, monkeypatch: pytest.MonkeyPatch
) -> None:
    db = MagicMock(spec=Session)
    owner = User(id=uuid4(), role=UserRole.USER, is_active=True)
    install = create_app(settings=test_settings)
    install.dependency_overrides.update(
        {
            get_db: lambda: db,
            get_settings: lambda: test_settings,
            get_current_user: lambda: owner,
        }
    )
    snapshot_id = uuid4()
    transport = httpx.ASGITransport(app=install, client=("127.0.0.1", 50000))
    path = f"/api/v1/charts/{snapshot_id}/report-readings"
    async with httpx.AsyncClient(transport=transport, base_url="http://127.0.0.1") as client:

        async def check(status: int, language: str = "en") -> dict[str, object]:
            response = await client.get(path, params={"language": language})
            assert response.status_code == status
            assert response.headers["cache-control"] == "no-store"
            assert str(snapshot_id) not in response.text
            body: dict[str, object] = response.json()
            return body

        respond = MagicMock()
        monkeypatch.setattr(chat, "respond_to_multipart_chat", respond)
        await check(404)  # Default settings do not enable the Prototype.
        monkeypatch.setattr(chat, "_prototype_enabled", lambda *_: True)
        install.dependency_overrides[get_current_user] = lambda: None
        await check(401)
        install.dependency_overrides[get_current_user] = lambda: MagicMock(role="unknown")
        await check(403)
        install.dependency_overrides[get_current_user] = lambda: owner
        await check(422, "invalid")
        respond.assert_not_called()

        revisions = MagicMock(return_value=None)
        monkeypatch.setattr(chat, "get_owned_snapshot_revisions", revisions)
        respond.return_value = None
        await check(404)
        revisions.assert_called_once_with(db, snapshot_id, owner_id=owner.id)
        respond.return_value = multipart_fallback("ne", FallbackCode.INSUFFICIENT_KNOWLEDGE)
        revisions.return_value = (1, 2)
        await check(409, "ne")
        revisions.return_value = (2, 2)
        body = await check(200, "ne")
        assert body["language"] == "ne"
        assert body["parts"] == []
        assert body["fallback_code"] == "insufficient_knowledge"
        request = respond.call_args.args[1]
        assert request.language == "ne" and request.snapshot_id == snapshot_id
        assert respond.call_args.kwargs["owner_id"] == owner.id
        assert "general_assistance" not in respond.call_args.kwargs
        db.commit.assert_not_called()
        assert db.rollback.called
