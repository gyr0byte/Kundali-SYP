"""Private disposable Windows fixture for the unified V2 demonstration."""

import ipaddress
import os
import secrets
import socket
import subprocess
import sys
import tempfile
import time
from contextlib import contextmanager
from datetime import UTC, datetime, timedelta
from pathlib import Path

import psycopg
from alembic import command
from alembic.config import Config
from cryptography import x509
from cryptography.hazmat.primitives import hashes, serialization
from cryptography.hazmat.primitives.asymmetric import rsa
from cryptography.x509.oid import NameOID
from psycopg import sql
from sqlalchemy import URL, text

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "backend"))
from app.db.connection import postgres_engine, postgres_url
from tests.integration.test_postgresql import _grant_restricted_test_roles

ROOT = Path("D:/DevCache/Kundali/v2k")
REPO = Path(__file__).resolve().parents[1]
BIN = Path("D:/PostgreSQL/bin")
MAIN = "kundali_test_v2k"
RESTORE = "kundali_test_v2k_restore"
ADMIN = "qualification_bootstrap"
RUNTIME = "kundali_dev_app"
EDITORIAL = "kundali_dev_editorial"
SCHEDULER = "qualification_scheduler"
MAIL = "qualification_mail"
ROLES = (ADMIN, RUNTIME, EDITORIAL, SCHEDULER, MAIL)


def tls_material(home):
    now = datetime.now(UTC)
    issuer = x509.Name(
        [x509.NameAttribute(NameOID.COMMON_NAME, "Kundali synthetic local CA")]
    )
    subject = x509.Name([x509.NameAttribute(NameOID.COMMON_NAME, "127.0.0.1")])
    ca_key = rsa.generate_private_key(public_exponent=65537, key_size=2048)
    server_key = rsa.generate_private_key(public_exponent=65537, key_size=2048)

    def builder(name, key):
        return (
            x509.CertificateBuilder()
            .subject_name(name)
            .issuer_name(issuer)
            .public_key(key.public_key())
            .serial_number(x509.random_serial_number())
            .not_valid_before(now - timedelta(days=1))
            .not_valid_after(now + timedelta(days=2))
        )

    ca = (
        builder(issuer, ca_key)
        .add_extension(x509.BasicConstraints(ca=True, path_length=0), True)
        .sign(ca_key, hashes.SHA256())
    )
    cert = (
        builder(subject, server_key)
        .add_extension(
            x509.SubjectAlternativeName(
                [x509.IPAddress(ipaddress.ip_address("127.0.0.1"))]
            ),
            False,
        )
        .add_extension(x509.BasicConstraints(ca=False, path_length=None), True)
        .sign(ca_key, hashes.SHA256())
    )
    (home / "ca.crt").write_bytes(ca.public_bytes(serialization.Encoding.PEM))
    (home / "server.crt").write_bytes(cert.public_bytes(serialization.Encoding.PEM))
    (home / "server.key").write_bytes(
        server_key.private_bytes(
            serialization.Encoding.PEM,
            serialization.PrivateFormat.TraditionalOpenSSL,
            serialization.NoEncryption(),
        )
    )


