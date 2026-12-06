"""Operator-only, single-pass hosted privacy verification. See the 17.4 runbook."""

import argparse
import getpass
import hashlib
import hmac
import json
import os
import re
import secrets
import shutil
import socket
import subprocess
import sys
import tempfile
import threading
import time
import warnings
from contextlib import nullcontext
from copy import deepcopy
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import patch

import httpx
import verify_live_privacy_db as db

ROOT = Path(__file__).resolve().parents[1]
API = "http://127.0.0.1:8174"
FRONTEND = "http://127.0.0.1:3174"
ALIASES = ("owner", "peer", "practitioner")
ALLOWED_AUDIT = {
    "auth:register",
    "astrologer:apply",
    "astrologer:approve",
    "profile:create",
    "profile:update",
    "review:submit",
    "review:claim",
    "review:decide",
    "alert:subscribe",
}
PRIVATE_FIELDS = {
    "password",
    "password_hash",
    "token_hash",
    "access_token",
    "refresh_token",
    "reset_token",
    "jwt_secret",
    "encryption_key",
    "payload_enc",
    "fingerprint_key",
    "evidence_payload",
    "evidence_sha256",
    "assigned_astrologer_id",
    "reviewer_id",
    "approved_by",
    "ip",
    "target_id",
    "metadata",
}

# Persist only these fixed labels. Both children can log sensitive paths or values.
STARTUP_SIGNALS = {
    "windows_profile_unavailable": re.compile(
        r"uv_os_homedir|ERR_INVALID_HOME", re.IGNORECASE
    ),
    "next_dev_lock": re.compile(
        r"another instance of next\.js|another next dev|acquire.{0,60}lock|lock.{0,40}held by",
        re.IGNORECASE,
    ),
    "address_in_use": re.compile(
        r"EADDRINUSE|address already in use|WinError 10048", re.IGNORECASE
    ),
    "dependency_missing": re.compile(
        r"MODULE_NOT_FOUND|No module named|Cannot find module|Could not find the Next\.js package",
        re.IGNORECASE,
    ),
    "invalid_startup_arguments": re.compile(
        r"unknown option|no such option|invalid value for", re.IGNORECASE
    ),
    "backend_configuration": re.compile(
        r"Application refused to start|invalid environment configuration", re.IGNORECASE
    ),
    "application_startup_failed": re.compile(
        r"Application startup failed|Error loading ASGI app", re.IGNORECASE
    ),
    "access_denied": re.compile(r"\b(?:EACCES|EPERM|PermissionError)\b", re.IGNORECASE),
}


class StartupOutput:
    """Drain child output without retaining its raw text."""

    def __init__(self, pipe):
        self._lock = threading.Lock()
        self._collecting = True
        self._signals = set()
        self._thread = threading.Thread(target=self._read, args=(pipe,), daemon=True)
        self._thread.start()

    def _read(self, pipe):
        with pipe:
            for raw in iter(lambda: pipe.readline(8192), b""):
                with self._lock:
                    if self._collecting:
                        line = raw.decode("utf-8", errors="replace")
                        self._signals.update(
                            signal
                            for signal, pattern in STARTUP_SIGNALS.items()
                            if pattern.search(line)
                        )

    def finish(self, *, exited=False):
        if exited:
            self._thread.join(timeout=2)
        with self._lock:
            self._collecting = False
            return sorted(self._signals)


def hidden(prompt):
    with warnings.catch_warnings():
        warnings.simplefilter("error", getpass.GetPassWarning)
        return getpass.getpass(prompt)


def terminal_password(seed, email):
    return (
        "K17.4!" + hmac.new(seed.encode(), email.encode(), hashlib.sha256).hexdigest()
    )


def private_keys(value):
    if isinstance(value, dict):
        return (set(value) & PRIVATE_FIELDS) | set().union(
            *(private_keys(v) for v in value.values())
        )
    if isinstance(value, list):
        return set().union(*(private_keys(v) for v in value))
    return set()


