"""Provider registration and transport dispatch for explicitly authorized offline selection."""

import asyncio
import re
from collections.abc import Iterable
from dataclasses import dataclass, replace
from enum import StrEnum
from time import monotonic

import httpx
from pydantic import ValidationError

from app.ai.llm_adapter import (
    MALFORMED_SELECTION_CORRECTION,
    MAX_SELECTION_CHOICES,
    ClaimChoice,
    Correction,
    GenerationRequest,
    ProviderError,
    ProviderFailure,
    SelectionBudget,
)
from app.ai.validator import MAX_RESPONSE_BYTES
from app.knowledge.chunking import HouseGeneral, PlanetGeneral, SignGeneral
from app.knowledge.provenance import canonical_bytes, sha256

_ENDPOINT = "https://selection.invalid/v1"
_MAX_REQUEST_BYTES = 2048
_GENERAL_FIELDS = {PlanetGeneral: "planet", SignGeneral: "sign", HouseGeneral: "house"}
_FAILOVER = frozenset(
    {ProviderFailure.TRANSPORT, ProviderFailure.UNAVAILABLE, ProviderFailure.RATE_LIMIT}
)


class ExecutionScope(StrEnum):
    LOCAL = "local"
    OFFLINE_SYNTHETIC = "offline_synthetic"
    PINNED_HOSTED_PILOT = "pinned_hosted_pilot"
    PRODUCTION_HOSTED = "production_hosted"


class Operation(StrEnum):
    SELECT_GENERAL = "select_general"


class InputClass(StrEnum):
    SYNTHETIC_GENERAL = "synthetic_general"
    PRIVATE_CHART = "private_chart"


class SelectionContract(StrEnum):
    GENERAL_V1 = "general-selection-v1"


@dataclass(frozen=True, slots=True)
class Capability:
    operation: Operation
    scope: ExecutionScope
    input_class: InputClass
    contract: SelectionContract


OFFLINE_GENERAL_SELECTION = Capability(
    Operation.SELECT_GENERAL,
    ExecutionScope.OFFLINE_SYNTHETIC,
    InputClass.SYNTHETIC_GENERAL,
    SelectionContract.GENERAL_V1,
)


def _supported(capability: Capability) -> bool:
    # StrEnum equality alone would also accept untyped strings.
    return type(capability) is Capability and (
        capability.operation is Operation.SELECT_GENERAL
        and capability.scope is ExecutionScope.OFFLINE_SYNTHETIC
        and capability.input_class is InputClass.SYNTHETIC_GENERAL
        and capability.contract is SelectionContract.GENERAL_V1
    )


@dataclass(frozen=True, slots=True, repr=False)
class ProviderRegistration:
    provider_id: str
    model_id: str
    capability: Capability
    transport: httpx.MockTransport | None


@dataclass(frozen=True, slots=True)
class SyntheticPermit:
    provider_id: str
    model_id: str
    capability: Capability


class DispatchKind(StrEnum):
    INITIAL = "initial"
    FAILOVER = "failover"
    CORRECTION = "correction"


@dataclass(frozen=True, slots=True)
class DispatchRecord:
    provider_id: str
    model_id: str
    kind: DispatchKind
    transport_started: bool = False
    response_received: bool = False
    failure: ProviderFailure | None = None
    elapsed_seconds: float | None = None


@dataclass(frozen=True, slots=True)
class GatewayDiagnostics:
    operation: Operation
    scope: ExecutionScope
    invocations: int
    reservations: int
    transport_attempts: int
    confirmed_responses: int
    last_failure: ProviderFailure | None
    dispatches: tuple[DispatchRecord, ...]


