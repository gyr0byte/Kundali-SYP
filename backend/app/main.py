"""FastAPI application entry point."""

import logging
import re
from collections.abc import AsyncGenerator, Awaitable, Callable
from contextlib import asynccontextmanager

from fastapi import APIRouter, FastAPI, Request, status
from fastapi.exception_handlers import request_validation_exception_handler
from fastapi.exceptions import RequestValidationError
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import JSONResponse, Response
from pydantic import ValidationError
from pydantic_settings import SettingsError
from sqlalchemy import make_url
from sqlalchemy.exc import ArgumentError

from app.ai.hosted_config import configured_demo
from app.ai.hosted_study import StudyAssistant
from app.api.v1.admin import AI_QUALITY_PATH, CALCULATION_QUALITY_PATH
from app.api.v1.admin import router as admin_router
from app.api.v1.admin_knowledge import router as admin_knowledge_router
from app.api.v1.alerts import ALERTS_PATH
from app.api.v1.alerts import router as alerts_router
from app.api.v1.analytics import router as analytics_router
from app.api.v1.astrologer import router as astrologer_router
from app.api.v1.auth import router as auth_router
from app.api.v1.billing import router as billing_router
from app.api.v1.birthplaces import router as birthplaces_router
from app.api.v1.charts import router as charts_router
from app.api.v1.chat import CHAT_PATH
from app.api.v1.chat import router as chat_router
from app.api.v1.contributions import CONTRIBUTION_PATHS, academic_router
from app.api.v1.contributions import router as contributions_router
from app.api.v1.conversations import CONVERSATIONS_PATH
from app.api.v1.conversations import router as conversations_router
from app.api.v1.growth import router as growth_router
from app.api.v1.hosted_assistant import ADMIN_DEMO_PATH, ASSISTANT_DEMO_PATH
from app.api.v1.hosted_assistant import router as hosted_assistant_router
from app.api.v1.marketplace import router as marketplace_router
from app.api.v1.milan import _local_request
from app.api.v1.milan import router as milan_router
from app.api.v1.moderation import MODERATION_PATH, REPORTS_PATH
from app.api.v1.moderation import router as moderation_router
from app.api.v1.panchang import PANCHANG_PATH
from app.api.v1.panchang import router as panchang_router
from app.api.v1.privacy import EXPORT_PATH
from app.api.v1.privacy import router as privacy_router
from app.api.v1.profiles import router as profiles_router
from app.api.v1.quality_operations import router as quality_operations_router
from app.api.v1.review_agreement import router as agreement_router
from app.api.v1.reviews import router as reviews_router
from app.api.v1.subscriptions import router as subscriptions_router
from app.api.v1.transits import TRANSITS_PATH
from app.api.v1.transits import router as transits_router
from app.calc.bikram_sambat import CALENDAR_DATE_ERROR_CODES
from app.core.config import Settings, get_settings
from app.core.security import validate_fernet_key
from app.knowledge.tier1_scope import DemoDatabase, demo_database

_PROFILE_INPUT_CODES = CALENDAR_DATE_ERROR_CODES | {
    "dst_gap",
    "dst_overlap",
    "invalid_birthplace",
    "missing_birthplace",
}
_PASSWORD_MANAGEMENT_PATHS = {
    "/api/v1/auth/forgot-password",
    "/api/v1/auth/reset-password",
    "/api/v1/auth/change-password",
}


def _tier1_demo_scope(settings: Settings) -> DemoDatabase | None:
    match = re.fullmatch(
        r"(kundali_tier1_[a-z0-9_]{1,32}):([1-9][0-9]{0,9})",
        settings.TIER1_ACADEMIC_DEMO_DATABASE or "",
    )
    if (
        settings.ENVIRONMENT not in {"dev", "test"}
        or match is None
        or not settings.KUNDALI_EDITORIAL_DATABASE_URL
    ):
        return None
    database, oid = match.groups()
    try:
        urls = (make_url(settings.DATABASE_URL), make_url(settings.KUNDALI_EDITORIAL_DATABASE_URL))
        if (
            any(
                url.get_backend_name() != "postgresql"
                or url.host != "127.0.0.1"
                or url.database != database
                for url in urls
            )
            or urls[0].port != urls[1].port
            or urls[0].username == urls[1].username
        ):
            return None
    except (ArgumentError, ValueError):
        return None
    return DemoDatabase(database, int(oid))


