"""Administrative reads and categorical triage for operational quality."""

from datetime import UTC
from typing import Annotated

from fastapi import APIRouter, Depends, HTTPException, Query
from sqlalchemy.orm import Session

from app.api.v1.reviews import _BoundedReviewRoute
from app.core.clock import Clock
from app.core.config import Settings
from app.core.dependencies import get_clock, get_db, get_settings
from app.core.permissions import UserRole, require_role
from app.db.models import User
from app.services import quality_history
from app.services.account_locks import (
    AdministrativeAuthorizationError,
    lock_administration,
    require_active_admin,
)
from app.services.audit_service import log_action

router = APIRouter(prefix="/admin/quality-operations", route_class=_BoundedReviewRoute)
Admin = Annotated[User, Depends(require_role(UserRole.ADMIN))]
Database = Annotated[Session, Depends(get_db)]
Time = Annotated[Clock, Depends(get_clock)]


@router.get("")
def history(
    admin: Admin,
    db: Database,
    clock: Time,
    settings: Annotated[Settings, Depends(get_settings)],
    days: int = Query(default=7, ge=7, le=30),
) -> quality_history.History:
    if days not in (7, 30):
        raise HTTPException(422, "Use a seven-day or thirty-day window")
    return quality_history.history(
        db, clock.now().astimezone(UTC).date(), days, settings.QUALITY_SYNTHETIC_DATA
    )


@router.get("/signals")
def signals(
    admin: Admin, db: Database, clock: Time, settings: Annotated[Settings, Depends(get_settings)]
) -> quality_history.SignalQueue:
    return quality_history.SignalQueue(
        synthetic=settings.QUALITY_SYNTHETIC_DATA,
        items=quality_history.buckets(db, clock.now().astimezone(UTC).date()),
    )


@router.post("/signals", status_code=204)
def decide(payload: quality_history.Triage, admin: Admin, db: Database, clock: Time) -> None:
    lock_administration(db)
    try:
        require_active_admin(db, admin.id)
    except AdministrativeAuthorizationError:
        raise HTTPException(403, "Active administrator required") from None
    quality_history.triage(db, clock.now().astimezone(UTC).date(), payload)
    log_action(
        db,
        "moderation:signal_triage",
        actor_id=admin.id,
        target_type="quality_signal",
        metadata={"signal": payload.metric, "disposition": payload.disposition},
    )
    db.commit()
