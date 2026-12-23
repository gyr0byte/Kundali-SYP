"""Transactional, password-confirmed live account erasure."""

from datetime import timedelta
from uuid import UUID

from sqlalchemy import delete, select, text
from sqlalchemy.orm import Session

from app.core.clock import Clock, ensure_utc
from app.core.config import Settings
from app.core.permissions import UserRole
from app.core.security import verify_password
from app.db.models import BirthProfile, User
from app.services.account_locks import lock_administration, lock_knowledge_exclusive, lock_user
from app.services.audit_service import log_action


class ErasureUnauthorized(Exception):
    """A current account or its password could not be verified."""


class ErasureLastAdmin(Exception):
    """Deletion would remove the last active administrator."""


class ErasureUnavailable(Exception):
    """The database cannot yet perform the required erasure lifecycle."""


def erase_account(
    db: Session,
    owner_id: UUID,
    role: UserRole,
    password: str,
    clock: Clock,
    settings: Settings | None = None,
) -> None:
    if db.get_bind().dialect.name != "postgresql":
        raise ErasureUnavailable
    # Keep the catalog check and DELETE in the same transaction. The table lock
    # is compatible with ordinary writers and prevents removal of the trigger.
    db.execute(text("SET LOCAL lock_timeout = '5s'"))
    db.execute(text("SET LOCAL statement_timeout = '30s'"))
    lock_administration(db)
    lock_knowledge_exclusive(db)
    db.execute(text("LOCK TABLE public.users IN ROW EXCLUSIVE MODE"))
    if not db.scalar(
        text("""
        SELECT EXISTS(SELECT FROM pg_catalog.pg_trigger
            WHERE tgrelid = 'public.users'::regclass AND tgname = 'minimise_deleted_account'
              AND tgtype = 11 AND tgenabled IN ('O', 'A')
              AND tgfoid = to_regprocedure('public.minimise_deleted_account()')
              AND NOT has_function_privilege(current_user, tgfoid, 'EXECUTE'))
          AND current_setting('session_replication_role') = 'origin'
    """)
    ):
        raise ErasureUnavailable
    account = lock_user(db, owner_id)
    if (
        account is None
        or not account.is_active
        or account.deleted_at is not None
        or account.role != role
    ):
        raise ErasureUnauthorized
    now = clock.now()
    locked_until = ensure_utc(account.locked_until)
    if locked_until is not None and locked_until > now:
        raise ErasureUnauthorized
    if not verify_password(password, account.password_hash):
        account.failed_login_attempts += 1
        if account.failed_login_attempts >= (settings.LOCKOUT_THRESHOLD if settings else 5):
            account.locked_until = now + timedelta(
                minutes=settings.LOCKOUT_MINUTES if settings else 15
            )
            log_action(
                db,
                "auth:lockout",
                actor_id=owner_id,
                target_type="user",
                target_id=str(owner_id),
                metadata={"reason": "too_many_failed_attempts"},
            )
        db.commit()
        raise ErasureUnauthorized
    if (
        account.role == UserRole.ADMIN
        and db.scalar(
            select(User.id)
            .where(
                User.role == UserRole.ADMIN,
                User.is_active.is_(True),
                User.deleted_at.is_(None),
                User.id != owner_id,
            )
            .limit(1)
        )
        is None
    ):
        raise ErasureLastAdmin
    # A profile edit or chart write already in progress can finish before we
    # delete its records. Nothing waits on the scheduler's session lock.
    db.scalars(
        select(BirthProfile.id)
        .where(BirthProfile.owner_id == owner_id)
        .order_by(BirthProfile.id)
        .with_for_update(key_share=True)
    ).all()
    from app.services.marketplace import remove_access

    remove_access(db, owner_id, owner_id, now, "erasure")
    deleted = db.scalar(delete(User).where(User.id == owner_id).returning(User.id))
    if deleted != owner_id:
        raise ErasureUnavailable
    db.commit()
