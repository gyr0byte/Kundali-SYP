"""Transaction-level advisory and row locking primitives.

Monotonic lock hierarchy (acquire strictly from lower to higher level):
- L1: ``lock_administration`` — ``pg_advisory_xact_lock(1263881796, 1)``
- L2: ``lock_knowledge_shared`` / ``lock_knowledge_exclusive`` —
      ``pg_advisory_xact_lock_shared`` / ``pg_advisory_xact_lock`` ``(1263881796, 2)``
- L3: ``lock_user`` — ``FOR NO KEY UPDATE`` on ``users``
- L4: ``AstrologerProfile`` (``FOR NO KEY UPDATE``)
- L5: ``BirthProfile`` (``FOR NO KEY UPDATE``)
- L6: Editorial-only knowledge row locks (``KnowledgeSource`` -> ``KnowledgeChunk`` ->
      ``KnowledgeDisplayApproval`` ``FOR UPDATE``)
- L7: ``ReviewItem`` (``FOR UPDATE``, ordered by ``id ASC``) -> ``ReviewDecision``
- L8: ``AlertSubscription`` -> ``TransitEvent`` (upsert) -> ``AlertNotification``.
      Alert operations lock the owner and, when personalised, the parent profile first.
      Profile changes already hold the profile lock and cascade to alert rows without
      taking a user row lock. A worker must commit between alert candidates.
The transit worker takes a session advisory lock (namespace, key 3) before
starting a batch. API and profile operations never request that lock.
"""

import uuid
from typing import Final

from sqlalchemy import select, text
from sqlalchemy.orm import Session

from app.core.permissions import UserRole
from app.db.models import User

# Fixed 32-bit application namespace ('KUND' = 0x4B554E44) for pg_advisory_xact_lock*.
ADVISORY_LOCK_NAMESPACE: Final[int] = 1263881796
ADMIN_LOCK_ID: Final[int] = 1
KNOWLEDGE_LIFECYCLE_LOCK_ID: Final[int] = 2


class AdministrativeAuthorizationError(ValueError):
    """The administrator lost authorization before the write could begin."""


def lock_administration(db: Session) -> None:
    """Serialize role and activity changes before reading state or locking a user (L1)."""
    if db.get_bind().dialect.name == "postgresql":
        db.execute(
            text("SELECT pg_advisory_xact_lock(:ns, :key)"),
            {"ns": ADVISORY_LOCK_NAMESPACE, "key": ADMIN_LOCK_ID},
        )


def lock_knowledge_shared(db: Session) -> None:
    """Acquire a shared transaction-level knowledge lifecycle advisory lock (L2, SELECT-only)."""
    if db.get_bind().dialect.name == "postgresql":
        db.execute(
            text("SELECT pg_advisory_xact_lock_shared(:ns, :key)"),
            {"ns": ADVISORY_LOCK_NAMESPACE, "key": KNOWLEDGE_LIFECYCLE_LOCK_ID},
        )


def lock_knowledge_exclusive(db: Session) -> None:
    """Acquire an exclusive transaction-level knowledge lifecycle advisory lock (L2)."""
    if db.get_bind().dialect.name == "postgresql":
        db.execute(
            text("SELECT pg_advisory_xact_lock(:ns, :key)"),
            {"ns": ADVISORY_LOCK_NAMESPACE, "key": KNOWLEDGE_LIFECYCLE_LOCK_ID},
        )


def lock_user(db: Session, user_id: uuid.UUID) -> User | None:
    """Use PostgreSQL FOR NO KEY UPDATE to allow foreign-key checks of the account (L3)."""
    return db.get(User, user_id, populate_existing=True, with_for_update={"key_share": True})


def require_active_admin(db: Session, actor_id: uuid.UUID) -> None:
    """Recheck the active admin via plain SELECT after taking the administration lock."""
    if (
        db.scalar(
            select(User.id)
            .where(
                User.id == actor_id,
                User.role == UserRole.ADMIN,
                User.is_active.is_(True),
                User.deleted_at.is_(None),
            )
            .execution_options(populate_existing=True)
        )
        is None
    ):
        raise AdministrativeAuthorizationError("Active administrator required")