class Run:
    def __init__(self, arguments):
        self.artifacts = arguments.artifacts
        self.shots = arguments.shots
        self.database = arguments.database
        self.host = arguments.host
        self.baseline = self.artifacts / "baseline-original.json"
        self.journal = self.artifacts / "verification.jsonl"
        self.fixture = {}
        self.phase = "initialise"
        self.identifier = "configuration"
        self.clients = httpx.Client(timeout=45, trust_env=False)
        self.engine = None
        self.children = []
        self.node = shutil.which("node")

    def note(self, kind, **fields):
        row = {"phase": self.phase, "kind": kind, **fields}
        with self.journal.open("a", encoding="utf-8") as file:
            file.write(json.dumps(row, sort_keys=True) + "\n")
            file.flush()
            os.fsync(file.fileno())

    def status(self, method, path, wanted, identifier, *, body=None, token=None):
        self.identifier = identifier
        headers = {"Authorization": "Bearer " + token} if token else {}
        response = self.clients.request(
            method, API + "/api/v1" + path, json=body, headers=headers
        )
        self.note("http", check=identifier, status=response.status_code)
        db.check(response.status_code == wanted, identifier)
        return response

    def read(self):
        return db.readonly(self.engine, self.database)

    def initialise(self):
        sys.path.insert(0, str(ROOT / "backend"))
        from app.db.connection import postgres_engine, postgres_url

        url = postgres_url(
            os.environ.get("DATABASE_URL", ""), os.environ.get("KUNDALI_DB_CA_FILE")
        )
        db.check(
            url.host == self.host
            and url.database == self.database
            and url.username == db.RUNTIME,
            "independently_confirmed_target",
        )
        self.identity = {
            "host": self.host,
            "database": self.database,
            "role": db.RUNTIME,
            "revision": db.REVISION,
        }
        self.engine = postgres_engine(url)
        db.check(self.node is not None, "installed_node")
        for folder in (self.artifacts, self.shots):
            db.check(
                folder.is_absolute()
                and folder.drive.upper() == "D:"
                and folder.is_dir(),
                "private_existing_d_drive_directory",
            )
        db.check(
            not self.baseline.exists() and not self.journal.exists(),
            "original_run_directory_unused",
        )

    def run_browser(self, mode, alias, locale):
        self.identifier = "browser_subprocess"
        fixture = self.fixture[alias]
        arguments = {
            "mode": mode,
            "alias": alias,
            "locale": locale,
            "shots": str(self.shots),
            "email": fixture["email"],
            "password": fixture["password"],
            "uuid": fixture["id"],
            "old_access": fixture["access_token"],
        }
        proc = subprocess.run(
            [self.node, str(ROOT / "scripts/verify_live_privacy_browser.mjs")],
            input=json.dumps(arguments).encode(),
            stdout=subprocess.PIPE,
            stderr=subprocess.DEVNULL,
            cwd=self.artifacts,
            env=self.frontend_env,
            timeout=160,
            check=False,
        )
        result = json.loads(proc.stdout)
        if proc.returncode or not result.get("ok"):
            safe_check = result.get("check")
            safe_exception = result.get("exception")
            if isinstance(safe_check, str) and re.fullmatch(r"[a-z0-9_]+", safe_check):
                self.identifier = safe_check
            self.note(
                "browser_failed",
                alias=alias,
                check=self.identifier,
                exception=safe_exception
                if isinstance(safe_exception, str)
                and re.fullmatch(r"[A-Za-z0-9_]+", safe_exception)
                else None,
                sqlstate=None,
            )
            raise db.CheckFailed(self.identifier)
        self.note("browser", alias=alias, **result["result"])

    def start_services(self):
        self.phase = "local_service_start"
        for service, port in (("backend", 8174), ("frontend", 3174)):
            self.identifier = f"{service}_port_preflight"
            try:
                with socket.socket() as sock:
                    if os.name == "nt":
                        sock.setsockopt(
                            socket.SOL_SOCKET, socket.SO_EXCLUSIVEADDRUSE, 1
                        )
                    sock.bind(("127.0.0.1", port))
            except OSError as error:
                self.note(
                    "startup_diagnostic",
                    service=service,
                    event="bind_failed",
                    port=port,
                    exception=type(error).__name__,
                    errno=error.errno,
                    winerror=getattr(error, "winerror", None),
                )
                raise
        backend_env = os.environ | {
            "CORS_ALLOWED_ORIGINS": json.dumps([FRONTEND]),
            "TRANSIT_SCHEDULER_ENABLED": "false",
            "PYTHONDONTWRITEBYTECODE": "1",
        }
        # Do not give Node or its Chromium subprocess loader credentials.
        names = {
            "PATH",
            "SYSTEMROOT",
            "WINDIR",
            "COMSPEC",
            "SYSTEMDRIVE",
            "PATHEXT",
            "TEMP",
            "TMP",
            "PLAYWRIGHT_BROWSERS_PATH",
            "NEXT_TELEMETRY_DISABLED",
            "XDG_CACHE_HOME",
            "NUMBER_OF_PROCESSORS",
        }
        self.frontend_env = {
            key: val for key, val in os.environ.items() if key.upper() in names
        }
        self.identifier = "frontend_private_windows_profile"
        # Node/libuv needs USERPROFILE on Windows, and these children must keep their caches on D:.
        profile = self.artifacts / "node-profile"
        roaming = profile / "AppData" / "Roaming"
        local = profile / "AppData" / "Local"
        for directory in (roaming, local):
            directory.mkdir(parents=True)
        self.frontend_env.update(
            {
                "USERPROFILE": str(profile),
                "APPDATA": str(roaming),
                "LOCALAPPDATA": str(local),
                "KUNDALI_API_BASE_URL": API + "/api/v1",
                "NEXT_PUBLIC_API_BASE_URL": API + "/api/v1",
                "KUNDALI_FRONTEND_ORIGIN": FRONTEND,
            }
        )
        commands = (
            (
                "backend",
                [
                    sys.executable,
                    "-B",
                    "-m",
                    "uvicorn",
                    "app.main:create_app",
                    "--factory",
                    "--host",
                    "127.0.0.1",
                    "--port",
                    "8174",
                    "--no-access-log",
                ],
                ROOT / "backend",
                backend_env,
            ),
            (
                "frontend",
                [
                    self.node,
                    "node_modules/next/dist/bin/next",
                    "dev",
                    "--hostname",
                    "127.0.0.1",
                    "--port",
                    "3174",
                ],
                ROOT / "frontend",
                self.frontend_env,
            ),
        )
        starts = {}
        for service, command, cwd, env in commands:
            self.identifier = f"{service}_subprocess_spawn"
            try:
                process = subprocess.Popen(
                    command,
                    cwd=cwd,
                    env=env,
                    stdin=subprocess.DEVNULL,
                    stdout=subprocess.PIPE,
                    stderr=subprocess.STDOUT,
                    creationflags=subprocess.CREATE_NO_WINDOW,
                )
            except OSError as error:
                self.note(
                    "startup_diagnostic",
                    service=service,
                    event="spawn_failed",
                    exception=type(error).__name__,
                    errno=error.errno,
                    winerror=getattr(error, "winerror", None),
                )
                raise
            self.children.append(process)
            starts[service] = (process, StartupOutput(process.stdout))
            self.note(
                "startup_diagnostic", service=service, event="spawned", pid=process.pid
            )

        for service, origin, path in (
            ("backend", API, "/health"),
            ("frontend", FRONTEND, "/login"),
        ):
            process, capture = starts[service]
            self.identifier = f"{service}_readiness"
            last_status = None
            last_transport = None
            # The first Next.js request compiles the login route. Leave that request
            # open during cold startup instead of repeatedly disconnecting it.
            read_timeout = 120 if service == "frontend" else 5
            deadline = time.monotonic() + (150 if service == "frontend" else 30)
            while time.monotonic() < deadline:
                exit_code = process.poll()
                if exit_code is not None:
                    signals = capture.finish(exited=True)
                    self.note(
                        "startup_diagnostic",
                        service=service,
                        event="exited",
                        pid=process.pid,
                        exit_code=exit_code,
                        signals=signals,
                        last_http_status=last_status,
                    )
                    raise db.CheckFailed(
                        f"{service}_startup_{signals[0] if signals else 'exited'}"
                    )
                try:
                    remaining = max(0.1, deadline - time.monotonic())
                    result = self.clients.get(
                        origin + path,
                        timeout=httpx.Timeout(min(read_timeout, remaining), connect=1),
                    )
                except httpx.TransportError as error:
                    last_transport = type(error).__name__
                    time.sleep(0.5)
                    continue
                last_status = result.status_code
                if last_status == 200:
                    if service == "backend":
                        db.check(
                            result.json().get("status") == "ok", "backend_health_ok"
                        )
                    elif not result.headers.get("content-type", "").startswith(
                        "text/html"
                    ):
                        raise db.CheckFailed("frontend_login_html")
                    self.note(
                        "startup_diagnostic",
                        service=service,
                        event="ready",
                        pid=process.pid,
                        status=last_status,
                        signals=capture.finish(),
                    )
                    break
                time.sleep(0.5)
            else:
                self.note(
                    "startup_diagnostic",
                    service=service,
                    event="readiness_timeout",
                    pid=process.pid,
                    last_http_status=last_status,
                    last_transport=last_transport,
                    signals=capture.finish(),
                )
                raise db.CheckFailed(self.identifier)
        print(
            "PASS dedicated FastAPI health on 8174 and Next.js login page on 3174.",
            flush=True,
        )

    def administrator_preflight(self):
        self.phase = "administrator_preflight_before_baseline"
        print(
            f"Finish administrator sign-in at {FRONTEND}/login and obtain the short-lived bearer now. "
            "Close the administrator browser tabs without signing out before submitting it. "
            "Keep those tabs closed until the run completes.",
            flush=True,
        )
        admin = hidden(
            "Existing short-lived administrator bearer for synthetic approval (hidden): "
        ).strip()
        db.check(
            re.fullmatch(r"[A-Za-z0-9_-]+\.[A-Za-z0-9_-]+\.[A-Za-z0-9_-]+", admin),
            "administrator_bearer_shape",
        )
        approver = self.status(
            "GET", "/me", 200, "administrator_live_identity", token=admin
        ).json()
        db.check(
            approver["role"] == "admin" and approver["is_active"],
            "active_administrator_confirmed",
        )
        self.approver = approver["id"]
        return admin

    def gate(self):
        self.phase = "original_read_only_baseline"
        run_code = secrets.token_hex(9)
        emails = {
            alias: f"kundali-17-4-{run_code}-{alias}@example.com" for alias in ALIASES
        }
        with self.read() as connection:
            original = db.snapshot(connection, self.identity)
            db.validate(original, self.identity)
            db.check(
                self.approver in original["rows"]["users"], "administrator_in_baseline"
            )
            db.check(
                all(
                    not db.account_by_email(connection, email)
                    for email in emails.values()
                ),
                "addresses_unused_active_and_inactive",
            )
        db.save_new(self.baseline, original)
        db.compare_baseline(self.baseline, original, self.identity, {})
        self.original = original
        self.note(
            "pass",
            check="baseline_reopened_and_comparison_loaded",
            counts={key: len(value) for key, value in original["rows"].items()},
        )
        print(
            f"PASS original baseline persisted, reopened and comparable: {self.baseline}",
            flush=True,
        )
        print("Proposed fresh inventory:", flush=True)
        for alias, email in emails.items():
            self.fixture[alias] = {"email": email}
            self.note("planned_account", alias=alias, email=email)
            print(f"  {alias} {email}", flush=True)
        print(
            "Scope includes registration, synthetic reset records, practitioner approval, profiles, charts, "
            "transit subscriptions, reviews, and permanent deletion of these three fresh accounts only.",
            flush=True,
        )
        print(
            "The approval also confirms that every hosted scheduler process is disabled for the session.",
            flush=True,
        )
        self.phase = "operator_authorisation"
        expected = "AUTHORISE 17.4 " + run_code
        db.check(
            input(f"Type {expected} to approve this exact inventory: ").strip()
            == expected,
            "operator_authorised",
        )
        seed = hidden(
            "Disposable synthetic seed (new random phrase, 20+ characters, retain until cleanup): "
        )
        db.check(len(seed) >= 20, "synthetic_seed_length")
        for fixture in self.fixture.values():
            fixture["password"] = terminal_password(seed, fixture["email"])
        del seed
        self.note("pass", check="exact_inventory_authorised")
        self.phase = "baseline_recheck_before_first_mutation"
        with self.read() as connection:
            db.compare_baseline(
                self.baseline, db.snapshot(connection, self.identity), self.identity, {}
            )

    def bind(self, alias, role):
        fixture = self.fixture[alias]
        account = self.status(
            "GET",
            "/me",
            200,
            "authenticated_fixture_identity",
            token=fixture["access_token"],
        ).json()
        with self.read() as conn:
            matches = [
                tuple(row) for row in db.account_by_email(conn, fixture["email"])
            ]
        db.check(
            matches == [(fixture["id"], role, True)]
            and account["id"] == fixture["id"]
            and account["role"] == role
            and account["email"] == fixture["email"]
            and account["is_active"],
            "fixture_uuid_role_bound",
        )

    def make_accounts(self, admin):
        self.phase = "fresh_synthetic_accounts"
        for alias, fixture in self.fixture.items():
            self.identifier = "address_still_unused"
            with self.read() as conn:
                db.check(
                    not db.account_by_email(conn, fixture["email"]), self.identifier
                )
            auth = {"email": fixture["email"], "password": fixture["password"]}
            created = self.status(
                "POST", "/auth/register", 201, "synthetic_register", body=auth
            ).json()
            db.check(
                created["email"] == fixture["email"]
                and created["role"] == "user"
                and created["id"] not in self.original["rows"]["users"]
                and created["id"]
                not in {item.get("id") for item in self.fixture.values()},
                "fresh_registration_uuid",
            )
            fixture["id"] = created["id"]
            self.note("registered", alias=alias, uuid=fixture["id"])
            self.login(alias)
            self.bind(alias, "user")
            self.status(
                "POST",
                "/auth/forgot-password",
                202,
                "synthetic_reset_requested",
                body={"email": fixture["email"]},
            )

        practitioner = self.fixture["practitioner"]
        self.status(
            "POST",
            "/astrologer/apply",
            201,
            "synthetic_application",
            token=practitioner["access_token"],
            body={
                "display_name": "Synthetic Privacy Practitioner",
                "tradition": "Synthetic Jyotish",
                "credentials": "Disposable privacy verification fixture.",
            },
        )
        self.bind("practitioner", "user")
        self.status(
            "POST",
            f"/admin/astrologers/{practitioner['id']}/approve",
            204,
            "synthetic_practitioner_approved",
            token=admin,
        )
        self.login("practitioner")
        self.bind("practitioner", "astrologer")

    def login(self, alias):
        fixture = self.fixture[alias]
        result = self.status(
            "POST",
            "/auth/login",
            200,
            "fixture_login",
            body={key: fixture[key] for key in ("email", "password")},
        ).json()
        fixture.update({key: result[key] for key in ("access_token", "refresh_token")})

    def calculate(self, profile, token):
        response = self.status(
            "POST",
            f"/profiles/{profile}/chart",
            200,
            "synthetic_snapshot",
            body={},
            token=token,
        )
        location = response.headers.get("Location", "")
        db.check(
            re.fullmatch(r"/api/v1/charts/[a-f0-9-]{36}", location),
            "snapshot_resource_location",
        )
        moon = next(
            item for item in response.json()["chart"]["facts"] if item["id"] == "f_moon"
        )
        return location.rsplit("/", 1)[1], moon["house"]

    def make_resources(self):
        self.phase = "synthetic_owned_and_shared_resources"
        practitioner = self.fixture["practitioner"]["access_token"]
        for alias in ("owner", "peer"):
            fixture = self.fixture[alias]
            token = fixture["access_token"]
            profile = self.status(
                "POST",
                "/profiles",
                201,
                "synthetic_birth_profile",
                token=token,
                body={
                    "label": "Synthetic privacy " + alias,
                    "input_calendar": "AD",
                    "entered_date": "2001-03-21",
                    "time_certainty": "exact",
                    "time_local": "09:30:00",
                    "place_name": "Synthetic privacy station",
                    "latitude": 27.7,
                    "longitude": 85.3,
                    "timezone": "Asia/Kathmandu",
                },
            ).json()["id"]
            snapshot, house = self.calculate(profile, token)
            historical = None
            if alias == "owner":
                historical = snapshot
                self.status(
                    "PATCH",
                    f"/profiles/{profile}",
                    200,
                    "synthetic_profile_revision",
                    body={"time_local": "09:42:00"},
                    token=token,
                )
                snapshot, house = self.calculate(profile, token)
                db.check(snapshot != historical, "created_two_chart_revisions")
            review = self.status(
                "POST",
                "/reviews",
                201,
                "synthetic_consented_review",
                token=token,
                body={
                    "consent_granted": True,
                    "submission_reason": "user_requested",
                    "language": "en",
                    "snapshot_id": snapshot,
                    "claim": {
                        "kind": "chart_fact",
                        "fact_id": "f_moon",
                        "target": {
                            "topic": "planet_in_house",
                            "planet": "Moon",
                            "house": house,
                        },
                        "certainty": "exact",
                    },
                },
            ).json()["review_id"]
            claim = self.status(
                "POST",
                f"/review/{review}/claim",
                200,
                "synthetic_review_claimed",
                token=practitioner,
            ).json()
            subscription = self.status(
                "POST",
                "/alerts/subscribe",
                201,
                "synthetic_subscription",
                token=token,
                body={"opt_in": True, "bodies": ["moon"], "snapshot_id": snapshot},
            ).json()["id"]
            if alias == "owner":
                self.status(
                    "POST",
                    f"/review/{review}/decide",
                    200,
                    "synthetic_structured_decision",
                    token=practitioner,
                    body={
                        "decision": "correction_requested",
                        "expected_evidence_sha256": claim["evidence_sha256"],
                        "reason_code": "conditional_framing_needed",
                        "reviewer_note": "Synthetic note about traditional whole-sign context.",
                        "proposed_text": "In traditional Jyotish, this placement invites calm reflection.",
                    },
                )
            fixture.update(
                profile=profile,
                snapshot=snapshot,
                historical=historical,
                review=review,
                subscription=subscription,
            )
            self.note(
                "fixture_resources",
                alias=alias,
                profile=profile,
                snapshot=snapshot,
                historical=historical,
                review=review,
                subscription=subscription,
            )

    def validate_export(self, alias):
        from app.api.schemas.privacy import AccountExportV1

        fixture = self.fixture[alias]
        response = self.status(
            "GET", "/me/export", 200, "authorised_export", token=fixture["access_token"]
        )
        db.check(
            "attachment" in response.headers.get("content-disposition", "")
            and "kundali-account-export.json"
            in response.headers.get("content-disposition", "")
            and "no-store" in response.headers.get("cache-control", "")
            and response.headers.get("content-type", "").startswith("application/json"),
            "api_attachment_headers",
        )
        raw = response.json()
        data = AccountExportV1.model_validate(raw)
        # Detect forbidden keys anywhere in the raw transport, including fields the model would ignore.
        # Chart metadata is public provenance, so only audit entries are tested for the bare metadata key.
        protected = private_keys(
            {k: v for k, v in raw.items() if k != "chart_snapshots"}
        )
        protected |= private_keys(raw.get("chart_snapshots", [])) - {"metadata"}
        db.check(
            raw.get("schema_version") == 1 and not protected,
            "export_version_and_private_field_exclusion",
        )
        db.check(
            str(data.account.id) == fixture["id"]
            and data.account.email == fixture["email"],
            "export_owner_identity",
        )
        for foreign_alias, foreign in self.fixture.items():
            if alias != foreign_alias:
                db.check(
                    all(foreign[key] not in response.text for key in ("id", "email")),
                    "foreign_identity_excluded",
                )
        if alias == "practitioner":
            db.check(
                data.astrologer_application is not None
                and data.astrologer_application.status == "approved"
                and len(data.authored_review_decisions) == 1
                and not data.birth_profiles,
                "practitioner_export_coverage",
            )
        else:
            db.check(
                len(data.birth_profiles) == 1
                and str(data.birth_profiles[0].id) == fixture["profile"]
                and data.birth_profiles[0].time_certainty == "exact"
                and data.birth_profiles[0].label == "Synthetic privacy " + alias,
                "readable_owned_birth_profile",
            )
            expected_snapshots = {fixture["snapshot"]: True}
            if fixture["historical"]:
                expected_snapshots[fixture["historical"]] = False
            db.check(
                {
                    str(row.snapshot_id): row.is_current_profile_revision
                    for row in data.chart_snapshots
                }
                == expected_snapshots,
                "owned_chart_revisions",
            )
            db.check(
                [str(row.review_id) for row in data.submitted_reviews]
                == [fixture["review"]]
                and (data.submitted_reviews[0].decision is not None)
                == (alias == "owner"),
                "owned_review_export",
            )
            db.check(
                [str(row.id) for row in data.transit_subscriptions]
                == [fixture["subscription"]]
                and not data.transit_notifications,
                "owned_transit_prefs_inbox_empty",
            )
            db.check(
                "auth:register" in {row.action for row in data.activity}
                and all(
                    set(item) == {"action", "created_at"} for item in raw["activity"]
                ),
                "bounded_activity_history",
            )
        self.note(
            "pass",
            check="export_fixture_coverage",
            alias=alias,
            sha256=hashlib.sha256(response.content).hexdigest(),
        )

    def erasure_record(self, alias):
        fixture = self.fixture[alias]
        self.login(alias)  # Fresh bearer for the non-erasing and post-erasure probes.
        self.bind(alias, "astrologer" if alias == "practitioner" else "user")
        if alias == "owner":
            self.status(
                "DELETE",
                "/me",
                422,
                "explicit_confirm_false_rejected",
                body={"password": fixture["password"], "confirm": False},
                token=fixture["access_token"],
            )
            self.bind(alias, "user")
        with self.read() as connection:
            owned = db.owned(connection, fixture["id"])
        db.check(
            owned["refresh_tokens"] and owned["password_reset_tokens"],
            "auth_artifacts_before_erasure",
        )
        db.check(
            bool(owned["astrologer_profiles"]) == (alias == "practitioner"),
            "application_before_erasure",
        )
        self.note(
            "owned_before_erasure",
            alias=alias,
            counts={key: len(value) for key, value in owned.items()},
        )
        self.note("erasure_dispatched_once", alias=alias, uuid=fixture["id"])
        self.run_browser("erase", alias, "ne" if alias == "practitioner" else "en")
        with self.read() as conn:
            db.assert_erased(conn, fixture["id"], owned)
            db.check(
                not db.account_by_email(conn, fixture["email"]), "deleted_email_absent"
            )
        self.note("pass", check="independent_committed_live_cascade", alias=alias)
        self.status(
            "GET", "/me", 401, "old_access_rejected", token=fixture["access_token"]
        )
        self.status(
            "POST",
            "/auth/refresh",
            401,
            "old_refresh_rejected",
            body={"refresh_token": fixture["refresh_token"]},
        )
        self.status(
            "POST",
            "/auth/login",
            401,
            "deleted_identity_login_rejected",
            body={key: fixture[key] for key in ("email", "password")},
        )
        if fixture.get("profile"):
            for key, resource in (
                ("profile", "profiles"),
                ("snapshot", "charts"),
                ("historical", "charts"),
                ("review", "reviews"),
            ):
                if fixture.get(key):
                    self.status(
                        "GET",
                        f"/{resource}/{fixture[key]}",
                        401,
                        "erased_old_resource_old_bearer",
                        token=fixture["access_token"],
                    )

    def confirm_review(self, connection, alias, *, erased, original):
        fixture = self.fixture[alias]
        state = db.review_state(connection, fixture["review"])
        if erased:
            db.check(
                state["submitter_id"] is None
                and state["snapshot_id"] is None
                and state["assigned_astrologer_id"] is None
                and not state["evidence"]
                and state["purged"]
                and state["evidence_sha256"] == db.SENTINEL,
                "erased_submitter_evidence_and_sentinel",
            )
        else:
            db.check(
                state["submitter_id"] == fixture["id"]
                and state["snapshot_id"] == fixture["snapshot"]
                and state["evidence"]
                and not state["purged"]
                and state["assigned_astrologer_id"] is None
                and state["evidence_sha256"] == original["evidence_sha256"],
                "surviving_submitter_evidence_preserved",
            )
        if alias == "owner":
            db.check(
                state["decision"] == state["status"] == "correction_requested"
                and state["reason_code"] == "conditional_framing_needed"
                and state["reviewer_id"] is None
                and not state["note"]
                and not state["proposed"]
                and state["redacted"]
                and state["decision_digest"] == state["evidence_sha256"],
                "structured_outcome_and_redaction",
            )
        else:
            db.check(
                state["status"] == ("cancelled" if erased else "submitted")
                and state["decision_id"] is None,
                "open_assignment_released_or_erased_review_cancelled",
            )
        return state

    def execute(self):
        self.initialise()
        self.start_services()
        admin = self.administrator_preflight()
        self.gate()
        self.make_accounts(admin)
        del admin
        self.make_resources()
        self.phase = "export_and_isolation"
        self.status("GET", "/me/export", 401, "anonymous_export_rejected")
        for alias in ALIASES:
            self.validate_export(alias)
        self.run_browser("export", "owner", "en")
        for key, resource in (
            ("profile", "profiles"),
            ("snapshot", "charts"),
            ("review", "reviews"),
        ):
            self.status(
                "GET",
                f"/{resource}/{self.fixture['owner'][key]}",
                404,
                "peer_cannot_read_owner_resource",
                token=self.fixture["peer"]["access_token"],
            )
        self.phase = "pre_erasure_reconciliation"
        with self.read() as conn:
            original_audits = set(self.original["rows"]["audit_logs"])
            audit = db.audit_delta(conn, original_audits)
            account_ids = {item["id"] for item in self.fixture.values()}
            owner_review = db.review_state(conn, self.fixture["owner"]["review"])
            peer_review = db.review_state(conn, self.fixture["peer"]["review"])
            db.check(
                owner_review["reviewer_id"] == self.fixture["practitioner"]["id"]
                and owner_review["note"]
                and owner_review["proposed"]
                and owner_review["evidence"],
                "decision_payload_existed_before_erasure",
            )
            db.check(
                peer_review["assigned_astrologer_id"]
                == self.fixture["practitioner"]["id"]
                and peer_review["status"] == "assigned",
                "open_assignment_existed",
            )
            db.check(
                audit
                and all(
                    row["action"] in ALLOWED_AUDIT
                    and (
                        row["actor_id"] in account_ids
                        or (
                            row["action"] == "astrologer:approve"
                            and row["actor_id"] == self.approver
                            and row["target_id"] == self.fixture["practitioner"]["id"]
                        )
                    )
                    for row in audit.values()
                ),
                "only_attributed_fixture_audit_deltas",
            )
        for alias in ("practitioner", "owner", "peer"):
            self.phase = "erase_" + alias
            self.erasure_record(alias)
            with self.read() as conn:
                self.confirm_review(
                    conn, "owner", erased=alias != "practitioner", original=owner_review
                )
                self.confirm_review(
                    conn, "peer", erased=alias == "peer", original=peer_review
                )
            self.note("pass", check="shared_review_stage_verified", alias=alias)
            if alias == "owner":
                for key, resource in (
                    ("profile", "profiles"),
                    ("snapshot", "charts"),
                    ("historical", "charts"),
                    ("review", "reviews"),
                ):
                    self.status(
                        "GET",
                        f"/{resource}/{self.fixture['owner'][key]}",
                        404,
                        "post_delete_peer_resource_rejected",
                        token=self.fixture["peer"]["access_token"],
                    )

        self.phase = "final_independent_preservation"
        with self.read() as conn:
            final = db.snapshot(conn, self.identity)
            audit_after = db.audit_delta(conn, original_audits)
            erasures = audit_after.keys() - audit.keys()
            db.check(
                len(erasures) == 3
                and all(
                    audit_after[key]["action"] == "privacy:account_erased"
                    and audit_after[key]["actor_id"] is None
                    and audit_after[key]["target_id"] is None
                    and audit_after[key]["ip_removed"]
                    and audit_after[key]["metadata_removed"]
                    for key in erasures
                ),
                "three_unlinked_erasure_events",
            )
            for key, prior in audit.items():
                current = audit_after.get(key)
                db.check(
                    current
                    and current["action"] == prior["action"]
                    and current["actor_id"]
                    == (None if prior["actor_id"] in account_ids else prior["actor_id"])
                    and current["target_id"] is None
                    and current["ip_removed"]
                    and current["metadata_removed"],
                    "synthetic_audit_minimised",
                )
            db.check(
                all(
                    not db.account_by_email(conn, item["email"])
                    for item in self.fixture.values()
                ),
                "all_exact_fixture_emails_absent",
            )
        expected = {
            "audit_logs": set(audit_after),
            "review_items": {
                self.fixture[alias]["review"] for alias in ("owner", "peer")
            },
            "review_decisions": {owner_review["decision_id"]},
        }
        db.save_new(self.artifacts / "final-observed.json", final)
        delta = db.compare_baseline(self.baseline, final, self.identity, expected)
        self.note(
            "pass",
            check="exact_original_preservation_and_expected_deltas",
            counts_delta=delta,
            sources=2,
            passages=9,
            active_approvals=9,
        )
        self.note("complete", checks="live_browser_api_database")
        print(
            "PASS live API/browser privacy, independent erasure, and exact original preservation.",
            flush=True,
        )

    def close(self):
        for child in reversed(self.children):
            if child.poll() is None:
                subprocess.run(
                    ["taskkill", "/PID", str(child.pid), "/T", "/F"],
                    stdout=subprocess.DEVNULL,
                    stderr=subprocess.DEVNULL,
                    timeout=15,
                    check=False,
                    creationflags=subprocess.CREATE_NO_WINDOW,
                )
                child.wait(timeout=15)
        self.clients.close()
        if self.engine is not None:
            self.engine.dispose()


