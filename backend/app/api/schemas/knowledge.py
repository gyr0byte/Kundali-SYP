"""Typed request and response schemas for authenticated editorial knowledge administration."""

from __future__ import annotations

import uuid
from datetime import datetime
from typing import Any, Literal

from pydantic import BaseModel, ConfigDict, Field, HttpUrl, field_validator

from app.knowledge.chunking import Applicability, Topic
from app.knowledge.provenance import Digest, Key, Language, Version

MAX_KNOWLEDGE_ACTION_BODY_BYTES = 16_384
MAX_MANIFEST_UPLOAD_BYTES = 2_000_000
MAX_MANIFEST_HTTP_BODY_BYTES = 2_500_000
MAX_MANIFEST_UPLOAD_CHUNKS = 200

RightsClearanceStatus = Literal["pending", "cleared", "rejected", "withdrawn"]
EditorialStatus = Literal["pending", "approved", "rejected"]
DisplayApprovalStatus = Literal["active", "revoked", "superseded"]
ExplanationReviewStatus = Literal["ineligible", "pending", "reviewed"]
SourceCollection = Literal["production", "test"]


class ManifestValidateRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")

    manifest_json: str = Field(min_length=2, max_length=MAX_MANIFEST_UPLOAD_BYTES)


class ManifestImportRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")

    manifest_json: str = Field(min_length=2, max_length=MAX_MANIFEST_UPLOAD_BYTES)
    expected_manifest_sha256: Digest


class RightsClearRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")

    review_reference: str = Field(min_length=3, max_length=500)
    expected_manifest_sha256: Digest


class RightsRejectRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")

    reason: str = Field(min_length=3, max_length=500)
    expected_manifest_sha256: Digest


class ChunkEditorialApproveRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")

    citation_id: str = Field(min_length=3, max_length=200)
    expected_content_sha256: Digest
    review_reference: str = Field(min_length=3, max_length=500)


class ChunkEditorialRejectRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")

    citation_id: str = Field(min_length=3, max_length=200)
    expected_content_sha256: Digest
    reason: str = Field(min_length=3, max_length=500)


class DisplayApproveRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")

    citation_id: str = Field(min_length=3, max_length=200)
    expected_content_sha256: Digest
    expected_language: Language
    expected_source_version: Version
    review_reference: str = Field(min_length=3, max_length=500)
    explanation_for: Applicability | None = None


class DisplayRevokeRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")

    citation_id: str = Field(min_length=3, max_length=200)
    reason: str = Field(min_length=3, max_length=500)


class ExplanationReviewRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")

    citation_id: str = Field(min_length=3, max_length=200)
    expected_approval_id: uuid.UUID
    expected_content_sha256: Digest
    expected_language: Language
    expected_source_version: Version
    expected_applicability: Applicability
    decision: Literal["attest", "remove"]
    confirmed: Literal[True]
    review_reference: str = Field(min_length=3, max_length=500)

    @field_validator("confirmed", mode="before")
    @classmethod
    def require_explicit_confirmation(cls, value: object) -> object:
        if value is not True:
            raise ValueError("Explicit review confirmation is required")
        return value


class SourcePublishRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")

    publication_review: str = Field(min_length=3, max_length=500)
    expected_manifest_sha256: Digest


class SourceWithdrawRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")

    reason: str = Field(min_length=3, max_length=500)
    rights_withdrawn: bool = False
    expected_manifest_sha256: Digest


class PublicationReadinessSummary(BaseModel):
    rights_cleared: bool
    editorial_approved_count: int
    editorial_pending_count: int
    editorial_rejected_count: int
    active_display_approval_count: int
    retrieval_eligible_count: int
    ready_on_publish_count: int
    has_newer_published_version: bool
    active_predecessor_version: int | None
    active_predecessor_approval_count: int
    can_publish_lifecycle: bool
    can_publish_with_usable_passages: bool
    blockers: list[str]


class KnowledgeSourceSummary(BaseModel):
    source_id: str
    version: int
    supersedes_version: int | None
    tier: int
    collection: SourceCollection
    title: str
    author: str
    translator: str | None
    edition: str
    language: str
    tradition: str
    rights_status: str
    rights_clearance_status: RightsClearanceStatus
    enabled: bool
    published_at: datetime | None
    withdrawn_at: datetime | None
    chunk_count: int
    editorial_approved_count: int
    active_display_approval_count: int
    retrieval_eligible_count: int
    manifest_sha256: str


