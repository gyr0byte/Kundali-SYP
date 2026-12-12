"""Bounded, single-host write-ahead restriction journal for protected local databases."""

import ctypes
import hashlib
import json
import os
from collections.abc import Iterator
from contextlib import contextmanager
from pathlib import Path
from typing import Any

import psycopg
from cryptography.fernet import Fernet


class RecoveryError(RuntimeError):
    """Fail closed without including data or credentials."""


def require(ok: object) -> None:
    if not ok:
        raise RecoveryError("Recovery invariant failed")


def local(path: Path) -> Path:
    require(path.is_absolute() and path.drive.upper() == "D:")
    resolved = path.resolve(strict=True)
    require(resolved.drive.upper() == "D:" and resolved.is_dir())
    return resolved


def digest(data: bytes) -> str:
    return hashlib.sha256(data).hexdigest()


def encode(value: object) -> bytes:
    return json.dumps(value, sort_keys=True, separators=(",", ":"), allow_nan=False).encode()


def dpapi(data: bytes, *, protect: bool) -> bytes:
    """Windows CurrentUser, UI forbidden. Never pass key material on a command line."""

    class Blob(ctypes.Structure):
        _fields_ = [("size", ctypes.c_uint32), ("ptr", ctypes.c_void_p)]

    require(os.name == "nt" and 0 < len(data) < 65536)
    buf = ctypes.create_string_buffer(data)
    source = Blob(len(data), ctypes.addressof(buf))
    output = Blob()
    api = ctypes.windll.crypt32
    fn = api.CryptProtectData if protect else api.CryptUnprotectData
    require(fn(ctypes.byref(source), None, None, None, None, 1, ctypes.byref(output)))
    try:
        return ctypes.string_at(output.ptr, output.size)
    finally:
        ctypes.memset(output.ptr, 0, output.size)
        ctypes.windll.kernel32.LocalFree(ctypes.c_void_p(output.ptr))


def persist(path: Path, data: bytes, *, append: bool = False) -> None:
    with path.open("ab" if append else "xb") as out:
        require(out.write(data) == len(data))
        out.flush()
        os.fsync(out.fileno())


class Journal:
    def __init__(self, directory: Path, custody: Path):
        self.directory = local(directory)
        self.custody = local(custody)
        require(self.directory != self.custody)
        self.log = self.directory / "restrictions.log"
        self.head = self.custody / "commit.receipt"
        self.ticket = self.custody / "cutoff.receipt"
        self.key = self.custody / "writer.dpapi"

    @contextmanager
    def locked(self) -> Iterator[None]:
        import msvcrt

        with (self.directory / "journal.lock").open("a+b") as lock:
            lock.seek(0)
            msvcrt.locking(lock.fileno(), msvcrt.LK_LOCK, 1)
            try:
                yield
            finally:
                lock.seek(0)
                msvcrt.locking(lock.fileno(), msvcrt.LK_UNLCK, 1)

    def initialize(self, archive_hash: str) -> tuple[str, str]:
        require(not self.ticket.exists())
        key = Fernet.generate_key()
        persist(self.key, dpapi(key, protect=True))
        first = Fernet(key).encrypt(encode({"archive": archive_hash, "format": 1}))
        persist(self.log, first + b"\n")
        head = digest(first)
        return head, digest(key)

    def activate(self, head: str) -> None:
        # Publish the first receipt only after the trigger installation has committed.
        require(digest(self.log.read_bytes().removesuffix(b"\n")) == head)
        cipher = Fernet(dpapi(self.key.read_bytes(), protect=False))
        persist(self.head, cipher.encrypt(head.encode()))

    def read(self) -> tuple[Fernet, str, str, list[list[str]]]:
        cipher = Fernet(dpapi(self.key.read_bytes(), protect=False))
        raw = self.log.read_bytes()
        require(raw.endswith(b"\n"))
        first, *lines = raw[:-1].split(b"\n")
        header = json.loads(cipher.decrypt(first))
        require(header["format"] == 1)
        head = digest(first)
        events = []
        for seq, line in enumerate(lines, 1):
            record = json.loads(cipher.decrypt(line))
            require(record["seq"] == seq and record["previous"] == head and record["events"])
            events.extend(record["events"])
            head = digest(line)
        require(cipher.decrypt(self.head.read_bytes()) == head.encode())
        return cipher, header["archive"], head, events

    def confirm(self, cipher: Fernet, head: str) -> None:
        temp = self.head.with_suffix(".pending")
        persist(temp, cipher.encrypt(head.encode()))
        os.replace(temp, self.head)

    def seal(self) -> str:
        """After fencing all writers, pin the last independently confirmed transaction."""
        with self.locked():
            cipher, archive, head, _ = self.read()
            if not self.ticket.exists():
                persist(self.ticket, cipher.encrypt(encode([archive, head])))
            pin = digest(self.ticket.read_bytes())
            self.validate(pin)
            return pin

    def validate(self, pin: str) -> tuple[str, list[list[str]]]:
        cipher, archive, head, events = self.read()
        ticket = self.ticket.read_bytes()
        require(digest(ticket) == pin and cipher.decrypt(ticket) == encode([archive, head]))
        return archive, events


class ProtectedConnection(psycopg.Connection[tuple[Any, ...]]):
    """The database rejects commits that omit the journal handshake."""

    def commit(self) -> None:
        if self.info.transaction_status != psycopg.pq.TransactionStatus.INTRANS:
            return super().commit()
        try:
            row = self.execute("SELECT * FROM recovery.batch()").fetchone()
            if not row:
                return super().commit()

            journal = Journal(
                Path(os.environ["KUNDALI_RECOVERY_DIR"]),
                Path(os.environ["KUNDALI_RECOVERY_CUSTODY"]),
            )
            with journal.locked():
                require(not journal.ticket.exists())
                # Re-read the database head after any other writer has released the file.
                batch = self.execute("SELECT * FROM recovery.batch()").fetchone()
                if batch is None:
                    raise RecoveryError()
                previous, nonce, events, at = batch
                cipher, _, head, _ = journal.read()
                require(head == previous)
                entry = cipher.encrypt(
                    encode(
                        {
                            "seq": journal.log.read_bytes().count(b"\n"),
                            "previous": head,
                            "events": events,
                            "at": at.isoformat(),
                        }
                    )
                )
                new = digest(entry)
                persist(journal.log, entry + b"\n", append=True)
                proof = digest(
                    (
                        digest(dpapi(journal.key.read_bytes(), protect=False)) + str(nonce) + new
                    ).encode()
                )
                self.execute("SET LOCAL synchronous_commit=on")
                self.execute("SELECT recovery.accept(%s,%s)", (new, proof))
                super().commit()
                journal.confirm(cipher, new)
        except Exception:
            self.rollback()
            raise RecoveryError("Protected transaction requires journal verification") from None
