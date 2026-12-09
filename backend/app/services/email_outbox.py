"""Transactional enqueue and bounded delivery of account email."""

from dataclasses import dataclass, field
from datetime import datetime, timedelta
from uuid import UUID, uuid4

from pydantic import ValidationError
from sqlalchemy import delete, func, select, update
from sqlalchemy.dialects.postgresql import insert as pg_insert
from sqlalchemy.dialects.sqlite import insert as sqlite_insert
from sqlalchemy.orm import Session, sessionmaker

from app.calc.transits import IngressEvent, StationEvent
from app.core.clock import Clock, ensure_utc
from app.core.config import MailSettings
from app.core.mailer import DeliveryResult, DeliveryState, EmailMessage, Mailer
from app.core.security import DecryptionError, decrypt_text, encrypt_text
from app.db.models import (
    AlertNotification,
    AlertSubscription,
    EmailOutbox,
    EmailPriority,
    EmailProviderCooldown,
    PasswordResetToken,
    TransitEmailDelivery,
    User,
)
from app.services.email_templates import account_email, transit_email

_SECURITY_NOTICE_TTL = timedelta(hours=1)
_SECURITY_NOTICE_BACKLOG = 5
_LEASE = timedelta(minutes=2)


def transit_email_expiry(
    settings: MailSettings, event: IngressEvent | StationEvent, now: datetime
) -> datetime | None:
    expiry = event.at_utc + timedelta(hours=settings.TRANSIT_EMAIL_MAX_AGE_HOURS)
    return expiry if settings.transit_email_simulation and event.at_utc <= now < expiry else None


def enqueue_transit_email(
    db: Session,
    *,
    user: User,
    notification_id: UUID,
    event: IngressEvent | StationEvent,
    now: datetime,
    expires_at: datetime,
    settings: MailSettings,
) -> None:
    """Use the scheduler transaction and its account lock for consent and deduplication."""
    today = TransitEmailDelivery.queued_at > now - timedelta(days=1)
    recent = select(func.count()).select_from(TransitEmailDelivery).where(today)
    if (db.scalar(recent) or 0) >= settings.TRANSIT_EMAIL_DAILY_LIMIT or (
        db.scalar(recent.where(TransitEmailDelivery.user_id == user.id)) or 0
    ) >= settings.TRANSIT_EMAIL_ACCOUNT_DAILY_LIMIT:
        return
    pending = (
        select(func.count())
        .select_from(EmailOutbox)
        .where(
            EmailOutbox.user_id == user.id,
            EmailOutbox.priority == EmailPriority.TRANSIT,
            EmailOutbox.expires_at > now,
        )
    )
    if (db.scalar(pending) or 0) >= settings.TRANSIT_EMAIL_PENDING_LIMIT:
        return
    insert = pg_insert if db.get_bind().dialect.name == "postgresql" else sqlite_insert
    claimed = db.scalar(
        insert(TransitEmailDelivery)
        .values(user_id=user.id, event_id=event.event_id, queued_at=now)
        .on_conflict_do_nothing(
            index_elements=[TransitEmailDelivery.user_id, TransitEmailDelivery.event_id]
        )
        .returning(TransitEmailDelivery.user_id)
    )
    if claimed is None:
        return
    key = settings.MAIL_OUTBOX_KEY
    if key is None:
        raise ValueError("Transit email simulation requires an outbox key")
    message = transit_email(settings, recipient=user.email, language=user.language, event=event)
    db.add(
        EmailOutbox(
            id=uuid4(),
            user_id=user.id,
            notification_id=notification_id,
            priority=EmailPriority.TRANSIT,
            attempts=0,
            available_at=now,
            expires_at=expires_at,
            payload_enc=encrypt_text(message.model_dump_json(), key),
        )
    )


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
    priority: int
    payload: bytes = field(repr=False)


@dataclass
class TransitDeliveryBudget:
    """Maximum transit attempts allowed in a single worker invocation."""

    remaining: int


def _purge_expired(db: Session, now: datetime) -> None:
    expired = (
        select(EmailOutbox.id)
        .where(EmailOutbox.expires_at <= now)
        .order_by(EmailOutbox.expires_at)
        .limit(100)
        .with_for_update(skip_locked=True)
    )
    db.execute(delete(EmailOutbox).where(EmailOutbox.id.in_(expired)))


