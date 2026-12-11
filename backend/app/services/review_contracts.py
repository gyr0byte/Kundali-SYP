"""Provider-independent contracts for astrologer review submissions, evidence, and views."""

from __future__ import annotations

import re
from datetime import datetime
from typing import Annotated, Literal
from unicodedata import category
from uuid import UUID

from pydantic import Field, field_validator, model_validator

from app.ai.guardrails import passage_is_safe
from app.ai.schemas import (
    CitationReference,
    ClaimCertainty,
    ClaimKind,
    Locale,
    Reference,
    ReviewableClaim,
)
from app.api.schemas.dasha import DashaMethod
from app.calc.ayanamsha import AyanamshaMode
from app.calc.dasha import DashaLevel, DashaLord
from app.calc.ephemeris import EphemerisSource, NodeType
from app.calc.facts import SUPPORTED_YEAR_DAYS
from app.db.models.review import (
    ReviewDecisionType,
    ReviewEvidenceScope,
    ReviewReasonCode,
    ReviewStatus,
    ReviewSubmissionReason,
)
from app.knowledge.chunking import Applicability, House, Pada, Planet, Sign
from app.knowledge.provenance import Digest, Label, Language, Record, Version

REVIEW_EVIDENCE_SCHEMA_VERSION: Literal[1] = 1
MAX_REVIEWER_NOTE_CHARS = 1000
MAX_PROPOSED_TEXT_CHARS = 1200

_EMAIL_RE = re.compile(r"[A-Za-z0-9._%+-]+@[A-Za-z0-9.-]+\.[A-Za-z]{2,}")
_ISO_DATE_RE = re.compile(r"\b(?:19|20)\d{2}-[01]\d-[0-3]\d\b")
_COORDINATE_RE = re.compile(r"(?:[-+]?\d{1,2}\.\d{3,})\s*,\s*(?:[-+]?\d{1,3}\.\d{3,})")
_LINK_OR_MARKUP_RE = re.compile(r"https?://|[<>]|\[[^\]]*\]\(", re.IGNORECASE)


class ReviewError(Exception):
    """Base domain error for the astrologer review workflow."""


class ReviewConsentRequiredError(ReviewError):
    """Explicit user consent was not provided before submitting review material."""


class ReviewAuthorizationError(ReviewError):
    """Caller lacks active role, approved astrologer status, or assignment ownership."""


class ReviewResourceNotFoundError(ReviewError):
    """Requested snapshot or review item does not exist or is not visible to the caller."""


class ReviewStateConflictError(ReviewError):
    """Review item cannot undergo the requested lifecycle transition."""


class ReviewInvalidEvidenceError(ReviewError):
    """Submitted review claim or reviewer rationale violated grounding, safety, or privacy rules."""


def _clean_reviewer_text(value: str, *, max_chars: int, field_name: str) -> str:
    cleaned = value.strip()
    if not 1 <= len(cleaned) <= max_chars:
        raise ValueError(f"{field_name} must be between 1 and {max_chars} characters")
    if any(category(ch) in {"Cc", "Cf", "Cs"} and ch != "\n" for ch in cleaned):
        raise ValueError(f"{field_name} contains disallowed control characters")
    if _LINK_OR_MARKUP_RE.search(cleaned):
        raise ValueError(f"{field_name} must not contain links or markup")
    if _EMAIL_RE.search(cleaned) or _ISO_DATE_RE.search(cleaned) or _COORDINATE_RE.search(cleaned):
        raise ValueError(
            f"{field_name} must not contain personal identifiers, dates, or coordinates"
        )
    return cleaned


class ReviewConventionsV1(Record):
    """Non-identifying calculation conventions needed to verify a chart-scoped claim."""

    engine_version: Label
    ayanamsha: AyanamshaMode
    house_system: Literal["whole_sign"]
    node_type: NodeType
    year_days: float
    ephemeris_source: EphemerisSource
    time_certainty: ClaimCertainty
    lagna_boundary_sensitive: bool

    @field_validator("year_days")
    @classmethod
    def check_year_days(cls, value: float) -> float:
        if type(value) is bool or float(value) not in SUPPORTED_YEAR_DAYS:
            raise ValueError("Unsupported Dasha year_days convention")
        return float(value)


