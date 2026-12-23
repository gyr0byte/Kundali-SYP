"""Isolated read models. The caller cannot supply a practitioner identifier."""

from datetime import date
from typing import Annotated

from fastapi import APIRouter, Depends, Request
from sqlalchemy import text

from app.api.v1.milan import _local_request
from app.api.v1.subscriptions import Config, Database, Time
from app.core.permissions import Permission, UserRole, require_permission
from app.db.models import User
from app.services import analytics
from app.services.account_locks import lock_administration, lock_user
from app.services.audit_service import log_action
from app.services.marketplace import eligible, require
from app.services.unified import unified

router = APIRouter(prefix="/analytics")


def period(
    http: Request,
    db: Database,
    settings: Config,
    clock: Time,
    days: int | None = None,
    start: date | None = None,
    end: date | None = None,
) -> analytics.Window:
    url = db.get_bind().engine.url
    require(
        settings.ENVIRONMENT == "test"
        and settings.ANALYTICS_DEMO
        and _local_request(http)
        and (
            unified(db, settings)
            if settings.UNIFIED_V2_DEMO
            else not (
                settings.SUBSCRIPTION_DEMO or settings.MARKETPLACE_DEMO or settings.BILLING_SANDBOX
            )
            and url.get_backend_name() == "postgresql"
            and url.host == "127.0.0.1"
            and url.database == "kundali_test_v2i"
            and db.scalar(
                text("""SELECT current_database()='kundali_test_v2i'
        AND inet_server_addr()=inet '127.0.0.1' AND current_user='kundali_dev_app'""")
            )
        ),
        404,
    )
    require(
        all(
            k in {"days", "start", "end"} and len(http.query_params.getlist(k)) == 1
            for k in http.query_params
        ),
        422,
    )
    db.execute(text("SET LOCAL statement_timeout='5s'"))
    return analytics.window(clock.now(), days, start, end)


Period = Annotated[analytics.Window, Depends(period)]


def authorize(db: Database, user: User, role: UserRole) -> None:
    lock_administration(db)
    actor = lock_user(db, user.id)
    require(
        actor
        and actor.is_active
        and actor.deleted_at is None
        and actor.role == role
        and actor.email.endswith("@example.com"),
        403,
    )
    if role == UserRole.ASTROLOGER:
        require(eligible(db, user.id), 403)


@router.get("/business")
def business(
    db: Database,
    user: Annotated[User, Depends(require_permission(Permission.ADMIN_METRICS_READ))],
    span: Period,
) -> analytics.Business:
    authorize(db, user, UserRole.ADMIN)
    result = analytics.report(db, span, None)
    assert isinstance(result, analytics.Business)
    log_action(db, "analytics:business", actor_id=user.id)
    db.commit()
    return result


@router.get("/mine")
def mine(
    db: Database,
    user: Annotated[User, Depends(require_permission(Permission.REVIEW_READ_QUEUE))],
    span: Period,
) -> analytics.Insights:
    authorize(db, user, UserRole.ASTROLOGER)
    result = analytics.report(db, span, user.id)
    assert isinstance(result, analytics.Insights)
    log_action(db, "analytics:mine", actor_id=user.id)
    db.commit()
    return result
