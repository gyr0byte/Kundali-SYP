"""Owner reporting and dedicated administrator moderation routes."""

from typing import Annotated
from uuid import UUID

from fastapi import APIRouter, Depends, HTTPException, Query, Response
from sqlalchemy.orm import Session

from app.api.schemas.moderation import (
    DecisionInput,
    PreviewInput,
    PreviewView,
    Reason,
    ReportInput,
    ReportPage,
    ReportSummary,
    ReportView,
    Status,
    WithdrawInput,
)
from app.api.v1.chat import BoundedChatRoute
from app.core.clock import Clock
from app.core.config import Settings
from app.core.dependencies import get_clock, get_db, get_rate_limiter, get_settings
from app.core.permissions import Permission, require_permission
from app.core.rate_limit import InMemoryRateLimiter
from app.db.models import User
from app.services import moderation_service as service

REPORTS_PATH = "/api/v1/reports"
MODERATION_PATH = "/api/v1/admin/moderation"
router = APIRouter(tags=["moderation"], route_class=BoundedChatRoute)
Owner = Annotated[User, Depends(require_permission(Permission.MODERATION_REPORT_OWN))]
Reader = Annotated[User, Depends(require_permission(Permission.MODERATION_READ))]
Moderator = Annotated[User, Depends(require_permission(Permission.MODERATION_DECIDE))]
Db = Annotated[Session, Depends(get_db)]
Config = Annotated[Settings, Depends(get_settings)]
Time = Annotated[Clock, Depends(get_clock)]
Limiter = Annotated[InMemoryRateLimiter, Depends(get_rate_limiter)]
Offset = Annotated[int, Query(ge=0, le=1000)]
Limit = Annotated[int, Query(ge=1, le=20)]


def _rate(limiter: InMemoryRateLimiter, user: User, action: str, limit: int) -> None:
    allowed, retry = limiter.check_rate_limit(f"moderation:{action}:{user.id}", limit, 60)
    if not allowed:
        raise HTTPException(
            429, "Too many moderation requests", headers={"Retry-After": str(retry)}
        )


def _serialized(result: PreviewView | ReportView) -> Response:
    return Response(result.model_dump_json(), media_type="application/json")


@router.post("/reports/preview", response_model=PreviewView)
def preview(
    request: PreviewInput, user: Owner, db: Db, settings: Config, clock: Time, limiter: Limiter
) -> Response:
    _rate(limiter, user, "preview", 15)
    try:
        return _serialized(service.preview(db, request, user.id, settings, clock))
    finally:
        db.rollback()


@router.post("/reports", status_code=201)
def submit(
    request: ReportInput, user: Owner, db: Db, settings: Config, clock: Time, limiter: Limiter
) -> ReportSummary:
    _rate(limiter, user, "submit", 6)
    return service.submit(db, request, user.id, settings, clock)


@router.get("/reports")
def list_owner(
    user: Owner, db: Db, clock: Time, limiter: Limiter, offset: Offset = 0, limit: Limit = 10
) -> ReportPage:
    _rate(limiter, user, "read", 60)
    return service.owner_reports(db, user.id, clock, offset, limit)


@router.get("/reports/{report_id}", response_model=ReportView)
def inspect_owner(
    report_id: UUID, user: Owner, db: Db, settings: Config, clock: Time, limiter: Limiter
) -> Response:
    _rate(limiter, user, "read", 60)
    try:
        return _serialized(service.inspect(db, report_id, user.id, settings, clock, admin=False))
    finally:
        db.rollback()


@router.post("/reports/{report_id}/withdraw")
def withdraw(
    report_id: UUID, request: WithdrawInput, user: Owner, db: Db, clock: Time, limiter: Limiter
) -> ReportSummary:
    _rate(limiter, user, "withdraw", 12)
    return service.withdraw(db, report_id, user.id, request.expected_revision, clock)


@router.get("/admin/moderation")
def queue(
    user: Reader,
    db: Db,
    clock: Time,
    limiter: Limiter,
    status: Status | None = None,
    reason: Reason | None = None,
    offset: Offset = 0,
    limit: Limit = 10,
) -> ReportPage:
    _rate(limiter, user, "admin-read", 60)
    return service.queue(db, user.id, clock, offset, limit, status, reason)


@router.get("/admin/moderation/{report_id}", response_model=ReportView)
def inspect_admin(
    report_id: UUID, user: Reader, db: Db, settings: Config, clock: Time, limiter: Limiter
) -> Response:
    _rate(limiter, user, "admin-read", 60)
    try:
        return _serialized(service.inspect(db, report_id, user.id, settings, clock, admin=True))
    finally:
        db.rollback()


@router.post("/admin/moderation/{report_id}/decisions")
def decide(
    report_id: UUID,
    request: DecisionInput,
    user: Moderator,
    db: Db,
    settings: Config,
    clock: Time,
    limiter: Limiter,
) -> ReportSummary:
    _rate(limiter, user, "decide", 20)
    return service.decide(db, report_id, user.id, request, settings, clock)