def _isolated_study_database(settings: Settings) -> bool:
    try:
        url = make_url(settings.DATABASE_URL)
        return (
            url.drivername == "postgresql+psycopg"
            and url.host == "127.0.0.1"
            and url.port is not None
            and url.database == "kundali_academic_demo"
            and url.username == "kundali_dev_app"
            and not url.query
            and bool(settings.KUNDALI_DB_CA_FILE)
        )
    except (ArgumentError, ValueError):
        return False


def create_app(settings: Settings | None = None) -> FastAPI:
    """Application factory configuring routers, middleware, and lifespan checks."""
    try:
        app_settings = settings if settings is not None else get_settings()
    except ValidationError as exc:
        fields = sorted({str(err["loc"][0]) for err in exc.errors() if err.get("loc")})
        detail = f" ({', '.join(fields)})" if fields else ""
        raise RuntimeError(
            f"Application refused to start: invalid or missing configuration{detail}"
        ) from None
    except SettingsError:
        raise RuntimeError(
            "Application refused to start: invalid environment configuration format"
        ) from None

    @asynccontextmanager
    async def lifespan(app: FastAPI) -> AsyncGenerator[None, None]:
        # Startup validation: App MUST refuse to start without valid secrets/keys
        if not app_settings.JWT_SECRET or len(app_settings.JWT_SECRET.strip()) < 32:
            raise RuntimeError(
                "Application refused to start: JWT_SECRET must be at least 32 characters"
            )
        try:
            validate_fernet_key(app_settings.ENCRYPTION_KEY)
        except ValueError:
            raise RuntimeError(
                "Application refused to start: ENCRYPTION_KEY must be a valid Fernet key"
            ) from None
        if app_settings.UNIFIED_V2_DEMO:
            from app.db.session import get_session_factory
            from app.services.unified import unified

            with get_session_factory()() as session:
                if not unified(session, app_settings):
                    raise RuntimeError("Unverified unified database identity or privileges")
        yield

    app = FastAPI(
        title="Kundali API",
        version="0.1.0",
        description="Deterministic Vedic astrology calculation and grounded platform backend",
        lifespan=lifespan,
    )

    # CORS middleware configuration
    if app_settings.CORS_ALLOWED_ORIGINS:
        app.add_middleware(
            CORSMiddleware,
            allow_origins=app_settings.CORS_ALLOWED_ORIGINS,
            allow_credentials=True,
            allow_methods=["*"],
            allow_headers=["*"],
            expose_headers=[
                "Location",
                "Retry-After",
                "X-Kundali-Review-Invitation",
                "X-Kundali-Context",
            ],
        )

    tier1_scope = _tier1_demo_scope(app_settings)

    # Mount API v1 router
    api_v1 = APIRouter(prefix="/api/v1")
    api_v1.include_router(auth_router)
    api_v1.include_router(admin_router)
    api_v1.include_router(subscriptions_router)
    if app_settings.ENVIRONMENT == "test" and app_settings.ANALYTICS_DEMO:
        api_v1.include_router(analytics_router)
    if app_settings.ENVIRONMENT == "test" and app_settings.MARKETPLACE_DEMO:
        api_v1.include_router(marketplace_router)
    if app_settings.ENVIRONMENT == "test" and app_settings.BILLING_SANDBOX:
        api_v1.include_router(billing_router)
        if app_settings.GROWTH_DEMO:
            api_v1.include_router(growth_router)
    api_v1.include_router(admin_knowledge_router)
    api_v1.include_router(alerts_router)
    api_v1.include_router(astrologer_router)
    api_v1.include_router(birthplaces_router)
    api_v1.include_router(privacy_router)
    api_v1.include_router(profiles_router)
    api_v1.include_router(charts_router)
    api_v1.include_router(chat_router)
    if app_settings.ENVIRONMENT == "dev":
        from functools import partial

        from app.ai.reading_study import configured_reading

        study = configured_reading(app_settings)
        if study is not None:
            from app.ai.reading_graph import qualify

            app.state.qualify_reading = partial(qualify, study)
    api_v1.include_router(conversations_router)
    if app_settings.HOSTED_ASSISTANT_DEMO_ENABLED and app_settings.ENVIRONMENT in {"dev", "test"}:
        demo = configured_demo()
        if isinstance(demo.assistant, StudyAssistant) and not _isolated_study_database(
            app_settings
        ):
            raise RuntimeError("Hosted study requires the isolated academic demo database")
        app.state.hosted_assistant_demo = demo
        app.state.hosted_assistant_origin = app_settings.KUNDALI_FRONTEND_ORIGIN
        api_v1.include_router(hosted_assistant_router)
    if app_settings.MILAN_ACADEMIC_DEMO_ENABLED and app_settings.ENVIRONMENT in {"dev", "test"}:
        api_v1.include_router(milan_router)
    api_v1.include_router(contributions_router)
    if tier1_scope is not None:
        api_v1.include_router(academic_router)
    api_v1.include_router(moderation_router)
    if app_settings.PANCHANG_ACADEMIC_DEMO_ENABLED and app_settings.ENVIRONMENT in {"dev", "test"}:
        api_v1.include_router(panchang_router)
    api_v1.include_router(reviews_router)
    if app_settings.REVIEW_AGREEMENT_ENABLED:
        api_v1.include_router(agreement_router)
    if app_settings.QUALITY_TELEMETRY_ENABLED:
        api_v1.include_router(quality_operations_router)
    api_v1.include_router(transits_router)
    app.include_router(api_v1)

    @app.middleware("http")
    async def prevent_private_response_caching(
        request: Request,
        call_next: Callable[[Request], Awaitable[Response]],
    ) -> Response:
        if app_settings.UNIFIED_V2_DEMO and (
            not _local_request(request)
            or request.headers.get("host") != "127.0.0.1:8471"
            or request.headers.get("origin", app_settings.KUNDALI_FRONTEND_ORIGIN)
            != app_settings.KUNDALI_FRONTEND_ORIGIN
            or any(k.startswith("x-forwarded-") for k in request.headers)
        ):
            return Response(status_code=403, headers={"Cache-Control": "no-store"})
        bounded_request = request.url.path.startswith(
            ("/api/v1/analytics", "/api/v1/marketplace", "/api/v1/billing", "/api/v1/admin/billing")
        )
        if bounded_request:
            length = request.headers.get("content-length", "0")
            if (
                "transfer-encoding" in request.headers
                or not length.isascii()
                or not length.isdecimal()
                or len(length) > 5
                or int(length) > 6144
                or len(request.url.query) > 512
            ):
                return JSONResponse(
                    {"detail": "Invalid request"},
                    status_code=413,
                    headers={"Cache-Control": "no-store"},
                )
        token = demo_database.set(
            tier1_scope if tier1_scope is not None and _local_request(request) else None
        )
        try:
            response = await call_next(request)
        except Exception as exc:
            if (
                not app_settings.UNIFIED_V2_DEMO
                and not bounded_request
                and app_settings.ENVIRONMENT in {"dev", "test"}
            ):
                raise
            # A server traceback can include validation inputs and driver diagnostics.
            logging.getLogger(__name__).error("request_failed %s", type(exc).__name__)
            return JSONResponse(
                status_code=500,
                content={"detail": "Internal server error"},
                headers={"Cache-Control": "no-store"},
            )
        finally:
            demo_database.reset(token)
        path = request.url.path
        if (
            "authorization" in request.headers
            or path.startswith("/api/v1/auth/")
            or path.rstrip("/") in {CHAT_PATH, EXPORT_PATH, "/api/v1/me"}
            or path == TRANSITS_PATH
            or path.rstrip("/") == f"/api/v1{PANCHANG_PATH}"
            or path.startswith(TRANSITS_PATH + "/")
            or path == ALERTS_PATH
            or path.startswith(ALERTS_PATH + "/")
            or path == CONVERSATIONS_PATH
            or path.startswith(CONVERSATIONS_PATH + "/")
            or path.rstrip("/") in {CALCULATION_QUALITY_PATH, AI_QUALITY_PATH}
            or (
                path.startswith("/api/v1/charts/")
                and path.rstrip("/").endswith(("/dasha", "/report-readings"))
            )
            or (path.startswith("/api/v1/charts/") and path.rstrip("/").endswith("/transits"))
            or path.startswith(
                (
                    "/api/v1/reviews",
                    "/api/v1/review/",
                    "/api/v1/analytics",
                    "/api/v1/marketplace",
                    "/api/v1/billing",
                    "/api/v1/admin/billing",
                    "/api/v1/subscription",
                    "/api/v1/admin/subscription",
                    "/api/v1/admin/reviews",
                    "/api/v1/admin/quality-operations",
                    f"/api/v1{ASSISTANT_DEMO_PATH}",
                    f"/api/v1{ADMIN_DEMO_PATH}",
                    "/api/v1/admin/knowledge",
                    REPORTS_PATH,
                    MODERATION_PATH,
                    *CONTRIBUTION_PATHS,
                )
            )
        ):
            response.headers["Cache-Control"] = "no-store"
        return response

    @app.exception_handler(RequestValidationError)
    async def profile_sanitized_validation_handler(
        request: Request, exc: RequestValidationError
    ) -> Response:
        """Keep sensitive submitted inputs out of validation errors."""
        if request.url.path.startswith(CONTRIBUTION_PATHS):
            return JSONResponse(
                status_code=422,
                content={"code": "contribution_invalid", "detail": "Invalid contribution request"},
            )
        if request.url.path.rstrip("/") in _PASSWORD_MANAGEMENT_PATHS:
            return JSONResponse(
                status_code=status.HTTP_422_UNPROCESSABLE_CONTENT,
                content={"detail": "Invalid password management request"},
            )
        if request.url.path.startswith("/api/v1/auth/"):
            return JSONResponse(
                status_code=422, content={"detail": "Invalid authentication request"}
            )
        if request.url.path.rstrip("/") == CHAT_PATH or (
            request.url.path == CONVERSATIONS_PATH
            or request.url.path.startswith(CONVERSATIONS_PATH + "/")
        ):
            return JSONResponse(
                status_code=status.HTTP_422_UNPROCESSABLE_CONTENT,
                content={"code": "invalid_request", "detail": "Invalid chat request"},
            )
        if request.url.path.startswith(
            (
                "/api/v1/profiles",
                "/api/v1/charts",
                "/api/v1/birthplaces",
                "/api/v1/reviews",
                "/api/v1/review/",
                "/api/v1/analytics",
                "/api/v1/marketplace",
                "/api/v1/billing",
                "/api/v1/admin/billing",
                "/api/v1/subscription",
                "/api/v1/admin/subscription",
                "/api/v1/admin/reviews",
                "/api/v1/admin/knowledge",
                REPORTS_PATH,
                MODERATION_PATH,
                TRANSITS_PATH,
                ALERTS_PATH,
            )
        ):
            sanitized_detail = [
                {
                    "type": str(err.get("type", "validation_error")),
                    "loc": list(err.get("loc", ())),
                    "msg": str(err.get("msg", "Invalid input")),
                }
                for err in exc.errors()
            ]
            input_error = next(
                (err["type"] for err in sanitized_detail if err["type"] in _PROFILE_INPUT_CODES),
                None,
            )
            return JSONResponse(
                status_code=status.HTTP_422_UNPROCESSABLE_CONTENT,
                content={
                    "detail": sanitized_detail,
                    **({"code": input_error} if input_error else {}),
                },
            )
        return await request_validation_exception_handler(request, exc)

    @app.get("/health", tags=["system"])
    def health_check() -> dict[str, str]:
        """Health check endpoint."""
        return {"status": "ok"}

    return app
