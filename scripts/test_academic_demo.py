"""Windows demo ownership regressions. No live process or database required."""

import subprocess
import sys
from unittest.mock import Mock, patch

import pytest

if sys.platform != "win32":
    pytest.skip("Windows demo", allow_module_level=True)

import academic_demo as demo

PORT = 54321


def record(pid):
    return [str(pid), str(demo.DATA), "123", str(PORT), "", demo.HOST, "", "ready"]


def test_only_verified_stale_record_can_be_ignored():
    child = Mock(pid=21)
    with (
        patch.object(
            demo, "read_identity", side_effect=[record(i) for i in (20, 20, 22, 21)]
        ),
        patch.object(demo, "process_identity", return_value=None),
        patch.object(subprocess, "run") as run,
    ):
        stale = demo.stop_postgres(PORT)
        assert not demo.postgres_ready(child, PORT, stale)
        with pytest.raises(RuntimeError, match="listener identity"):
            demo.postgres_ready(child, PORT, stale)
        assert demo.postgres_ready(child, PORT, stale)
        run.assert_not_called()


def test_cim_denial_is_not_a_dead_pid():
    with (
        patch.object(subprocess, "run", return_value=Mock(returncode=1, stdout="")),
        pytest.raises(RuntimeError, match="CIM"),
    ):
        demo.process_identity(10)


@pytest.mark.parametrize("scenario", ["changed", "wrong-command", "wrong-child"])
def test_never_stop_unverified_process(scenario):
    child = Mock(pid=22 if scenario == "wrong-child" else 21)
    child.poll.return_value = None
    identity = {
        "ExecutablePath": str(demo.PG / "postgres.exe"),
        "CommandLine": subprocess.list2cmdline(demo.postgres_args(PORT)),
    }
    if scenario == "wrong-command":
        identity["CommandLine"] += " --other"
    with (
        patch.object(
            demo, "read_identity", side_effect=[record(21), record(21), record(22)]
        ),
        patch.object(demo, "process_identity", return_value=identity),
        patch.object(subprocess, "run") as run,
    ):
        with pytest.raises(RuntimeError):
            demo.stop_postgres(PORT, child)
        run.assert_not_called()
