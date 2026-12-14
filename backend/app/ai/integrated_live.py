"""Single-use, local operator study. No HTTP route, secret discovery or resume mode."""

import json
from collections.abc import Callable
from dataclasses import asdict, dataclass
from datetime import UTC, datetime, timedelta
from pathlib import Path
from time import monotonic, sleep
from types import MappingProxyType
from uuid import UUID

import httpx
from pydantic import SecretStr

from app.ai.hosted_transport import RestAdapter
from app.ai.integrated_cases import CASES, design_digest
from app.ai.integrated_manifest import CORPUS, LIMITS, PROCESSING, verify
from app.ai.integrated_seal import DESIGN, Branch, Pin
from app.ai.llm_adapter import HostedAttempt, Operation, ProviderError, ProviderFailure
from app.ai.provider_gateway import HostedGateway, HostedRegistration
from app.ai.reading_contract import MODEL
from app.ai.reading_seal import ENDPOINT
from app.knowledge.provenance import canonical_bytes, sha256
from app.recovery.journal import persist


@dataclass(frozen=True, repr=False)
class Approval:
    encrypted_digest: str
    approved_at: datetime
    supplemental_rights: bool
    free_only: bool
    zero_retention: bool


@dataclass(repr=False)
class Ticket:
    study: "LiveStudy"
    index: int
    operation: Operation
    digest: str
    sent: bool = False
    status: int | None = None

    def consume(self, url: str, body: bytes) -> None:
        study = self.study
        if (
            self.sent
            or study.pending is not self
            or not study.current()
            or url != ENDPOINT
            or len(body) > 5120
            or sha256(body) != self.digest
            or study.expected(self.index, self.operation) != self.digest
            or monotonic() < study.next_request
        ):
            study.halted = True
            raise ProviderError(ProviderFailure.INTEGRITY)
        self.sent = True

    def observe(self, response: httpx.Response) -> None:
        self.status = response.status_code
        limits = {}
        for key in ("limit-tokens", "remaining-tokens", "limit-requests", "remaining-requests"):
            value = response.headers.get("x-ratelimit-" + key, "")
            if value.isascii() and value.isdigit() and len(value) <= 12:
                limits[key] = int(value)
        self.study.limits = limits


