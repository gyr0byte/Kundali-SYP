"""Local-only trace and expiry checks."""

import os
from pathlib import Path
from unittest.mock import patch

import pytest

from tests.v21_packets import encode
from tests.v21r_cases import KEYS
from tests.v21r_expiry import CUTOFF, sweep
from tests.v21r_trace import trace


@pytest.mark.skipif(os.name != "nt", reason="D-drive custody")
def test_sweep(tmp_path: Path) -> None:
    for i, utc in enumerate((CUTOFF - 604801, CUTOFF - 100)):
        name = f"0-{i:02}"
        (tmp_path / f"{name}.reserved").write_bytes(encode(dict(slot=name, utc=utc)))
        (tmp_path / f"{name}.draft").touch()
    assert sweep(tmp_path, CUTOFF - 2) == CUTOFF - 1
    assert sweep(tmp_path, CUTOFF - 1) == CUTOFF
    assert not (tmp_path / "0-00.draft").exists() and (tmp_path / "0-01.draft").exists()
    assert sweep(tmp_path, CUTOFF) is None and not list(tmp_path.glob("*.draft"))
    assert len(list(tmp_path.glob("*.reserved"))) == 2


def test_trace(capsys: pytest.CaptureFixture[str]) -> None:
    rows = [dict(name="05-MX", proposal=KEYS["05-MX"].plan.model_dump(mode="json"))]
    with patch("tests.v21r_trace.records", return_value=rows):
        trace()
    text = capsys.readouterr().out
    assert "get_planet_placement" in text and "Venus 6 औँ भावमा छ।" in text