def self_test_administrator_order(folder, initial, late_change, expected_failure):
    class FirstSyntheticMutationReached(Exception):
        pass

    path = folder / (late_change or "stable")
    path.mkdir()
    identity = initial["identity"]
    run = Run(
        SimpleNamespace(
            artifacts=path,
            shots=path,
            **{field: identity[field] for field in ("database", "host")},
        )
    )
    run.identity = identity
    observed = deepcopy(initial)
    events = []

    def verify_bearer(method, resource, wanted, identifier, *, token):
        assert (method, resource, wanted, identifier) == (
            "GET",
            "/me",
            200,
            "administrator_live_identity",
        )
        assert token == "fixture.preissued.bearer"
        events.append("administrator_verified")
        observed["rows"]["refresh_tokens"]["admin-session"] = "c" * 64
        return httpx.Response(
            200, json={"role": "admin", "is_active": True, "id": "fixture-id"}
        )

    def snapshot(_connection, _identity):
        events.append("snapshot")
        return deepcopy(observed)

    def authorise(_prompt):
        events.append("authorised")
        if late_change == "added":
            observed["rows"]["refresh_tokens"]["late-session"] = "d" * 64
        elif late_change == "rotated":
            observed["rows"]["refresh_tokens"]["admin-session"] = "e" * 64
            observed["rows"]["refresh_tokens"]["replacement-session"] = "f" * 64
        return "AUTHORISE 17.4 " + "7" * 18

    def stop_before_creation(token):
        assert token == "fixture.preissued.bearer"
        events.append("first_synthetic_mutation")
        raise FirstSyntheticMutationReached

    try:
        with (
            patch.object(run, "initialise"),
            patch.object(run, "start_services"),
            patch.object(run, "status", side_effect=verify_bearer),
            patch.object(run, "read", side_effect=nullcontext),
            patch.object(run, "make_accounts", side_effect=stop_before_creation),
            patch.object(db, "snapshot", side_effect=snapshot),
            patch.object(db, "account_by_email", return_value=[]),
            patch.object(secrets, "token_hex", return_value="7" * 18),
            patch(
                f"{__name__}.hidden",
                side_effect=[
                    "fixture.preissued.bearer",
                    "disposable fixture seed phrase",
                ],
            ),
            patch("builtins.input", side_effect=authorise),
            patch("builtins.print"),
        ):
            try:
                run.execute()
            except FirstSyntheticMutationReached:
                assert expected_failure is None
            except db.CheckFailed as error:
                assert str(error) == expected_failure
            else:
                raise AssertionError("Verification did not hit the expected gate")
        assert events == [
            "administrator_verified",
            "snapshot",
            "authorised",
            "snapshot",
        ] + (["first_synthetic_mutation"] if expected_failure is None else [])
        saved = json.loads(run.baseline.read_text(encoding="utf-8"))
        assert saved["rows"]["refresh_tokens"] == {"admin-session": "c" * 64}
    finally:
        run.close()


