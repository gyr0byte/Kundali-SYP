"""Opt-in loopback API for the daily Panchang academic demonstration."""

from collections.abc import Callable, Coroutine
from ipaddress import ip_address
from threading import BoundedSemaphore
from typing import Annotated, Any, Literal
from urllib.parse import urlsplit
from zoneinfo import ZoneInfoNotFoundError

from fastapi import APIRouter, Depends, Request, Response
from fastapi.exceptions import RequestValidationError
from fastapi.responses import JSONResponse
from fastapi.routing import APIRoute
from pydantic import AwareDatetime, BaseModel, ConfigDict, Field, field_validator
from sqlalchemy.orm import Session
from starlette.exceptions import HTTPException
from starlette.requests import ClientDisconnect
from starlette.types import Message

from app.calc.ayanamsha import CalculationError
from app.calc.bikram_sambat import BikramSambatDate, CalendarDateError, bs_to_ad, parse_ad_date
from app.calc.civil_dates import CivilDateError
from app.calc.panchang_daily import DailyPanchang, PanchangInputError, calculate_daily_panchang
from app.calc.timezones import load_timezone
from app.core.clock import Clock
from app.core.config import Settings
from app.core.dependencies import get_clock, get_db, get_rate_limiter, get_settings
from app.core.permissions import Permission, require_permission
from app.core.rate_limit import InMemoryRateLimiter
from app.db.models import User
from app.services.calendar_month import CalendarMonth, calendar_month, month_days
from app.services.entitlements import require_feature
from app.services.transit_service import TransitBusyError, run_transit_calculation

PANCHANG_PATH = "/panchang"
_NO_STORE = {"Cache-Control": "no-store"}
_PROXY_HEADERS = ("forwarded", "x-forwarded-for", "x-forwarded-host", "x-forwarded-proto")
_WORK_SLOT = BoundedSemaphore(1)
_PER_MINUTE = 12


class PanchangRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")
    calendar: Literal["AD", "BS"]
    date: Annotated[str, Field(min_length=10, max_length=16)]
    latitude: Annotated[float, Field(strict=True, ge=-90, le=90, allow_inf_nan=False)]
    longitude: Annotated[float, Field(strict=True, ge=-180, le=180, allow_inf_nan=False)]
    timezone: Annotated[str, Field(min_length=1, max_length=80)]
    evaluation_utc: AwareDatetime | None = None

    @field_validator("evaluation_utc", mode="before")
    @classmethod
    def validate_instant(cls, value: object) -> object:
        if value is not None and (
            not isinstance(value, str) or "T" not in value or len(value) > 35
        ):
            raise ValueError("Evaluation requires an ISO UTC timestamp")
        return value


def _loopback(host: str | None, *, allow_localhost: bool = False) -> bool:
    if allow_localhost and host == "localhost":
        return True
    try:
        return host is not None and ip_address(host).is_loopback
    except ValueError:
        return False


def _local_request(request: Request) -> bool:
    try:
        origin_value = request.headers.get("origin")
        origin = urlsplit(origin_value or "")
        return (
            request.client is not None
            and _loopback(request.client.host)
            and _loopback(request.url.hostname, allow_localhost=True)
            and not any(header in request.headers for header in _PROXY_HEADERS)
            and (
                origin_value is None
                or (
                    origin.scheme in {"http", "https"}
                    and _loopback(origin.hostname, allow_localhost=True)
                )
            )
        )
    except ValueError:
        return False


def _error(status: int, code: str, *, retry_after: int | None = None) -> JSONResponse:
    headers = dict(_NO_STORE)
    if retry_after is not None:
        headers["Retry-After"] = str(retry_after)
    return JSONResponse(status_code=status, content={"detail": {"code": code}}, headers=headers)


class _PanchangRoute(APIRoute):
    def get_route_handler(self) -> Callable[[Request], Coroutine[Any, Any, Response]]:
        handler = super().get_route_handler()

        async def bounded(request: Request) -> Response:
            if not _local_request(request):
                return _error(404, "not_found")
            body = bytearray()
            try:
                async for chunk in request.stream():
                    if len(body) + len(chunk) > 1024:
                        return _error(413, "request_too_large")
                    body.extend(chunk)
            except ClientDisconnect:
                return _error(400, "invalid_request")

            async def receive() -> Message:
                return {"type": "http.request", "body": bytes(body), "more_body": False}

            try:
                response = await handler(Request(request.scope, receive))
            except RequestValidationError:
                return _error(422, "invalid_request")
            except HTTPException as exc:
                return JSONResponse(
                    status_code=exc.status_code,
                    content={"detail": exc.detail},
                    headers={**(exc.headers or {}), **_NO_STORE},
                )
            except Exception:
                return _error(500, "calculation_unavailable")
            response.headers.update(_NO_STORE)
            return response

        return bounded


router = APIRouter(route_class=_PanchangRoute)
_Reader = Annotated[User, Depends(require_permission(Permission.CHART_READ_OWN))]


@router.get(PANCHANG_PATH, status_code=204)
def panchang_availability(_current_user: _Reader) -> Response:
    return Response(status_code=204)


@router.post(PANCHANG_PATH, response_model=DailyPanchang)
def daily_panchang(
    request: PanchangRequest,
    current_user: _Reader,
    limiter: Annotated[InMemoryRateLimiter, Depends(get_rate_limiter)],
) -> DailyPanchang | Response:
    allowed, retry_after = limiter.check_rate_limit(f"panchang:{current_user.id}", _PER_MINUTE, 60)
    if not allowed:
        return _error(429, "rate_limited", retry_after=retry_after)
    if not _WORK_SLOT.acquire(blocking=False):
        return _error(503, "busy", retry_after=1)
    try:
        day = (
            parse_ad_date(request.date)
            if request.calendar == "AD"
            else bs_to_ad(BikramSambatDate.parse(request.date))
        )
        return calculate_daily_panchang(
            day,
            timezone=request.timezone,
            latitude=request.latitude,
            longitude=request.longitude,
            evaluation_utc=request.evaluation_utc,
        )
    except (CalendarDateError, CivilDateError, PanchangInputError) as exc:
        return _error(422, exc.code)
    except CalculationError:
        return _error(503, "source_unavailable")
    finally:
        _WORK_SLOT.release()


class MonthRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")
    calendar: Literal["AD", "BS"]
    date: Annotated[str, Field(min_length=10, max_length=16)]
    timezone: Annotated[str, Field(min_length=1, max_length=80)]


def _month_access(
    current_user: _Reader,
    db: Session = Depends(get_db),
    settings: Settings = Depends(get_settings),
    clock: Clock = Depends(get_clock),
) -> None:
    require_feature(db, settings, current_user.id, "calendar", clock.now())


@router.post(
    PANCHANG_PATH + "/month", response_model=CalendarMonth, dependencies=[Depends(_month_access)]
)
async def monthly_calendar(
    request: MonthRequest,
    current_user: _Reader,
    limiter: Annotated[InMemoryRateLimiter, Depends(get_rate_limiter)],
) -> CalendarMonth | Response:
    allowed, retry_after = limiter.check_rate_limit(f"calendar:{current_user.id}", 12, 60)
    if not allowed:
        return _error(429, "rate_limited", retry_after=retry_after)
    try:
        zone = load_timezone(request.timezone)
        days = month_days(request.calendar, request.date)
        return await run_transit_calculation(lambda: calendar_month(days, zone))
    except ZoneInfoNotFoundError:
        return _error(422, "invalid_timezone")
    except CalendarDateError as exc:
        return _error(422, exc.code)
    except TransitBusyError:
        return _error(503, "busy", retry_after=1)
