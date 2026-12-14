"""Hermetic dispatch tests. No provider access, key, protected packet or database."""

from datetime import UTC, datetime, timedelta
from pathlib import Path
from uuid import uuid4

import httpx
import pytest
from langsmith import tracing_context
from pydantic import SecretStr

from app.ai import integrated_live as live
from app.ai.integrated_cases import CASES
from app.ai.integrated_manifest import CORPUS, LIMITS
from app.ai.integrated_seal import DESIGN
from app.ai.llm_adapter import HostedAttempt, ProviderError
from app.ai.native_selection import select
from app.ai.reading_contract import MODEL
from app.ai.reading_seal import ENDPOINT
from app.knowledge.provenance import canonical_bytes, sha256
from tests.unit.test_native_selection import call, envelope


@pytest.mark.parametrize(
    "mode", ["ok", "wrong", "rate", "usage", "tamper", "expired", "zdr", "repeat", "budget"]
)
def test_one_shot(tmp_path: Path, monkeypatch: pytest.MonkeyPatch, mode: str) -> None:
    path = tmp_path / "conditional.dpapi"
    if path.drive.upper() != "D:":
        pytest.skip("Windows-only study")
    monkeypatch.setattr(live, "PROCESSING", datetime.now(UTC) + timedelta(hours=1))
    monkeypatch.setattr(live, "verify", lambda *args: None)
    rows = []
    for i, c in CASES.items():
        rows.append(
            dict(
                index=i,
                owner=str(uuid4()),
                snapshot=str(uuid4()),
                chart="a" * 64,
                selection=dict(body_sha256=sha256(c.wire())),
                generation=dict(
                    branch=dict(body=sha256(b"{}"), binding="a" * 64, size=2), request=dict(body={})
                )
                if i <= 9
                else None,
            )
        )
    raw = canonical_bytes(
        dict(
            design=DESIGN,
            study="7.4B",
            local=dict(corpus=CORPUS),
            limits=LIMITS,
            endpoint=ENDPOINT,
            model=MODEL,
            provider="groq",
            method="POST",
            requests=rows,
        )
    )
    path.write_bytes(raw)
    now = datetime.now(UTC) - timedelta(hours=25 if mode == "expired" else 0)
    approval = live.Approval(sha256(raw), now, True, True, mode != "zdr")

    def open_study() -> live.LiveStudy:
        return live.LiveStudy(path, raw, approval, SecretStr("offline"))

    seen: list[bytes] = []

    def send(request: httpx.Request) -> httpx.Response:
        assert (tmp_path / "inference-ledger/1-select_tools.reserved").exists()
        seen.append(request.content)
        if mode == "rate":
            return httpx.Response(429)
        data = envelope([call()])
        if mode == "usage":
            del data["usage"]
        return httpx.Response(200, json=data)

    monkeypatch.setattr(httpx, "AsyncHTTPTransport", lambda **kw: httpx.MockTransport(send))
    if mode in ("expired", "zdr"):
        with pytest.raises(PermissionError):
            open_study()
        return
    study = open_study()
    idx = 2 if mode == "wrong" else 1
    gateway, reserve = study.gateway(idx)
    if mode == "tamper":
        path.write_bytes(b"changed")
    if mode == "budget":
        study.attempts = 21
    attempts: list[HostedAttempt] = []
    with tracing_context(enabled=False):
        if mode in {"rate", "wrong", "tamper", "budget"}:
            with pytest.raises(ProviderError):
                select(gateway, CASES[idx].packet(), reserve, attempts)
        else:
            assert select(gateway, CASES[idx].packet(), reserve, attempts).tool_calls
    assert study.settle(attempts) == (mode in {"ok", "repeat"})
    assert len(seen) == (0 if mode in {"wrong", "tamper", "budget"} else 1)
    if mode == "repeat":
        study.next_request = 0
        assert not study.gateway(1)[1]()
    study.close()
    assert not study.current() and (study.root / "closed").is_file()
    with pytest.raises(FileExistsError):
        open_study()