def _claim_next(
    db: Session, now: datetime, attempts_limit: int, allow_transit: bool
) -> DeliveryClaim | None:
    due = select(EmailOutbox).where(EmailOutbox.available_at <= now, EmailOutbox.expires_at > now)
    if not allow_transit:
        due = due.where(EmailOutbox.priority < EmailPriority.TRANSIT)
    job = db.scalars(
        due.order_by(EmailOutbox.priority, EmailOutbox.available_at, EmailOutbox.id)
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
    return DeliveryClaim(
        job.id, job.claim_id, job.attempts, expires_at, job.priority, job.payload_enc
    )


def _eligible_lease(db: Session, claim: DeliveryClaim, now: datetime) -> bool:
    job = db.execute(
        select(EmailOutbox.id, EmailOutbox.notification_id, EmailOutbox.user_id)
        .join(User, User.id == EmailOutbox.user_id)
        .where(
            EmailOutbox.id == claim.job_id,
            EmailOutbox.claim_id == claim.claim_id,
            EmailOutbox.expires_at > now,
            User.is_active.is_(True),
            User.deleted_at.is_(None),
        )
    ).one_or_none()
    if job is None:
        return False
    if job.notification_id is None:
        return True
    return (
        db.scalar(
            select(AlertNotification.id)
            .join(AlertSubscription, AlertSubscription.id == AlertNotification.subscription_id)
            .where(
                AlertNotification.id == job.notification_id,
                AlertSubscription.owner_id == job.user_id,
                AlertSubscription.email_effective_at.is_not(None),
            )
        )
        is not None
    )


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
    if result.state == DeliveryState.THROTTLED:
        cooldown = db.get(EmailProviderCooldown, settings.MAIL_PROVIDER)
        if cooldown is None:
            db.add(EmailProviderCooldown(provider=settings.MAIL_PROVIDER, until=retry_at))
        else:
            cooldown.until = retry_at
    if (
        result.state in {DeliveryState.RETRY, DeliveryState.THROTTLED}
        and claim.attempts < settings.MAIL_MAX_ATTEMPTS
        and retry_at < claim.expires_at
    ):
        db.execute(update(EmailOutbox).where(*match).values(available_at=retry_at, claim_id=None))
    else:
        db.execute(delete(EmailOutbox).where(*match))


def deliver_next(
    factory: sessionmaker[Session],
    *,
    settings: MailSettings,
    clock: Clock,
    mailer: Mailer,
    transit_budget: TransitDeliveryBudget | None = None,
) -> DeliveryState | None:
    """Send one due job. A process crash leaves a lease for bounded recovery."""
    key = settings.MAIL_OUTBOX_KEY
    if settings.MAIL_PROVIDER == "disabled" or key is None:
        return None
    with factory.begin() as db:
        _purge_expired(db, clock.now())
    with factory.begin() as db:
        now = clock.now()
        cooldown = db.get(EmailProviderCooldown, settings.MAIL_PROVIDER)
        if cooldown is not None:
            until = ensure_utc(cooldown.until)
            if until is not None and now < until:
                return None
        claim = _claim_next(
            db,
            now,
            settings.MAIL_MAX_ATTEMPTS,
            settings.transit_email_simulation
            and (transit_budget is None or transit_budget.remaining > 0),
        )
    if claim is None:
        return None
    if claim.priority == EmailPriority.TRANSIT and transit_budget is not None:
        transit_budget.remaining -= 1
    try:
        message = EmailMessage.model_validate_json(decrypt_text(claim.payload, key))
    except (ValidationError, DecryptionError):
        result = DeliveryResult(DeliveryState.REJECTED)
    else:
        # Confirm the lease still exists after decrypting. This read closes before I/O.
        with factory() as db:
            current = _eligible_lease(db, claim, clock.now())
        if not current or clock.now() >= claim.expires_at:
            return None
        result = mailer.send(message, claim.job_id)
    with factory.begin() as db:
        _finish(db, claim, result, clock.now(), settings)
    return result.state