def _selection_packet(request: GenerationRequest) -> tuple[bytes, str]:
    """Project explicit general-concept primitives. No internal object is serialized wholesale."""
    if (
        type(request) is not GenerationRequest
        or type(request.language) is not str
        or request.language not in ("en", "ne")
        or type(request.choices) is not tuple
        or not 1 <= len(request.choices) <= MAX_SELECTION_CHOICES
        or (
            request.correction is not None
            and (
                type(request.correction) is not Correction
                or request.correction is not MALFORMED_SELECTION_CORRECTION
            )
        )
    ):
        raise ProviderError(ProviderFailure.NOT_AUTHORIZED)
    choices = []
    for expected, choice in enumerate(request.choices, 1):
        if (
            type(choice) is not ClaimChoice
            or type(choice.number) is not int
            or choice.number != expected
            or type(choice.kind) is not str
            or choice.kind != "general_explanation"
        ):
            raise ProviderError(ProviderFailure.NOT_AUTHORIZED)
        target = choice.target
        field = _GENERAL_FIELDS.get(type(target))
        if field is None or getattr(target, "__pydantic_extra__", None):
            raise ProviderError(ProviderFailure.NOT_AUTHORIZED)
        if vars(target).keys() != {"topic", field}:
            raise ProviderError(ProviderFailure.NOT_AUTHORIZED)
        data = {"topic": target.topic, field: vars(target)[field]}
        if type(data["topic"]) is not str or type(data[field]) is not (
            int if field == "house" else str
        ):
            raise ProviderError(ProviderFailure.NOT_AUTHORIZED)
        try:
            type(target).model_validate(data, strict=True)
        except ValidationError:
            raise ProviderError(ProviderFailure.NOT_AUTHORIZED) from None
        if choices and data != choices[0]["target"]:
            raise ProviderError(ProviderFailure.NOT_AUTHORIZED)
        choices.append({"number": expected, "kind": "general_explanation", "target": data})
    body: dict[str, object] = {
        "schema": SelectionContract.GENERAL_V1.value,
        "language": request.language,
        "choices": choices,
    }
    fingerprint = sha256(canonical_bytes(body))
    if request.correction is not None:
        body["correction"] = MALFORMED_SELECTION_CORRECTION.code
    encoded = canonical_bytes(body)
    if len(encoded) > _MAX_REQUEST_BYTES:
        raise ProviderError(ProviderFailure.NOT_AUTHORIZED)
    return encoded, fingerprint


def _check_response(response: httpx.Response) -> None:
    if response.status_code != 200:
        failure = {
            401: ProviderFailure.CONFIGURATION,
            403: ProviderFailure.CONFIGURATION,
            404: ProviderFailure.CONFIGURATION,
            408: ProviderFailure.TIMEOUT,
            422: ProviderFailure.SAFETY_REFUSAL,
            429: ProviderFailure.RATE_LIMIT,
            500: ProviderFailure.UNAVAILABLE,
            502: ProviderFailure.UNAVAILABLE,
            503: ProviderFailure.UNAVAILABLE,
            504: ProviderFailure.TIMEOUT,
        }.get(response.status_code, ProviderFailure.INTEGRITY)
        raise ProviderError(failure)
    if (
        response.headers.get("content-encoding", "identity").lower() != "identity"
        or response.headers.get("content-type", "").partition(";")[0].strip().lower()
        != "application/json"
    ):
        raise ProviderError(ProviderFailure.INTEGRITY)


