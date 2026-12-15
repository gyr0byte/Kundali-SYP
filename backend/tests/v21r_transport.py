"""Shared V2.1R response policy and mock rehearsal. No network transport or credential path."""

from hashlib import sha256
from pathlib import Path
from typing import Any

import httpx
from pydantic import ValidationError

from app.ai.hosted_transport import _text
from app.recovery.journal import persist
from tests import v21rc
from tests.v21_live import MAX_TOKENS, read_record, require, seal
from tests.v21_packets import MODELS, URLS, encode
from tests.v21_study import decode
from tests.v21r_cases import packets, parse

RECOVERABLE = {"unavailable", "provider_schema", "local_schema"}
LIMIT = 13
PINS = (
    "9b1cf8e11e567a8d3f9fc51e1a6f6ea7c0bc77c4bcb9a5f20ff52d13797916ff",
    "09c943cd5fdfe21686438f53b93e84281fcec7a82201bc4e01cc2ad82ffa5fc4",
)


def classify(
    response: httpx.Response, vendor: int, *, stage_c: bool = False
) -> tuple[str, dict[str, Any]]:
    status = response.status_code
    if status in (401, 403):
        return "authentication", {}
    if status == 402:
        return "billing", {}
    if response.headers.get("content-encoding", "identity") != "identity":
        return "integrity", {}
    data = decode(response.content)
    require(isinstance(data, dict))
    error = data.get("error", {})
    require(isinstance(error, dict))
    if any(k in obj for obj in (data, error) for k in ("cost", "billing")):
        return "billing", {}
    if error.get("code") in ("content_filter", "content_policy_violation", "privacy"):
        return "privacy", {}
    identity = "model" if vendor else "modelVersion"
    if data.get(identity, MODELS[vendor] if status != 200 else None) != MODELS[vendor]:
        return "identity", {}
    if status == 429:
        return "rate_limit", {}
    if status == 503:
        return "unavailable", {}
    if status == 400:
        if vendor and error.get("code") == "json_validate_failed":
            return "provider_schema", {}
        if error.get("code") == "invalid_json_schema":
            return "request_schema", {}
        return "request_rejected", {}
    if status != 200 or error:
        return "integrity", {}
    raw, usage = _text(data, bool(vendor))
    require(usage.input_tokens is not None and 0 < usage.input_tokens <= 5000)
    require(usage.output_tokens is not None and 0 < usage.output_tokens <= 1024)
    require(
        usage.total_tokens is not None
        and usage.input_tokens is not None
        and usage.output_tokens is not None
        and usage.input_tokens + usage.output_tokens <= usage.total_tokens <= MAX_TOKENS
    )
    try:
        plan = v21rc.parse(raw) if stage_c else parse(raw)
    except ValidationError as exc:
        # Only a missing required field is safe to skip. Unexpected keys or
        # out-of-vocabulary output require investigation without retaining text.
        if all(e["type"] == "missing" for e in exc.errors(include_input=False)):
            return "local_schema", {}
        return "integrity", {}
    except (ValueError, RecursionError):
        return "integrity", {}
    # Store only the closed, unnormalized synthetic projection. No provider envelope.
    return "valid", plan.model_dump(mode="json")


def rehearse(
    root: Path,
    model: str,
    mock: httpx.MockTransport,
    *,
    continuation: bool = False,
    retry: bool = False,
) -> list[str]:
    """Single-use mock ledger. Unknown outcomes consume their slot and block restart."""
    require(type(mock) is httpx.MockTransport and root.drive.upper() == "D:")
    vendor = MODELS.index(model)
    manifest = packets(model)
    hashes = {name: sha256(body).hexdigest() for name, body in manifest.items()}
    require(sha256(encode(hashes)).hexdigest() == PINS[vendor])
    history: list[str] = []
    retried = False
    persist(root / f"{vendor}.run", b"V2.1R")
    with httpx.Client(transport=mock, trust_env=False, follow_redirects=False) as client:
        for name, body in manifest.items():
            while True:
                require(len(history) < LIMIT)
                stem = root / f"{vendor}-{len(history):02}"
                receipt = sha256(body).hexdigest()
                persist(stem.with_suffix(".reserved"), receipt.encode())
                response = client.post(URLS[vendor], content=body)
                status, proposal = classify(response, vendor)
                record = dict(name=name, status=status, receipt=receipt, proposal=proposal)
                result = stem.with_suffix(".result")
                seal(result, record)
                require(read_record(result) == record)
                history.append(status)
                if status == "valid":
                    break
                if status not in RECOVERABLE or not continuation or history.count(status) > 1:
                    return history
                if status == "unavailable" and retry and not retried:
                    retried = True
                    continue
                break
    return history
