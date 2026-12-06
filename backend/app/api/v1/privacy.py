"""Authenticated account portability endpoint."""

from collections.abc import Iterator
from threading import BoundedSemaphore
from typing import Annotated

from fastapi import APIRouter, Depends, HTTPException, Response
from sqlalchemy.orm import Session

from app.api.schemas.privacy import AccountExportV1
from app.core.clock import Clock
from app.core.config import Settings
from app.core.dependencies import (
    get_clock,
    get_current_user,
    get_db,
    get_rate_limiter,
    get_settings,
)
from app.core.rate_limit import InMemoryRateLimiter
from app.db.models import User
from app.services.privacy_export import (
    ExportAccountUnavailable,
    ExportChanged,
    ExportTooLarge,
    export_account,
)

EXPORT_PATH = "/api/v1/me/export"
router = APIRouter(tags=["privacy"])
_slots = BoundedSemaphore(2)
_Account = Annotated[User, Depends(get_current_user)]


def _admit_export(
    account: _Account, limiter: Annotated[InMemoryRateLimiter, Depends(get_rate_limiter)]
) -> Iterator[None]:
    allowed, retry_after = limiter.check_rate_limit(f"account-export:{account.id}", 2, 60)
    if not allowed:
        raise HTTPException(
            429, "Too many export requests", headers={"Retry-After": str(retry_after)}
        )
    if not _slots.acquire(blocking=False):
        raise HTTPException(503, "Account export is busy", headers={"Retry-After": "1"})
    try:
        yield
    finally:
        _slots.release()


@router.get(
    "/me/export",
    response_model=AccountExportV1,
    dependencies=[Depends(_admit_export, scope="request")],
)
def download_account_export(
    account: _Account,
    db: Annotated[Session, Depends(get_db)],
    settings: Annotated[Settings, Depends(get_settings)],
    clock: Annotated[Clock, Depends(get_clock)],
) -> Response:
    try:
        payload = export_account(db, account.id, account.role, settings, clock.now())
    except ExportAccountUnavailable:
        raise HTTPException(
            401, "Account is unavailable", headers={"WWW-Authenticate": "Bearer"}
        ) from None
    except ExportChanged:
        raise HTTPException(409, "Account data changed during export. Try again.") from None
    except ExportTooLarge:
        raise HTTPException(413, "Complete account export exceeds the size limit") from None
    except Exception:
        # Validation and decryption exceptions can contain data from the record.
        raise HTTPException(500, "Unable to prepare account export") from None
    return Response(
        payload,
        media_type="application/json",
        headers={
            "Content-Disposition": 'attachment; filename="kundali-account-export.json"',
            "X-Content-Type-Options": "nosniff",
        },
    )
