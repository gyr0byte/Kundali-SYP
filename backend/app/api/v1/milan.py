"""Inactive private Milan route contract. The application does not include this router."""

from collections.abc import Callable, Coroutine
from typing import Any

from fastapi import APIRouter, Depends, Request, Response
from fastapi.exceptions import RequestValidationError
from fastapi.responses import JSONResponse
from fastapi.routing import APIRoute
from sqlalchemy.orm import Session
from starlette.exceptions import HTTPException
from starlette.requests import ClientDisconnect
from starlette.types import Message

from app.calc.ashtakoota import MilanScore
from app.core.config import Settings
from app.core.dependencies import get_db, get_settings
from app.core.permissions import Permission, require_permission
from app.db.models import User
from app.services.milan_eligibility import MilanInputUnavailable
from app.services.milan_service import (
    MilanPairNotFound,
    MilanRequest,
    MilanSnapshotIntegrityError,
    compare_milan,
)

_LIMIT_BYTES = 2048
_NO_STORE = {"Cache-Control": "no-store"}


def _error(status: int, message: str, *, code: str | None = None) -> JSONResponse:
    detail = message if code is None else {"code": code, "message": message}
    return JSONResponse(status_code=status, content={"detail": detail}, headers=_NO_STORE)


class _PrivateMilanRoute(APIRoute):
    def get_route_handler(self) -> Callable[[Request], Coroutine[Any, Any, Response]]:
        handler = super().get_route_handler()

        async def bounded(request: Request) -> Response:
            body = bytearray()
            try:
                async for chunk in request.stream():
                    if len(body) + len(chunk) > _LIMIT_BYTES:
                        return _error(413, "Milan request is too large", code="request_too_large")
                    body.extend(chunk)
            except ClientDisconnect:
                return _error(400, "Incomplete Milan request", code="invalid_request")

            async def receive() -> Message:
                return {"type": "http.request", "body": bytes(body), "more_body": False}

            try:
                response = await handler(Request(request.scope, receive))
            except RequestValidationError:
                return _error(422, "Invalid Milan request", code="invalid_request")
            except HTTPException as exc:
                return JSONResponse(
                    status_code=exc.status_code,
                    content={"detail": exc.detail},
                    headers={**(exc.headers or {}), **_NO_STORE},
                )
            except Exception:
                return _error(500, "Unable to compare Kundali snapshots")
            response.headers.update(_NO_STORE)
            return response

        return bounded


router = APIRouter(route_class=_PrivateMilanRoute)


@router.post("/milan", response_model=MilanScore)
def compare_milan_endpoint(
    request: MilanRequest,
    current_user: User = Depends(require_permission(Permission.CHART_READ_OWN)),
    db: Session = Depends(get_db),
    app_settings: Settings = Depends(get_settings),
) -> MilanScore | Response:
    try:
        return compare_milan(
            db, owner_id=current_user.id, request=request, app_settings=app_settings
        )
    except MilanPairNotFound:
        return _error(404, "Item not found")
    except MilanSnapshotIntegrityError:
        return _error(409, "Unable to verify the selected snapshot", code="snapshot_integrity")
    except MilanInputUnavailable as exc:
        status = 422 if exc.code == "same_profile" else 409
        return _error(status, "Selected Kundali snapshots cannot be compared", code=exc.code)