def self_test():
    identity = {
        "host": "fixture",
        "database": "fixture",
        "role": db.RUNTIME,
        "revision": db.REVISION,
    }
    digest = "a" * 64
    passages = [
        [f"citation-{i}", "source-a", 1, "en", digest, digest] for i in range(9)
    ]
    state = {
        "format": 1,
        "identity": identity,
        "rows": {table: {} for table in db.ROW_KEYS},
        "sources": [
            [name, 1, digest, digest, digest] for name in ("source-a", "source-b")
        ],
        "passages": passages,
        "approvals": [row[:5] for row in passages],
        "checkpoint": [[1, None, None, None]],
    }
    state["rows"]["transit_scheduler_progress"]["1"] = digest
    state["rows"]["users"]["fixture-id"] = digest
    with tempfile.TemporaryDirectory(prefix="privacy-self-test-") as temp:
        self_test_administrator_order(Path(temp), state, None, None)
        self_test_administrator_order(
            Path(temp), state, "added", "reconciled_refresh_tokens"
        )
        self_test_administrator_order(
            Path(temp), state, "rotated", "preserved_refresh_tokens"
        )
        file = Path(temp) / "baseline.json"
        db.save_new(file, state)
        assert not any(db.compare_baseline(file, state, identity, {}).values())
        try:
            db.save_new(file, {})
        except FileExistsError:
            pass
        else:
            raise AssertionError("baseline overwrite allowed")
        state["rows"]["audit_logs"]["new"] = digest
        assert (
            db.compare_baseline(file, state, identity, {"audit_logs": {"new"}})[
                "audit_logs"
            ]
            == 1
        )
        for expected, identifier in (
            ({}, "reconciled_audit_logs"),
            ({"audit_logs": {"new"}}, "preserved_users"),
        ):
            if expected:
                state["rows"]["users"]["fixture-id"] = "b" * 64
            try:
                db.compare_baseline(file, state, identity, expected)
            except db.CheckFailed as exc:
                assert db.diagnostic(exc, "self_test")["check"] == identifier
            else:
                raise AssertionError("preservation error went undetected")
    error = type("SyntheticDBError", (Exception,), {"sqlstate": "42501"})(
        "do not disclose fixture secret"
    )
    result = db.diagnostic(error, "read_only", "source_hash")
    assert result == {
        "phase": "read_only",
        "check": "source_hash",
        "exception": "SyntheticDBError",
        "sqlstate": "42501",
    }
    assert private_keys([{"evidence_payload": "secret"}]) == {"evidence_payload"}
    assert terminal_password("seed", "a@example.com") != terminal_password(
        "seed", "b@example.com"
    )
    print(
        "Administrator-first baseline, late token insertion and rotation guards, "
        "immutable file, fixture scoping and sanitized failure checks passed."
    )


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--self-test", action="store_true")
    parser.add_argument("--artifacts", type=Path)
    parser.add_argument("--shots", type=Path)
    parser.add_argument("--host")
    parser.add_argument("--database")
    args = parser.parse_args()
    if args.self_test:
        self_test()
        return 0
    if (
        not all((args.artifacts, args.shots, args.host, args.database))
        or not sys.stdin.isatty()
    ):
        parser.error(
            "live execution requires operator console, private directories and independently confirmed target"
        )
    run = Run(args)
    code = 0
    try:
        run.execute()
    except (Exception, KeyboardInterrupt) as error:  # noqa: BLE001 - console boundary suppresses private exception text
        info = db.diagnostic(error, run.phase, run.identifier)
        print(json.dumps(info), flush=True)
        if run.journal.exists():
            run.note(
                "failed",
                **{key: value for key, value in info.items() if key != "phase"},
            )
        code = 1
    finally:
        try:
            run.close()
        except Exception as error:  # noqa: BLE001 - same sanitisation for subprocess shutdown
            print(
                json.dumps(db.diagnostic(error, "local_service_shutdown")), flush=True
            )
            code = 1
        print(f"Private evidence directory: {run.artifacts}", flush=True)
        print(f"Screenshot directory: {run.shots}", flush=True)
    return code


if __name__ == "__main__":
    raise SystemExit(main())
