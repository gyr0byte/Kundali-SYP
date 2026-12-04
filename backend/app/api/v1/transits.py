"""Authenticated, read-only transit endpoints."""

import logging
from collections.abc import Callable, Coroutine
from datetime import UTC
from typing import Annotated, Any
from uuid import UUID

from fastapi import APIRouter, Depends, HTTPException, Query, Request, Response
from fastapi.exceptions import RequestValidationError
from fastapi.responses import JSONResponse
from fastapi.routing import APIRoute
from sqlalchemy import select
from sqlalchemy.orm import Session
from starlette.concurrency import run_in_threadpool
from starlette.exceptions import HTTPException as StarletteHTTPException

from app.api.schemas.chart import SnapshotResponse
from app.api.schemas.transit import (
    TransitIngressQuery,
    TransitIngressResponse,
    TransitOverlayResponse,
    TransitPositionQuery,
    TransitPositionsResponse,
    TransitSettings,
)
from app.calc.ayanamsha import CalculationError
from app.calc.ephemeris import EphemerisDateRangeError
from app.core.clock import Clock
from app.core.config import Settings
from app.core.dependencies import get_clock, get_db, get_rate_limiter, get_settings
from app.core.permissions import Permission, require_permission
from app.core.rate_limit import InMemoryRateLimiter
from app.db.models import User
from app.services.chart_service import get_chart_snapshot, get_snapshot_read_access
from app.services.transit_service import (
    TransitBusyError,
    TransitSettingsConflictError,
    ingress_parameters,
    run_transit_calculation,
    transit_ingresses,
    transit_overlay,
    transit_positions,
)

TRANSITS_PATH = "/api/v1/transits"
logger = logging.getLogger(__name__)


class _PrivateTransitRoute(APIRoute):
    def get_route_handler(self) -> Callable[[Request], Coroutine[Any, Any, Response]]:
        handler = super().get_route_handler()

        async def sanitized(request: Request) -> Response:
            try:
                return await handler(request)
            except (StarletteHTTPException, RequestValidationError):
                raise
            except Exception:
                logger.error("Transit request failed")
                return JSONResponse(
                    status_code=500, content={"detail": "Unable to calculate transits"}
                )

        return sanitized


router = APIRouter(tags=["transits"], route_class=_PrivateTransitRoute)
_Account = Annotated[User, Depends(require_permission(Permission.CHART_READ_OWN))]
_Database = Annotated[Session, Depends(get_db)]
_Clock = Annotated[Clock, Depends(get_clock)]
_Limiter = Annotated[InMemoryRateLimiter, Depends(get_rate_limiter)]


async def _limit_request(
    request: Request, limiter: InMemoryRateLimiter, owner_id: UUID, *, ingress: bool = False
) -> None:
    if len(request.query_params) != len(request.query_params.multi_items()):
        raise HTTPException(422, "Repeated transit query parameter")
    scope, limit = ("transit-ingresses", 6) if ingress else ("transit-positions", 30)
    allowed, retry_after = await run_in_threadpool(
        limiter.check_rate_limit, f"{scope}:{owner_id}", limit, 60
    )
    if not allowed:
        raise HTTPException(
            429, "Too many transit requests", headers={"Retry-After": str(retry_after)}
        )


async def _calculate[T](calculate: Callable[[], T]) -> T:
    try:
        return await run_transit_calculation(calculate)
    except TransitBusyError:
        raise HTTPException(
            503, "Transit calculation capacity is busy", headers={"Retry-After": "1"}
        ) from None
    except TransitSettingsConflictError:
        raise HTTPException(
            409, "Requested transit settings conflict with the snapshot conventions"
        ) from None
    except EphemerisDateRangeError:
        raise HTTPException(422, "Requested transit dates are outside ephemeris coverage") from None
    except CalculationError:
        logger.error("Transit ephemeris calculation failed")
        raise HTTPException(500, "Unable to calculate transits") from None


def _recheck_access(
    db: Session, owner_id: UUID, snapshot_id: UUID | None = None
) -> tuple[int, int] | None:
    try:
        if snapshot_id is None:
            active = bool(db.scalar(select(User.is_active).where(User.id == owner_id)))
            revisions = None
        else:
            active, revisions = get_snapshot_read_access(db, snapshot_id, owner_id=owner_id)
        if not active:
            raise HTTPException(
                401, "User account is unavailable", headers={"WWW-Authenticate": "Bearer"}
            )
        return revisions
    finally:
        db.rollback()


def _read_snapshot(
    db: Session, snapshot_id: UUID, owner_id: UUID, settings: Settings
) -> SnapshotResponse | None:
    try:
        return get_chart_snapshot(db, snapshot_id, owner_id=owner_id, app_settings=settings)
    finally:
        db.rollback()


@router.get("/transits/positions")
async def read_transit_positions(
    request: Request,
    query: Annotated[TransitPositionQuery, Query()],
    account: _Account,
    db: _Database,
    clock: _Clock,
    limiter: _Limiter,
) -> TransitPositionsResponse:
    """Return the nine sidereal body positions at a UTC instant."""
    owner_id = account.id
    await run_in_threadpool(db.rollback)
    await _limit_request(request, limiter, owner_id)
    at = query.date if query.date is not None else clock.now().astimezone(UTC)
    settings = TransitSettings(
        **query.model_dump(include={"ayanamsha", "node_type"}, exclude_none=True)
    )
    result = await _calculate(lambda: transit_positions(at, settings))
    await run_in_threadpool(_recheck_access, db, owner_id)
    return result


@router.get("/transits/upcoming")
async def read_ingresses(
    request: Request,
    query: Annotated[TransitIngressQuery, Query()],
    account: _Account,
    db: _Database,
    clock: _Clock,
    limiter: _Limiter,
) -> TransitIngressResponse:
    """Return sign crossings in a bounded, half-open UTC window."""
    owner_id = account.id
    await run_in_threadpool(db.rollback)
    now = clock.now().astimezone(UTC)
    try:
        bodies, start, end = ingress_parameters(query, now)
    except ValueError as exc:
        raise HTTPException(422, str(exc)) from None
    await _limit_request(request, limiter, owner_id, ingress=True)
    settings = TransitSettings(
        **query.model_dump(include={"ayanamsha", "node_type"}, exclude_none=True)
    )
    result = await _calculate(lambda: transit_ingresses(bodies, start, end, now, settings))
    await run_in_threadpool(_recheck_access, db, owner_id)
    return result


@router.get("/charts/{snapshot_id}/transits")
async def read_transit_overlay(
    request: Request,
    snapshot_id: UUID,
    query: Annotated[TransitPositionQuery, Query()],
    account: _Account,
    db: _Database,
    clock: _Clock,
    limiter: _Limiter,
    settings: Annotated[Settings, Depends(get_settings)],
) -> TransitOverlayResponse:
    """Return Whole Sign transit houses based on an owned immutable snapshot."""
    owner_id = account.id
    await _limit_request(request, limiter, owner_id)
    snapshot = await run_in_threadpool(_read_snapshot, db, snapshot_id, owner_id, settings)
    if snapshot is None:
        raise HTTPException(404, "Item not found")

    at = query.date if query.date is not None else clock.now().astimezone(UTC)
    result = await _calculate(lambda: transit_overlay(snapshot, query, at))
    revisions = await run_in_threadpool(_recheck_access, db, owner_id, snapshot_id)
    if revisions is None:
        raise HTTPException(404, "Item not found")
    saved, current = revisions
    if saved != snapshot.profile_revision:
        raise RuntimeError("Immutable snapshot revision changed")
    result.snapshot.is_current_profile_revision = saved == current
    return result