class Cluster:
    def __init__(self):
        if not __debug__ or ROOT.resolve() != ROOT or REPO.drive.lower() != "d:":
            raise RuntimeError("Unsafe fixture path or disabled safety checks")
        self.home = Path(tempfile.mkdtemp(prefix="run-", dir=ROOT)).resolve()
        assert self.home.parent == ROOT and self.home.drive.casefold() == "d:"
        self.data = self.home / "cluster"
        self.passwords = {role: secrets.token_urlsafe(36) for role in ROLES}
        self.env = {
            k: v
            for k, v in os.environ.items()
            if k.upper()
            in {
                "PATH",
                "SYSTEMROOT",
                "WINDIR",
                "SYSTEMDRIVE",
                "COMSPEC",
                "PATHEXT",
                "NUMBER_OF_PROCESSORS",
            }
        }
        self.env.update(
            TMP=str(self.home), TEMP=str(self.home), PYTHONDONTWRITEBYTECODE="1"
        )
        self.port = 0
        self.server = None
        self.verified = False

    @property
    def ca(self):
        return str(self.home / "ca.crt")

    def run(
        self, name, *args, role=None, database=None, log="commands.log", timeout=240
    ):
        executable = BIN / f"{name}.exe"
        env = dict(self.env)
        if role:
            assert (
                self.verified
                and database in {MAIN, RESTORE, "postgres"}
                and role in self.passwords
            )
            env.update(
                PGPASSWORD=self.passwords[role],
                PGSSLROOTCERT=self.ca,
                PGSSLMODE="verify-full",
                PGCHANNELBINDING="require",
                PGGSSENCMODE="disable",
                PGCONNECT_TIMEOUT="25",
            )
            args = (
                "--host=127.0.0.1",
                f"--port={self.port}",
                f"--username={role}",
                f"--dbname={database}",
                *args,
            )
        with (self.home / log).open("ab") as output:
            subprocess.run(
                [str(executable), *map(str, args)],
                env=env,
                stdout=output,
                stderr=output,
                check=True,
                timeout=timeout,
                creationflags=subprocess.CREATE_NO_WINDOW,
            )

    def start(self):
        tls_material(self.home)
        path = self.home / "bootstrap.pw"
        path.write_text(self.passwords[ADMIN] + "\n", encoding="ascii")
        try:
            self.run(
                "initdb",
                "-D",
                self.data,
                "-U",
                ADMIN,
                "--auth=scram-sha-256",
                f"--pwfile={path}",
                "--no-sync",
                "--encoding=UTF8",
                "--locale=C",
            )
        finally:
            path.unlink(missing_ok=True)
        with socket.socket() as listener:
            listener.bind(("127.0.0.1", 0))
            self.port = listener.getsockname()[1]
        with (self.data / "postgresql.conf").open("a", encoding="ascii") as conf:
            conf.write(
                "\nlisten_addresses = '127.0.0.1'\n"
                f"port = {self.port}\nlog_min_error_statement = panic\nlog_parameter_max_length_on_error = 0\nshared_buffers = '32MB'\n"
                "ssl = on\nssl_min_protocol_version = 'TLSv1.2'\n"
                f"ssl_cert_file = '{(self.home / 'server.crt').as_posix()}'\n"
                f"ssl_key_file = '{(self.home / 'server.key').as_posix()}'\n"
                f"extension_control_path = 'D:/DevCache/Kundali/pg-qualification-0017/overlay;$system'\n"
            )
        (self.data / "pg_hba.conf").write_text(
            f"hostssl all {','.join(ROLES)} 127.0.0.1/32 scram-sha-256\n",
            encoding="ascii",
        )
        with (self.home / "postgres.log").open("wb") as log:
            self.server = subprocess.Popen(
                [str(BIN / "postgres.exe"), "-D", str(self.data)],
                env=self.env,
                stdout=log,
                stderr=log,
                creationflags=subprocess.CREATE_NO_WINDOW,
            )
        for _ in range(300):
            if self.server.poll() is not None:
                raise RuntimeError(
                    "Disposable PostgreSQL exited. See the isolated postgres.log."
                )
            pidpath = self.data / "postmaster.pid"
            if pidpath.exists():
                lines = pidpath.read_text().splitlines()
                if len(lines) >= 8 and lines[7].strip() == "ready":
                    assert int(lines[0]) == self.server.pid
                    assert Path(lines[1]).resolve() == self.data
                    assert int(lines[3]) == self.port and lines[5] == "127.0.0.1"
                    break
            time.sleep(0.2)
        else:
            raise RuntimeError("Disposable PostgreSQL did not become ready.")
        with self.raw(ADMIN, "postgres") as db:
            version, directory, addr, port, runtime_role, configured = db.execute(
                "SELECT version(), current_setting('data_directory'), host(inet_server_addr()), "
                "inet_server_port(), current_user, current_setting('listen_addresses')"
            ).fetchone()
            assert (
                "PostgreSQL 18.4" in version and Path(directory).resolve() == self.data
            )
            assert (addr, port, runtime_role, configured) == (
                "127.0.0.1",
                self.port,
                ADMIN,
                "127.0.0.1",
            )
            ssl = db.execute(
                "SELECT ssl,version,cipher FROM pg_stat_ssl WHERE pid=pg_backend_pid()"
            ).fetchone()
            assert ssl and ssl[0] and db.pgconn.ssl_in_use
        self.verified = True
        print(
            f"Verified PostgreSQL 18.4 PID {self.server.pid}, local 127.0.0.1:{self.port}, {ssl[1]}, SCRAM, current cluster {self.home.name}.",
            flush=True,
        )
        for mode, address in (("disable", "127.0.0.1"), ("verify-full", "localhost")):
            try:
                with self.raw(ADMIN, "postgres", mode=mode, host=address):
                    raise AssertionError(
                        "Insecure or mismatched hostname unexpectedly connected"
                    )
            except psycopg.OperationalError:
                pass
        print(
            "Plaintext and wrong hostname rejected. No DB session used before process/path/port validation.",
            flush=True,
        )

    def raw(self, role, database, *, mode="verify-full", host="127.0.0.1"):
        assert role in self.passwords and database in {"postgres", MAIN, RESTORE}
        return psycopg.connect(
            host=host,
            hostaddr="127.0.0.1",
            port=self.port,
            dbname=database,
            user=role,
            password=self.passwords[role],
            sslmode=mode,
            sslrootcert=self.ca,
            channel_binding="disable" if mode == "disable" else "require",
            gssencmode="disable",
            connect_timeout=25,
            autocommit=True,
        )

    def url(self, role, database):
        assert self.verified and role in self.passwords and database in {MAIN, RESTORE}
        return URL.create(
            "postgresql+psycopg",
            username=role,
            password=self.passwords[role],
            host="127.0.0.1",
            port=self.port,
            database=database,
        ).render_as_string(hide_password=False)

    def engine(self, role, database=MAIN):
        return postgres_engine(postgres_url(self.url(role, database), self.ca))

    def create_databases(self):
        with self.raw(ADMIN, "postgres") as db:
            for role in ROLES[1:]:
                db.execute(
                    sql.SQL(
                        "CREATE ROLE {} LOGIN NOSUPERUSER NOCREATEDB NOCREATEROLE NOINHERIT PASSWORD {}"
                    ).format(sql.Identifier(role), sql.Literal(self.passwords[role]))
                )
            for database in (MAIN,):
                db.execute(
                    sql.SQL("CREATE DATABASE {}").format(sql.Identifier(database))
                )
                db.execute(
                    sql.SQL("REVOKE ALL ON DATABASE {} FROM PUBLIC").format(
                        sql.Identifier(database)
                    )
                )
                for role in (RUNTIME, EDITORIAL, SCHEDULER, MAIL):
                    db.execute(
                        sql.SQL("GRANT CONNECT ON DATABASE {} TO {}").format(
                            sql.Identifier(database), sql.Identifier(role)
                        )
                    )

    def migrate(self):
        engine = self.engine(ADMIN)
        try:
            with engine.begin() as db:
                assert db.scalar(text("SELECT current_database()")) == MAIN
                db.execute(text("REVOKE CREATE ON SCHEMA public FROM PUBLIC"))
                cfg = Config(str(REPO / "backend/alembic.ini"))
                cfg.set_main_option("script_location", str(REPO / "backend/migrations"))
                cfg.attributes["connection"] = db
                command.upgrade(cfg, "head")
                rev = db.scalar(text("SELECT version_num FROM alembic_version"))
                vector = db.scalar(
                    text("SELECT extversion FROM pg_extension WHERE extname = 'vector'")
                )
                assert rev == "0024_growth" and vector == "0.8.7"
                assert db.scalar(text("SELECT '[1,2,3]'::vector(3)::text")) == "[1,2,3]"
                db.execute(
                    text("""GRANT SELECT, INSERT, UPDATE ON
                    subscriptions,payment_orders,payment_periods,payment_events,
                    market_listings,market_services,market_slots,appointments,appointment_notices,
                    invite_codes,referrals,campaigns,promotion_quotes,support_tickets,support_entries
                    TO kundali_dev_app""")
                )
                db.execute(
                    text("""GRANT SELECT ON tier1_publications, tier1_accepted_candidates
                    TO kundali_dev_app,kundali_dev_editorial""")
                )
            _grant_restricted_test_roles(
                engine, editorial_role=EDITORIAL, runtime_role=RUNTIME
            )
        finally:
            engine.dispose()
        for file in (
            "account-erasure",
            "transit-alerts",
            "transit-scheduler",
            "email-outbox",
            "transit-email",
            "assistant-conversations",
            "assistant-moderation",
            "knowledge-contributions",
            "quality-observations",
            "review-agreement",
        ):
            self.run(
                "psql",
                "-X",
                "-v",
                "ON_ERROR_STOP=1",
                "-v",
                f"app_role={RUNTIME}",
                "-v",
                f"editorial_role={EDITORIAL}",
                "-v",
                f"mail_role={MAIL}",
                "-v",
                f"scheduler_role={SCHEDULER}",
                "-f",
                REPO / "scripts" / f"grant-{file}.sql",
                role=ADMIN,
                database=MAIN,
                log="grants.log",
            )
        print(
            f"Applied complete Alembic chain through {rev}, pgvector {vector}, and restricted grant scripts.",
            flush=True,
        )

    def verify_restore(self):
        """One in-memory encrypted archive, restored only into a new sibling."""
        from cryptography.fernet import Fernet

        if not self.verified or self.server.poll() is not None:
            raise RuntimeError("Cluster unavailable")

        def tool(name, database, *args, data=None):
            return subprocess.run(
                [
                    BIN / (name + ".exe"),
                    "-h",
                    "127.0.0.1",
                    "-p",
                    str(self.port),
                    "-U",
                    ADMIN,
                    "-d",
                    database,
                    *args,
                ],
                input=data,
                capture_output=True,
                check=True,
                timeout=120,
                creationflags=subprocess.CREATE_NO_WINDOW,
                env=dict(
                    self.env,
                    PGPASSWORD=self.passwords[ADMIN],
                    PGSSLROOTCERT=self.ca,
                    PGSSLMODE="verify-full",
                    PGCHANNELBINDING="require",
                    PGGSSENCMODE="disable",
                ),
            ).stdout

        box = Fernet(Fernet.generate_key())
        archive = box.encrypt(tool("pg_dump", MAIN, "-Fc"))
        with self.raw(ADMIN, "postgres") as db:
            db.execute(sql.SQL("CREATE DATABASE {}").format(sql.Identifier(RESTORE)))
            db.execute(
                sql.SQL("REVOKE ALL ON DATABASE {} FROM PUBLIC").format(
                    sql.Identifier(RESTORE)
                )
            )
        tool(
            "pg_restore",
            RESTORE,
            "--exit-on-error",
            "--single-transaction",
            data=box.decrypt(archive),
        )
        with self.raw(ADMIN, MAIN) as source, self.raw(ADMIN, RESTORE) as target:
            for table in (
                "alembic_version",
                "users",
                "birth_profiles",
                "chart_snapshots",
                "payment_orders",
                "payment_periods",
                "subscriptions",
                "appointments",
                "appointment_notices",
                "support_tickets",
                "audit_logs",
            ):
                statement = sql.SQL(
                    "SELECT row_to_json(t)::text FROM {} t ORDER BY 1"
                ).format(sql.Identifier(table))
                if (
                    source.execute(statement).fetchall()
                    != target.execute(statement).fetchall()
                ):
                    raise RuntimeError("Restore mismatch")
            print("Encrypted restore compared", len(archive), "bytes", flush=True)
            for statement in (
                "SELECT count(*),count(*) FILTER (WHERE role='astrologer') FROM users",
                "SELECT count(*),sum(amount) FROM payment_orders WHERE state='delivered'",
                "SELECT count(*),count(snapshot) FROM appointments",
                "SELECT count(*) FROM payment_periods",
                "SELECT count(*) FROM chart_snapshots",
                "SELECT count(*) FROM support_tickets",
            ):
                print(target.execute(statement).fetchone(), flush=True)

    @contextmanager
    def managed(self):
        try:
            self.start()
            self.create_databases()
            self.migrate()
            yield self
        finally:
            if self.server and self.server.poll() is None:
                assert self.data.parent == self.home and self.home.parent == ROOT
                identity = (self.data / "postmaster.pid").read_text().splitlines()
                if (
                    int(identity[0]) != self.server.pid
                    or Path(identity[1]).resolve() != self.data
                ):
                    raise RuntimeError("Refusing to stop an unrecognized cluster")
                self.run(
                    "pg_ctl", "-D", self.data, "-m", "fast", "-w", "-t", "180", "stop"
                )
                self.server.wait(timeout=20)
                print(
                    "Disposable PostgreSQL stopped. Cluster and evidence stayed on D:.",
                    flush=True,
                )
            (self.home / "server.key").unlink(missing_ok=True)