class KnowledgeSourceListResponse(BaseModel):
    items: list[KnowledgeSourceSummary]
    total: int
    limit: int
    offset: int


class KnowledgeSourceDetail(BaseModel):
    source_id: str
    version: int
    supersedes_version: int | None
    tier: int
    collection: SourceCollection
    title: str
    author: str
    translator: str | None
    editor: str | None
    edition: str
    publisher: str
    publication: str
    language: str
    tradition: str
    source_url: HttpUrl | str | None
    artifact_url: HttpUrl | str | None
    archive_id: str | None
    retrieved_on: str | None
    artifact_format: str | None
    selection: str | None
    transcription: str | None
    artifact_sha256: str
    content_sha256: str
    manifest_sha256: str
    rights_status: str
    rights: dict[str, Any]
    rights_clearance_status: RightsClearanceStatus
    rights_cleared_by: uuid.UUID | None
    rights_cleared_at: datetime | None
    rights_clearance_reference: str | None
    enabled: bool
    publication_review: str | None
    published_by: uuid.UUID | None
    published_at: datetime | None
    withdrawn_by: uuid.UUID | None
    withdrawn_at: datetime | None
    withdrawal_reason: str | None
    chunk_count: int
    readiness: PublicationReadinessSummary


class DisplayApprovalRecord(BaseModel):
    id: uuid.UUID
    citation_id: str
    source_id: str
    source_version: int
    content_sha256: str
    language: str
    status: DisplayApprovalStatus
    approved_by: uuid.UUID | None
    approved_at: datetime
    review_reference: str
    explanation_review_reference: str | None
    revoked_by: uuid.UUID | None
    revoked_at: datetime | None
    revocation_reason: str | None


class DisplayApprovalListResponse(BaseModel):
    items: list[DisplayApprovalRecord]
    total: int
    limit: int
    offset: int


class KnowledgeChunkSummary(BaseModel):
    citation_id: str
    source_id: str
    source_version: int
    chunk_key: str
    revision: int
    language: str
    topic: Topic
    tradition: str
    locator: dict[str, Any]
    applicability: dict[str, Any]
    content_preview: str
    content_sha256: str
    editorial_status: EditorialStatus
    editorial_review: str | None
    editorial_reviewed_by: uuid.UUID | None
    editorial_reviewed_at: datetime | None
    has_active_display_approval: bool
    display_approval_status: DisplayApprovalStatus | None
    retrieval_eligible: bool
    explanation_status: ExplanationReviewStatus
    safety_passed: bool


class KnowledgeChunkListResponse(BaseModel):
    items: list[KnowledgeChunkSummary]
    total: int
    limit: int
    offset: int


class KnowledgeChunkDetail(BaseModel):
    citation_id: str
    source_id: str
    source_version: int
    chunk_key: str
    revision: int
    language: str
    topic: Topic
    tradition: str
    locator: dict[str, Any]
    applicability: dict[str, Any]
    content: str
    content_sha256: str
    editorial_status: EditorialStatus
    editorial_review: str | None
    editorial_reviewed_by: uuid.UUID | None
    editorial_reviewed_at: datetime | None
    safety_passed: bool
    active_display_approval: DisplayApprovalRecord | None
    retrieval_eligible: bool
    explanation_status: ExplanationReviewStatus


class ManifestChunkPreview(BaseModel):
    key: Key
    revision: int
    citation_id: str
    language: str
    topic: str
    content_sha256: str
    safety_passed: bool


class ManifestValidationPreview(BaseModel):
    source_id: str
    version: int
    supersedes_version: int | None
    tier: int
    collection: SourceCollection
    title: str
    author: str
    translator: str | None
    edition: str
    language: str
    tradition: str
    rights_status: str
    rights: dict[str, Any]
    manifest_sha256: str
    content_sha256: str
    artifact_sha256: str
    chunk_count: int
    identical_exists: bool
    conflict_reason: str | None
    chunks: list[ManifestChunkPreview]


class ManifestImportResponse(BaseModel):
    source_id: str
    version: int
    chunk_count: int
    inserted: bool
    source: KnowledgeSourceDetail


class KnowledgeWithdrawalResponse(BaseModel):
    source_id: str
    version: int
    rights_withdrawn: bool
    revoked_approval_count: int
    purged_review_count: int
    review_evidence_erased: bool
    source: KnowledgeSourceDetail
