"""Role-based access control (RBAC) permissions and role mapping."""

from collections.abc import Callable
from enum import StrEnum
from typing import Any

from fastapi import Depends, HTTPException, status


class UserRole(StrEnum):
    """User roles supported by the system."""

    USER = "user"
    ASTROLOGER = "astrologer"
    ADMIN = "admin"


class Permission(StrEnum):
    """Fine-grained permission identifiers."""

    ACCOUNT_SELF = "account:self"
    PROFILE_MANAGE_OWN = "profile:manage_own"
    CHART_READ_OWN = "chart:read_own"
    CHAT_USE = "chat:use"
    ASTROLOGER_APPLY = "astrologer:apply"
    REVIEW_READ_QUEUE = "review:read_queue"
    REVIEW_DECIDE = "review:decide"
    MODERATION_REPORT_OWN = "moderation:report_own"
    MODERATION_READ = "moderation:read"
    MODERATION_DECIDE = "moderation:decide"
    KNOWLEDGE_AUTHOR = "knowledge:author"
    KNOWLEDGE_EDIT_CONTRIBUTIONS = "knowledge:edit_contributions"
    KNOWLEDGE_PUBLISH = "knowledge:publish"
    ADMIN_ASTROLOGERS_MANAGE = "admin:astrologers_manage"
    ADMIN_USERS_MANAGE = "admin:users_manage"
    ADMIN_AUDIT_READ = "admin:audit_read"
    ADMIN_METRICS_READ = "admin:metrics_read"
    ADMIN_CALCULATION_QUALITY_READ = "admin:calculation_quality_read"
    ADMIN_AI_QUALITY_READ = "admin:ai_quality_read"


# Complete mapping of roles to sets of allowed permissions
ROLE_PERMISSIONS: dict[UserRole, set[Permission]] = {
    UserRole.USER: {
        Permission.ACCOUNT_SELF,
        Permission.PROFILE_MANAGE_OWN,
        Permission.CHART_READ_OWN,
        Permission.CHAT_USE,
        Permission.MODERATION_REPORT_OWN,
        Permission.ASTROLOGER_APPLY,
    },
    UserRole.ASTROLOGER: {
        # Inherits user capabilities
        Permission.ACCOUNT_SELF,
        Permission.PROFILE_MANAGE_OWN,
        Permission.CHART_READ_OWN,
        Permission.CHAT_USE,
        Permission.MODERATION_REPORT_OWN,
        Permission.ASTROLOGER_APPLY,
        # Astrologer-specific capabilities
        Permission.REVIEW_READ_QUEUE,
        Permission.REVIEW_DECIDE,
        Permission.KNOWLEDGE_AUTHOR,
    },
    UserRole.ADMIN: {
        # All permissions
        perm
        for perm in Permission
    },
}


def has_permission(role: UserRole, permission: Permission) -> bool:
    """Check if a role possesses the specified permission."""
    perms = ROLE_PERMISSIONS.get(role, set())
    return permission in perms


def require_role(
    *allowed_roles: UserRole,
) -> Callable[..., Any]:
    """Dependency factory checking that the current user has one of the allowed roles."""
    from app.core.dependencies import get_current_user

    def _role_checker(current_user: Any = Depends(get_current_user)) -> Any:
        if current_user is None:
            raise HTTPException(
                status_code=status.HTTP_401_UNAUTHORIZED,
                detail="Authentication required",
                headers={"WWW-Authenticate": "Bearer"},
            )
        role = getattr(current_user, "role", None)
        if isinstance(role, str):
            try:
                role = UserRole(role)
            except ValueError:
                role = None

        if role not in allowed_roles:
            raise HTTPException(
                status_code=status.HTTP_403_FORBIDDEN,
                detail="Insufficient permissions",
            )
        return current_user

    return _role_checker


def require_permission(
    permission: Permission,
) -> Callable[..., Any]:
    """Dependency factory checking that current user's role has the required permission."""
    from app.core.dependencies import get_current_user

    def _permission_checker(current_user: Any = Depends(get_current_user)) -> Any:
        if current_user is None:
            raise HTTPException(
                status_code=status.HTTP_401_UNAUTHORIZED,
                detail="Authentication required",
                headers={"WWW-Authenticate": "Bearer"},
            )
        role = getattr(current_user, "role", None)
        if isinstance(role, str):
            try:
                role = UserRole(role)
            except ValueError:
                role = None

        if not role or not has_permission(role, permission):
            raise HTTPException(
                status_code=status.HTTP_403_FORBIDDEN,
                detail="Insufficient permissions",
            )
        return current_user

    return _permission_checker
