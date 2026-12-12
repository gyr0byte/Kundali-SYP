"""Privileged local backup, cutoff and quarantined restore. Never grants CONNECT."""

import argparse
import json
import os
import re
import subprocess
from dataclasses import dataclass
from pathlib import Path
from typing import Any

import psycopg
from cryptography.fernet import Fernet
from psycopg import sql

from app.core.security import validate_fernet_key
from app.recovery.capture import install
from app.recovery.journal import Journal, digest, dpapi, encode, persist, require
from app.recovery.replay import DB, inventory, reconcile, schema

BIN = Path("D:/PostgreSQL/bin")


@dataclass(frozen=True)
class Local:
    port: int
    name: str

    def __post_init__(self) -> None:
        require(
            0 < self.port < 65536
            and re.fullmatch(
                r"kundali_(?:(?:test|recovery_source)_[a-z0-9_]{1,36}|restore_[0-9a-f]{32})",
                self.name,
            )
        )
        require(not any(k in os.environ for k in ("PGSERVICE", "PGHOSTADDR", "PGOPTIONS")))

    @property
    def target(self) -> bool:
        return self.name.startswith("kundali_restore_")

    def connect(self, *, maintenance: bool = False) -> DB:
        ca = Path(os.environ["KUNDALI_DB_CA_FILE"]).resolve(strict=True)
        require(ca.drive.upper() == "D:" and ca.is_file())
        name = "postgres" if maintenance else self.name
        db = psycopg.connect(
            host="127.0.0.1",
            hostaddr="127.0.0.1",
            port=self.port,
            user=os.environ["KUNDALI_RECOVERY_OWNER"],
            password=os.environ["KUNDALI_RECOVERY_PASSWORD"],
            dbname=name,
            sslmode="verify-full",
            sslrootcert=str(ca),
            channel_binding="require",
            gssencmode="disable",
            connect_timeout=5,
            autocommit=True,
        )
        require(
            db.execute("""SELECT current_database(),inet_server_port(),host(inet_server_addr()),
            current_setting('listen_addresses'),current_user""").fetchone()
            == (name, self.port, "127.0.0.1", "127.0.0.1", os.environ["KUNDALI_RECOVERY_OWNER"])
        )
        db.execute("SET search_path=pg_catalog,public")
        db.execute("SET TIME ZONE 'UTC'")
        return db

    def archive(self, data: bytes | None = None) -> bytes:
        require(self.target == (data is not None))
        env = {
            k: v
            for k, v in os.environ.items()
            if k.upper()
            in {"SYSTEMROOT", "WINDIR", "TEMP", "TMP", "PATH", "COMSPEC", "SYSTEMDRIVE"}
        }
        env.update(
            PGHOST="127.0.0.1",
            PGHOSTADDR="127.0.0.1",
            PGPORT=str(self.port),
            PGUSER=os.environ["KUNDALI_RECOVERY_OWNER"],
            PGPASSWORD=os.environ["KUNDALI_RECOVERY_PASSWORD"],
            PGSSLMODE="verify-full",
            PGSSLROOTCERT=os.environ["KUNDALI_DB_CA_FILE"],
            PGCHANNELBINDING="require",
            PGGSSENCMODE="disable",
            PGCONNECT_TIMEOUT="5",
        )
        args = (
            ["pg_restore.exe", "--exit-on-error", "--single-transaction"]
            if self.target
            else ["pg_dump.exe", "--format=custom"]
        )
        result = subprocess.run(
            [str(BIN / args[0]), *args[1:], "--no-password", "-d", self.name],
            input=data,
            env=env,
            capture_output=True,
            timeout=180,
            check=True,
        )
        return result.stdout

    def create(self) -> None:
        require(self.target)
        with self.connect(maintenance=True) as db:
            identifier = sql.Identifier(self.name)
            db.execute(
                sql.SQL("CREATE DATABASE {} TEMPLATE template0 ALLOW_CONNECTIONS false").format(
                    identifier
                )
            )
            db.execute(sql.SQL("REVOKE ALL ON DATABASE {} FROM PUBLIC").format(identifier))
            db.execute(sql.SQL("ALTER DATABASE {} ALLOW_CONNECTIONS true").format(identifier))


def approvers(db: DB) -> str:
    rows = db.execute("""SELECT id::text,approved_by::text FROM public.knowledge_display_approvals
        WHERE status='active' ORDER BY id""").fetchall()
    return digest(encode(rows))


