"""Authenticated account portability endpoint."""

from collections.abc import Iterator
from threading import BoundedSemaphore
from typing import Annotated

from fastapi import APIRouter, Depends, HTTPException, Request, Response
from pydantic import BaseModel, ConfigDict, Field, SecretStr, StrictBool, ValidationError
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
from app.services.account_erasure import (
    ErasureLastAdmin,
    ErasureUnauthorized,
    ErasureUnavailable,
    erase_account,
)
from app.services.privacy_export import (
    ExportAccountUnavailable,
    ExportChanged,
    ExportTooLarge,
    export_account,
)

EXPORT_PATH = "/api/v1/me/export"
router = APIRouter(tags=["privacy"])
_slots = BoundedSemaphore(2)
_erasure_slots = BoundedSemaphore(2)
_Account = Annotated[User, Depends(get_current_user)]


class ErasureConfirmation(BaseModel):
    model_config = ConfigDict(extra="forbid")

    password: Annotated[SecretStr, Field(min_length=1, max_length=128)]
    confirm: StrictBool


async def _read_erasure_confirmation(request: Request, account: _Account) -> ErasureConfirmation:
    body = bytearray()
    async for chunk in request.stream():
        if len(body) + len(chunk) > 2048:
            raise HTTPException(413, "Account deletion request is too large")
        body.extend(chunk)
    try:
        payload = ErasureConfirmation.model_validate_json(body)
    except ValidationError:
        raise HTTPException(422, "Provide a password and explicit deletion confirmation") from None
    if not payload.confirm:
        raise HTTPException(422, "Explicit deletion confirmation is required")
    return payload


@router.delete(
    "/me",
    status_code=204,
    openapi_extra={
        "requestBody": {
            "required": True,
            "content": {"application/json": {"schema": ErasureConfirmation.model_json_schema()}},
        }
    },
)
def permanently_delete_account(
    account: _Account,
    payload: Annotated[ErasureConfirmation, Depends(_read_erasure_confirmation)],
    db: Annotated[Session, Depends(get_db)],
    clock: Annotated[Clock, Depends(get_clock)],
    limiter: Annotated[InMemoryRateLimiter, Depends(get_rate_limiter)],
    settings: Annotated[Settings, Depends(get_settings)],
) -> Response:
    allowed, retry_after = limiter.check_rate_limit(f"account-erasure:{account.id}", 3, 60)
    if not allowed:
        raise HTTPException(
            429, "Too many account deletion attempts", headers={"Retry-After": str(retry_after)}
        )
    if not _erasure_slots.acquire(blocking=False):
        raise HTTPException(503, "Account deletion is busy", headers={"Retry-After": "1"})
    try:
        erase_account(
            db, account.id, account.role, payload.password.get_secret_value(), clock, settings
        )
    except ErasureUnauthorized:
        raise HTTPException(
            401, "Account or password could not be verified", headers={"WWW-Authenticate": "Bearer"}
        ) from None
    except ErasureLastAdmin:
        raise HTTPException(409, "Cannot delete the last active administrator") from None
    except ErasureUnavailable:
        raise HTTPException(503, "Account deletion is unavailable") from None
    except Exception:
        raise HTTPException(500, "Unable to complete account deletion") from None
    finally:
        _erasure_slots.release()
    return Response(status_code=204)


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
        payload = export_account(
            db, account.id, account.role, settings, clock.now(), current_time=clock.now
        )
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