class ProviderGateway:
    """A dormant registry for synthetic transports. Registration grants no permission."""

    def __init__(
        self, registrations: Iterable[ProviderRegistration], permits: Iterable[SyntheticPermit] = ()
    ) -> None:
        self._registry: dict[str, ProviderRegistration] = {}
        for entry in registrations:
            if (
                type(entry) is not ProviderRegistration
                or type(entry.provider_id) is not str
                or not re.fullmatch(r"synthetic-[a-z0-9]+(?:-[a-z0-9]+)*", entry.provider_id)
                or len(entry.provider_id) > 48
                or type(entry.model_id) is not str
                or not re.fullmatch(r"[a-z0-9]+(?:[.-][a-z0-9]+)*", entry.model_id)
                or len(entry.model_id) > 48
                or not _supported(entry.capability)
                or (
                    entry.transport is not None and type(entry.transport) is not httpx.MockTransport
                )
                or entry.provider_id in self._registry
            ):
                raise ValueError("Invalid or duplicate synthetic provider registration")
            self._registry[entry.provider_id] = entry
        self._permitted: set[str] = set()
        for permit in permits:
            if type(permit) is not SyntheticPermit or type(permit.provider_id) is not str:
                raise ValueError("Invalid synthetic permit")
            registered = self._registry.get(permit.provider_id)
            if (
                registered is None
                or type(permit.model_id) is not str
                or registered.model_id != permit.model_id
                or not _supported(permit.capability)
                or permit.provider_id in self._permitted
            ):
                raise ValueError("Synthetic permit does not match one registered capability")
            self._permitted.add(permit.provider_id)
        self._enabled = False
        self._closed = False
        self._disabled: set[str] = set()

    def enable_offline(self) -> None:
        if self._closed:
            raise ProviderError(ProviderFailure.DISABLED)
        self._enabled = True

    def disable_provider(self, provider_id: str) -> None:
        if provider_id not in self._registry:
            raise ProviderError(ProviderFailure.NOT_AUTHORIZED)
        self._disabled.add(provider_id)

    def shutdown(self) -> None:
        self._enabled = False
        self._closed = True

    def start(self, capability: Capability, *, timeout_seconds: float = 8.0) -> "GatewaySelection":
        if not _supported(capability) or not self._permitted:
            raise ProviderError(ProviderFailure.NOT_AUTHORIZED)
        self._require_enabled()
        return GatewaySelection(self, capability, SelectionBudget(timeout_seconds))

    def _require_enabled(self, provider_id: str | None = None) -> None:
        if not self._enabled or provider_id in self._disabled:
            raise ProviderError(ProviderFailure.DISABLED)