class LiveStudy:
    """One approved directory, sequential slots and a permanent close marker."""

    def __init__(self, path: Path, rebuilt: bytes, approval: Approval, key: SecretStr):
        now = datetime.now(UTC)
        if (
            path.resolve().drive.upper() != "D:"
            or path.name != "conditional.dpapi"
            or not (
                approval.supplemental_rights
                is approval.free_only
                is approval.zero_retention
                is True
            )
            or not approval.approved_at
            <= now
            < min(approval.approved_at + timedelta(days=1), PROCESSING)
        ):
            raise PermissionError("Inactive authorization")
        verify(path, approval.encrypted_digest, rebuilt)
        data = json.loads(rebuilt)
        if (
            data["study"] != "7.4B"
            or data["design"] != DESIGN
            or design_digest() != DESIGN
            or data["local"]["corpus"] != CORPUS
            or data["limits"] != LIMITS
            or data["provider"] != "groq"
            or data["model"] != MODEL
            or data["method"] != "POST"
            or data["endpoint"] != ENDPOINT
            or len(data["requests"]) != 12
        ):
            raise PermissionError("Study mismatch")
        pins = {}
        for i, row in enumerate(data["requests"], 1):
            gen = row["generation"]
            if (
                row["index"] != i
                or bool(gen) != (i <= 9)
                or sha256(CASES[i].wire()) != row["selection"]["body_sha256"]
            ):
                raise PermissionError("Request mismatch")
            branch = Branch(**gen["branch"]) if gen else None
            if branch and sha256(canonical_bytes(gen["request"]["body"])) != branch.body:
                raise PermissionError("Branch mismatch")
            pins[i] = Pin(
                UUID(row["owner"]),
                UUID(row["snapshot"]),
                row["chart"],
                row["selection"]["body_sha256"],
                branch,
            )
        self.pins = MappingProxyType(pins)
        self.path = path
        self.approval = approval
        self.key = key
        self.halted = False
        self.pending: Ticket | None = None
        self.next_request = 0.0
        self.limits: dict[str, int] = {}
        self.last_selection = 0
        self.eligible = 0
        self.attempts = 0
        self.root = path.parent / "inference-ledger"
        self.root.mkdir()
        self.records: dict[str, str] = {}
        self._record("started", dict(approved_digest=approval.encrypted_digest))

    def _record(self, name: str, values: dict[str, object]) -> None:
        raw = canonical_bytes(dict(utc=datetime.now(UTC).isoformat(), **values))
        persist(self.root / name, raw)
        self.records[name] = sha256(raw)

    def current(self) -> bool:
        return (
            not self.halted
            and datetime.now(UTC) + timedelta(seconds=6)
            < min(PROCESSING, self.approval.approved_at + timedelta(days=1))
            and sha256(self.path.read_bytes()) == self.approval.encrypted_digest
            and {p.name for p in self.root.iterdir()} == self.records.keys()
            and all(sha256((self.root / k).read_bytes()) == v for k, v in self.records.items())
        )

    def pace(self) -> None:
        if self.limits.get("remaining-requests") == 0:
            self.halted = True
            raise PermissionError("Organization request quota exhausted")
        delay = self.next_request - monotonic()
        if delay > 0:
            sleep(delay)
        if not self.current():
            self.halted = True
            raise PermissionError("Study no longer current")

    def expected(self, i: int, op: Operation) -> str:
        pin = self.pins[i]
        if op == Operation.SELECT_TOOLS:
            return pin.selection
        if op != Operation.PERSONALIZED or not pin.generation:
            raise PermissionError("No permitted generation")
        return pin.generation.body

    def gateway(
        self, index: int, branch: Branch | None = None
    ) -> tuple[HostedGateway, Callable[[], bool]]:
        native = branch is None
        op = Operation.SELECT_TOOLS if native else Operation.PERSONALIZED
        ticket = Ticket(self, index, op, self.expected(index, op))
        adapter = RestAdapter(
            "groq", MODEL, self.key, reading=True, native=native, require_model=True, ticket=ticket
        )

        def reserve() -> bool:
            if (
                not self.current()
                or self.pending
                or self.attempts >= 21
                or monotonic() < self.next_request
                or (native and index != self.last_selection + 1)
                or (
                    not native and (index != self.eligible or self.pins[index].generation != branch)
                )
            ):
                self.halted = True
                return False
            self.pending = ticket
            self.eligible = 0
            if native:
                self.last_selection = index
            self._record(
                f"{index}-{op.value}.reserved", dict(body_sha256=ticket.digest, endpoint=ENDPOINT)
            )
            self.attempts += 1
            return True

        return HostedGateway((HostedRegistration(adapter, frozenset({op})),), 1), reserve

    def settle(self, attempts: list[HostedAttempt]) -> bool:
        ticket = self.pending
        self.halted = True
        if not ticket or not ticket.sent or len(attempts) != 1:
            return False
        a = attempts[0]
        u = a.usage
        self._record(
            f"{ticket.index}-{ticket.operation.value}.result",
            dict(attempt=asdict(a), http=ticket.status, limits=self.limits),
        )
        self.pending = None
        if (
            ticket.status != 200
            or a.operation != ticket.operation
            or a.provider != "groq"
            or a.model != MODEL
            or a.outcome not in ("accepted", "invalid_response")
            or not u.input_tokens
            or not 0 < u.input_tokens <= 6144
            or u.output_tokens is None
            or not 0 <= u.output_tokens <= 1536
            or u.total_tokens != u.input_tokens + u.output_tokens
        ):
            return False
        if ticket.operation == Operation.SELECT_TOOLS and a.outcome == "accepted":
            self.eligible = ticket.index
        # At most three dispatches in a rolling minute. Wait a full minute on
        # missing headers or insufficient remaining headroom for the next call.
        space = self.limits.get("remaining-tokens", 0)
        tpm = self.limits.get("limit-tokens", 0)
        self.next_request = monotonic() + (22 if space >= 3000 and tpm >= 8000 else 62)
        self.halted = False
        self.halted = not self.current()
        return not self.halted

    def close(self) -> None:
        stopped = self.halted or self.pending is not None or self.last_selection != 12
        self.halted = True
        self._record("closed", dict(reserved=self.attempts, stopped=stopped))
