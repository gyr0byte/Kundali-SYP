"""Windows process ownership for the local demo supervisor."""

import ctypes as ct
import msvcrt
import subprocess
import sys
from contextlib import contextmanager
from ctypes import wintypes as wt
from pathlib import Path


class _Limits(ct.Structure):
    _fields_ = [
        ("process_time", ct.c_int64),
        ("job_time", ct.c_int64),
        ("flags", wt.DWORD),
        ("minimum", ct.c_size_t),
        ("maximum", ct.c_size_t),
        ("process_limit", wt.DWORD),
        ("affinity", ct.c_size_t),
        ("priority", wt.DWORD),
        ("scheduling", wt.DWORD),
    ]


class _ExtendedLimits(ct.Structure):
    _fields_ = [
        ("limits", _Limits),
        ("io", ct.c_uint64 * 6),
        ("memory", ct.c_size_t * 4),
    ]


class AppJob:
    """Own the API and Next process trees even if the supervisor dies."""

    def __init__(self):
        self.kernel = ct.WinDLL("kernel32", use_last_error=True)
        self.kernel.CreateJobObjectW.argtypes = [ct.c_void_p, wt.LPCWSTR]
        self.kernel.CreateJobObjectW.restype = wt.HANDLE
        self.kernel.SetInformationJobObject.argtypes = [
            wt.HANDLE,
            ct.c_int,
            ct.c_void_p,
            wt.DWORD,
        ]
        self.kernel.AssignProcessToJobObject.argtypes = [wt.HANDLE, wt.HANDLE]
        self.kernel.CloseHandle.argtypes = [wt.HANDLE]
        self.handle = self.kernel.CreateJobObjectW(None, None)
        if not self.handle:
            raise ct.WinError(ct.get_last_error())
        limits = _ExtendedLimits()
        limits.limits.flags = 0x2000  # JOB_OBJECT_LIMIT_KILL_ON_JOB_CLOSE
        if not self.kernel.SetInformationJobObject(
            self.handle, 9, ct.byref(limits), ct.sizeof(limits)
        ):
            failure = ct.get_last_error()
            self.close()
            raise ct.WinError(failure)

    def launch(self, script, args, cwd, env, log):
        with log.open("ab") as output:
            gated = subprocess.Popen(
                [sys.executable, "-B", script, "_child", *args],
                cwd=cwd,
                env=env,
                stdin=subprocess.PIPE,
                stdout=output,
                stderr=subprocess.STDOUT,
                creationflags=subprocess.CREATE_NO_WINDOW,
            )
        # The child cannot start its service until the supervisor assigns it.
        assert gated.stdin is not None
        try:
            if not self.kernel.AssignProcessToJobObject(
                self.handle, int(gated._handle)
            ):
                raise ct.WinError(ct.get_last_error())
            gated.stdin.write(b"1")
        finally:
            gated.stdin.close()
        return gated

    def close(self):
        if self.handle:
            self.kernel.CloseHandle(self.handle)
            self.handle = None


@contextmanager
def demo_lock(path: Path):
    """The Python supervisor, rather than its invoking shell, owns the Windows lock."""
    with path.open("a+b") as stream:
        stream.seek(0)
        try:
            msvcrt.locking(stream.fileno(), msvcrt.LK_NBLCK, 1)
        except OSError:
            yield False
        else:
            try:
                yield True
            finally:
                stream.seek(0)
                msvcrt.locking(stream.fileno(), msvcrt.LK_UNLCK, 1)
