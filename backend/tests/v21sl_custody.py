"""Windows-only, one-run V2.1S-L custody. No network or credential discovery."""

import os
import subprocess
import sys
import tempfile
import threading
import time
from collections.abc import Callable
from hashlib import sha256
from pathlib import Path
from typing import Any

from app.recovery.journal import dpapi
from tests.v21_live import read_record, require, seal
from tests.v21s_review import PIN, RESERVATION

STORE = Path("D:/DevSecrets/Kundali/v21sl")
SLOTS = "02 03 04 05 06 08 09 10 11 13 14 15 16 17 20 21 22 23 24".split()
BUDGET = 114456
LIFETIME = 3000


def check_root(root: Path) -> None:
    require(os.name == "nt" and root.drive.upper() == "D:" and root.resolve(strict=True) == root)


def hold(root: Path, raw: bytes, review: Callable[[bytes], Any]) -> Any:
    """Delete on handle close, including forced termination. No spill in a system temp."""
    check_root(root)
    protected = dpapi(raw, protect=True)
    with tempfile.NamedTemporaryFile(dir=root, suffix=".sealed", delete=True) as f:
        name = Path(f.name)
        require(f.write(protected) == len(protected))
        f.flush()
        os.fsync(f.fileno())
        f.seek(0)
        restored = dpapi(f.read(), protect=False)
        require(restored == raw)
        result = review(restored)
    require(not name.exists())
    return result


class Ledger:
    """Exclusive files flushed with fsync. Existence of the run marker forbids restart."""

    def __init__(self, root: Path, commit: str, checked: int):
        check_root(root)
        require(not any(root.iterdir()))
        self.root = root
        self.count = 0
        self.pending = False
        self.last = 0.0
        self.start = time.monotonic()
        self.checked = checked
        self.marker = dict(pin=PIN, commit=commit, checked=checked, at=time.time())
        self.write("started", self.marker)

    def write(self, name: str, record: dict[str, Any]) -> None:
        check_root(self.root)
        path = self.root / name
        seal(path, record)
        require(read_record(path) == record)

    def guard(self) -> None:
        require(0 <= time.time() - self.checked < 7200 - 60)
        require(0 <= time.monotonic() - self.start < LIFETIME - 60)
        require(read_record(self.root / "started") == self.marker)

    def reserve(self, key: str, body: bytes) -> None:
        self.guard()
        require(not self.pending and self.count < len(SLOTS) and SLOTS[self.count] == key)
        require(not self.count or time.monotonic() - self.last >= 61)
        require((self.count + 1) * RESERVATION <= BUDGET)
        self.write(
            key + ".reserved",
            dict(
                at=time.time(),
                slot=key,
                sha256=sha256(body).hexdigest(),
                tokens=RESERVATION,
                ordinal=self.count + 1,
            ),
        )
        self.count += 1
        self.pending = True

    def finish(self, key: str, metrics: dict[str, Any]) -> None:
        require(self.pending and SLOTS[self.count - 1] == key)
        self.write(key + ".result", dict(slot=key, **metrics))
        self.pending = False
        self.last = time.monotonic()


def watchdog(seconds: float) -> threading.Timer:
    timer = threading.Timer(seconds, os._exit, args=(74,))
    timer.daemon = True
    timer.start()
    return timer


def crash_check(root: Path) -> None:
    """Kill a process with a live handle, then exercise its autonomous deadline."""
    check_root(root)
    for how in ("crash", "expiry"):
        with tempfile.TemporaryDirectory(dir=root) as temp:
            path = Path(temp)
            with subprocess.Popen(
                [sys.executable, "-B", "-m", "tests.v21sl_custody", how, temp],
                stdin=subprocess.DEVNULL,
                stdout=subprocess.DEVNULL,
                stderr=subprocess.DEVNULL,
                creationflags=subprocess.CREATE_NO_WINDOW,
            ) as child:
                try:
                    until = time.monotonic() + 45
                    while not (path / "ready").exists():
                        require(time.monotonic() < until and child.poll() is None)
                        time.sleep(0.025)
                    require(len(list(path.glob("*.sealed"))) == 1)
                    if how == "crash":
                        (path / "abort").touch(exist_ok=False)
                    status = child.wait(timeout=10)
                    require(status == (72 if how == "crash" else 74))
                finally:
                    if child.poll() is None:
                        child.kill()
            require(not list(path.glob("*.sealed")))
            require(read_record(path / "02.reserved")["tokens"] == RESERVATION)
            try:
                Ledger(path, "mock", int(time.time()))
            except ValueError:
                pass
            else:
                raise AssertionError("restart")


if __name__ == "__main__":
    mode, directory = sys.argv[1:]
    folder = Path(directory)
    require(
        mode in ("crash", "expiry")
        and folder.parent == STORE.parent
        and folder.name.startswith("tmp")
    )
    ledger = Ledger(folder, "mock", int(time.time()))
    ledger.reserve("02", b"synthetic")

    def pause(_: bytes) -> None:
        watchdog(2 if mode == "expiry" else 30)
        (folder / "ready").touch(exist_ok=False)
        if mode == "crash":
            while not (folder / "abort").exists():
                time.sleep(0.01)
            os._exit(72)
        time.sleep(40)

    hold(folder, b"synthetic test response", pause)
