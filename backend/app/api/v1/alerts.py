"""Authenticated transit subscriptions and private in-app notifications."""

import logging
from collections.abc import Callable, Coroutine
from typing import Annotated, Any
from uuid import UUID

from fastapi import APIRouter, Depends, HTTPException, Query, Request, Response
from fastapi.exceptions import RequestValidationError
from fastapi.responses import JSONResponse
from fastapi.routing import APIRoute
from sqlalchemy.orm import Session
from starlette.exceptions import HTTPException as StarletteHTTPException

from app.api.schemas.alert import (
    AlertInboxQuery,
    AlertNotificationResponse,
    AlertPage,
    AlertPageQuery,
    AlertReadUpdate,
    AlertSubscriptionCreate,
    AlertSubscriptionResponse,
    AlertSubscriptionUpdate,
)
from app.core.clock import Clock
from app.core.config import Settings
from app.core.dependencies import get_clock, get_db, get_settings
from app.core.permissions import Permission, require_permission
from app.db.models import User
from app.services import alert_service

ALERTS_PATH = "/api/v1/alerts"
logger = logging.getLogger(__name__)


class _AlertRoute(APIRoute):
    def get_route_handler(self) -> Callable[[Request], Coroutine[Any, Any, Response]]:
        handler = super().get_route_handler()

        async def handle(request: Request) -> Response:
            try:
                return await handler(request)
            except alert_service.AlertNotFoundError:
                raise HTTPException(404, "Item not found") from None
            except alert_service.AlertAccountUnavailableError:
                raise HTTPException(
                    401, "User account is unavailable", headers={"WWW-Authenticate": "Bearer"}
                ) from None
            except alert_service.AlertConflictError as exc:
                raise HTTPException(409, str(exc)) from None
            except (StarletteHTTPException, RequestValidationError):
                raise
            except Exception:
                logger.error("Transit alert request failed")
                return JSONResponse(status_code=500, content={"detail": "Unable to manage alerts"})

        return handle


def _validate_query(request: Request) -> None:
    if request.method != "GET" and request.query_params:
        raise HTTPException(422, "Unexpected alert query parameter")
    if len(request.query_params) != len(request.query_params.multi_items()):
        raise HTTPException(422, "Repeated alert query parameter")


router = APIRouter(
    prefix="/alerts",
    tags=["alerts"],
    route_class=_AlertRoute,
    dependencies=[Depends(_validate_query)],
)
_Account = Annotated[User, Depends(require_permission(Permission.CHART_READ_OWN))]
_Database = Annotated[Session, Depends(get_db)]
_Clock = Annotated[Clock, Depends(get_clock)]
_Settings = Annotated[Settings, Depends(get_settings)]


@router.post("/subscribe", status_code=201)
def subscribe(
    body: AlertSubscriptionCreate,
    account: _Account,
    db: _Database,
    clock: _Clock,
    settings: _Settings,
) -> AlertSubscriptionResponse:
    return alert_service.create_subscription(db, account.id, body, clock.now(), settings)


@router.get("/subscriptions")
def subscriptions(
    query: Annotated[AlertPageQuery, Query()],
    account: _Account,
    db: _Database,
    settings: _Settings,
) -> AlertPage[AlertSubscriptionResponse]:
    return alert_service.list_subscriptions(db, account.id, query, settings)


@router.patch("/subscriptions/{subscription_id}")
def change_subscription(
    subscription_id: UUID,
    body: AlertSubscriptionUpdate,
    account: _Account,
    db: _Database,
    clock: _Clock,
    settings: _Settings,
) -> AlertSubscriptionResponse:
    return alert_service.update_subscription(
        db, account.id, subscription_id, body, clock.now(), settings
    )


@router.delete("/subscriptions/{subscription_id}", status_code=204)
def withdraw_subscription(subscription_id: UUID, account: _Account, db: _Database) -> Response:
    alert_service.delete_subscription(db, account.id, subscription_id)
    return Response(status_code=204)


@router.get("/notifications")
def notifications(
    query: Annotated[AlertInboxQuery, Query()], account: _Account, db: _Database
) -> AlertPage[AlertNotificationResponse]:
    return alert_service.list_notifications(db, account.id, query)


@router.patch("/notifications/{notification_id}")
def change_notification_read_state(
    notification_id: UUID, body: AlertReadUpdate, account: _Account, db: _Database, clock: _Clock
) -> AlertNotificationResponse:
    return alert_service.set_notification_read(
        db, account.id, notification_id, body.read, clock.now()
    )
