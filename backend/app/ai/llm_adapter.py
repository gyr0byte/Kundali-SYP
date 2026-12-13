"""Async provider boundary for selecting from vetted structured claims."""

import asyncio
import math
from dataclasses import dataclass, field
from enum import StrEnum
from typing import Literal, Protocol

from app.ai.schemas import ClaimKind, Locale
from app.knowledge.chunking import Applicability

MAX_SELECTION_CHOICES = 12


@dataclass(frozen=True, slots=True)
class ClaimChoice:
    number: int
    kind: ClaimKind
    target: Applicability


@dataclass(frozen=True, slots=True)
class Correction:
    code: Literal["malformed_selection"]
    guidance: Literal["Return a JSON object with a choices array of distinct offered integers."]


MALFORMED_SELECTION_CORRECTION = Correction(
    "malformed_selection",
    "Return a JSON object with a choices array of distinct offered integers.",
)


@dataclass(frozen=True, slots=True)
class GenerationRequest:
    """Selection-only DTO. Concepts may encode private scope and are local by default."""

    language: Locale
    choices: tuple[ClaimChoice, ...]
    correction: Correction | None = None
    deadline: float | None = None


class GenerationProvider(Protocol):
    async def generate(self, request: GenerationRequest) -> str | bytes:
        """Return JSON with a choices array. Cooperate with asyncio cancellation."""
        ...


class GenerationAbstained(RuntimeError):
    """The selector has no defensible choice from the provided options."""


class ProviderFailure(StrEnum):
    TRANSPORT = "transport"
    TRANSPORT_UNCERTAIN = "transport_uncertain"
    UNAVAILABLE = "unavailable"
    TIMEOUT = "timeout"
    ATTEMPT_BUDGET = "attempt_budget"
    RATE_LIMIT = "rate_limit"
    CONFIGURATION = "configuration"
    NOT_AUTHORIZED = "not_authorized"
    DISABLED = "disabled"
    CANCELLED = "cancelled"
    SAFETY_REFUSAL = "safety_refusal"
    INTEGRITY = "integrity"
    UNEXPECTED = "unexpected"
    RETIRED = "retired"
    INVALID_RESPONSE = "invalid_response"


class ProviderError(RuntimeError):
    """Explicit adapter failure category. Unclassified exceptions fail closed."""

    def __init__(self, reason: ProviderFailure) -> None:
        super().__init__(reason.value)
        self.reason = reason


def selection_deadline(timeout_seconds: float) -> float:
    if not math.isfinite(timeout_seconds) or not 0 < timeout_seconds <= 30:
        raise ValueError("Generation timeout must be between zero and thirty seconds")
    return asyncio.get_running_loop().time() + timeout_seconds


@dataclass(slots=True, repr=False)
class SelectionBudget:
    """One monotonic deadline and two dispatch reservations for a synthetic request."""

    timeout_seconds: float = 8.0
    deadline: float = field(init=False)
    attempts: int = field(init=False, default=0)
    _stop: ProviderFailure | None = field(init=False, default=None)

    def __post_init__(self) -> None:
        self.deadline = selection_deadline(self.timeout_seconds)

    def check(self) -> None:
        if self._stop is not None:
            raise ProviderError(self._stop)
        if asyncio.get_running_loop().time() >= self.deadline:
            self.stop(ProviderFailure.TIMEOUT)
            raise ProviderError(ProviderFailure.TIMEOUT)

    def reserve(self) -> None:
        self.check()
        if self.attempts >= 2:
            raise ProviderError(ProviderFailure.ATTEMPT_BUDGET)
        self.attempts += 1

    def stop(self, reason: ProviderFailure) -> ProviderFailure:
        if self._stop is None:
            self._stop = reason
        return self._stop


class OfflineExecution(GenerationProvider, Protocol):
    @property
    def deadline(self) -> float: ...

    def stop(self, reason: ProviderFailure) -> None: ...


class OfflineSelection:
    """Direct in-process fake for selection tests that do not exercise a transport."""

    def __init__(self, provider: GenerationProvider, timeout_seconds: float = 8.0) -> None:
        self._provider = provider
        self._budget = SelectionBudget(timeout_seconds)

    @property
    def deadline(self) -> float:
        return self._budget.deadline

    @property
    def attempts(self) -> int:
        return self._budget.attempts

    async def generate(self, request: GenerationRequest) -> str | bytes:
        self._budget.reserve()
        return await self._provider.generate(request)

    def stop(self, reason: ProviderFailure) -> None:
        self._budget.stop(reason)


class Operation(StrEnum):
    SELECT_TOOLS = "select_tools"
    PERSONALIZED = "personalized"
    GENERATE_READING = "generate_reading"
    SELECT_GENERAL = "select_general"
    EXTRACT_INTENT = "extract_intent"
    EXPLAIN_GENERAL = "explain_general"


@dataclass(frozen=True, slots=True)
class HostedUsage:
    input_tokens: int | None = None
    output_tokens: int | None = None
    total_tokens: int | None = None


@dataclass(frozen=True, slots=True)
class HostedAttempt:
    provider: str
    model: str
    operation: Operation
    outcome: str
    elapsed_ms: int
    usage: HostedUsage
    detail: str | None = None
