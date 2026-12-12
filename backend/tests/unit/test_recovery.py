"""Local custody failure cases. All material is random and disposable."""

import os
from pathlib import Path
from uuid import uuid4

import pytest
from cryptography.fernet import Fernet, InvalidToken

from app.recovery.journal import Journal, RecoveryError, digest, dpapi, encode, persist
from app.recovery.offline import Local, open_backup, recover


@pytest.fixture
def journal(tmp_path: Path) -> Journal:
    if os.name != "nt" or tmp_path.drive.upper() != "D:":
        pytest.skip("Windows CurrentUser DPAPI fixture requires D: scratch")
    copy = tmp_path / "copy"
    vault = tmp_path / "vault"
    copy.mkdir()
    vault.mkdir()
    return Journal(copy, vault)


@pytest.mark.parametrize(
    "name", ["postgres", "kundali_demo", "kundali_restore_123", "kundali_test_x/other"]
)
def test_reject_target(name: str) -> None:
    with pytest.raises(RecoveryError):
        Local(5432, name)


def test_never_replay_on_source(journal: Journal) -> None:
    with pytest.raises(RecoveryError):
        recover(Local(5432, "kundali_test_x"), journal, "a" * 64, create=False)


def test_interrupted_install_and_unconfirmed_commit(journal: Journal) -> None:
    head, _ = journal.initialize("a" * 64)
    with pytest.raises(FileNotFoundError):
        journal.seal()
    journal.activate(head)
    cipher = journal.read()[0]
    record = cipher.encrypt(
        encode({"previous": head, "seq": 1, "events": [["erase", str(uuid4())]]})
    )
    persist(journal.log, record + b"\n", append=True)
    with pytest.raises(RecoveryError):
        journal.seal()
    assert not journal.ticket.exists()


@pytest.mark.parametrize(
    "case", ["missing", "partial", "tail", "order", "altered", "receipt", "pin", "ticket"]
)
def test_cutoff(journal: Journal, case: str) -> None:
    head, _ = journal.initialize("a" * 64)
    journal.activate(head)
    old = journal.head.read_bytes()
    cipher = journal.read()[0]
    for seq in (1, 2):
        record = cipher.encrypt(
            encode({"previous": head, "seq": seq, "events": [["erase", str(uuid4())]]})
        )
        persist(journal.log, record + b"\n", append=True)
        head = digest(record)
        journal.confirm(cipher, head)
    pin = journal.seal()
    assert pin == journal.seal() and len(journal.validate(pin)[1]) == 2
    raw = journal.log.read_bytes()
    first, a, b = raw.splitlines(keepends=True)
    if case == "missing":
        journal.log.unlink()
    elif case == "partial":
        journal.log.write_bytes(raw[:-1])
    elif case == "tail":
        journal.log.write_bytes(first + a)
    elif case == "order":
        journal.log.write_bytes(first + b + a)
    elif case == "altered":
        journal.log.write_bytes(first + b"X" + a[1:] + b)
    elif case == "receipt":
        journal.head.write_bytes(old)
    elif case == "pin":
        pin = "0" * 64
    else:
        journal.ticket.write_bytes(cipher.encrypt(encode(["a" * 64, digest(first.strip())])))
        pin = digest(journal.ticket.read_bytes())
    with pytest.raises((OSError, RecoveryError, InvalidToken)):
        journal.validate(pin)


@pytest.mark.parametrize("key", ["archive", "profile", "writer"])
@pytest.mark.parametrize("case", ["unavailable", "wrong", "corrupt", "archive_damage"])
def test_custody(journal: Journal, key: str, case: str) -> None:
    archive, profile = Fernet.generate_key(), Fernet.generate_key()
    meta = {"canary": Fernet(profile).encrypt(b"kundali-profile-v1").decode()}
    blob = Fernet(archive).encrypt(encode(meta) + b"\nPGDMPtest")
    backup = journal.directory / "backup.fernet"
    persist(backup, blob)
    for name, value in (("archive", archive), ("profile", profile)):
        persist(journal.custody / (name + ".dpapi"), dpapi(value, protect=True))
    journal.activate(journal.initialize(digest(blob))[0])
    pin = journal.seal()
    assert open_backup(journal, journal.validate(pin)[0]) == (meta, b"PGDMPtest")
    path = journal.custody / (key + ".dpapi")
    if case == "unavailable":
        path.unlink()
    elif case == "wrong":
        path.write_bytes(dpapi(Fernet.generate_key(), protect=True))
    elif case == "corrupt":
        path.write_bytes(path.read_bytes()[:12])
    else:
        backup.write_bytes(blob[:-10])
    with pytest.raises((OSError, RecoveryError, InvalidToken)):
        open_backup(journal, journal.validate(pin)[0])
