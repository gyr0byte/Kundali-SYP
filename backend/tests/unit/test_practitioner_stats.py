"""HTTP and SQL contract checks with no database connection."""

from unittest.mock import MagicMock
from uuid import uuid4

import httpx
import pytest
from sqlalchemy.dialects import postgresql
from sqlalchemy.orm import Session

from app.core.dependencies import get_current_user, get_db, get_settings
from app.core.permissions import UserRole
from app.db.models import User
from app.main import create_app


@pytest.fixture
def anyio_backend():
    return "asyncio"


@pytest.mark.anyio
@pytest.mark.parametrize(
    ("role", "row", "status", "expected"),
    [
        (None, None, 401, None),
        (UserRole.USER, None, 403, None),
        (UserRole.ADMIN, None, 403, None),
        (UserRole.ASTROLOGER, None, 403, None),
        (UserRole.ASTROLOGER, (0, 0, 0), 200, (0, 0, 0, 0, None)),
        (UserRole.ASTROLOGER, (2, 3, 1), 200, (6, 2, 3, 1, 3333)),
        (UserRole.ASTROLOGER, (2, 1, 0), 200, (3, 2, 1, 0, 6667)),
    ],
)
async def test_stats_scope_counts_and_no_store(test_settings, role, row, status, expected):
    viewer = uuid4()
    db = MagicMock(spec=Session)
    db.execute.return_value.one_or_none.return_value = row
    app = create_app(settings=test_settings)
    app.dependency_overrides[get_db] = lambda: db
    app.dependency_overrides[get_settings] = lambda: test_settings
    if role is not None:
        app.dependency_overrides[get_current_user] = lambda: User(id=viewer, role=role)
    async with httpx.AsyncClient(
        transport=httpx.ASGITransport(app=app), base_url="http://test"
    ) as client:
        result = await client.get("/api/v1/review/stats", params={"reviewer_id": str(uuid4())})
    assert result.status_code == status
    assert result.headers["Cache-Control"] == "no-store"
    if expected is not None:
        assert result.json() == dict(
            zip(
                ("reviewed", "verified", "corrections", "rejected", "approval_rate_basis_points"),
                expected,
                strict=True,
            )
        )
    if role is not None and role != UserRole.USER:
        db.execute.assert_called_once()
        statement = db.execute.call_args.args[0].compile(dialect=postgresql.dialect())
        sql = str(statement)
        assert "review_decisions.reviewer_id = users.id" in sql
        assert "users.is_active IS true" in sql and "users.deleted_at IS NULL" in sql
        assert "astrologer_profiles.status" in sql
        assert "review_items.consent_withdrawn_at IS NULL" in sql
        assert "review_items.evidence_purged_at IS NULL" in sql
        assert "review_decisions.notes_redacted_at IS NULL" in sql
        assert "evidence_payload" not in sql and "reviewer_note" not in sql
        assert viewer in statement.params.values()
    else:
        db.execute.assert_not_called()
    db.commit.assert_not_called()
