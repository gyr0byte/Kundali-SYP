"""Bounded fixture and report formats shared by the evaluator and the reader."""

import hashlib
import json
from collections import Counter, defaultdict
from datetime import UTC, date, datetime, time
from decimal import Decimal
from fractions import Fraction
from math import isfinite
from statistics import fmean, median
from typing import Annotated, Literal, Self

from pydantic import (
    AwareDatetime,
    BaseModel,
    ConfigDict,
    Field,
    StringConstraints,
    field_validator,
    model_validator,
)

from app.calc.ayanamsha import AyanamshaMode
from app.calc.ephemeris import CelestialBody, NodeType

MAX_REPORT_BYTES = 768 * 1024
MAX_MANIFEST_BYTES = 96 * 1024
MAX_OBSERVATIONS = 1400
Module = Literal[
    "civil",
    "ephemeris",
    "houses",
    "lunar",
    "dasha",
    "uncertainty",
    "divisional_dignity",
    "transits",
    "milan",
    "panchang",
]
Evidence = Literal["mathematical", "same_engine", "independent", "regression"]
Status = Literal[
    "passed",
    "failed",
    "inconclusive",
    "not_comparable",
    "missing_reference",
    "not_run",
    "unqualified",
]
Unit = Literal["degrees", "degrees_per_day", "seconds", "days", "julian_days", "category"]
Source = Literal["swieph", "moshier", "mixed"]
Detail = Literal[
    "within_tolerance",
    "exceeded_tolerance",
    "classification_mismatch",
    "boundary_overlap",
    "uncertain_birth_time",
    "different_convention",
    "unsupported",
    "engine_error",
    "reference_missing",
    "milan_pending",
    "panchang_pending",
]
Key = Annotated[str, StringConstraints(pattern=r"^[a-z0-9][a-z0-9_-]{0,63}$")]
Digest = Annotated[str, StringConstraints(pattern=r"^[a-f0-9]{64}$")]
Label = Annotated[str, StringConstraints(min_length=1, max_length=220, pattern=r"^[^\x00-\x1f]+$")]
Number = Annotated[float, Field(allow_inf_nan=False, ge=-1e10, le=1e10)]
Error = Annotated[float, Field(allow_inf_nan=False, ge=0, le=1e10)]
Value = Number | Label
Count = Annotated[int, Field(ge=0, le=MAX_OBSERVATIONS)]


class Record(BaseModel):
    model_config = ConfigDict(extra="forbid", frozen=True, strict=True, hide_input_in_errors=True)


def canonical(value: BaseModel) -> bytes:
    return json.dumps(
        value.model_dump(mode="json"),
        sort_keys=True,
        separators=(",", ":"),
        allow_nan=False,
        ensure_ascii=False,
    ).encode("utf-8")


def sha256(value: bytes) -> str:
    return hashlib.sha256(value).hexdigest()


def _unique_fields(pairs: list[tuple[str, object]]) -> dict[str, object]:
    fields = dict(pairs)
    if len(fields) != len(pairs):
        raise ValueError("Duplicate JSON key")
    return fields


def strict_json(raw: bytes) -> object:
    return json.loads(raw.decode("utf-8"), object_pairs_hook=_unique_fields)


class Reference(Record):
    id: Key
    title: Label
    category: Evidence
    version: Label
    method: Label
    limitations: Label
    url: (
        Annotated[
            str, StringConstraints(pattern=r"^https://[A-Za-z0-9./_?=%&+:#@-]+$", max_length=700)
        ]
        | None
    ) = None
    retrieved_on: date | None = None
    artifact_sha256: Digest | None = None

    @model_validator(mode="after")
    def independent_provenance(self) -> Self:
        if self.category == "independent" and (self.url is None or self.retrieved_on is None):
            raise ValueError("Independent evidence requires a dated public source")
        return self


class ChartInput(Record):
    date: date
    time: time
    timezone: Annotated[str, StringConstraints(pattern=r"^[A-Za-z][A-Za-z0-9_+/-]{0,63}$")]
    latitude: Annotated[float, Field(ge=-90, le=90, allow_inf_nan=False)]
    longitude: Annotated[float, Field(ge=-180, le=180, allow_inf_nan=False)]

    @model_validator(mode="after")
    def civil_input(self) -> Self:
        if self.time.tzinfo is not None or not 1650 <= self.date.year <= 2200:
            raise ValueError("Fixture must use a bounded local civil input")
        return self


