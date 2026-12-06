"""Service layer orchestrating deterministic chart computation for owned birth profiles."""

from __future__ import annotations

import datetime
import hmac
import json
import uuid
from typing import Final, Literal

from pydantic import BaseModel, ConfigDict, ValidationError
from sqlalchemy import Select, select, true
from sqlalchemy.orm import Session, undefer

from app.api.schemas.chart import (
    CalculationResponse,
    ChartCalculationResponse,
    ChartConflictErrorCode,
    ChartFactUnits,
    ChartSnapshotResponse,
    MoonCalculationResponse,
    MoonSnapshotResponse,
    SnapshotResponse,
)
from app.calc.ayanamsha import CalculationError
from app.calc.ephemeris import EphemerisDateRangeError
from app.calc.facts import ChartSettings, compute_chart_facts
from app.calc.moon_window import MoonDateRangeError, calculate_moon_window
from app.calc.timeconv import TimeConversionError, TimeInput
from app.core.config import Settings
from app.core.security import decrypt_text, encrypt_text
from app.db.models.chart import ChartSnapshot
from app.db.models.profile import BirthProfile, InputCalendar, TimeCertainty
from app.db.models.user import User
from app.services.profile_service import ProfileCalcInputs, decrypt_profile_calc_inputs

SNAPSHOT_SCHEMA_VERSION = 1
MOON_SNAPSHOT_SCHEMA_VERSION: Final = 2


class _StoredSnapshotV1(BaseModel):
    """Versioned encrypted document, with immutable engine-order facts and their units."""

    model_config = ConfigDict(extra="forbid")

    schema_version: Literal[1] = 1
    snapshot_id: uuid.UUID
    profile_revision: int
    fact_units: ChartFactUnits
    result: ChartCalculationResponse


class _StoredSnapshotV2(BaseModel):
    """Versioned limited result without a natal fact array."""

    model_config = ConfigDict(extra="forbid")

    schema_version: Literal[2] = MOON_SNAPSHOT_SCHEMA_VERSION
    snapshot_id: uuid.UUID
    profile_revision: int
    result: MoonCalculationResponse


class ChartProfileConflictError(RuntimeError):
    """Raised when a profile state precludes deterministic calculation (HTTP 409)."""

    def __init__(self, *, code: ChartConflictErrorCode, detail: str) -> None:
        super().__init__(detail)
        self.code = code
        self.detail = detail


class ChartTimeInputError(ValueError):
    """Raised when known birth time or timezone transition validation fails (HTTP 422)."""

    def __init__(self, *, code: str, detail: str) -> None:
        super().__init__(detail)
        self.code = code
        self.detail = detail


class ChartCalculationFailureError(RuntimeError):
    """An internal failure with a fixed, privacy-safe diagnostic category (HTTP 500)."""

    def __init__(
        self,
        *,
        category: Literal["invalid_stored_birth_data", "native_calculation", "unexpected"],
    ) -> None:
        super().__init__("Unable to compute birth chart")
        self.category = category


def _map_time_conversion_error(exc: TimeConversionError) -> ChartTimeInputError:
    """Translate TimeConversionError into a sanitized PII-free domain error."""
    messages_by_code = {
        "dst_gap": "A clock change skipped this local birth time in the profile timezone.",
        "dst_overlap": "A clock change repeated this local birth time in the profile timezone.",
        "nonexistent_local_date": "This local date did not occur in the profile timezone.",
        "invalid_timezone": "Birth profile timezone is invalid or unsupported.",
        "invalid_coordinates": "Birth profile coordinates are out of valid geographic bounds.",
        "invalid_utc_offset": "Birth profile UTC offset is invalid.",
        "missing_timezone_spec": "Birth profile timezone specification is missing.",
        "conflicting_timezone_spec": "Birth profile timezone specification is conflicting.",
    }
    safe_msg = messages_by_code.get(
        exc.code,
        "Birth date, time, or timezone cannot be resolved for calculation.",
    )
    return ChartTimeInputError(code=exc.code, detail=safe_msg)


