"""Service layer orchestrating deterministic chart computation for owned birth profiles."""

from __future__ import annotations

import datetime
import hmac
import json
import uuid
from dataclasses import dataclass
from hashlib import sha256
from typing import Final, Literal

from pydantic import BaseModel, ConfigDict, ValidationError
from sqlalchemy import Select, select, true
from sqlalchemy.orm import Session, undefer

from app.api.schemas.chart import (
    CalculationResponse,
    ChartCalculationResponse,
    ChartConflictErrorCode,
    ChartDignityResponse,
    ChartFactUnits,
    ChartHistoryItem,
    ChartHistoryMetadata,
    ChartHistoryPage,
    ChartHistoryQuery,
    ChartSnapshotResponse,
    MoonCalculationResponse,
    MoonSnapshotResponse,
    NatalYogasResponse,
    PlanetaryDignity,
    SnapshotResponse,
)
from app.calc.ayanamsha import CalculationError
from app.calc.dignity import RULESET, classify_dignity
from app.calc.ephemeris import EphemerisDateRangeError
from app.calc.facts import ChartFactLagna, ChartFactPlacement, ChartSettings, compute_chart_facts
from app.calc.moon_window import MoonDateRangeError, calculate_moon_window
from app.calc.timeconv import TimeConversionError, TimeInput
from app.calc.yogas import assess_manglik, detect_yogas
from app.core.config import Settings
from app.core.security import DecryptionError, decrypt_text, encrypt_text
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
        .where(User.id == owner_id, User.deleted_at.is_(None))
    ).one_or_none()
    if row is None or not row.is_active:
        return False, None
    revisions = (
        (row.saved_revision, row.current_revision) if row.saved_revision is not None else None
    )
    return True, revisions


class ChartHistoryAccessError(LookupError):
    """The account or requested profile is unavailable."""


class ChartHistoryChangedError(ValueError):
    """A selected snapshot or its profile changed while assembling the page."""


def _history_access(db: Session, owner_id: uuid.UUID, profile_id: uuid.UUID | None) -> None:
    if (
        db.scalar(
            select(User.id).where(
                User.id == owner_id, User.is_active.is_(True), User.deleted_at.is_(None)
            )
        )
        is None
    ):
        raise ChartHistoryAccessError
    if (
        profile_id is not None
        and db.scalar(
            select(BirthProfile.id).where(
                BirthProfile.id == profile_id, BirthProfile.owner_id == owner_id
            )
        )
        is None
    ):
        raise ChartHistoryAccessError


def _history_metadata(result: SnapshotResponse) -> ChartHistoryMetadata:
    if isinstance(result, MoonSnapshotResponse):
        return ChartHistoryMetadata(
            time_certainty=result.time_certainty,
            ayanamsha=result.moon.ayanamsha,
            engine=result.moon.method,
            ephemeris_source=result.moon.ephemeris_source,
        )
    settings = result.chart.settings
    return ChartHistoryMetadata(
        time_certainty=result.time_certainty,
        ayanamsha=settings.ayanamsha,
        node_type=settings.node_type,
        house_system=settings.house_system,
        year_days=settings.year_days,
        preset=settings.preset,
        engine=result.chart.engine_version,
        ephemeris_source=result.chart.metadata.ephemeris_source,
    )


def list_chart_history(
    db: Session, query: ChartHistoryQuery, *, owner_id: uuid.UUID, app_settings: Settings
) -> ChartHistoryPage:
    _history_access(db, owner_id, query.profile_id)
    owned_profiles = BirthProfile.owner_id == owner_id
    if query.profile_id is not None:
        owned_profiles = owned_profiles & (BirthProfile.id == query.profile_id)
    statement = (
        select(ChartSnapshot, BirthProfile.revision)
        .join(BirthProfile, ChartSnapshot.profile_id == BirthProfile.id)
        .where(owned_profiles)
        .options(undefer(ChartSnapshot.payload_enc))
        .order_by(ChartSnapshot.created_at.desc(), ChartSnapshot.id.desc())
        .offset(query.offset)
        .limit(query.limit + 1)
    )
    rows = db.execute(statement).all()
    items = []
    for snapshot, revision in rows[: query.limit]:
        try:
            metadata = _history_metadata(
                serialize_chart_snapshot(snapshot, revision, app_settings=app_settings)
            )
        except (ValueError, DecryptionError):
            metadata = None
        items.append(
            ChartHistoryItem(
                snapshot_id=snapshot.id,
                profile_id=snapshot.profile_id,
                profile_revision=snapshot.profile_revision,
                schema_version=snapshot.schema_version,
                is_current_profile_revision=snapshot.profile_revision == revision,
                created_at=snapshot.created_at.replace(tzinfo=datetime.UTC)
                if snapshot.created_at.tzinfo is None
                else snapshot.created_at,
                metadata=metadata,
            )
        )
    # Take a fresh view before releasing private metadata. No payload is needed here.
    db.rollback()
    _history_access(db, owner_id, query.profile_id)
    if items:
        current = {
            snapshot_id: revision
            for snapshot_id, revision in db.execute(
                select(ChartSnapshot.id, BirthProfile.revision)
                .join(BirthProfile, ChartSnapshot.profile_id == BirthProfile.id)
                .join(User, BirthProfile.owner_id == User.id)
                .where(
                    owned_profiles,
                    User.is_active.is_(True),
                    User.deleted_at.is_(None),
                    ChartSnapshot.id.in_([item.snapshot_id for item in items]),
                )
            )
        }
        if len(current) != len(items):
            raise ChartHistoryChangedError
        for item in items:
            item.is_current_profile_revision = current[item.snapshot_id] == item.profile_revision
    next_offset = query.offset + query.limit
    return ChartHistoryPage(
        items=items,
        offset=query.offset,
        limit=query.limit,
        next_offset=next_offset if len(rows) > query.limit and next_offset <= 10_000 else None,
    )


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