def backup(source: Local, journal: Journal, roles: list[str]) -> str:
    require(not source.target and roles)
    key = Fernet.generate_key()
    profile = validate_fernet_key(os.environ["ENCRYPTION_KEY"]).encode()
    with source.connect() as db, db.transaction(), journal.locked():
        db.execute("SET LOCAL synchronous_commit=on")
        db.execute("SET LOCAL lock_timeout='5s'")
        require(db.execute("SELECT to_regnamespace('recovery')").fetchone() == (None,))
        tables = [
            sql.Identifier("public", r[0])
            for r in db.execute(
                "SELECT tablename FROM pg_tables WHERE schemaname='public' ORDER BY 1"
            )
        ]
        db.execute(sql.SQL("LOCK TABLE {} IN SHARE MODE").format(sql.SQL(",").join(tables)))
        (cutoff,) = db.execute("SELECT clock_timestamp()::text").fetchall()[0]
        for (label,) in db.execute("SELECT label_enc FROM public.birth_profiles"):
            Fernet(profile).decrypt(label)
        meta = {
            "cutoff": cutoff,
            "schema": schema(db),
            "approvals": inventory(db),
            "approvers": approvers(db),
            "canary": Fernet(profile).encrypt(b"kundali-profile-v1").decode(),
        }
        dump = source.archive()
        require(dump.startswith(b"PGDMP"))
        blob = Fernet(key).encrypt(encode(meta) + b"\n" + dump)
        persist(journal.custody / "archive.dpapi", dpapi(key, protect=True))
        persist(journal.custody / "profile.dpapi", dpapi(profile, protect=True))
        persist(journal.directory / "backup.fernet", blob)
        require(open_backup(journal, digest(blob)) == (meta, dump))
        head, verifier = journal.initialize(digest(blob))
        install(db, head, verifier, roles)
    journal.activate(head)
    return str(cutoff)


def open_backup(journal: Journal, expected: str) -> tuple[dict[str, Any], bytes]:
    blob = (journal.directory / "backup.fernet").read_bytes()
    require(digest(blob) == expected)
    key = dpapi((journal.custody / "archive.dpapi").read_bytes(), protect=False)
    profile = dpapi((journal.custody / "profile.dpapi").read_bytes(), protect=False)
    header, dump = Fernet(key).decrypt(blob).split(b"\n", 1)
    meta = json.loads(header)
    require(
        Fernet(profile).decrypt(meta["canary"]) == b"kundali-profile-v1"
        and dump.startswith(b"PGDMP")
    )
    return meta, dump


def isolated(db: DB) -> None:
    require(
        db.execute("""SELECT NOT EXISTS(
        SELECT FROM pg_roles r,pg_database d WHERE d.datname=current_database()
        AND r.rolcanlogin AND NOT r.rolsuper AND r.oid<>d.datdba
        AND has_database_privilege(r.oid,d.oid,'CONNECT'))
        AND NOT EXISTS(SELECT FROM pg_stat_activity WHERE datname=current_database()
            AND pid<>pg_backend_pid() AND backend_type='client backend')
        AND current_setting('session_replication_role')='origin'""").fetchone()
        == (True,)
    )


def recover(target: Local, journal: Journal, pin: str, *, create: bool) -> str:
    require(target.target and re.fullmatch("[a-f0-9]{64}", pin))
    with journal.locked():
        expected, events = journal.validate(pin)
        meta, dump = open_backup(journal, expected)
        if create:
            target.create()
            with target.connect() as db, db.transaction():
                isolated(db)
                db.execute("CREATE SCHEMA quarantine")
                db.execute("REVOKE ALL ON SCHEMA quarantine FROM PUBLIC")
                db.execute(
                    """CREATE TABLE quarantine.restore AS SELECT oid,datname,
                    %s::text AS pin,NULL::text AS reconciled
                    FROM pg_database WHERE datname=current_database()""",
                    (pin,),
                )
            target.archive(dump)
        with target.connect() as db, db.transaction():
            isolated(db)
            marker = db.execute(
                """SELECT reconciled FROM quarantine.restore q
                JOIN pg_database d USING(oid,datname) WHERE datname=current_database()
                AND pin=%s FOR UPDATE OF q""",
                (pin,),
            ).fetchall()
            require(len(marker) == 1 and schema(db) == meta["schema"])
            before = inventory(db)
            if marker[0][0] is None:
                require(before == meta["approvals"] and approvers(db) == meta["approvers"])
            else:
                require(digest(encode([before, approvers(db)])) == marker[0][0])
            reconcile(db, events)
            after = inventory(db)
            require(all(before.get(k) == v for k, v in after.items()))
            receipt = digest(encode([after, approvers(db)]))
            require(marker[0][0] in (None, receipt))
            db.execute("UPDATE quarantine.restore SET reconciled=%s", (receipt,))
            isolated(db)
        return str(meta["cutoff"])


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("operation", choices=("backup", "seal", "restore", "replay"))
    parser.add_argument("--confirm", help="127.0.0.1:port/exact_database")
    parser.add_argument("--writer", action="append", default=[])
    parser.add_argument("--pin")
    args = parser.parse_args()
    try:
        journal = Journal(
            Path(os.environ["KUNDALI_RECOVERY_DIR"]), Path(os.environ["KUNDALI_RECOVERY_CUSTODY"])
        )
        if args.operation == "seal":
            print("Cutoff SHA256", journal.seal())
            return 0
        match = re.fullmatch(r"127\.0\.0\.1:([1-9][0-9]{0,4})/([a-z0-9_]+)", args.confirm or "")
        if not match:
            return 2
        db = Local(int(match[1]), match[2])
        if args.operation == "backup":
            print("Protected snapshot UTC", backup(db, journal, args.writer))
        else:
            print(
                "Quarantined snapshot UTC",
                recover(db, journal, args.pin, create=args.operation == "restore"),
            )
        return 0
    except Exception:
        print("Recovery operation failed. Keep serving closed.")
        return 1


if __name__ == "__main__":
    raise SystemExit(main())
