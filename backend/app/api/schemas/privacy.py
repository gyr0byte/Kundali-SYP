"""Versioned account export projections."""

from datetime import datetime
from typing import Literal
from uuid import UUID

from pydantic import BaseModel, ConfigDict, Field

from app.api.schemas.alert import AlertNotificationResponse, AlertSubscriptionResponse
from app.api.schemas.chart import SnapshotResponse
from app.api.schemas.contributions import ContributionView, RevisionView
from app.api.schemas.conversation import ExportConversation
from app.api.schemas.moderation import ReportView
from app.api.schemas.profile import BirthProfileResponse
from app.api.schemas.user import UserResponse


class ExportAccount(UserResponse):
    updated_at: datetime


class ExportAstrologerApplication(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    display_name: str
    credentials: str
    tradition: str
    status: str
    approved_at: datetime | None


class ExportAuthoredDecision(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    decision: str
    reason_code: str | None
    decided_at: datetime
    notes_redacted_at: datetime | None


class ExportReceivedDecision(ExportAuthoredDecision):
    reviewer_note: str | None
    proposed_text: str | None


class ExportReview(BaseModel):
    review_id: UUID
    submission_reason: str
    status: str
    language: str
    evidence_scope: str
    snapshot_id: UUID | None
    evidence_schema_version: int
    consent_granted_at: datetime
    consent_withdrawn_at: datetime | None
    evidence_purged_at: datetime | None
    created_at: datetime
    completed_at: datetime | None
    cancelled_at: datetime | None
    decision: ExportReceivedDecision | None


class ExportActivity(BaseModel):
    action: str
    created_at: datetime


class ExportBirthProfile(BirthProfileResponse):
    revision: int


class ExportContributionRevision(RevisionView):
    contribution_id: UUID


class AccountExportV1(BaseModel):
    schema_version: Literal[1] = 1
    generated_at: datetime
    account: ExportAccount
    astrologer_application: ExportAstrologerApplication | None
    birth_profiles: list[ExportBirthProfile]
    chart_snapshots: list[SnapshotResponse]
    submitted_reviews: list[ExportReview]
    authored_review_decisions: list[ExportAuthoredDecision]
    transit_subscriptions: list[AlertSubscriptionResponse]
    transit_notifications: list[AlertNotificationResponse]
    conversations: list[ExportConversation]
    moderation_reports: list[ReportView]
    knowledge_contributions: list[ContributionView]
    knowledge_contribution_revisions: list[ExportContributionRevision]
    activity: list[ExportActivity]
    growth: dict[str, object] | None = Field(default=None, exclude_if=lambda v: v is None)
    marketplace: dict[str, object] | None = Field(default=None, exclude_if=lambda v: v is None)
