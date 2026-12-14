"""No credentials, external calls or connected state required."""

from dataclasses import replace
from pathlib import Path

import pytest

from app.ai.integrated_cases import CASES
from app.ai.integrated_manifest import (
    LIMITS,
    TokenCheck,
    build,
    inventory,
    protect,
    request_record,
    verify,
)
from app.knowledge.provenance import sha256


def test_budget_and_inventory() -> None:
    assert len({cid for i in CASES for cid in inventory(i)}) == 8
    assert all(inventory(i) for i in range(1, 10))
    assert not any(inventory(i) for i in range(10, 13))
    assert LIMITS["attempts"] == 21
    with pytest.raises(ValueError, match="Incomplete"):
        build({}, {}, lambda _: pytest.fail("unexpected"), {}, {})


def test_count_must_match_request() -> None:
    body = CASES[3].wire()
    check = TokenCheck(sha256(body), 6144, "a" * 64, 0)
    assert request_record(body, lambda _: check)["bytes"] == len(body)
    for bad in (
        replace(check, harmony_tokens=6145),
        replace(check, harmony_tokens=0),
        replace(check, body_sha256=sha256(CASES[4].wire())),
        replace(check, rendered_sha256=""),
        replace(check, schema_tokens=-1),
    ):
        with pytest.raises(ValueError, match="Unverified"):
            request_record(body, lambda _: bad)


def test_approval_requires_matching_ciphertext_and_rebuild(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    path = tmp_path / "test.dpapi"

    def reversible(data: bytes, *, protect: bool) -> bytes:
        return data[::-1]

    monkeypatch.setattr("app.ai.integrated_manifest.dpapi", reversible)
    data = b"synthetic"
    with pytest.raises(ValueError):
        protect(path, data, b"changed")
    if path.drive.upper() != "D:":
        with pytest.raises(ValueError):
            protect(path, data, data)
        return
    digest = protect(path, data, data)
    verify(path, digest, data)
    with pytest.raises(ValueError):
        protect(path, data, data)
    with pytest.raises(ValueError):
        verify(path, digest, b"changed")
    with pytest.raises(ValueError):
        verify(path, "0" * 64, data)
