"""Single-process mock study. No key loader, network registration or resume mode."""

import os
from collections.abc import Callable, Mapping
from dataclasses import dataclass
from datetime import UTC, datetime, timedelta
from pathlib import Path
from types import MappingProxyType
from uuid import UUID

import httpx
from pydantic import SecretStr

from app.ai.hosted_transport import RestAdapter
from app.ai.integrated_cases import CASES, design_digest
from app.ai.llm_adapter import HostedAttempt, Operation
from app.ai.personalized import Plan
from app.ai.personalized_study import fingerprint, wire
from app.ai.provider_gateway import HostedGateway, HostedRegistration
from app.ai.reading_contract import MODEL
from app.ai.reading_seal import ENDPOINT
from app.knowledge.provenance import canonical_bytes, sha256

DESIGN = "0b7feb1ed468aa84a8233aae7c09ccd6ceded4b3de2db9c31184f6bc3c665b2d"


@dataclass(frozen=True, repr=False)
class Branch:
    binding: str
    body: str
    size: int

    @classmethod
    def capture(cls, plan: Plan) -> "Branch":
        body = wire(plan)
        return cls(fingerprint(plan), sha256(body), len(body))


@dataclass(frozen=True, repr=False)
class Pin:
    owner: UUID
    snapshot: UUID
    chart: str
    selection: str
    # Empty unless separately cleared for processing, even on successful selection.
    generation: Branch | None = None


class Rehearsal:
    def __init__(
        self, root: Path, pins: Mapping[int, Pin], expires: datetime, mock: httpx.MockTransport
    ):
        if (
            type(mock) is not httpx.MockTransport
            or design_digest() != DESIGN
            or not pins
            or not pins.keys() <= CASES.keys()
            or any(i > 9 and pin.generation for i, pin in pins.items())
            or not timedelta(0) < expires - datetime.now(UTC) <= timedelta(days=1)
            or any(pin.selection != sha256(CASES[i].wire()) for i, pin in pins.items())
        ):
            raise ValueError("Invalid mock study")
        self.root = root
        self.pins = MappingProxyType(dict(pins))
        self.expires = expires
        self.mock = mock
        self.pending = False
        self.halted = False
        root.mkdir()  # Exclusive creation. Never reopen even after a crash.

    def current(self) -> bool:
        return (
            not self.halted
            and datetime.now(UTC) < self.expires
            and self.root.is_dir()
            and not (self.root / "halt").exists()
        )

    def gateway(
        self, index: int, branch: Branch | None = None
    ) -> tuple[HostedGateway, Callable[[], bool]]:
        pin = self.pins[index]
        native = branch is None
        op = Operation.SELECT_TOOLS if native else Operation.PERSONALIZED
        expected = branch.body if branch else pin.selection

        async def checked(request: httpx.Request) -> httpx.Response:
            if (
                not self.pending
                or not self.current()
                or request.method != "POST"
                or str(request.url) != ENDPOINT
                or sha256(request.content) != expected
            ):
                self.halted = True
                raise ValueError("Wire mismatch")
            return await self.mock.handle_async_request(request)

        adapter = RestAdapter(
            "groq",
            MODEL,
            SecretStr("offline"),
            httpx.MockTransport(checked),
            reading=True,
            native=native,
            require_model=True,
        )

        def reserve() -> bool:
            if self.pending or not self.current() or type(self.mock) is not httpx.MockTransport:
                return False
            if branch and (
                branch != pin.generation
                or not self.receipt(index, Operation.SELECT_TOOLS).is_file()
            ):
                return False
            self.pending = True
            try:
                with self.receipt(index, op).open("xb") as file:
                    file.write(
                        canonical_bytes(
                            dict(
                                endpoint=ENDPOINT,
                                operation=op,
                                body_sha256=expected,
                                binding=branch.binding if branch else pin.chart,
                                utc=datetime.now(UTC).isoformat(),
                            )
                        )
                    )
                    file.flush()
                    os.fsync(file.fileno())
                return self.current()
            except OSError:
                self.halted = True
                return False

        return HostedGateway((HostedRegistration(adapter, frozenset({op})),), 1), reserve

    def receipt(self, index: int, op: Operation) -> Path:
        return self.root / f"{index}-{op.value}.reserved"

    def settle(self, attempts: list[HostedAttempt]) -> bool:
        if self.pending and attempts and self.current():
            last = attempts[-1]
            u = last.usage
            if (
                last.outcome in {"accepted", "invalid_response"}
                and u.input_tokens
                and 0 < u.input_tokens <= 6144
                and u.output_tokens is not None
                and 0 <= u.output_tokens <= 1536
                and u.total_tokens == u.input_tokens + u.output_tokens
            ):
                self.pending = False
                return True
        self.halted = True
        return False
