"""Owner and editor contracts for standalone knowledge candidates."""

import re
from datetime import datetime
from typing import Annotated, Final, Literal
from unicodedata import category, normalize
from uuid import UUID

from pydantic import Field, StringConstraints, field_validator, model_validator

from app.ai.guardrails import passage_is_safe
from app.knowledge.chunking import Applicability, DashaRule
from app.knowledge.practitioner_promotion import PromotionBinding, PromotionBlocker
from app.knowledge.provenance import Digest, Record, Version, canonical_bytes, sha256

TERMS_VERSION: Final = "academic-contribution-v1"
SCOPE: Final = "restricted-academic-editorial-review"
Language = Literal["en", "ne"]
Decision = Literal["accepted", "changes_requested", "rejected"]
Status = Literal["draft", "submitted", "accepted", "changes_requested", "rejected", "withdrawn"]
Attribution = Annotated[str, StringConstraints(strict=True, min_length=1, max_length=100)]


def clean_plain_text(value: str) -> str:
    return normalize("NFC", value.replace("\r\n", "\n").replace("\r", "\n")).strip()


def contains_private_or_markup(value: str) -> bool:
    return any(category(c) in {"Cc", "Cf", "Cs"} and c != "\n" for c in value) or bool(
        re.search(
            r"[<>`]|\[[^\]]*\]\(|(?:https?://|www\.)|\S+@\S+|\b\d{4}-\d{2}-\d{2}\b", value, re.I
        )
    )


class ContributionContent(Record):
    title: str = Field(strict=True, min_length=1, max_length=160)
    language: Language
    passage: str = Field(strict=True, min_length=1, max_length=3000)
    applicability: Applicability
    convention: str | None = Field(default=None, strict=True, min_length=1, max_length=160)
    reference: str | None = Field(default=None, strict=True, min_length=1, max_length=300)
    limitations: str = Field(strict=True, min_length=1, max_length=1000)

    @field_validator("title", "passage", "convention", "reference", "limitations", mode="before")
    @classmethod
    def normalize_text(cls, value: object) -> object:
        return clean_plain_text(value) if isinstance(value, str) else value

    def digest(self) -> str:
        return sha256(canonical_bytes(self.model_dump(mode="json")))


class DraftContent(ContributionContent):
    @model_validator(mode="after")
    def screen(self) -> "DraftContent":
        if (
            isinstance(self.applicability, DashaRule)
            and self.applicability.level == "MD"
            and self.applicability.parent_lord is not None
        ):
            raise ValueError("Mahadasha cannot have a parent lord")
        text = "\n".join(
            filter(
                None, (self.title, self.passage, self.convention, self.reference, self.limitations)
            )
        )
        if contains_private_or_markup(text) or not passage_is_safe(text):
            raise ValueError("Contribution text did not pass safety screening")
        return self


class DraftEdit(Record):
    version: Version
    content: DraftContent


class ReviewDraftInput(Record):
    review_id: UUID
    content: DraftContent
    standalone_confirmed: Literal[True]

    @field_validator("standalone_confirmed", mode="before")
    @classmethod
    def require_confirmation(cls, value: object) -> bool:
        if value is not True:
            raise ValueError("Explicit standalone authorship confirmation is required")
        return True


class SubmitInput(Record):
    version: Version
    terms_version: Literal["academic-contribution-v1"]
    original_authorship: Literal[True]
    submission_rights: Literal[True]
    scope_consent: Literal[True]
    attribution_consent: Literal[True]
    attribution: Attribution

    @field_validator(
        "original_authorship",
        "submission_rights",
        "scope_consent",
        "attribution_consent",
        mode="before",
    )
    @classmethod
    def exact_consent(cls, value: object) -> bool:
        if value is not True:
            raise ValueError("Explicit consent is required")
        return True


class DecisionInput(Record):
    revision: Version
    digest: Digest
    decision: Decision
    reason: str | None = Field(default=None, strict=True, min_length=1, max_length=1000)

    @field_validator("reason", mode="before")
    @classmethod
    def clean_reason(cls, value: object) -> object:
        return clean_plain_text(value) if isinstance(value, str) else value

    @model_validator(mode="after")
    def require_reason(self) -> "DecisionInput":
        if self.decision != "accepted" and not self.reason:
            raise ValueError("Editorial feedback is required")
        if self.reason and contains_private_or_markup(self.reason):
            raise ValueError("Use plain editorial feedback without contact information")
        return self


class VersionInput(Record):
    version: Version


class AttributionPreview(Record):
    attribution: Attribution
    credential_approved_at: datetime
    terms_version: Literal["academic-contribution-v1"] = TERMS_VERSION
    scope: Literal["restricted-academic-editorial-review"] = SCOPE


class RightsDeclaration(AttributionPreview):
    original_authorship: Literal[True] = True
    submission_rights: Literal[True] = True
    scope_consent: Literal[True] = True
    attribution_consent: Literal[True] = True
    accepted_at: datetime
    digest: Digest


class DecisionView(Record):
    decision: Decision
    reason: str | None
    decided_at: datetime


class RevisionView(Record):
    revision: Version
    content: ContributionContent
    rights: RightsDeclaration
    editorial: DecisionView | None


class ContributionSummary(Record):
    id: UUID
    title: str
    language: Language
    status: Status
    version: Version
    current_revision: int
    updated_at: datetime


class ContributionView(ContributionSummary):
    draft: ContributionContent | None
    latest: RevisionView | None
    attribution_withdrawn_at: datetime | None


class ContributionPage(Record):
    items: list[ContributionSummary]
    next_offset: int | None


class OwnerPage(ContributionPage):
    author: AttributionPreview | None


class RevisionPage(Record):
    items: list[RevisionView]
    next_offset: int | None


class PromotionInspection(Record):
    revision: RevisionView
    binding: PromotionBinding
    blockers: list[PromotionBlocker]
    release_status: Literal["unreleased", "existing_lineage"]
