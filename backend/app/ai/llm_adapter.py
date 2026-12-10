"""Async provider boundary for selecting from vetted structured claims."""

import asyncio
import math
from dataclasses import dataclass, field
from enum import StrEnum
from typing import Literal, Protocol

from app.ai.schemas import ClaimKind, Locale
from app.knowledge.chunking import Applicability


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
    UNAVAILABLE = "unavailable"
    TIMEOUT = "timeout"
    ATTEMPT_BUDGET = "attempt_budget"
    SAFETY_REFUSAL = "safety_refusal"
    INTEGRITY = "integrity"
    UNEXPECTED = "unexpected"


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
class OfflineSelection:
    """Injected synthetic selection with one deadline and at most two calls per request."""

    provider: GenerationProvider
    timeout_seconds: float = 8.0
    deadline: float = field(init=False)
    attempts: int = field(init=False, default=0)
    _timed_out: bool = field(init=False, default=False)

    def __post_init__(self) -> None:
        self.deadline = selection_deadline(self.timeout_seconds)

    def reserve(self) -> ProviderFailure | None:
        if self._timed_out or asyncio.get_running_loop().time() >= self.deadline:
            return ProviderFailure.TIMEOUT
        if self.attempts >= 2:
            return ProviderFailure.ATTEMPT_BUDGET
        self.attempts += 1
        return None

    def stop_after_timeout(self) -> None:
        """Close dispatch after a timeout, even if the OS timer fired slightly early."""
        self._timed_out = True