@dataclass(frozen=True, slots=True, repr=False)
class SnapshotEvidenceStamp:
    profile_id: uuid.UUID
    profile_revision: int
    schema_version: int
    fingerprint_key: str
    ciphertext_sha256: bytes


def read_owned_snapshot_evidence(
    db: Session, snapshot_id: uuid.UUID, *, owner_id: uuid.UUID, app_settings: Settings
) -> tuple[SnapshotResponse, SnapshotEvidenceStamp] | None:
    """Verify a snapshot and capture the stored identity from the same owner-scoped read."""
    row = db.execute(
        _owned_snapshot(snapshot_id, owner_id)
        .options(undefer(ChartSnapshot.payload_enc))
        .execution_options(populate_existing=True)
    ).one_or_none()
    if row is None:
        return None
    stored, current = row
    snapshot = serialize_chart_snapshot(stored, current, app_settings=app_settings)
    stamp = SnapshotEvidenceStamp(
        stored.profile_id,
        stored.profile_revision,
        stored.schema_version,
        stored.fingerprint_key,
        sha256(stored.payload_enc).digest(),
    )
    return snapshot, stamp


def recheck_owned_snapshot_evidence(
    db: Session, snapshot_id: uuid.UUID, *, owner_id: uuid.UUID, expected: SnapshotEvidenceStamp
) -> tuple[bool, int] | None:
    """Recheck the stored identity under the caller's release lock without decrypting again."""
    row = db.execute(
        _owned_snapshot(snapshot_id, owner_id).with_only_columns(
            ChartSnapshot.profile_id,
            ChartSnapshot.profile_revision,
            ChartSnapshot.schema_version,
            ChartSnapshot.fingerprint_key,
            ChartSnapshot.payload_enc,
            BirthProfile.revision,
        )
    ).one_or_none()
    if row is None:
        return None
    profile, saved, schema, fingerprint, ciphertext, current = row
    stamp = SnapshotEvidenceStamp(profile, saved, schema, fingerprint, sha256(ciphertext).digest())
    return stamp == expected, current


def derive_snapshot_dignity(snapshot: SnapshotResponse) -> ChartDignityResponse:
    """Derive a separate view of saved placements, without mutating the snapshot."""
    placements = []
    if isinstance(snapshot, ChartSnapshotResponse):
        for fact in snapshot.chart.facts:
            if not isinstance(fact, ChartFactPlacement):
                continue
            classification = classify_dignity(fact.planet, fact.sign_index, fact.degree)
            placements.append(
                PlanetaryDignity(
                    planet=fact.planet,
                    classification=classification,
                    status="unsupported"
                    if classification is None
                    else "conditional"
                    if snapshot.time_certainty == TimeCertainty.APPROXIMATE
                    else "established",
                )
            )
    return ChartDignityResponse(
        snapshot_id=snapshot.snapshot_id,
        rule_set=RULESET,
        time_certainty=snapshot.time_certainty,
        placements=placements,
    )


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


def derive_snapshot_yogas(snapshot: SnapshotResponse) -> NatalYogasResponse:
    source: str | None
    placements = None
    if isinstance(snapshot, ChartSnapshotResponse):
        chart = snapshot.chart

        placements = [f for f in chart.facts if isinstance(f, ChartFactPlacement | ChartFactLagna)]
        chart_id, version = chart.chart_id, chart.engine_version
        ayanamsha = chart.settings.ayanamsha
        source = chart.metadata.ephemeris_source
    else:
        moon = snapshot.moon
        chart_id, version = moon.chart_id, moon.method
        ayanamsha = moon.ayanamsha
        source = moon.ephemeris_source
    return NatalYogasResponse(
        snapshot_id=snapshot.snapshot_id,
        chart_id=chart_id,
        time_certainty=snapshot.time_certainty,
        engine_version=version,
        ayanamsha=ayanamsha,
        ephemeris_source=source,
        manglik=assess_manglik(
            placements, approximate=snapshot.time_certainty == TimeCertainty.APPROXIMATE
        ),
        results=detect_yogas(
            placements, approximate=snapshot.time_certainty == TimeCertainty.APPROXIMATE
        ),
    )
