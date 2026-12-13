"""No live credential or study material is used by these tests."""

import json
from dataclasses import replace
from datetime import UTC, datetime
from pathlib import Path
from uuid import uuid4

import pytest

from app.ai import reading_seal as seal
from app.ai.personalized import Plan, Unit
from app.ai.personalized_study import fingerprint, wire
from app.ai.reading_contract import MODEL
from app.knowledge.conditions import InterpretationScope
from app.knowledge.provenance import canonical_bytes, sha256


@pytest.fixture(autouse=True)
def fixed_expiry(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr(seal, "EXPIRY", datetime(2099, 1, 1, tzinfo=UTC))


def test_complete_packet_only() -> None:
    plans = {}
    rows = []
    for case in seal.CASES:
        count = 3 if case.startswith("moon") else 2 if case.startswith("venus") else 1
        units = {
            f"k{i}": Unit(
                f"part-{i}",
                f"{case}-{i}",
                uuid4(),
                sha256(case.encode()),
                InterpretationScope.GENERAL,
                "limit",
                "test",
            )
            for i in range(1, count + 1)
        }
        data = dict(evidence={k: dict(passage=case) for k in units})
        p = Plan(canonical_bytes(data), units)
        plans[case] = p
        rows.append(
            dict(
                case=case,
                body=json.loads(wire(p, historical=True)),
                body_sha256=sha256(wire(p, historical=True)),
                normalized=data,
                binding=fingerprint(p, historical=True),
                sources={k: dict(citation=u.citation, digest=u.digest) for k, u in units.items()},
            )
        )
    packet = dict(
        provider="Groq",
        model=MODEL,
        endpoint=seal.ENDPOINT,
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
        expires=seal.EXPIRY.isoformat(),
        storage="D:/DevSecrets/Kundali/reading-phase3, CurrentUser DPAPI, synthetic only",
        requests=rows,
    )
    raw = canonical_bytes(packet)
    assert len(seal.verify_packet(raw, sha256(raw), plans)) == 12
    for bad in (
        raw + b" ",
        canonical_bytes(dict(packet, repairs=1)),
        canonical_bytes(dict(packet, requests=rows[:-1])),
    ):
        with pytest.raises(ValueError):
            seal.verify_packet(bad, sha256(bad), plans)
    with pytest.raises(ValueError):
        seal.verify_packet(raw, "0" * 64, plans)
    last = plans["period-ne"].units
    last["k1"] = replace(last["k1"], approval=uuid4())
    with pytest.raises(ValueError):
        seal.verify_packet(raw, sha256(raw), plans)


def test_reservation_closure(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    reserve = seal.reserve_once
    assert not reserve(tmp_path, "moon-en", "digest")
    (tmp_path / "started").touch()
    assert not reserve(tmp_path, "other", "digest")
    assert reserve(tmp_path, "moon-en", "digest")
    assert not reserve(tmp_path, "moon-en", "digest")
    (tmp_path / "closed").touch()
    assert not reserve(tmp_path, "sun-en", "digest")
    assert json.loads((tmp_path / "moon-en.reserved").read_bytes())["body_sha256"] == "digest"
    monkeypatch.setattr(seal, "EXPIRY", datetime(2000, 1, 1, tzinfo=UTC))
    other = tmp_path / "expired"
    other.mkdir()
    (other / "started").touch()
    assert not reserve(other, "moon-en", "digest")