class ReviewPlacementFactV1(Record):
    """Categorical placement fact stripped of exact longitudes, timestamps, and IDs."""

    kind: Literal["placement"] = "placement"
    fact_id: Reference
    planet: Planet
    sign: Sign
    house: House
    nakshatra: Label
    pada: Pada
    retrograde: bool
    certainty: ClaimCertainty


class ReviewDashaFactV1(Record):
    """Categorical active Dasha lordship stripped of birth and period timestamps."""

    kind: Literal["active_dasha"] = "active_dasha"
    fact_id: Reference
    method: DashaMethod
    level: DashaLevel
    lord: DashaLord
    parent_lord: DashaLord | None = None
    certainty: ClaimCertainty


ReviewFactV1 = Annotated[
    ReviewPlacementFactV1 | ReviewDashaFactV1,
    Field(discriminator="kind"),
]


class ReviewSourceEvidenceV1(Record):
    """Exact cited passage and public provenance shown side by side during review."""

    citation_id: CitationReference
    source_version: Version
    language: Language
    tier: Literal[1, 2, 3]
    title: Label
    author: Label | None = None
    edition: Label | None = None
    chapter: Label | None = None
    page: Label | None = None
    verse: Label | None = None
    attribution: Label
    passage_text: str = Field(min_length=1, max_length=1200)
    content_sha256: Digest


class ReviewClaimEvidenceV1(Record):
    """Validated claim and server-rendered reading submitted for verification."""

    kind: ClaimKind
    target: Applicability
    claim_text: str = Field(min_length=1, max_length=400)
    rendered_answer: str = Field(min_length=1, max_length=2000)
    disclaimer: str = Field(min_length=1, max_length=400)
    conditional: bool
    citation_id: CitationReference | None = None


class ReviewEvidenceV1(Record):
    """Version 1 privacy-minimised reviewer packet."""

    schema_version: Literal[1] = REVIEW_EVIDENCE_SCHEMA_VERSION
    scope: ReviewEvidenceScope
    language: Locale
    conventions: ReviewConventionsV1 | None = None
    facts: tuple[ReviewFactV1, ...] = Field(default=(), max_length=1)
    sources: tuple[ReviewSourceEvidenceV1, ...] = Field(default=(), max_length=1)
    claim: ReviewClaimEvidenceV1

    @field_validator("schema_version", mode="before")
    @classmethod
    def version_must_be_integer(cls, value: object) -> object:
        if type(value) is not int:
            raise ValueError("Expected integer schema_version")
        return value

    @model_validator(mode="after")
    def check_scope_and_citation_invariants(self) -> ReviewEvidenceV1:
        if self.scope == ReviewEvidenceScope.GENERAL:
            if self.conventions is not None or self.facts:
                raise ValueError("General review evidence must not include chart facts")
        else:
            if self.conventions is None or len(self.facts) != 1:
                raise ValueError("Chart review evidence requires conventions and one scoped fact")

        if self.claim.citation_id is None:
            if self.sources:
                raise ValueError("Uncited fact claims must not include source passages")
        elif len(self.sources) != 1 or self.sources[0].citation_id != self.claim.citation_id:
            raise ValueError("Cited review claims require the matching source passage")
        return self


class ReviewSubmissionRequest(Record):
    """Explicit user-authorised submission of a single validated claim for review."""

    consent_granted: bool
    submission_reason: ReviewSubmissionReason
    language: Locale = "en"
    snapshot_id: UUID | None = None
    claim: ReviewableClaim
    sample_invitation: Digest | None = None

    @field_validator("consent_granted", mode="before")
    @classmethod
    def strict_bool_consent(cls, value: object) -> object:
        if type(value) is not bool:
            raise ValueError("consent_granted must be a boolean")
        return value