class Baseline(Record):
    fixture_sha256: Digest
    moon_longitude: Number
    lagna_longitude: Number
    moon_nakshatra: Label
    moon_pada: Annotated[int, Field(ge=1, le=4)]
    lagna_sign: Label


class ChartFixture(Record):
    id: Key
    classification: Literal["synthetic"]
    input: ChartInput
    ayanamsha: AyanamshaMode
    node: NodeType
    certainty: Literal["exact", "approximate"]
    year_days: Number
    expected: Literal["direct-swiss"]
    baseline: Baseline | None = None

    @field_validator("year_days")
    @classmethod
    def supported_year(cls, value: float) -> float:
        if value not in (360.0, 365.2425, 365.25):
            raise ValueError("Unsupported fixture year length")
        return value


class Probe(Record):
    id: Key
    classification: Literal["synthetic", "public_reference"]
    operation: Literal[
        "civil_utc",
        "julian_day",
        "gregorian",
        "bs_date",
        "bs_roundtrip",
        "longitude",
        "house",
        "lunar_bin",
        "horizons_moon",
        "dasha",
        "moon_window",
        "varga",
        "stored_varga",
        "dignity",
        "ingress",
        "coverage",
        "availability",
    ]
    module: Module
    reference: Key
    inputs: Annotated[tuple[Label, ...], Field(max_length=5)]
    expected: Value | None = None
    tolerance: Error | None = None
    state: (
        Literal["inconclusive", "not_comparable", "missing_reference", "not_run", "unqualified"]
        | None
    ) = None
    detail: Detail | None = None

    @model_validator(mode="after")
    def expected_or_gap(self) -> Self:
        arity = {
            "civil_utc": 3,
            "julian_day": 1,
            "gregorian": 1,
            "bs_date": 1,
            "bs_roundtrip": 1,
            "longitude": 1,
            "house": 2,
            "lunar_bin": 1,
            "horizons_moon": 1,
            "dasha": 5,
            "moon_window": 3,
            "varga": 2,
            "stored_varga": 2,
            "dignity": 3,
            "ingress": 4,
            "coverage": 1,
            "availability": 0,
        }
        if len(self.inputs) != arity[self.operation]:
            raise ValueError("Incorrect fixture argument count")
        if self.operation == "availability":
            if (
                self.state is None
                or self.detail is None
                or self.inputs
                or self.expected is not None
            ):
                raise ValueError("Availability row requires a reason and no executable input")
        elif self.state is not None and not (self.state == "inconclusive" and self.detail):
            raise ValueError(
                "Only known classification uncertainty is allowed on executable probes"
            )
        elif self.expected is None and self.operation != "ingress":
            raise ValueError("Executable probe must define an expected value")
        elif self.tolerance is None and not isinstance(self.expected, str):
            raise ValueError("Categorical expectations require text")
        try:
            self._validate_arguments()
        except (OverflowError, ZeroDivisionError) as exc:
            raise ValueError("Invalid fixture argument") from exc
        return self

    def _validate_arguments(self) -> None:
        args = self.inputs
        match self.operation:
            case "civil_utc" | "moon_window" | "ingress" | "bs_roundtrip":
                day = date.fromisoformat(args[1] if self.operation == "ingress" else args[0])
                if not 1801 <= day.year <= 2199:
                    raise ValueError("Civil probe date outside the evaluation scope")
                if self.operation == "civil_utc" and time.fromisoformat(args[1]).tzinfo is not None:
                    raise ValueError("Local civil clocks require an IANA zone")
                if self.operation == "moon_window":
                    AyanamshaMode(args[2])
                if self.operation == "ingress" and (
                    args[0] not in tuple(CelestialBody)
                    or not all(0 <= int(sign) < 12 for sign in args[2:])
                    or args[2] == args[3]
                    or self.tolerance != 60.0
                ):
                    raise ValueError("Invalid ingress probe")
            case "julian_day" | "horizons_moon" | "coverage" | "dasha":
                instant = datetime.fromisoformat(args[1] if self.operation == "dasha" else args[0])
                if instant.utcoffset() is None:
                    raise ValueError("Explicit offset required")
                if self.operation == "dasha" and (
                    args[2] not in {"360", "365.2425", "365.25"}
                    or args[3] not in {"exact", "approximate"}
                    or not 0 <= float(args[0]) < 360
                    or self.tolerance != 1.0
                ):
                    raise ValueError("Invalid Dasha probe")
            case "house" | "longitude" | "lunar_bin":
                if not all(isfinite(float(value)) and abs(float(value)) <= 720 for value in args):
                    raise ValueError("Invalid geometry probe")
            case "varga" | "stored_varga":
                if args[0] not in {"d9", "d10"} or abs(Fraction(args[1])) > 720:
                    raise ValueError("Invalid divisional probe")
            case "dignity":
                if not 0 <= int(args[1]) < 12 or not 0 <= float(args[2]) < 30:
                    raise ValueError("Invalid dignity probe")