def _validate_supported_profile_state(profile: BirthProfile) -> None:
    """Enforce unsupported-state checks before decrypting or invoking Swiss Ephemeris."""
    if profile.input_calendar == InputCalendar.BS and profile.date_ad_enc is None:
        raise ChartProfileConflictError(
            code="AWAITING_BS_CONVERSION",
            detail=("Review and save the birth date to resolve this legacy Bikram Sambat profile."),
        )


def _ensure_complete_decrypted_inputs(calc_inputs: ProfileCalcInputs) -> tuple[str, str, str]:
    """Verify decrypted calculation fields are complete before constructing TimeInput."""
    if calc_inputs.input_calendar == InputCalendar.BS and calc_inputs.date_ad is None:
        raise ChartProfileConflictError(
            code="AWAITING_BS_CONVERSION",
            detail=("Review and save the birth date to resolve this legacy Bikram Sambat profile."),
        )
    if not calc_inputs.date_ad or not calc_inputs.date_ad.strip():
        raise ChartProfileConflictError(
            code="INCOMPLETE_BIRTH_DATA",
            detail="Birth profile is missing resolved Gregorian AD date information.",
        )
    if not calc_inputs.time_local or not calc_inputs.time_local.strip():
        raise ChartProfileConflictError(
            code="INCOMPLETE_BIRTH_DATA",
            detail="Birth profile is missing local birth time information.",
        )
    if not calc_inputs.timezone or not calc_inputs.timezone.strip():
        raise ChartProfileConflictError(
            code="INCOMPLETE_BIRTH_DATA",
            detail="Birth profile is missing timezone information.",
        )
    return (
        calc_inputs.date_ad.strip(),
        calc_inputs.time_local.strip(),
        calc_inputs.timezone.strip(),
    )


def calculate_profile_chart(
    profile: BirthProfile,
    *,
    owner_id: uuid.UUID,
    calc_settings: ChartSettings,
    app_settings: Settings,
) -> CalculationResponse:
    """Decrypt owned birth profile fields in memory and compute deterministic ChartFacts.

    Does not persist charts, cache computed outputs, or emit per-request AuditLog records.
    """
    if str(profile.owner_id) != str(owner_id):
        raise PermissionError("Profile ownership mismatch")

    _validate_supported_profile_state(profile)

    calc_inputs = decrypt_profile_calc_inputs(
        profile,
        owner_id=owner_id,
        settings=app_settings,
    )
    certainty = calc_inputs.time_certainty
    if certainty == TimeCertainty.UNKNOWN:
        if not calc_inputs.date_ad or not calc_inputs.timezone:
            raise ChartProfileConflictError(
                code="INCOMPLETE_BIRTH_DATA",
                detail="A resolved date and timezone are required for the Moon window.",
            )
        try:
            moon = calculate_moon_window(
                datetime.date.fromisoformat(calc_inputs.date_ad),
                calc_inputs.timezone,
                calc_settings.ayanamsha,
            )
        except (MoonDateRangeError, EphemerisDateRangeError):
            raise ChartProfileConflictError(
                code="CHART_DATE_OUT_OF_RANGE",
                detail="The local date is outside the supported Moon window coverage.",
            ) from None
        except TimeConversionError as exc:
            raise _map_time_conversion_error(exc) from None
        except CalculationError:
            raise ChartCalculationFailureError(category="native_calculation") from None
        except ValueError:
            raise ChartCalculationFailureError(category="invalid_stored_birth_data") from None
        return MoonCalculationResponse(
            profile_id=calc_inputs.profile_id,
            profile_updated_at=calc_inputs.updated_at,
            input_calendar=calc_inputs.input_calendar,
            time_certainty=certainty,
            moon=moon,
        )

    date_ad_str, time_local_str, timezone_str = _ensure_complete_decrypted_inputs(calc_inputs)

    try:
        parsed_date = datetime.date.fromisoformat(date_ad_str)
        parsed_time = datetime.time.fromisoformat(time_local_str)
    except ValueError:
        raise ChartCalculationFailureError(category="invalid_stored_birth_data") from None

    try:
        birth_input = TimeInput(
            date=parsed_date,
            time=parsed_time,
            latitude=calc_inputs.latitude,
            longitude=calc_inputs.longitude,
            timezone=timezone_str,
        )
    except TimeConversionError as exc:
        raise _map_time_conversion_error(exc) from None
    except ValidationError:
        raise ChartTimeInputError(
            code="invalid_time_input",
            detail="Birth date, time, or coordinate parameters failed validation.",
        ) from None

    try:
        chart = compute_chart_facts(birth_input=birth_input, settings=calc_settings)
    except TimeConversionError as exc:
        raise _map_time_conversion_error(exc) from None
    except EphemerisDateRangeError:
        raise ChartProfileConflictError(
            code="CHART_DATE_OUT_OF_RANGE",
            detail=(
                "The birth date is outside the available ephemeris coverage. "
                "Check the saved birth date or contact support."
            ),
        ) from None
    except CalculationError:
        raise ChartCalculationFailureError(category="native_calculation") from None
    except Exception:
        raise ChartCalculationFailureError(category="unexpected") from None

    return ChartCalculationResponse(
        profile_id=calc_inputs.profile_id,
        profile_updated_at=calc_inputs.updated_at,
        input_calendar=calc_inputs.input_calendar,
        time_certainty=certainty,
        chart=chart,
    )


