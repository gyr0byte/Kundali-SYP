"""Transactional enqueue and bounded delivery of account email."""

from dataclasses import dataclass, field
from datetime import datetime, timedelta
from uuid import UUID, uuid4

from pydantic import ValidationError
from sqlalchemy import delete, select, update
from sqlalchemy.orm import Session, sessionmaker

from app.core.clock import Clock, ensure_utc
from app.core.config import MailSettings
from app.core.mailer import DeliveryResult, DeliveryState, EmailMessage, Mailer
from app.core.security import DecryptionError, decrypt_text, encrypt_text
from app.db.models import EmailOutbox, EmailPriority, PasswordResetToken, User
from app.services.email_templates import account_email

_SECURITY_NOTICE_TTL = timedelta(hours=1)
_SECURITY_NOTICE_BACKLOG = 5
_LEASE = timedelta(minutes=2)


def enqueue_account_email(
    db: Session,
    *,
    user: User,
    now: datetime,
    settings: MailSettings,
    reset: PasswordResetToken | None = None,
    raw_token: str | None = None,
) -> None:
    """Called inside the account mutation transaction, after locking the account."""
    if settings.MAIL_PROVIDER == "disabled":
        return
    key = settings.MAIL_OUTBOX_KEY
    if not key or (reset is None) != (raw_token is None):
        raise ValueError("Invalid email enqueue configuration")
    if reset is None:
        # Keep the newest notifications if repeated changes outpace the sender.
        older = (
            select(EmailOutbox.id)
            .where(
                EmailOutbox.user_id == user.id,
                EmailOutbox.priority == EmailPriority.PASSWORD_CHANGED,
            )
            .order_by(EmailOutbox.expires_at.desc(), EmailOutbox.id)
            .offset(_SECURITY_NOTICE_BACKLOG - 1)
        )
        db.execute(delete(EmailOutbox).where(EmailOutbox.id.in_(older)))
    message = account_email(
        settings, recipient=user.email, language=user.language, reset_token=raw_token
    )
    db.add(
        EmailOutbox(
            id=uuid4(),
            user_id=user.id,
            reset_token_id=reset.id if reset else None,
            payload_enc=encrypt_text(message.model_dump_json(), key),
            priority=EmailPriority.RECOVERY if reset else EmailPriority.PASSWORD_CHANGED,
            available_at=now,
            expires_at=reset.expires_at if reset else now + _SECURITY_NOTICE_TTL,
            attempts=0,
        )
    )


def cancel_recovery(
    db: Session, user_id: UUID, now: datetime, *, cancel_all_mail: bool = False
) -> None:
    db.execute(
        update(PasswordResetToken)
        .where(PasswordResetToken.user_id == user_id, PasswordResetToken.used_at.is_(None))
        .values(used_at=now)
    )
    jobs = delete(EmailOutbox).where(EmailOutbox.user_id == user_id)
    if not cancel_all_mail:
        jobs = jobs.where(EmailOutbox.priority == EmailPriority.RECOVERY)
    db.execute(jobs)


@dataclass(frozen=True)
class DeliveryClaim:
    job_id: UUID
    claim_id: UUID
    attempts: int
    expires_at: datetime
    payload: bytes = field(repr=False)


def _purge_expired(db: Session, now: datetime) -> None:
    expired = (
        select(EmailOutbox.id)
        .where(EmailOutbox.expires_at <= now)
        .order_by(EmailOutbox.expires_at)
        .limit(100)
        .with_for_update(skip_locked=True)
    )
    db.execute(delete(EmailOutbox).where(EmailOutbox.id.in_(expired)))


def _claim_next(db: Session, now: datetime, attempts_limit: int) -> DeliveryClaim | None:
    job = db.scalars(
        select(EmailOutbox)
        .where(EmailOutbox.available_at <= now, EmailOutbox.expires_at > now)
        .order_by(EmailOutbox.priority, EmailOutbox.available_at, EmailOutbox.id)
        .limit(1)
        .with_for_update(skip_locked=True)
    ).first()
    if job is None:
        return None
    # Lock only the outbox row. Plain, narrow reads avoid reversing the auth lock order.
    active = db.scalar(
        select(User.id).where(
            User.id == job.user_id, User.is_active.is_(True), User.deleted_at.is_(None)
        )
    )
    if active is None or job.attempts >= attempts_limit:
        db.delete(job)
        return None
    if job.reset_token_id:
        current = db.scalar(
            select(PasswordResetToken.id).where(
                PasswordResetToken.id == job.reset_token_id,
                PasswordResetToken.used_at.is_(None),
                PasswordResetToken.expires_at > now,
            )
        )
        if current is None:
            db.delete(job)
            return None
    job.claim_id = uuid4()
    job.available_at = now + _LEASE
    job.attempts += 1
    expires_at = ensure_utc(job.expires_at)
    assert expires_at is not None  # The database column is non-nullable.
    return DeliveryClaim(job.id, job.claim_id, job.attempts, expires_at, job.payload_enc)


def _finish(
    db: Session, claim: DeliveryClaim, result: DeliveryResult, now: datetime, settings: MailSettings
) -> None:
    match = (EmailOutbox.id == claim.job_id, EmailOutbox.claim_id == claim.claim_id)
    retry_at = now + timedelta(
        seconds=max(
            settings.MAIL_RETRY_BASE_SECONDS * 2 ** (claim.attempts - 1),
            min(result.retry_after_seconds or 0, 86400),
        )
    )
    if (
        result.state in {DeliveryState.RETRY, DeliveryState.THROTTLED}
        and claim.attempts < settings.MAIL_MAX_ATTEMPTS
        and retry_at < claim.expires_at
    ):
        db.execute(update(EmailOutbox).where(*match).values(available_at=retry_at, claim_id=None))
    else:
        db.execute(delete(EmailOutbox).where(*match))


def deliver_next(
    factory: sessionmaker[Session], *, settings: MailSettings, clock: Clock, mailer: Mailer
) -> DeliveryState | None:
    """Send one due job. A process crash leaves a lease for bounded recovery."""
    key = settings.MAIL_OUTBOX_KEY
    if settings.MAIL_PROVIDER == "disabled" or key is None:
        return None
    with factory.begin() as db:
        _purge_expired(db, clock.now())
    with factory.begin() as db:
        claim = _claim_next(db, clock.now(), settings.MAIL_MAX_ATTEMPTS)
    if claim is None:
        return None
    try:
        message = EmailMessage.model_validate_json(decrypt_text(claim.payload, key))
    except (ValidationError, DecryptionError):
        result = DeliveryResult(DeliveryState.REJECTED)
    else:
        # Confirm the lease still exists after decrypting. This read closes before I/O.
        with factory() as db:
            current = db.scalar(
                select(EmailOutbox.id).where(
                    EmailOutbox.id == claim.job_id,
                    EmailOutbox.claim_id == claim.claim_id,
                    EmailOutbox.expires_at > clock.now(),
                )
            )
        if current is None or clock.now() >= claim.expires_at:
            return None
        result = mailer.send(message, claim.job_id)
    with factory.begin() as db:
        _finish(db, claim, result, clock.now(), settings)
    return result.state
