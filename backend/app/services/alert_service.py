"""Transit alert consent, owned inbox access, and one-candidate transactional writes."""

from datetime import UTC, datetime
from uuid import UUID, uuid4

from sqlalchemy import Select, delete, func, select, update
from sqlalchemy.dialects.postgresql import insert as pg_insert
from sqlalchemy.dialects.sqlite import insert as sqlite_insert
from sqlalchemy.orm import Session

from app.api.schemas.alert import (
    AlertEventResponse,
    AlertInboxQuery,
    AlertNotificationResponse,
    AlertPage,
    AlertPageQuery,
    AlertSubscriptionCreate,
    AlertSubscriptionResponse,
    AlertSubscriptionUpdate,
)
from app.api.schemas.transit import TransitHouseOverlay, TransitSettings
from app.calc.transits import (
    IngressDirection,
    IngressEvent,
    StationEvent,
    ingress_event_id,
    station_event_id,
)
from app.core.config import Settings
from app.core.security import DecryptionError
from app.db.models import (
    AlertNotification,
    AlertSubscription,
    BirthProfile,
    ChartSnapshot,
    EmailOutbox,
    TransitEvent,
)
from app.db.models.alert import BODY_BITS
from app.services.account_locks import lock_user
from app.services.audit_service import log_action
from app.services.chart_service import get_chart_snapshot
from app.services.email_outbox import enqueue_transit_email, transit_email_expiry
from app.services.transit_service import (
    NatalTransitReferences,
    TransitSettingsConflictError,
    event_overlays,
    natal_transit_references,
)


class AlertNotFoundError(LookupError):
    """The resource does not exist in the caller's scope."""


class AlertAccountUnavailableError(PermissionError):
    """The account became unavailable after authentication."""


class AlertConflictError(ValueError):
    """Consent conflicts with an existing subscription or unavailable evidence."""


def _utc(value: datetime) -> datetime:
    # SQLite's test dialect drops the timezone on retrieval. All writes use UTC.
    return value.replace(tzinfo=UTC) if value.tzinfo is None else value.astimezone(UTC)


def _lock_active_account(db: Session, owner_id: UUID) -> bool:
    account = lock_user(db, owner_id)
    return account is not None and account.is_active and account.deleted_at is None


def _require_active_account(db: Session, owner_id: UUID) -> None:
    if not _lock_active_account(db, owner_id):
        raise AlertAccountUnavailableError


def _lock_snapshot_profile(db: Session, snapshot_id: UUID, owner_id: UUID) -> None:
    profile_id = db.scalar(
        select(BirthProfile.id)
        .join(ChartSnapshot, ChartSnapshot.profile_id == BirthProfile.id)
        .where(ChartSnapshot.id == snapshot_id, BirthProfile.owner_id == owner_id)
        .with_for_update(of=BirthProfile, key_share=True)
    )
    if profile_id is None:
        raise AlertNotFoundError


def _current_references(
    db: Session, snapshot_id: UUID, owner_id: UUID, settings: Settings
) -> NatalTransitReferences:
    try:
        snapshot = get_chart_snapshot(db, snapshot_id, owner_id=owner_id, app_settings=settings)
        if snapshot is not None and snapshot.is_current_profile_revision:
            references = natal_transit_references(snapshot)
            if all(0 <= sign < 12 for sign in references.lagna_signs + references.moon_signs):
                return references
    except (DecryptionError, ValueError):
        pass
    raise AlertConflictError("Current chart snapshot evidence is unavailable") from None


def _owned_subscription(db: Session, subscription_id: UUID, owner_id: UUID) -> AlertSubscription:
    statement = select(AlertSubscription).where(
        AlertSubscription.id == subscription_id, AlertSubscription.owner_id == owner_id
    )
    subscription = db.scalar(statement.execution_options(populate_existing=True))
    if subscription is not None and subscription.snapshot_id is not None:
        _lock_snapshot_profile(db, subscription.snapshot_id, owner_id)
        # Profile edits can delete this row while we wait on the parent lock.
        subscription = db.scalar(statement.execution_options(populate_existing=True))
    if subscription is None:
        raise AlertNotFoundError
    return subscription


def serialize_subscription(
    subscription: AlertSubscription, settings: Settings | None = None
) -> AlertSubscriptionResponse:
    return AlertSubscriptionResponse(
        id=subscription.id,
        snapshot_id=subscription.snapshot_id,
        event_type=subscription.event_type,
        bodies=tuple(body for body, bit in BODY_BITS.items() if subscription.body_mask & bit),
        enabled=subscription.enabled,
        email_enabled=subscription.email_effective_at is not None,
        email_availability="simulation"
        if settings and settings.transit_email_simulation
        else "unavailable",
        created_at=_utc(subscription.created_at),
        effective_at=_utc(subscription.effective_at),
    )


