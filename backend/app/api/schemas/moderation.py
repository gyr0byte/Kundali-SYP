"""Bounded contracts for reporting one Assistant answer or citation."""

from typing import Annotated, Literal, Self
from uuid import UUID

from pydantic import AwareDatetime, Field, field_validator, model_validator

from app.ai.schemas import CitationReference, Locale, ReviewableClaim
from app.api.schemas.conversation import PartId, Revision
from app.knowledge.provenance import Digest, Label, Language, Record, Version

Scope = Literal["answer", "citation"]
Reason = Literal[
    "incorrect_calculation",
    "incorrect_interpretation",
    "irrelevant_citation",
    "unsupported_claim",
    "unsafe_content",
    "privacy_concern",
    "other",
]
Status = Literal["submitted", "confirmed", "dismissed", "resolved", "withdrawn"]
EvidenceState = Literal["reconstructed", "reason_only", "unavailable", "withdrawn"]
DecisionReason = Literal[
    "finding_recorded",
    "insufficient_evidence",
    "duplicate_issue",
    "outside_scope",
    "addressed",
    "no_action_needed",
]


class SavedSelection(Record):
    kind: Literal["saved"]
    conversation_id: UUID
    turn_id: UUID
    part_id: PartId


class UnsavedSelection(Record):
    kind: Literal["unsaved"]
    language: Locale
    snapshot_id: UUID | None = None
    claim: ReviewableClaim


Selection = Annotated[SavedSelection | UnsavedSelection, Field(discriminator="kind")]


class PreviewInput(Record):
    scope: Scope
    reason: Reason
    include_evidence: Annotated[bool, Field(strict=True)]
    selection: Selection | None = None

    @model_validator(mode="after")
    def check_selection(self) -> Self:
        if self.include_evidence and self.selection is None:
            raise ValueError("Evidence sharing requires a selection")
        return self


class ReportInput(PreviewInput):
    request_id: UUID
    consent_granted: Literal[True]
    preview_binding: Digest

    @field_validator("consent_granted", mode="before")
    @classmethod
    def check_consent(cls, value: object) -> object:
        if value is not True:
            raise ValueError("Explicit consent is required")
        return value


class SharedCitation(Record):
    citation_id: CitationReference
    title: Label
    source_version: Version
    language: Language
    passage: str = Field(min_length=1, max_length=1200)
    content_sha256: Digest


class SharedEvidence(Record):
    language: Locale
    answer: str | None = Field(default=None, min_length=1, max_length=400)
    conditional: bool | None = None
    engine_version: str | None = Field(default=None, min_length=1, max_length=100)
    citation: SharedCitation | None = None


class PreviewView(Record):
    scope: Scope
    reason: Reason
    evidence_state: EvidenceState
    evidence: SharedEvidence | None
    binding: Digest
    retention_days: Annotated[int, Field(ge=1, le=30)]


class ReportSummary(Record):
    report_id: UUID
    scope: Scope
    reason: Reason
    status: Status
    revision: Revision
    created_at: AwareDatetime
    expires_at: AwareDatetime
    withdrawn_at: AwareDatetime | None
    confirmed_at: AwareDatetime | None
    decided_at: AwareDatetime | None
    decision_reason: DecisionReason | None


class ReportView(ReportSummary):
    evidence_state: EvidenceState
    evidence_id: UUID | None
    evidence: SharedEvidence | None


class ReportPage(Record):
    items: tuple[ReportSummary, ...] = Field(max_length=20)
    next_offset: int | None


class WithdrawInput(Record):
    expected_revision: Revision


class DecisionInput(WithdrawInput):
    decision: Literal["confirmed", "dismissed", "resolved"]
    reason: DecisionReason
    expected_evidence_id: UUID | None

    @model_validator(mode="after")
    def check_reason(self) -> Self:
        allowed = {
            "confirmed": {"finding_recorded"},
            "dismissed": {"insufficient_evidence", "duplicate_issue", "outside_scope"},
            "resolved": {"addressed", "no_action_needed"},
        }
        if self.reason not in allowed[self.decision]:
            raise ValueError("Choose a reason for this decision")
        return self