class Tolerances(Record):
    longitude_degrees: Annotated[float, Field(ge=0.01, le=0.01)]
    speed_degrees_per_day: Annotated[float, Field(ge=0.000001, le=0.000001)]
    lagna_uncertainty_degrees: Annotated[float, Field(ge=0.5, le=0.5)]
    dasha_days: Annotated[float, Field(ge=1.0, le=1.0)]
    ingress_seconds: Annotated[float, Field(ge=60.0, le=60.0)]


class Manifest(Record):
    version: Literal[1]
    tolerances: Tolerances
    references: Annotated[tuple[Reference, ...], Field(min_length=4, max_length=25)]
    charts: Annotated[tuple[ChartFixture, ...], Field(min_length=1, max_length=30)]
    probes: Annotated[tuple[Probe, ...], Field(max_length=90)]

    @field_validator("version", mode="before")
    @classmethod
    def integer_version(cls, value: object) -> object:
        if type(value) is not int:
            raise ValueError("Fixture version must be an integer")
        return value

    @model_validator(mode="after")
    def distinct_bound_fixtures(self) -> Self:
        refs = {ref.id for ref in self.references}
        ids = [chart.id for chart in self.charts] + [probe.id for probe in self.probes]
        if len(refs) != len(self.references) or len(ids) != len(set(ids)):
            raise ValueError("Repeated fixture or reference ID")
        if any(probe.reference not in refs for probe in self.probes):
            raise ValueError("Unknown fixture reference")
        required = {"direct-swiss", "whole-sign", "nakshatra", "repeated-input", "engine-baseline"}
        if not required <= refs:
            raise ValueError("Required chart reference metadata is missing")
        if sum(probe.operation == "ingress" for probe in self.probes) > 5:
            raise ValueError("Transit reference scan budget exceeded")
        if sum(probe.operation == "moon_window" for probe in self.probes) > 4:
            raise ValueError("Moon-window budget exceeded")
        return self


def numeric_error(actual: Value, expected: Value, unit: Unit) -> float:
    if unit == "seconds" and isinstance(actual, str) and isinstance(expected, str):
        observed, reference = datetime.fromisoformat(actual), datetime.fromisoformat(expected)
        if observed.utcoffset() is None or reference.utcoffset() is None:
            raise ValueError("Explicit UTC offset required for temporal evidence")
        return abs((observed.astimezone(UTC) - reference.astimezone(UTC)).total_seconds())
    if isinstance(actual, str) or isinstance(expected, str) or unit == "category":
        raise ValueError("Numeric metric requires matching units and values")
    distance = abs(Decimal(str(actual)) - Decimal(str(expected)))
    if unit == "degrees":
        distance %= 360
        distance = min(distance, 360 - distance)
    return float(distance)


class Observation(Record):
    case_id: Key
    module: Module
    metric: Key
    reference: Key
    evidence: Evidence
    convention: Label
    unit: Unit
    status: Status
    detail: Detail
    actual: Value | None = None
    expected: Value | None = None
    tolerance: Error | None = None
    error: Error | None = None
    source: Source | None = None

    @model_validator(mode="after")
    def verify_measurement(self) -> Self:
        if self.status not in {"passed", "failed"}:
            if self.error is not None:
                raise ValueError("Ineligible observations cannot contribute an error")
            return self
        if self.expected is None or self.actual is None:
            raise ValueError("An executed comparison needs both values")
        if self.unit == "category":
            if not isinstance(self.actual, str) or not isinstance(self.expected, str):
                raise ValueError("Category values must be text")
            agrees = self.actual == self.expected
            if self.error is not None or self.tolerance is not None:
                raise ValueError("A categorical check uses exact agreement")
        else:
            distance = numeric_error(self.actual, self.expected, self.unit)
            if self.error != distance or self.tolerance is None:
                raise ValueError("Numeric discrepancy is inconsistent")
            agrees = distance <= self.tolerance
        if agrees != (self.status == "passed"):
            raise ValueError("Outcome does not match the comparison")
        detail = (
            "within_tolerance"
            if agrees
            else ("classification_mismatch" if self.unit == "category" else "exceeded_tolerance")
        )
        if self.detail != detail:
            raise ValueError("Outcome explanation does not match the comparison")
        return self