def _audit_subscription(db: Session, subscription: AlertSubscription, action: str) -> None:
    log_action(db, action, subscription.owner_id, "alert_subscription", str(subscription.id))


def create_subscription(
    db: Session, owner_id: UUID, request: AlertSubscriptionCreate, now: datetime, settings: Settings
) -> AlertSubscriptionResponse:
    _require_active_account(db, owner_id)
    if request.snapshot_id is not None:
        _lock_snapshot_profile(db, request.snapshot_id, owner_id)
        _current_references(db, request.snapshot_id, owner_id, settings)
    duplicate = db.scalar(
        select(AlertSubscription.id).where(
            AlertSubscription.owner_id == owner_id,
            AlertSubscription.snapshot_id == request.snapshot_id,
            AlertSubscription.event_type == request.event_type,
        )
    )
    if duplicate is not None:
        raise AlertConflictError("A subscription for this scope already exists")
    subscription = AlertSubscription(
        id=uuid4(),
        owner_id=owner_id,
        snapshot_id=request.snapshot_id,
        event_type=request.event_type,
        body_mask=sum(BODY_BITS[body] for body in request.bodies),
        enabled=True,
        created_at=_utc(now),
        effective_at=_utc(now),
    )
    db.add(subscription)
    _audit_subscription(db, subscription, "alert:subscribe")
    result = serialize_subscription(subscription, settings)
    db.commit()
    return result


def list_subscriptions(
    db: Session, owner_id: UUID, query: AlertPageQuery, settings: Settings | None = None
) -> AlertPage[AlertSubscriptionResponse]:
    _require_active_account(db, owner_id)
    owned = AlertSubscription.owner_id == owner_id
    total = db.scalar(select(func.count()).select_from(AlertSubscription).where(owned)) or 0
    rows = db.scalars(
        select(AlertSubscription)
        .where(owned)
        .order_by(AlertSubscription.id)
        .limit(query.limit)
        .offset(query.offset)
    )
    return AlertPage[AlertSubscriptionResponse](
        items=[serialize_subscription(row, settings) for row in rows],
        total=total,
        limit=query.limit,
        offset=query.offset,
    )


def _clear_inbox(db: Session, subscription_id: UUID) -> None:
    db.execute(
        delete(AlertNotification).where(AlertNotification.subscription_id == subscription_id)
    )


def update_subscription(
    db: Session,
    owner_id: UUID,
    subscription_id: UUID,
    request: AlertSubscriptionUpdate,
    now: datetime,
    settings: Settings,
) -> AlertSubscriptionResponse:
    _require_active_account(db, owner_id)
    subscription = _owned_subscription(db, subscription_id, owner_id)
    body_mask = (
        sum(BODY_BITS[body] for body in request.bodies)
        if request.bodies is not None
        else subscription.body_mask
    )
    enabled = request.enabled if request.enabled is not None else subscription.enabled
    email_enabled = subscription.email_effective_at is not None
    desired_email = request.email_enabled if request.email_enabled is not None else email_enabled
    bodies_changed = body_mask != subscription.body_mask
    if (body_mask, enabled, desired_email) != (
        subscription.body_mask,
        subscription.enabled,
        email_enabled,
    ):
        if subscription.snapshot_id is not None and (
            (enabled and (bodies_changed or not subscription.enabled))
            or (desired_email and (bodies_changed or not email_enabled))
        ):
            _current_references(db, subscription.snapshot_id, owner_id, settings)
        if not desired_email and email_enabled:
            db.execute(
                delete(EmailOutbox).where(
                    EmailOutbox.notification_id.in_(
                        select(AlertNotification.id).where(
                            AlertNotification.subscription_id == subscription.id
                        )
                    )
                )
            )
            db.execute(
                delete(AlertNotification).where(
                    AlertNotification.subscription_id == subscription.id,
                    AlertNotification.in_app.is_(False),
                )
            )
        if not enabled and subscription.enabled:
            if desired_email:
                db.execute(
                    update(AlertNotification)
                    .where(AlertNotification.subscription_id == subscription.id)
                    .values(in_app=False, read_at=None)
                )
            else:
                _clear_inbox(db, subscription.id)
        if bodies_changed:
            removed = [
                body for body, bit in BODY_BITS.items() if subscription.body_mask & ~body_mask & bit
            ]
            if removed:
                db.execute(
                    delete(AlertNotification).where(
                        AlertNotification.subscription_id == subscription.id,
                        AlertNotification.event_id.in_(
                            select(TransitEvent.id).where(TransitEvent.body.in_(removed))
                        ),
                    )
                )
        if bodies_changed or enabled != subscription.enabled:
            subscription.body_mask = body_mask
            subscription.enabled = enabled
            subscription.effective_at = _utc(now)
        if desired_email and (not email_enabled or bodies_changed):
            subscription.email_effective_at = _utc(now)
        elif not desired_email:
            subscription.email_effective_at = None
        _audit_subscription(db, subscription, "alert:preferences")
    result = serialize_subscription(subscription, settings)
    db.commit()
    return result


