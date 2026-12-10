"""Compare a pair of owned immutable snapshots in explicit Milan role order."""

from uuid import UUID

from pydantic import BaseModel, ConfigDict
from sqlalchemy import and_, select
from sqlalchemy.orm import Session, aliased, undefer

from app.calc.ashtakoota import MilanScore, score_milan
from app.calc.ashtakoota_maitreya_data import maitreya_table_score
from app.calc.milan_geometry import classify_moon
from app.core.config import Settings
from app.core.permissions import Permission, UserRole, has_permission
from app.db.models import BirthProfile, ChartSnapshot, User
from app.services.chart_service import (
    MOON_SNAPSHOT_SCHEMA_VERSION,
    SNAPSHOT_SCHEMA_VERSION,
    serialize_chart_snapshot,
)
from app.services.milan_eligibility import MilanInputUnavailable, prepare_milan_inputs


class MilanSelection(BaseModel):
    model_config = ConfigDict(extra="forbid")
    profile_id: UUID
    snapshot_id: UUID


class MilanRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")
    bride: MilanSelection
    groom: MilanSelection


class MilanPairNotFound(LookupError):
    """An account or one of the designated associations is unavailable."""


class MilanSnapshotIntegrityError(ValueError):
    """A selected immutable snapshot could not be verified."""


def _read_pair(
    db: Session, owner_id: UUID, request: MilanRequest
) -> tuple[ChartSnapshot, ChartSnapshot, int, int]:
    bride, groom = aliased(ChartSnapshot), aliased(ChartSnapshot)
    bride_profile, groom_profile = aliased(BirthProfile), aliased(BirthProfile)
    row = db.execute(
        select(bride, groom, bride_profile.revision, groom_profile.revision, User.role)
        .select_from(User)
        .join(bride_profile, bride_profile.owner_id == User.id)
        .join(groom_profile, groom_profile.owner_id == User.id)
        .join(
            bride, and_(bride.profile_id == bride_profile.id, bride.id == request.bride.snapshot_id)
        )
        .join(
            groom, and_(groom.profile_id == groom_profile.id, groom.id == request.groom.snapshot_id)
        )
        .where(
            User.id == owner_id,
            User.is_active.is_(True),
            User.deleted_at.is_(None),
            bride_profile.id == request.bride.profile_id,
            groom_profile.id == request.groom.profile_id,
        )
        .options(undefer(bride.payload_enc), undefer(groom.payload_enc))
        .execution_options(populate_existing=True, autoflush=False)
    ).one_or_none()
    if row is None:
        raise MilanPairNotFound
    left, right, left_revision, right_revision, role = row
    if not isinstance(role, UserRole) or not has_permission(role, Permission.CHART_READ_OWN):
        raise MilanPairNotFound
    if left.profile_revision != left_revision or right.profile_revision != right_revision:
        raise MilanInputUnavailable("stale_snapshot")
    return left, right, left_revision, right_revision


def _binding(snapshot: ChartSnapshot) -> tuple[object, ...]:
    return (
        snapshot.id,
        snapshot.profile_id,
        snapshot.profile_revision,
        snapshot.schema_version,
        snapshot.fingerprint_key,
        snapshot.created_at,
        snapshot.payload_enc,
    )


def compare_milan(
    db: Session, *, owner_id: UUID, request: MilanRequest, app_settings: Settings
) -> MilanScore:
    if request.bride.profile_id == request.groom.profile_id:
        raise MilanInputUnavailable("same_profile")
    bride, groom, bride_rev, groom_rev = _read_pair(db, owner_id, request)
    bindings = (_binding(bride), _binding(groom))
    issue: MilanInputUnavailable | MilanSnapshotIntegrityError | None = None
    result: MilanScore | None = None
    try:
        if any(
            snap.schema_version not in (SNAPSHOT_SCHEMA_VERSION, MOON_SNAPSHOT_SCHEMA_VERSION)
            for snap in (bride, groom)
        ):
            raise MilanInputUnavailable("unsupported_snapshot")
        resolved_bride = serialize_chart_snapshot(bride, bride_rev, app_settings=app_settings)
        resolved_groom = serialize_chart_snapshot(groom, groom_rev, app_settings=app_settings)
        inputs = prepare_milan_inputs(bride=resolved_bride, groom=resolved_groom)
        result = score_milan(
            bride=classify_moon(inputs.bride.possible_padas, inputs.bride.longitude_interval),
            groom=classify_moon(inputs.groom.possible_padas, inputs.groom.longitude_interval),
            approximate=any(
                side.time_certainty != "exact" for side in (inputs.bride, inputs.groom)
            ),
            tables=maitreya_table_score,
        )
    except MilanInputUnavailable as exc:
        issue = exc
    except ValueError:
        issue = MilanSnapshotIntegrityError()
    # Recheck before returning either a result or a content-derived diagnostic.
    db.rollback()
    live_bride, live_groom, _, _ = _read_pair(db, owner_id, request)
    if (_binding(live_bride), _binding(live_groom)) != bindings:
        raise MilanPairNotFound
    if issue is not None:
        raise issue from None
    assert result is not None
    return result