def _fingerprint_key(profile_id: uuid.UUID, chart_id: str, encryption_key: str) -> str:
    """Index the existing fingerprint without publishing equality across profiles."""
    message = f"kundali:chart-snapshot:lookup:v1:{profile_id}:{chart_id}".encode()
    return hmac.digest(encryption_key.encode("ascii"), message, "sha256").hex()


def _result_id(result: CalculationResponse) -> str:
    return (
        result.moon.chart_id
        if isinstance(result, MoonCalculationResponse)
        else result.chart.chart_id
    )


def persist_chart_snapshot(
    db: Session,
    result: CalculationResponse,
    *,
    profile_revision: int,
    owner_id: uuid.UUID,
    app_settings: Settings,
) -> uuid.UUID:
    """Lock the parent briefly to verify freshness and serialize same-profile inserts."""
    live_revision = db.scalar(
        select(BirthProfile.revision)
        .where(BirthProfile.id == result.profile_id, BirthProfile.owner_id == owner_id)
        .with_for_update(key_share=True)
    )
    if live_revision != profile_revision:
        raise ChartProfileConflictError(
            code="PROFILE_CHANGED",
            detail=(
                "The birth profile changed or was removed during calculation. "
                "Reopen the profile and retry."
            ),
        )

    key = app_settings.ENCRYPTION_KEY
    lunar = isinstance(result, MoonCalculationResponse)
    schema_version = MOON_SNAPSHOT_SCHEMA_VERSION if lunar else SNAPSHOT_SCHEMA_VERSION
    fingerprint = _fingerprint_key(result.profile_id, _result_id(result), key)
    snapshot_id = db.scalar(
        select(ChartSnapshot.id).where(
            ChartSnapshot.profile_id == result.profile_id,
            ChartSnapshot.profile_revision == profile_revision,
            ChartSnapshot.schema_version == schema_version,
            ChartSnapshot.fingerprint_key == fingerprint,
        )
    )
    if snapshot_id is None:
        snapshot_id = uuid.uuid4()
        document: _StoredSnapshotV1 | _StoredSnapshotV2
        if isinstance(result, MoonCalculationResponse):
            document = _StoredSnapshotV2(
                snapshot_id=snapshot_id,
                profile_revision=profile_revision,
                result=result,
            )
        else:
            document = _StoredSnapshotV1(
                snapshot_id=snapshot_id,
                profile_revision=profile_revision,
                result=result,
                fact_units=ChartFactUnits(),
            )
        canonical = json.dumps(
            document.model_dump(mode="json"),
            sort_keys=True,
            separators=(",", ":"),
            ensure_ascii=False,
            allow_nan=False,
        )
        db.add(
            ChartSnapshot(
                id=snapshot_id,
                profile_id=result.profile_id,
                profile_revision=profile_revision,
                schema_version=schema_version,
                fingerprint_key=fingerprint,
                payload_enc=encrypt_text(canonical, key),
            )
        )
    db.commit()
    return snapshot_id