def delete_subscription(db: Session, owner_id: UUID, subscription_id: UUID) -> None:
    _require_active_account(db, owner_id)
    subscription = _owned_subscription(db, subscription_id, owner_id)
    db.delete(subscription)
    _audit_subscription(db, subscription, "alert:withdraw")
    db.commit()


def _inbox_query(owner_id: UUID) -> Select[AlertNotification, TransitEvent, UUID | None]:
    return (
        select(AlertNotification, TransitEvent, AlertSubscription.snapshot_id)
        .join(AlertSubscription, AlertSubscription.id == AlertNotification.subscription_id)
        .join(TransitEvent, TransitEvent.id == AlertNotification.event_id)
        .where(
            AlertSubscription.owner_id == owner_id,
            AlertSubscription.enabled.is_(True),
            AlertNotification.in_app.is_(True),
        )
    )


def serialize_notification(
    notification: AlertNotification, event: TransitEvent
) -> AlertNotificationResponse:
    return AlertNotificationResponse(
        id=notification.id,
        subscription_id=notification.subscription_id,
        event=AlertEventResponse(
            event_id=event.id,
            event_type=event.event_type,
            body=event.body,
            at_utc=_utc(event.at_utc),
            from_sign_index=event.from_sign_index,
            to_sign_index=event.to_sign_index,
            direction=event.direction,
            ephemeris_source=event.ephemeris_source,
            settings=TransitSettings(ayanamsha=event.ayanamsha, node_type=event.node_type),
        ),
        lagna_house=notification.lagna_house,
        moon_house=notification.moon_house,
        created_at=_utc(notification.created_at),
        read_at=_utc(notification.read_at) if notification.read_at is not None else None,
    )


def list_notifications(
    db: Session, owner_id: UUID, query: AlertInboxQuery
) -> AlertPage[AlertNotificationResponse]:
    _require_active_account(db, owner_id)
    owned = _inbox_query(owner_id)
    if query.state == "unread":
        owned = owned.where(AlertNotification.read_at.is_(None))
    elif query.state == "read":
        owned = owned.where(AlertNotification.read_at.is_not(None))
    total = db.scalar(owned.with_only_columns(func.count(), maintain_column_froms=True)) or 0
    rows = db.execute(
        owned.order_by(AlertNotification.created_at.desc(), AlertNotification.id.desc())
        .limit(query.limit)
        .offset(query.offset)
    )
    return AlertPage[AlertNotificationResponse](
        items=[serialize_notification(notification, event) for notification, event, _ in rows],
        total=total,
        limit=query.limit,
        offset=query.offset,
    )


def set_notification_read(
    db: Session, owner_id: UUID, notification_id: UUID, read: bool, now: datetime
) -> AlertNotificationResponse:
    _require_active_account(db, owner_id)
    owned = _inbox_query(owner_id).where(AlertNotification.id == notification_id)
    row = db.execute(owned.execution_options(populate_existing=True)).one_or_none()
    if row is not None and row[2] is not None:
        _lock_snapshot_profile(db, row[2], owner_id)
        row = db.execute(owned.execution_options(populate_existing=True)).one_or_none()
    if row is None:
        raise AlertNotFoundError
    notification, event, _ = row
    if read and notification.read_at is None:
        notification.read_at = _utc(now)
    elif not read:
        notification.read_at = None
    result = serialize_notification(notification, event)
    db.commit()
    return result


def _established_house(overlay: TransitHouseOverlay) -> int | None:
    if overlay.status == "established" and len(overlay.possibilities) == 1:
        return overlay.possibilities[0].houses[0].house
    return None


