"""Strict owner-facing saved conversation contracts."""

from typing import Annotated, Literal
from uuid import UUID

from pydantic import AwareDatetime, Field, StringConstraints, field_validator, model_validator

from app.ai.guardrails import MAX_QUESTION_CHARS
from app.ai.schemas import Locale
from app.api.schemas.chat import CalculationResponse, MultipartChatResponse
from app.db.models.profile import TimeCertainty
from app.knowledge.provenance import Record

Scope = Literal["general", "chart"]
PartId = Literal["part-1", "part-2", "part-3"]
Title = Annotated[
    str, StringConstraints(strict=True, strip_whitespace=True, min_length=1, max_length=80)
]
Question = Annotated[
    str,
    StringConstraints(
        strict=True, strip_whitespace=True, min_length=1, max_length=MAX_QUESTION_CHARS
    ),
]
Revision = Annotated[int, Field(strict=True, ge=1, le=2_147_483_647)]


class CreateConversation(Record):
    title: Title
    scope: Scope
    snapshot_id: UUID | None = None
    confirm_storage: Literal[True]

    @field_validator("confirm_storage", mode="before")
    @classmethod
    def explicit_consent(cls, value: object) -> object:
        if value is not True:
            raise ValueError("Storage requires explicit confirmation")
        return value

    @model_validator(mode="after")
    def check_scope(self) -> "CreateConversation":
        if (self.snapshot_id is not None) != (self.scope == "chart"):
            raise ValueError("Chart-bound conversations require a saved snapshot")
        return self


class RenameConversation(Record):
    title: Title
    expected_revision: Revision


class FollowUp(Record):
    turn_id: UUID
    part_id: PartId


class TurnInput(Record):
    language: Locale = "en"
    question: Question | None = None
    follow_up: FollowUp | None = None

    @model_validator(mode="after")
    def one_input(self) -> "TurnInput":
        if (self.question is None) == (self.follow_up is None):
            raise ValueError("Send a question or select one prior claim")
        return self


class SubmitTurn(TurnInput):
    request_id: UUID
    expected_revision: Revision


class ConversationView(Record):
    id: UUID
    title: Title
    scope: Scope
    snapshot_id: UUID | None
    snapshot_revision: int | None
    is_current_profile_revision: bool | None
    time_certainty: TimeCertainty | None
    revision: int
    turn_count: int
    created_at: AwareDatetime
    updated_at: AwareDatetime
    expires_at: AwareDatetime


class ConversationPage(Record):
    items: tuple[ConversationView, ...]
    next_offset: int | None
    retention_days: int


class TurnView(Record):
    id: UUID
    position: int
    created_at: AwareDatetime
    question: Question
    follow_up: bool
    language: Locale
    response: MultipartChatResponse | CalculationResponse | None


class TurnPage(Record):
    conversation: ConversationView
    items: tuple[TurnView, ...]
    before: int | None


class TurnReceipt(Record):
    conversation: ConversationView
    turn: TurnView | None
    transient_response: MultipartChatResponse | None = None


class ExportConversation(Record):
    conversation: ConversationView
    turns: tuple[TurnView, ...]