def _owned_snapshot(snapshot_id: uuid.UUID, owner_id: uuid.UUID) -> Select[ChartSnapshot, int]:
    return (
        select(ChartSnapshot, BirthProfile.revision)
        .join(BirthProfile, ChartSnapshot.profile_id == BirthProfile.id)
        .where(ChartSnapshot.id == snapshot_id, BirthProfile.owner_id == owner_id)
    )


def get_owned_snapshot_revisions(
    db: Session, snapshot_id: uuid.UUID, *, owner_id: uuid.UUID
) -> tuple[int, int] | None:
    """Check ownership and revision without loading or decrypting snapshot content."""
    row = db.execute(
        _owned_snapshot(snapshot_id, owner_id).with_only_columns(
            ChartSnapshot.profile_revision, BirthProfile.revision
        )
    ).one_or_none()
    return (row[0], row[1]) if row is not None else None


def get_snapshot_read_access(
    db: Session, snapshot_id: uuid.UUID, *, owner_id: uuid.UUID
) -> tuple[bool, tuple[int, int] | None]:
    """Read account activity and owned revisions in one statement without loading content."""
    owned = (
        _owned_snapshot(snapshot_id, owner_id)
        .with_only_columns(
            ChartSnapshot.profile_revision.label("saved_revision"),
            BirthProfile.revision.label("current_revision"),
        )
        .subquery()
    )
    row = db.execute(
        select(User.is_active, owned.c.saved_revision, owned.c.current_revision)
        .select_from(User)
        .outerjoin(owned, true())
        .where(User.id == owner_id)
    ).one_or_none()
    if row is None or not row.is_active:
        return False, None
    revisions = (
        (row.saved_revision, row.current_revision) if row.saved_revision is not None else None
    )
    return True, revisions


def get_chart_snapshot(
    db: Session, snapshot_id: uuid.UUID, *, owner_id: uuid.UUID, app_settings: Settings
) -> SnapshotResponse | None:
    """Read and decrypt a snapshot after checking live profile ownership."""
    row = db.execute(
        _owned_snapshot(snapshot_id, owner_id).options(undefer(ChartSnapshot.payload_enc))
    ).one_or_none()
    if row is None:
        return None

    snapshot, current_revision = row
    return serialize_chart_snapshot(snapshot, current_revision, app_settings=app_settings)


def serialize_chart_snapshot(
    snapshot: ChartSnapshot, current_revision: int, *, app_settings: Settings
) -> SnapshotResponse:
    """Decrypt and verify an already owner-scoped snapshot."""
    key = app_settings.ENCRYPTION_KEY
    model: type[_StoredSnapshotV1] | type[_StoredSnapshotV2]
    if snapshot.schema_version == SNAPSHOT_SCHEMA_VERSION:
        model = _StoredSnapshotV1
    elif snapshot.schema_version == MOON_SNAPSHOT_SCHEMA_VERSION:
        model = _StoredSnapshotV2
    else:
        raise ValueError("Unsupported chart snapshot schema")
    stored = model.model_validate_json(decrypt_text(snapshot.payload_enc, key))
    if (
        stored.snapshot_id != snapshot.id
        or stored.profile_revision != snapshot.profile_revision
        or stored.result.profile_id != snapshot.profile_id
        or not hmac.compare_digest(
            snapshot.fingerprint_key,
            _fingerprint_key(snapshot.profile_id, _result_id(stored.result), key),
        )
    ):
        raise ValueError("Chart snapshot integrity check failed")

    response_data = dict(
        **stored.result.model_dump(),
        snapshot_id=snapshot.id,
        schema_version=stored.schema_version,
        profile_revision=stored.profile_revision,
        is_current_profile_revision=current_revision == stored.profile_revision,
        created_at=(
            snapshot.created_at
            if snapshot.created_at.tzinfo is not None
            else snapshot.created_at.replace(tzinfo=datetime.UTC)
        ),
    )
    if isinstance(stored, _StoredSnapshotV2):
        return MoonSnapshotResponse.model_validate(response_data)
    return ChartSnapshotResponse.model_validate({**response_data, "fact_units": stored.fact_units})