def subscription_transit_settings(
    db: Session,
    owner_id: UUID,
    subscription_id: UUID,
    snapshot_id: UUID | None,
    settings: Settings,
) -> TransitSettings | None:
    """Read planning conventions. Verify under the write locks before retiring evidence."""
    if snapshot_id is None:
        return TransitSettings()
    try:
        return _current_references(db, snapshot_id, owner_id, settings).settings
    except AlertConflictError:
        if not _lock_active_account(db, owner_id):
            return None
        try:
            subscription = _owned_subscription(db, subscription_id, owner_id)
        except AlertNotFoundError:
            return None
        if (subscription.enabled or subscription.email_effective_at is not None) and (
            subscription.snapshot_id == snapshot_id
        ):
            refreshed = _references_or_disable(db, subscription, owner_id, snapshot_id, settings)
            return refreshed.settings if refreshed is not None else None
        return None


def _references_or_disable(
    db: Session,
    subscription: AlertSubscription,
    owner_id: UUID,
    snapshot_id: UUID,
    settings: Settings,
) -> NatalTransitReferences | None:
    try:
        return _current_references(db, snapshot_id, owner_id, settings)
    except AlertConflictError:
        _clear_inbox(db, subscription.id)
        subscription.enabled = False
        subscription.email_effective_at = None
        _audit_subscription(db, subscription, "alert:evidence_unavailable")
        return None


def record_transit_notification(
    db: Session,
    *,
    owner_id: UUID,
    subscription_id: UUID,
    event: IngressEvent | StationEvent,
    now: datetime,
    settings: Settings,
) -> UUID | None:
    """Attempt one candidate in a caller-owned transaction. Commit between candidates."""
    account = lock_user(db, owner_id)
    if account is None or not account.is_active or account.deleted_at is not None:
        return None
    try:
        subscription = _owned_subscription(db, subscription_id, owner_id)
    except AlertNotFoundError:
        return None
    in_app = subscription.enabled and event.at_utc >= _utc(subscription.effective_at)
    email_at = subscription.email_effective_at
    email_expiry = transit_email_expiry(settings, event, now)
    send_email = (
        email_at is not None and event.at_utc >= _utc(email_at) and email_expiry is not None
    )
    if (
        subscription.event_type != event.event_type
        or not subscription.body_mask & BODY_BITS[event.body]
    ):
        return None
    if not (in_app or send_email):
        return None

    lagna_house = moon_house = None
    if subscription.snapshot_id is None:
        defaults = TransitSettings()
        if (event.ayanamsha, event.node_type) != (defaults.ayanamsha, defaults.node_type):
            return None
    else:
        references = _references_or_disable(
            db, subscription, owner_id, subscription.snapshot_id, settings
        )
        if references is None:
            return None
        try:
            lagna, moon = event_overlays(event, references)
        except TransitSettingsConflictError:
            return None
        lagna_house, moon_house = _established_house(lagna), _established_house(moon)
        if lagna_house is None and moon_house is None:
            return None

    if isinstance(event, IngressEvent):
        from_sign, to_sign = event.from_sign_index, event.to_sign_index
        upper_sign = to_sign if event.direction == IngressDirection.DIRECT else from_sign
        if event.boundary_longitude != upper_sign * 30 or event.event_id != ingress_event_id(
            event.body,
            event.ayanamsha,
            event.node_type,
            event.boundary_longitude,
            event.direction,
            event.at_utc,
        ):
            raise ValueError("Invalid ingress identity")
    else:
        from_sign = to_sign = event.sign_index
        if event.event_id != station_event_id(
            event.body,
            event.ayanamsha,
            event.node_type,
            event.direction,
            event.at_utc,
        ):
            raise ValueError("Invalid station identity")

    insert = pg_insert if db.get_bind().dialect.name == "postgresql" else sqlite_insert
    db.execute(
        insert(TransitEvent)
        .values(
            id=event.event_id,
            event_type=event.event_type,
            body=event.body,
            at_utc=_utc(event.at_utc),
            from_sign_index=from_sign,
            to_sign_index=to_sign,
            direction=event.direction,
            ayanamsha=event.ayanamsha,
            node_type=event.node_type,
            ephemeris_source=event.ephemeris_source,
        )
        .on_conflict_do_nothing(index_elements=[TransitEvent.id])
    )
    notification_id = db.scalar(
        insert(AlertNotification)
        .values(
            id=uuid4(),
            subscription_id=subscription.id,
            event_id=event.event_id,
            lagna_house=lagna_house,
            moon_house=moon_house,
            created_at=_utc(now),
            in_app=in_app,
        )
        .on_conflict_do_nothing(
            index_elements=[AlertNotification.subscription_id, AlertNotification.event_id]
        )
        .returning(AlertNotification.id)
    )
    if notification_id is not None and send_email and email_expiry is not None:
        enqueue_transit_email(
            db,
            user=account,
            notification_id=notification_id,
            event=event,
            now=_utc(now),
            expires_at=email_expiry,
            settings=settings,
        )
    return notification_id
