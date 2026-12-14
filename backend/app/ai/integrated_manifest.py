"""Phase 7.4B preparation only. No inference authority, HTTP or credentials."""

import json
import zlib
from collections.abc import Callable, Mapping
from dataclasses import asdict, dataclass
from datetime import datetime
from pathlib import Path

from app.ai.conversation_context import Reference
from app.ai.integrated_cases import CASES, design_digest
from app.ai.integrated_seal import DESIGN, Branch, Pin
from app.ai.personalized import Plan
from app.ai.personalized_study import wire
from app.ai.reading_contract import MODEL
from app.ai.reading_seal import ENDPOINT
from app.ai.tool_scope import Scope
from app.knowledge.provenance import canonical_bytes, sha256
from app.recovery.journal import dpapi, persist

CORPUS = "56a656b8c459db36932b74daef2da6eaa1f4f16e49304abc572c0eaae840b251"
PROCESSING = datetime.fromisoformat("2026-12-14T20:00:00+05:45")
REVIEW = datetime.fromisoformat("2026-12-21T20:00:00+05:45")
LIMITS = dict(
    turns=12,
    selections=12,
    generations=9,
    attempts=21,
    outer_ceiling=24,
    unused_slots=3,
    selection_rounds=1,
    generations_per_turn=1,
    tool_executions=3,
    repairs=0,
    retries=0,
    external_reviews=0,
    probes=0,
    redirects=0,
    input_tokens=6144,
    completion_tokens=1536,
    body_bytes=5120,
    deadline_seconds=6,
    usd=0,
    free_tier_required=True,
    zdr_required=True,
    approval_window_hours=24,
    processing_end=PROCESSING.isoformat(),
    review_end=REVIEW.isoformat(),
)


@dataclass(frozen=True)
class TokenCheck:
    body_sha256: str
    harmony_tokens: int
    rendered_sha256: str
    schema_tokens: int


Counter = Callable[[bytes], TokenCheck]


def request_record(body: bytes, count: Counter) -> dict[str, object]:
    data = json.loads(body)
    if (
        canonical_bytes(data) != body
        or len(body) > 5120
        or data["model"] != MODEL
        or data["max_completion_tokens"] != 1536
    ):
        raise ValueError("Request changed")
    check = count(body)
    if (
        type(check) is not TokenCheck
        or check.body_sha256 != sha256(body)
        or type(check.harmony_tokens) is not int
        or type(check.schema_tokens) is not int
        or check.harmony_tokens <= 0
        or check.schema_tokens < 0
        or ("response_format" in data) != (check.schema_tokens > 0)
        or check.harmony_tokens + check.schema_tokens > 6144
        or len(check.rendered_sha256) != 64
    ):
        raise ValueError("Unverified input length")
    return dict(body=data, bytes=len(body), **asdict(check))


def inventory(index: int) -> tuple[str, ...]:
    lang = CASES[index].language
    placements = f"kundali-phase2-placements-{lang}@1/"
    moon = placements + "moon-aries@1"
    if index in (1, 4):
        return (moon,)
    if index in (2, 3):
        return (placements + "venus-virgo@1",)
    if index in (5, 6, 9):
        return moon, f"kundali-samhita-packet-{lang}@1/ashwini-natal-motifs@1"
    if index in (7, 8):
        return (f"kundali-lessons-packet-{lang}@1/pair-17@1",)
    return ()


def build(
    pins: Mapping[int, Pin],
    plans: Mapping[int, Plan],
    count: Counter,
    approvals: Mapping[str, tuple[str, str]],
    local: dict[str, object],
) -> bytes:
    """Bind the verified readback to every reachable request. Never trust a prior seal."""
    if (
        design_digest() != DESIGN
        or set(pins) != set(CASES)
        or set(plans) != set(range(1, 10))
        or set(approvals) != {c for i in CASES for c in inventory(i)}
        or len({p.owner for p in pins.values()}) != 1
        or local.get("corpus") != CORPUS
    ):
        raise ValueError("Incomplete or changed study")
    rows = []
    for i, case in CASES.items():
        pin = pins[i]
        if pin.selection != sha256(case.wire()) or len(pin.chart) != 64:
            raise ValueError("Selection binding changed")
        expected = case.expected
        row: dict[str, object] = dict(
            index=i,
            owner=str(pin.owner),
            snapshot=str(pin.snapshot),
            chart=pin.chart,
            prior=case.prior,
            expected=(
                [Reference.capture(op).model_dump() for op in expected.baseline]
                if isinstance(expected, Scope)
                else expected
            ),
            selection=request_record(case.wire(), count),
            generation=None,
        )
        if i in plans:
            plan = plans[i]
            data = json.loads(plan.payload)
            if (
                tuple(u.citation for u in plan.units.values()) != inventory(i)
                or set(data["evidence"]) != set(plan.units)
                or data["language"] != case.language
                or pin.generation != Branch.capture(plan)
            ):
                raise ValueError("Generation binding changed")
            units = {}
            for key, u in plan.units.items():
                if (
                    approvals[u.citation] != (u.digest, str(u.approval))
                    or sha256(data["evidence"][key]["passage"].encode()) != u.digest
                ):
                    raise ValueError("Passage or approval changed")
                units[key] = {**asdict(u), "approval": str(u.approval)}
            row["generation"] = dict(
                request=request_record(wire(plan), count),
                units=units,
                evidence_sha256=sha256(plan.payload),
                branch=asdict(pin.generation),
            )
        elif pin.generation is not None:
            raise ValueError("Control cannot generate")
        rows.append(row)
    return canonical_bytes(
        dict(
            study="7.4B",
            design=DESIGN,
            provider="groq",
            model=MODEL,
            endpoint=ENDPOINT,
            method="POST",
            limits=LIMITS,
            local=local,
            requests=rows,
            rights="Separate operator approval of the exact adaptations and processing is required",
        )
    )


def protect(path: Path, raw: bytes, rebuilt: bytes) -> str:
    """Exclusive CurrentUser DPAPI file. Require independent reconstruction before storage."""
    if raw != rebuilt or path.resolve().drive.upper() != "D:" or path.exists():
        raise ValueError("Changed packet or invalid destination")
    cipher = dpapi(zlib.compress(raw, 9), protect=True)
    persist(path, cipher)
    digest = sha256(cipher)
    verify(path, digest, rebuilt)
    return digest


def verify(path: Path, digest: str, rebuilt: bytes) -> None:
    cipher = path.read_bytes()
    if sha256(cipher) != digest or zlib.decompress(dpapi(cipher, protect=False)) != rebuilt:
        raise ValueError("Protected manifest mismatch")