class ReviewDecisionInput(Record):
    """Practitioner verification, correction request, or rejection for an assigned review."""

    decision: ReviewDecisionType
    expected_evidence_sha256: Digest
    reason_code: ReviewReasonCode | None = None
    reviewer_note: str | None = None
    proposed_text: str | None = None

    @field_validator("reviewer_note")
    @classmethod
    def validate_reviewer_note(cls, value: str | None) -> str | None:
        if value is None:
            return None
        return _clean_reviewer_text(
            value,
            max_chars=MAX_REVIEWER_NOTE_CHARS,
            field_name="reviewer_note",
        )

    @field_validator("proposed_text")
    @classmethod
    def validate_proposed_text(cls, value: str | None) -> str | None:
        if value is None:
            return None
        cleaned = _clean_reviewer_text(
            value,
            max_chars=MAX_PROPOSED_TEXT_CHARS,
            field_name="proposed_text",
        )
        if not passage_is_safe(cleaned):
            raise ValueError("proposed_text violated content safety guardrails")
        return cleaned

    @model_validator(mode="after")
    def check_decision_requirements(self) -> ReviewDecisionInput:
        if self.decision in (
            ReviewDecisionType.CORRECTION_REQUESTED,
            ReviewDecisionType.REJECTED,
        ) and (self.reason_code is None or self.reviewer_note is None):
            raise ValueError(
                "reason_code and reviewer_note are required for correction_requested and rejected"
            )
        if (
            self.decision != ReviewDecisionType.CORRECTION_REQUESTED
            and self.proposed_text is not None
        ):
            raise ValueError("proposed_text is only permitted for correction_requested decisions")
        return self


class ReviewerDecisionView(Record):
    """Reviewer-facing decision projection with zero raw account UUIDs."""

    decision_id: UUID
    decision: ReviewDecisionType
    reason_code: ReviewReasonCode | None = None
    reviewer_note: str | None = None
    proposed_text: str | None = None
    evidence_schema_version: int
    evidence_sha256: Digest
    decided_at: datetime
    notes_redacted_at: datetime | None = None
    decided_by_viewer: bool


class PractitionerStats(Record):
    """Personal counts over the review decisions currently eligible for reporting."""

    reviewed: int
    verified: int
    corrections: int
    rejected: int
    approval_rate_basis_points: int | None


class ReviewerQueueItemView(Record):
    """Queue summary excluding derived astrological evidence and all account/snapshot UUIDs."""

    review_id: UUID
    submission_reason: ReviewSubmissionReason
    status: ReviewStatus
    language: Locale
    evidence_scope: ReviewEvidenceScope
    evidence_schema_version: int
    evidence_sha256: Digest
    is_assigned_to_viewer: bool
    assigned_at: datetime | None = None
    completed_at: datetime | None = None
    created_at: datetime


class ReviewerReviewDetailView(Record):
    """Side-by-side reviewer view omitting user identity, account UUIDs, and birth details."""

    review_id: UUID
    submission_reason: ReviewSubmissionReason
    status: ReviewStatus
    language: Locale
    evidence_scope: ReviewEvidenceScope
    evidence_schema_version: int
    evidence_sha256: Digest
    evidence_available: bool
    evidence: ReviewEvidenceV1 | None = None
    is_assigned_to_viewer: bool
    assigned_at: datetime | None = None
    completed_at: datetime | None = None
    consent_withdrawn_at: datetime | None = None
    evidence_purged_at: datetime | None = None
    created_at: datetime
    decision: ReviewerDecisionView | None = None


class SubmitterDecisionSummary(Record):
    """Submitter-visible decision summary omitting the reviewer's raw account UUID."""

    decision: ReviewDecisionType
    reason_code: ReviewReasonCode | None = None
    reviewer_display_name: Label | None = None
    reviewer_note: str | None = None
    proposed_text: str | None = None
    decided_at: datetime
    notes_redacted_at: datetime | None = None


class SubmitterReviewView(Record):
    """Owner-scoped lifecycle projection for the user who submitted the review."""

    review_id: UUID
    submission_reason: ReviewSubmissionReason
    status: ReviewStatus
    language: Locale
    evidence_scope: ReviewEvidenceScope
    snapshot_id: UUID | None = None
    evidence_schema_version: int
    evidence_sha256: Digest
    consent_granted_at: datetime
    consent_withdrawn_at: datetime | None = None
    evidence_purged_at: datetime | None = None
    created_at: datetime
    completed_at: datetime | None = None
    cancelled_at: datetime | None = None
    decision: SubmitterDecisionSummary | None = None
