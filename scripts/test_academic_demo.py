"""Windows demo ownership regressions. No live process or database required."""

import subprocess
import sys
from pathlib import Path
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


def test_start_leaves_running_cluster_alone():
    with (
        patch.object(demo, "read_identity", return_value=record(21)),
        patch.object(demo, "process_identity", return_value={"ExecutablePath": "busy"}),
        patch.object(demo, "check_ports"),
        patch.object(subprocess, "run") as shutdown,
        patch.object(demo, "start") as start,
        pytest.raises(RuntimeError, match="matching Stop"),
    ):
        demo.run({}, PORT, False)
    shutdown.assert_not_called()
    start.assert_not_called()


@pytest.mark.parametrize("busy", [demo.WEB_PORT, demo.API_PORT, PORT])
def test_port_conflict_before_database_handling(busy):
    def bind(address):
        if address == (demo.HOST, busy):
            raise OSError

    with (
        patch.object(demo, "process_identity", return_value={"pid": 1}),
        patch.object(demo.socket, "socket") as probe,
        patch.object(demo, "stop_postgres") as shutdown,
        pytest.raises(RuntimeError, match=f":{busy}"),
    ):
        probe.return_value.__enter__.return_value.bind.side_effect = bind
        demo.run({}, PORT, False)
    shutdown.assert_not_called()


def test_overlapping_ports_are_invalid():
    with pytest.raises(ValueError, match="Overlapping"):
        demo.check_ports(demo.API_PORT)


@pytest.mark.parametrize(
    "flag,folder,ports",
    [
        ("--unified", "academic-demo-unified", (3200, 8425)),
        ("--prototype", "academic-demo-v21u", (3201, 8426)),
        ("--semantic", "academic-demo-v21t2", (3201, 8426)),
        ("--conversation", "academic-demo-v21t1", (3201, 8426)),
    ],
)
def test_stop_targets_only_its_own_cluster(monkeypatch, flag, folder, ports):
    for name in ("HOME", "DATA", "WEB_PORT", "API_PORT", "DATABASE"):
        monkeypatch.setattr(demo, name, getattr(demo, name))
    with (
        patch.object(sys, "argv", ["demo", flag, "--stop", str(PORT)]),
        patch.object(demo, "verify_paths") as verify,
        patch.object(demo, "stop") as stop,
    ):
        demo.main()
        verify.assert_called_once_with(PORT)
        stop.assert_called_once_with(PORT)
        assert demo.HOME.name == folder
        assert demo.DATA == demo.HOME / "cluster"
        assert (demo.WEB_PORT, demo.API_PORT) == ports
        assert demo.DATABASE == "kundali_tier1_unified"


def test_prototype_reports_never_fall_back_to_other_sessions(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setattr(demo, "HOSTED_AI_REPORTS", tmp_path)
    (tmp_path / "ai-quality-v1.json").touch()
    home = tmp_path / "academic-demo-v21u"
    assert demo.quality_directories(home) == (
        home / "quality" / "calculation",
        home / "quality" / "ai",
    )
    assert demo.quality_directories(tmp_path / "academic-demo-unified")[1] == tmp_path


def test_profiles_are_mutually_exclusive():
    with (
        patch.object(sys, "argv", ["demo", "--unified", "--legacy"]),
        pytest.raises(SystemExit, match="2"),
    ):
        demo.main()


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