class CaseView(Record):
    id: Key
    classification: Literal["synthetic", "public_reference"]
    input: ChartInput | None = None
    parameters: tuple[Label, ...] = Field(default=(), max_length=5)
    digest: Digest


class Counts(Record):
    passed: Count = 0
    failed: Count = 0
    inconclusive: Count = 0
    not_comparable: Count = 0
    missing_reference: Count = 0
    not_run: Count = 0
    unqualified: Count = 0


class Summary(Record):
    module: Module
    evidence: Evidence
    metric: Key
    unit: Unit
    tolerance: Error | None
    counts: Counts
    comparable: Count
    mean_error: Error | None
    median_error: Error | None
    max_error: Error | None
    exceeded: Count


def summarize(observations: tuple[Observation, ...]) -> tuple[Summary, ...]:
    groups: dict[tuple[Module, Evidence, Key, Unit, float | None], list[Observation]] = defaultdict(
        list
    )
    for row in observations:
        groups[row.module, row.evidence, row.metric, row.unit, row.tolerance].append(row)
    summaries = []
    for (module, evidence, metric, unit, tolerance), rows in groups.items():
        counts = Counts.model_validate(dict(Counter(row.status for row in rows)))
        errors = [row.error for row in rows if row.error is not None]
        summaries.append(
            Summary(
                module=module,
                evidence=evidence,
                metric=metric,
                unit=unit,
                tolerance=tolerance,
                counts=counts,
                comparable=counts.passed + counts.failed,
                mean_error=fmean(errors) if errors else None,
                median_error=median(errors) if errors else None,
                max_error=max(errors) if errors else None,
                exceeded=counts.failed if tolerance is not None else 0,
            )
        )
    return tuple(summaries)


class EphemerisFile(Record):
    name: Annotated[str, StringConstraints(pattern=r"^[a-zA-Z0-9_-]{1,40}\.se1$")]
    sha256: Digest


class Environment(Record):
    engine: Label
    native: Label
    binding: Label
    tzdata: Label
    calendar: Label
    calendar_sha256: Digest
    native_sha256: Digest
    code_sha256: Digest
    fixture_sha256: Digest
    ephemeris_files: tuple[EphemerisFile, ...] = Field(max_length=64)
    requested_flags: Label


class EvidenceReport(Record):
    environment: Environment
    fixture_version: Literal[1]
    references: tuple[Reference, ...] = Field(min_length=4, max_length=25)
    cases: tuple[CaseView, ...] = Field(min_length=1, max_length=120)
    observations: tuple[Observation, ...] = Field(min_length=1, max_length=MAX_OBSERVATIONS)
    summaries: tuple[Summary, ...] = Field(min_length=1, max_length=300)

    @model_validator(mode="after")
    def verify_records(self) -> Self:
        refs = {ref.id: ref.category for ref in self.references}
        cases = {case.id for case in self.cases}
        if len(cases) != len(self.cases) or len(refs) != len(self.references):
            raise ValueError("Duplicate case or reference")
        identities = {
            (row.case_id, row.module, row.metric, row.reference) for row in self.observations
        }
        order = [
            (row.module, row.evidence, row.metric, row.case_id, row.reference)
            for row in self.observations
        ]
        if len(identities) != len(self.observations) or order != sorted(order):
            raise ValueError("Observation identities or ordering are invalid")
        if {row.case_id for row in self.observations} != cases or any(
            refs.get(row.reference) != row.evidence for row in self.observations
        ):
            raise ValueError("Observation provenance is invalid")
        if self.summaries != summarize(self.observations):
            raise ValueError("Report aggregates do not match observations")
        return self


class Report(Record):
    schema_version: Literal[1] = 1
    generated_at: AwareDatetime
    git_commit: Annotated[str, StringConstraints(pattern=r"^[a-f0-9]{40}$")] | None
    evidence_sha256: Digest
    evidence: EvidenceReport

    @field_validator("schema_version", mode="before")
    @classmethod
    def integer_version(cls, value: object) -> object:
        if type(value) is not int:
            raise ValueError("Report version must be an integer")
        return value

    @model_validator(mode="after")
    def verify_reproducible_digest(self) -> Self:
        if self.evidence_sha256 != sha256(canonical(self.evidence)):
            raise ValueError("Evidence digest does not match")
        return self


class Envelope(Record):
    checksum: Digest
    report: Report

    @model_validator(mode="after")
    def verify_report_digest(self) -> Self:
        if self.checksum != sha256(canonical(self.report)):
            raise ValueError("Report checksum does not match")
        return self
