"""Provider-independent delivery of one immutable transactional email."""

from dataclasses import dataclass
from enum import StrEnum
from logging import getLogger
from typing import Protocol
from uuid import UUID

from pydantic import BaseModel, ConfigDict, Field


class EmailMessage(BaseModel):
    """Immutable envelope and content. Keep the complete value out of logs."""

    model_config = ConfigDict(frozen=True, extra="forbid", hide_input_in_errors=True)
    recipient: str = Field(repr=False)
    sender: str | None = Field(repr=False)
    reply_to: str | None = Field(repr=False)
    subject: str = Field(repr=False)
    text: str = Field(repr=False)
    html: str = Field(repr=False)


class DeliveryState(StrEnum):
    ACCEPTED = "accepted"
    RETRY = "retry"
    THROTTLED = "throttled"
    REJECTED = "rejected"


@dataclass(frozen=True)
class DeliveryResult:
    state: DeliveryState
    retry_after_seconds: int | None = None


class Mailer(Protocol):
    """Attempt once using the supplied stable idempotency identifier."""

    def send(self, message: EmailMessage, delivery_id: UUID) -> DeliveryResult: ...


class ConsoleMailer:
    """Development sink that reports simulated acceptance without message contents."""

    def send(self, message: EmailMessage, delivery_id: UUID) -> DeliveryResult:
        getLogger(__name__).info("development_email_simulated")
        return DeliveryResult(DeliveryState.ACCEPTED)
