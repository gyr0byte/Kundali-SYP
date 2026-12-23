"""Core FastAPI dependencies for authentication, database, and system services."""

from collections.abc import Generator
from typing import Any

from fastapi import Depends, HTTPException, status
from fastapi.security import HTTPAuthorizationCredentials, HTTPBearer
from sqlalchemy import select
from sqlalchemy.exc import SQLAlchemyError
from sqlalchemy.orm import Session

from app.core.clock import Clock, SystemClock
from app.core.config import Settings, get_settings
from app.core.permissions import Permission, UserRole, require_permission
from app.core.rate_limit import InMemoryRateLimiter
from app.core.security import decode_access_token
from app.db.connection import (
    DatabaseConfigurationError,
    DatabaseConnectionError,
    EditorialDatabaseUnavailableError,
)
from app.db.session import get_db, get_editorial_session_factory

__all__ = [
    "get_clock",
    "get_current_user",
    "get_db",
    "get_editorial_db",
    "get_owned_or_404",
    "get_rate_limiter",
    "get_settings",
]

# Bearer token security scheme
oauth2_scheme = HTTPBearer(auto_error=False)

# Singleton instances
_system_clock = SystemClock()
_rate_limiter = InMemoryRateLimiter(clock=_system_clock)


def get_clock() -> Clock:
    """Dependency returning system clock."""
    return _system_clock


def get_rate_limiter() -> InMemoryRateLimiter:
    """Dependency returning application rate limiter."""
    return _rate_limiter


def get_current_user(
    auth: HTTPAuthorizationCredentials | None = Depends(oauth2_scheme),
    db: Session = Depends(get_db),
    settings: Settings = Depends(get_settings),
) -> Any:
    """Decode JWT access token and return the authenticated user."""
    if not auth or not auth.credentials:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Authentication required",
            headers={"WWW-Authenticate": "Bearer"},
        )

    try:
        payload = decode_access_token(auth.credentials, secret=settings.JWT_SECRET)
    except Exception:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Invalid or expired token",
            headers={"WWW-Authenticate": "Bearer"},
        ) from None

    user_id = payload.get("sub")
    if not user_id:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Invalid token payload",
            headers={"WWW-Authenticate": "Bearer"},
        )

    import uuid

    try:
        user_uuid = uuid.UUID(str(user_id))
        family_id = uuid.UUID(str(payload.get("sid")))
    except (ValueError, TypeError):
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Invalid session identifier",
            headers={"WWW-Authenticate": "Bearer"},
        ) from None

    from app.db.models import RefreshToken, User

    # Rotation keeps the family alive. Logout, replay and recovery revoke it.
    active_session = (
        select(RefreshToken.id)
        .where(
            RefreshToken.user_id == user_uuid,
            RefreshToken.family_id == family_id,
            RefreshToken.revoked_at.is_(None),
        )
        .exists()
    )
    user = db.scalar(select(User).where(User.id == user_uuid, active_session))
    if not user:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Invalid or expired session",
            headers={"WWW-Authenticate": "Bearer"},
        )

    if settings.UNIFIED_V2_DEMO and not user.email.endswith("@example.com"):
        raise HTTPException(status_code=403, detail="Unavailable")
    if not getattr(user, "is_active", True):
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="User account is deactivated",
            headers={"WWW-Authenticate": "Bearer"},
        )

    if user.role == UserRole.ADMIN and payload.get("role") != UserRole.ADMIN:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Sign in again to access this account",
            headers={"WWW-Authenticate": "Bearer"},
        )

    db.info["chat_session"] = family_id
    db.info["chat_admin_token"] = payload.get("role") == UserRole.ADMIN
    return user


def get_owned_or_404[T](
    model: type[T],
    item_id: Any,
    owner_id: Any,
    db: Session,
    owner_field: str = "owner_id",
) -> T:
    """Fetch an item by ID and verify ownership.

    Returns HTTP 404 for missing or non-owned resources.
    """
    item = db.get(model, item_id)
    if not item:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Item not found")

    item_owner = getattr(item, owner_field, None)
    if str(item_owner) != str(owner_id):
        # Return 404 to avoid leaking existence of another user's resource
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Item not found")

    return item


def get_editorial_db(
    _admin: Any = Depends(require_permission(Permission.KNOWLEDGE_PUBLISH)),
    settings: Settings = Depends(get_settings),
) -> Generator[Session, None, None]:
    """Yield an isolated session using KUNDALI_EDITORIAL_DATABASE_URL after admin auth."""
    try:
        factory = get_editorial_session_factory(settings)
        session = factory()
    except (
        EditorialDatabaseUnavailableError,
        DatabaseConfigurationError,
        DatabaseConnectionError,
        SQLAlchemyError,
    ):
        raise HTTPException(
            status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
            detail={
                "code": "editorial_unavailable",
                "message": "Editorial administration is currently unavailable.",
            },
        ) from None
    try:
        yield session
    except Exception:
        try:
            session.rollback()
        except Exception:
            pass
        raise
    finally:
        try:
            session.close()
        except Exception:
            pass
