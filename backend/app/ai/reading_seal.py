"""Offline checks for the one-shot personalized study. No key, permit or registration."""

import json
import os
from datetime import UTC, datetime
from pathlib import Path

from app.ai.personalized import Plan
from app.ai.personalized_study import fingerprint, wire
from app.ai.reading_contract import MODEL
from app.knowledge.provenance import canonical_bytes, sha256

CASES = tuple(
    f"{task}-{lang}"
    for task in ("sun", "moon", "opening", "house", "venus", "period")
    for lang in ("en", "ne")
)
ENDPOINT = "https://api.groq.com/openai/v1/chat/completions"
EXPIRY = datetime.fromisoformat("2026-12-19T23:59:00+05:45")


def verify_packet(raw: bytes, expected: str, plans: dict[str, Plan]) -> dict[str, str]:
    """Rebuild every request locally before permitting even the first reservation."""
    if sha256(raw) != expected or tuple(plans) != CASES or datetime.now(UTC) >= EXPIRY:
        raise ValueError("Wrong or expired study")
    data = json.loads(raw)
    if canonical_bytes(data) != raw:
        raise ValueError("Noncanonical proposal")
    rows = data.pop("requests")
    if len(rows) != len(CASES) or data != dict(
        provider="Groq",
        model=MODEL,
        endpoint=ENDPOINT,
        primary=12,
        repairs=0,
        external_review=0,
        timeout_seconds=6,
        input_tokens=6144,
        completion_tokens=1536,
        wire_bytes=5120,
        free_tier=True,
        zdr=True,
        usd=0,
        stop_on_429=True,
        expires=EXPIRY.isoformat(),
        storage="D:/DevSecrets/Kundali/reading-phase3, CurrentUser DPAPI, synthetic only",
    ):
        raise ValueError("Unexpected inference terms")
    digests = {}
    revisions = set()
    for case, row in zip(CASES, rows, strict=True):
        plan = plans[case]
        body = wire(plan, historical=True)
        sources = {k: dict(citation=u.citation, digest=u.digest) for k, u in plan.units.items()}
        normalized = json.loads(plan.payload)
        if (
            row["case"] != case
            or len(body) > 5120
            or sha256(body) != row["body_sha256"]
            or canonical_bytes(row["body"]) != body
            or row["binding"] != fingerprint(plan, historical=True)
            or row["normalized"] != normalized
            or row["sources"] != sources
            or set(normalized["evidence"]) != set(sources)
        ):
            raise ValueError("Study binding changed")
        for key, unit in plan.units.items():
            if sha256(normalized["evidence"][key]["passage"].encode()) != unit.digest:
                raise ValueError("Passage changed")
            revisions.add(unit.citation)
        digests[case] = sha256(body)
    if len(revisions) != 18 or len(set(digests.values())) != 12:
        raise ValueError("Incomplete study")
    return digests


def reserve_once(root: Path, case: str, digest: str) -> bool:
    """Exclusive, flushed journal entry. A crashed run consumes its slot."""
    if (
        case not in CASES
        or datetime.now(UTC) >= EXPIRY
        or (root / "halt").exists()
        or (root / "closed").exists()
        or not (root / "started").is_file()
    ):
        return False
    try:
        with (root / (case + ".reserved")).open("xb") as receipt:
            receipt.write(
                canonical_bytes(dict(body_sha256=digest, utc=datetime.now(UTC).isoformat()))
            )
            receipt.flush()
            os.fsync(receipt.fileno())
        return True
    except OSError:
        return False