class GatewaySelection:
    """One sequential request, including every clause, correction and alternate."""

    def __init__(self, gateway: ProviderGateway, capability: Capability, budget: SelectionBudget):
        self._gateway = gateway
        self._capability = capability
        self._budget = budget
        self._invocations = 0
        self._last_failure: ProviderFailure | None = None
        self._dispatches: list[DispatchRecord] = []
        self._active: tuple[int, float] | None = None
        self._correction: tuple[str, ProviderRegistration] | None = None
        self._busy = False

    @property
    def deadline(self) -> float:
        return self._budget.deadline

    def diagnostics(self) -> GatewayDiagnostics:
        return GatewayDiagnostics(
            self._capability.operation,
            self._capability.scope,
            self._invocations,
            self._budget.attempts,
            sum(item.transport_started for item in self._dispatches),
            sum(item.response_received for item in self._dispatches),
            self._last_failure,
            tuple(self._dispatches),
        )

    def stop(self, reason: ProviderFailure) -> None:
        reason = self._budget.stop(reason)
        self._last_failure = reason
        if self._active is not None:
            index, started = self._active
            self._finish(index, started, reason)

    def _finish(self, index: int, started: float, reason: ProviderFailure | None) -> None:
        event = self._dispatches[index]
        if event.elapsed_seconds is None:
            self._dispatches[index] = replace(
                event, failure=reason, elapsed_seconds=monotonic() - started
            )

    async def generate(self, request: GenerationRequest) -> bytes:
        self._invocations += 1
        try:
            if not _supported(self._capability) or not self._gateway._permitted:
                raise ProviderError(ProviderFailure.NOT_AUTHORIZED)
            self._budget.check()
            self._gateway._require_enabled()
            if self._busy:
                raise ProviderError(ProviderFailure.INTEGRITY)
            # This check precedes reading fields from anything except the exact internal DTO.
            body, fingerprint = _selection_packet(request)
            if type(request.deadline) is not float or request.deadline != self.deadline:
                raise ProviderError(ProviderFailure.NOT_AUTHORIZED)
            binding, self._correction = self._correction, None
            self._busy = True
            try:
                if request.correction is not None:
                    if binding is None or binding[0] != fingerprint:
                        raise ProviderError(ProviderFailure.INTEGRITY)
                    return await self._dispatch(binding[1], body, DispatchKind.CORRECTION)

                failure = ProviderFailure.UNAVAILABLE
                kind = DispatchKind.INITIAL
                for entry in self._gateway._registry.values():
                    if entry.provider_id not in self._gateway._permitted:
                        continue
                    if entry.provider_id in self._gateway._disabled:
                        if kind == DispatchKind.INITIAL:
                            failure = ProviderFailure.DISABLED
                        continue
                    if entry.transport is None:
                        continue
                    try:
                        result = await self._dispatch(entry, body, kind)
                    except ProviderError as exc:
                        if exc.reason not in _FAILOVER:
                            raise
                        failure = exc.reason
                        kind = DispatchKind.FAILOVER
                    else:
                        self._correction = (fingerprint, entry)
                        return result
                raise ProviderError(failure)
            finally:
                self._busy = False
        except ProviderError as exc:
            if exc.reason in _FAILOVER:
                self._last_failure = exc.reason
            else:
                self.stop(exc.reason)
            raise
        except asyncio.CancelledError:
            self.stop(ProviderFailure.CANCELLED)
            raise

    async def _dispatch(
        self, entry: ProviderRegistration, body: bytes, kind: DispatchKind
    ) -> bytes:
        if (
            self._gateway._registry.get(entry.provider_id) is not entry
            or entry.provider_id not in self._gateway._permitted
        ):
            raise ProviderError(ProviderFailure.NOT_AUTHORIZED)
        self._gateway._require_enabled(entry.provider_id)
        transport = entry.transport
        if transport is None:
            raise ProviderError(ProviderFailure.UNAVAILABLE)
        self._budget.reserve()
        index = len(self._dispatches)
        started = monotonic()
        self._dispatches.append(DispatchRecord(entry.provider_id, entry.model_id, kind))
        self._active = (index, started)
        failure = None
        try:
            request = httpx.Request(
                "POST",
                _ENDPOINT,
                content=body,
                headers={"content-type": "application/json", "accept-encoding": "identity"},
            )
            async with asyncio.timeout_at(self.deadline) as timer:
                # One transport invocation, with no SDK retry, redirect or network fallback.
                self._dispatches[index] = replace(self._dispatches[index], transport_started=True)
                response = await transport.handle_async_request(request)
                try:
                    if timer.expired():
                        raise ProviderError(ProviderFailure.TIMEOUT)
                    self._budget.check()
                    self._dispatches[index] = replace(
                        self._dispatches[index], response_received=True
                    )
                    self._gateway._require_enabled(entry.provider_id)
                    _check_response(response)
                    output = bytearray()
                    async for part in response.aiter_bytes():
                        if len(output) + len(part) > MAX_RESPONSE_BYTES:
                            raise ProviderError(ProviderFailure.INTEGRITY)
                        output.extend(part)
                finally:
                    await response.aclose()
                if timer.expired():
                    raise ProviderError(ProviderFailure.TIMEOUT)
                self._budget.check()
                self._gateway._require_enabled(entry.provider_id)
                return bytes(output)
        except ProviderError as exc:
            failure = exc.reason
            raise
        except (TimeoutError, httpx.TimeoutException):
            failure = ProviderFailure.TIMEOUT
            raise ProviderError(failure) from None
        except httpx.ConnectError:
            failure = ProviderFailure.TRANSPORT
            raise ProviderError(failure) from None
        except httpx.TransportError:
            failure = ProviderFailure.TRANSPORT_UNCERTAIN
            raise ProviderError(failure) from None
        except asyncio.CancelledError:
            failure = ProviderFailure.CANCELLED
            raise
        except Exception:
            failure = ProviderFailure.UNEXPECTED
            raise ProviderError(failure) from None
        finally:
            self._finish(index, started, failure)
            self._active = None
