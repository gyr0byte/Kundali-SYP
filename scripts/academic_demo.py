"""Run the provisioned local-only academic demonstration until stopped."""

import argparse
import json
import os
import secrets
import socket
import subprocess
import sys
import time
from pathlib import Path
from urllib.error import URLError
from urllib.request import ProxyHandler, build_opener

from academic_demo_processes import AppJob, demo_lock
from sqlalchemy import URL

REPO = Path(__file__).resolve().parents[1]
HOME = Path("D:/DevCache/Kundali/academic-demo-0020")
DATA = HOME / "cluster"
PG = Path("D:/PostgreSQL/bin")
REPORTS = HOME.with_name("readiness-c8d8ede")
AI_REPORTS = HOME.with_name("tier1-qualification") / "ai-quality"
OPERATIONAL_AI_REPORTS = HOME.with_name("operational-quality") / "ai-quality"
ASSISTANT_AI_REPORTS = HOME.with_name("assistant-quality-improvement") / "candidate"
HOSTED_AI_REPORTS = HOME.with_name("hosted-assistant") / "coverage-readiness-regression"
HOST = "127.0.0.1"
WEB_PORT, API_PORT = 3196, 8421
DATABASE = "kundali_tier1_integrated_demo"
NO_WINDOW = subprocess.CREATE_NO_WINDOW
DIRECT_HTTP = build_opener(ProxyHandler({}))


def start(args, cwd, env, log):
    with (HOME / log).open("ab") as output:
        return subprocess.Popen(
            args,
            cwd=cwd,
            env=env,
            stdin=subprocess.DEVNULL,
            stdout=output,
            stderr=subprocess.STDOUT,
            creationflags=NO_WINDOW,
        )


def wait_until(process, ready, seconds, label):
    deadline = time.monotonic() + seconds
    while time.monotonic() < deadline and process.poll() is None:
        if (HOME / "stop.request").is_file():
            raise InterruptedError
        if ready():
            return
        time.sleep(0.25)
    raise RuntimeError(f"{label} did not become ready. Inspect the dedicated D: log.")


def read_identity():
    pid_file = DATA / "postmaster.pid"
    try:
        return pid_file.read_text().splitlines()
    except FileNotFoundError:
        return []


def postgres_ready(process, port, stale=None):
    lines = read_identity()
    # A crashed server can leave "ready" until its successor replaces the file.
    if lines == stale:
        return False
    if len(lines) < 8 or lines[7].strip() != "ready":
        return False
    if (
        int(lines[0]) != process.pid
        or Path(lines[1]).resolve() != DATA
        or (int(lines[3]) != port or lines[5] != HOST)
    ):
        raise RuntimeError(
            "PostgreSQL listener identity did not match the dedicated cluster."
        )
    return True


def http_ready(url, timeout):
    try:
        with DIRECT_HTTP.open(url, timeout=timeout) as result:
            return result.status == 200
    except (OSError, URLError):
        return False


def listening(port):
    with socket.socket() as probe:
        probe.settimeout(0.2)
        return probe.connect_ex((HOST, port)) == 0


def postgres_args(port):
    return [str(PG / "postgres.exe"), "-D", str(DATA), "-h", HOST, "-p", str(port)]


def stop_postgres(port, owned=None, stale=None, *, check_only=False):
    if owned is not None:
        # Stop can arrive while PostgreSQL is still creating its identity file.
        deadline = time.monotonic() + 12
        while owned.poll() is None and time.monotonic() < deadline:
            lines = read_identity()
            if lines != stale and len(lines) >= 6:
                break
            time.sleep(0.2)
        if owned.poll() is not None:
            return
    lines = read_identity()
    if not lines and owned is None and not (DATA / "postmaster.pid").exists():
        return
    if (
        len(lines) < 6
        or Path(lines[1]).resolve() != DATA
        or int(lines[3]) != port
        or lines[5] != HOST
    ):
        raise RuntimeError("PostgreSQL PID file does not identify this demo cluster.")
    pid = int(lines[0])
    if pid <= 0 or (owned is not None and (pid != owned.pid or lines == stale)):
        raise RuntimeError("Invalid PostgreSQL process identity.")
    identity = process_identity(pid)
    if identity is None:
        return lines  # Only PostgreSQL itself may replace this verified stale file.
    if check_only:
        raise RuntimeError(
            "A process still holds the demo cluster PID. Check the supervisor "
            "and use the matching Stop command before restarting."
        )
    expected = subprocess.list2cmdline(postgres_args(port))
    if (
        not identity.get("ExecutablePath")
        or Path(identity["ExecutablePath"]).resolve() != PG / "postgres.exe"
        or identity.get("CommandLine") != expected
        or read_identity() != lines
        or (owned is not None and owned.poll() is not None)
    ):
        raise RuntimeError(
            "Refusing to stop a process outside the dedicated PostgreSQL cluster."
        )
    subprocess.run(
        [PG / "pg_ctl.exe", "-D", DATA, "-m", "fast", "-w", "-t", "40", "stop"],
        check=True,
        timeout=45,
        creationflags=NO_WINDOW,
        capture_output=True,
    )


def process_identity(pid):
    found = subprocess.run(
        [
            "powershell.exe",
            "-NoProfile",
            "-NonInteractive",
            "-Command",
            (
                "$ErrorActionPreference='Stop'; "
                f"Get-CimInstance Win32_Process -Filter 'ProcessId={pid}' "
                "| Select-Object ExecutablePath,CommandLine | ConvertTo-Json -Compress"
            ),
        ],
        text=True,
        capture_output=True,
        check=False,
        timeout=12,
        creationflags=NO_WINDOW,
    )
    if found.returncode:
        raise RuntimeError(
            "Windows CIM identity lookup failed. "
            "Run the demo in a Windows session with Win32_Process access."
        )
    return json.loads(found.stdout) if found.stdout.strip() else None


def confirm_closed():
    deadline = time.monotonic() + 12
    while time.monotonic() < deadline and any(
        listening(port) for port in (WEB_PORT, API_PORT)
    ):
        time.sleep(0.25)
    if any(listening(port) for port in (WEB_PORT, API_PORT)):
        raise RuntimeError(
            "An application port is still occupied. Unowned processes were left alone."
        )


def stop(port):
    deadline = time.monotonic() + 100
    while time.monotonic() < deadline:
        with demo_lock(HOME / "running.lock") as acquired:
            if acquired:
                stop_postgres(port)
                confirm_closed()
                if listening(port):
                    raise RuntimeError("The database port is still occupied.")
                print(
                    "Demo stopped. Application and database ports are closed.",
                    flush=True,
                )
                return
            (HOME / "stop.request").touch()
        time.sleep(0.4)
    raise RuntimeError("Demo shutdown timed out. Check the dedicated logs.")


def verify_paths(port):
    if type(port) is not int or not 1024 <= port <= 65535:
        raise ValueError("Invalid dedicated PostgreSQL port.")
    if (
        HOME.resolve() != HOME
        or DATA.resolve() != DATA
        or (HOME / "provisioned").read_text().strip() != DATABASE
    ):
        raise ValueError("Invalid dedicated cluster path or marker.")


def check_ports(port):
    if port in (WEB_PORT, API_PORT):
        raise ValueError("Overlapping demo ports.")
    for service_port in (WEB_PORT, API_PORT, port):
        with socket.socket() as probe:
            probe.setsockopt(socket.SOL_SOCKET, socket.SO_EXCLUSIVEADDRUSE, 1)
            try:
                probe.bind((HOST, service_port))
            except OSError as error:
                raise RuntimeError(
                    f"Cannot reserve {HOST}:{service_port}. Check for a port conflict."
                ) from error


def quality_directories(home: Path) -> tuple[Path, Path]:
    if home.name == "academic-demo-v21u":
        # Never substitute historical experiment reports for missing prototype evidence.
        return home / "quality" / "calculation", home / "quality" / "ai"
    candidates = (
        HOSTED_AI_REPORTS,
        ASSISTANT_AI_REPORTS,
        OPERATIONAL_AI_REPORTS,
        AI_REPORTS,
    )
    return REPORTS / "calculation", next(
        (folder for folder in candidates if (folder / "ai-quality-v1.json").is_file()),
        REPORTS / "ai",
    )


def run(private, port, legacy, unified=False, mock_selector=False, mock_composer=False):
    # Starting a second supervisor must never stop an existing service.
    if not process_identity(os.getpid()):
        raise RuntimeError("Windows could not identify the demo supervisor.")
    check_ports(port)
    stale = stop_postgres(port, check_only=True)

    def dsn(role, password):
        return URL.create(
            "postgresql+psycopg",
            username=role,
            password=password,
            host=HOST,
            port=port,
            database=DATABASE,
        ).render_as_string(hide_password=False)

    # Inherit only Windows process plumbing. The application and browser never inherit
    # hosted secrets, provider settings, libpq overrides or the owner credential.
    env = {
        key: value
        for key, value in os.environ.items()
        if key.upper()
        in {
            "PATH",
            "SYSTEMROOT",
            "WINDIR",
            "SYSTEMDRIVE",
            "COMSPEC",
            "PATHEXT",
            "NUMBER_OF_PROCESSORS",
            "USERPROFILE",
            "LOCALAPPDATA",
            "APPDATA",
        }
    }
    env.update(TMP=str(HOME), TEMP=str(HOME), PYTHONDONTWRITEBYTECODE="1")
    backend = REPO / "backend"
    frontend = REPO / "frontend"
    if (backend / ".env").exists() or any(frontend.glob(".env*")):
        raise RuntimeError("Unexpected dotenv files in the demo service directories.")
    web_origin, api_origin = f"http://{HOST}:{WEB_PORT}", f"http://{HOST}:{API_PORT}"
    calculation_reports, ai_reports = quality_directories(HOME)
    api_env = dict(
        env,
        ENVIRONMENT="dev",
        DATABASE_URL=dsn("kundali_dev_app", private["runtime"]),
        KUNDALI_EDITORIAL_DATABASE_URL=dsn(
            "kundali_dev_editorial", private["editorial"]
        ),
        KUNDALI_DB_CA_FILE=str(HOME / "ca.crt"),
        JWT_SECRET=private["jwt"],
        ENCRYPTION_KEY=private["fernet"],
        CORS_ALLOWED_ORIGINS=json.dumps([web_origin]),
        KUNDALI_FRONTEND_ORIGIN=web_origin,
        MILAN_ACADEMIC_DEMO_ENABLED="true",
        PANCHANG_ACADEMIC_DEMO_ENABLED="true",
        MAIL_PROVIDER="disabled",
        TRANSIT_EMAIL_ENABLED="false",
        TRANSIT_SCHEDULER_ENABLED="false",
        CALCULATION_QUALITY_REPORT_DIR=str(calculation_reports),
        AI_QUALITY_REPORT_DIR=str(ai_reports),
    )
    frontend_env = dict(
        env,
        NEXT_TELEMETRY_DISABLED="1",
        KUNDALI_FRONTEND_ORIGIN=web_origin,
        KUNDALI_API_BASE_URL=f"{api_origin}/api/v1",
        NEXT_PUBLIC_API_BASE_URL=f"{api_origin}/api/v1",
    )
    if unified and WEB_PORT == 3201:
        api_env.update(
            ASSISTANT_PROTOTYPE_ENABLED="true", JWT_SECRET=secrets.token_urlsafe(48)
        )
        frontend_env["NEXT_PUBLIC_ASSISTANT_PROTOTYPE_ENABLED"] = "true"
    api_env["ASSISTANT_MOCK_COMPOSITION_ENABLED"] = str(mock_composer).lower()
    if mock_selector:
        api_env["ASSISTANT_SEMANTIC_FALLBACK_ENABLED"] = "true"
    if not legacy:
        oid = private["oid"]
        if type(oid) is not int or oid <= 0:
            raise ValueError("Invalid dedicated database identity.")
        api_env.update(
            TIER1_ACADEMIC_DEMO_DATABASE=f"{DATABASE}:{oid}",
            REVIEW_AGREEMENT_ENABLED="true",
        )
        frontend_env.update(
            NEXT_PUBLIC_REVIEW_AGREEMENT_ENABLED="true",
            KUNDALI_INTEGRATED_NEXT="true",
        )
        if not unified:
            api_env.update(
                QUALITY_TELEMETRY_ENABLED="true",
                QUALITY_SYNTHETIC_DATA="true",
                HOSTED_ASSISTANT_DEMO_ENABLED="true",
            )
            frontend_env["NEXT_PUBLIC_QUALITY_TELEMETRY_ENABLED"] = "true"
    hosted_enabled = not unified and (
        not legacy or os.environ.get("HOSTED_ASSISTANT_DEMO_ENABLED") == "true"
    )
    if hosted_enabled:
        frontend_env["NEXT_PUBLIC_HOSTED_ASSISTANT_DEMO_ENABLED"] = "true"

    postgres = api = web = None
    job = AppJob()
    try:
        postgres = start(
            postgres_args(port),
            HOME,
            env,
            "postgres.log",
        )
        wait_until(
            postgres, lambda: postgres_ready(postgres, port, stale), 40, "PostgreSQL"
        )
        ready = subprocess.run(
            [sys.executable, "-B", REPO / "scripts/check_db.py"],
            cwd=backend,
            env=api_env,
            check=True,
            timeout=15,
            capture_output=True,
            text=True,
        )
        if not legacy and "0020_quality_observations" not in ready.stdout:
            raise RuntimeError("Integrated demo requires migration 0020.")
        print("Database readiness checks passed.", flush=True)
        if legacy and hosted_enabled:
            for name in (
                "HOSTED_ASSISTANT_DEMO_ENABLED",
                "HOSTED_ASSISTANT_STUDY_SHA256",
                "HOSTED_ASSISTANT_STUDY_AUTHORIZED",
                "HOSTED_ASSISTANT_FIXTURE_SHA256",
                "HOSTED_ASSISTANT_FREE_TIER_CALLS",
                "HOSTED_ASSISTANT_MODEL_ORDER",
                "HOSTED_ASSISTANT_GROQ_ZDR_CONFIRMED",
                "HOSTED_ASSISTANT_GEMINI_UNPAID_TERMS_ACCEPTED",
                "GROQ_API_KEY",
                "GEMINI_API_KEY",
            ):
                if name in os.environ:
                    api_env[name] = os.environ.pop(name)
        api = job.launch(
            __file__,
            [
                sys.executable,
                "-B",
                "-m",
                "uvicorn",
                "tests.v21t2:mock_app" if mock_selector else "app.main:create_app",
                "--factory",
                "--host",
                HOST,
                "--port",
                str(API_PORT),
                "--no-proxy-headers",
                "--no-access-log",
            ],
            backend,
            api_env,
            HOME / "api.log",
        )
        web = job.launch(
            __file__,
            [
                "node.exe",
                frontend / "node_modules/next/dist/bin/next",
                "dev",
                "--hostname",
                HOST,
                "--port",
                str(WEB_PORT),
            ],
            frontend,
            frontend_env,
            HOME / "frontend.log",
        )
        wait_until(api, lambda: http_ready(f"{api_origin}/health", 3), 45, "FastAPI")
        wait_until(web, lambda: listening(WEB_PORT), 90, "Next.js listener")
        print(
            "Next.js is listening. Waiting for the login page to compile.", flush=True
        )
        wait_until(
            web, lambda: http_ready(f"{web_origin}/login", 65), 180, "Next.js login"
        )
        label = "Legacy" if legacy else "Integrated synthetic"
        suffix = " -Legacy" if legacy else ""
        if unified:
            label, suffix = "Unified academic", " -Unified"
        if WEB_PORT == 3201:
            label, suffix = "Assistant prototype", " -Prototype"
        if HOME.name == "academic-demo-v21t2":
            label = "Semantic mock" if mock_selector else "Semantic baseline"
            suffix = " -Semantic"
        if HOME.name == "academic-demo-v21t1":
            label, suffix = "Conversation", " -Conversation"
        print(
            f"{label} demo ready at {web_origin}/login. "
            f"Use Ctrl+C or .\\scripts\\academic-demo.ps1 Stop{suffix}.",
            flush=True,
        )
        while not (HOME / "stop.request").exists():
            if any(process.poll() is not None for process in (postgres, api, web)):
                raise RuntimeError("A demo service exited. Inspect the logs on D:.")
            time.sleep(0.5)
    except (KeyboardInterrupt, InterruptedError):
        pass
    finally:
        try:
            job.close()
            for process in (web, api):
                if process is not None:
                    process.wait(timeout=10)
            confirm_closed()
        finally:
            if postgres is not None and postgres.poll() is None:
                stop_postgres(port, postgres, stale)
                postgres.wait(timeout=10)
        print("Demo services stopped. Synthetic database retained on D:.", flush=True)


def main():
    global HOME, DATA, WEB_PORT, API_PORT, DATABASE
    parser = argparse.ArgumentParser()
    profile = parser.add_mutually_exclusive_group()
    profile.add_argument("--legacy", action="store_true")
    profile.add_argument("--unified", action="store_true")
    profile.add_argument("--prototype", action="store_true")
    profile.add_argument("--conversation", action="store_true")
    profile.add_argument("--semantic", action="store_true")
    parser.add_argument("--mock-selector", action="store_true")
    parser.add_argument("--mock-composer", action="store_true")
    parser.add_argument("--stop", type=int, metavar="DB_PORT")
    args = parser.parse_args()
    if args.mock_composer and (not args.prototype or args.stop is not None):
        parser.error("Use mock composition only at prototype startup")
    if args.mock_selector and not args.semantic:
        parser.error("Only the semantic demo supports a mock")
    prototype = args.prototype or args.conversation or args.semantic
    if prototype:
        folder = "academic-demo-v21t1" if args.conversation else "academic-demo-v21u"
        HOME = HOME.with_name("academic-demo-v21t2" if args.semantic else folder)
        DATA = HOME / "cluster"
        WEB_PORT, API_PORT = 3201, 8426
        DATABASE = "kundali_tier1_unified"
    elif args.unified:
        HOME = HOME.with_name("academic-demo-unified")
        DATA = HOME / "cluster"
        WEB_PORT, API_PORT = 3200, 8425
        DATABASE = "kundali_tier1_unified"
    elif args.legacy:
        HOME = HOME.with_name("academic-demo-0017")
        DATA = HOME / "cluster"
        WEB_PORT, API_PORT = 3000, 8000
        DATABASE = "kundali_academic_demo"
    if args.stop is not None:
        verify_paths(args.stop)
        stop(args.stop)
        return
    entered = time.time()
    private = json.loads(os.environ.pop("KUNDALI_LOCAL_DEMO_PRIVATE", ""))
    port = 56607 if prototype else private["port"]
    verify_paths(port)
    with demo_lock(HOME / "running.lock") as acquired:
        if not acquired:
            raise RuntimeError("The demo supervisor is already running.")
        request = HOME / "stop.request"
        if request.exists() and request.stat().st_mtime < entered:
            request.unlink()
        (HOME / "supervisor.pid").write_text(str(os.getpid()), encoding="ascii")
        run(
            private,
            port,
            args.legacy,
            args.unified or prototype,
            args.mock_selector,
            args.mock_composer,
        )


if __name__ == "__main__":
    if sys.argv[1:2] == ["_child"]:
        sys.exit(
            subprocess.call(sys.argv[2:]) if sys.stdin.buffer.read(1) == b"1" else 1
        )
    try:
        main()
    except (OSError, RuntimeError, ValueError, subprocess.SubprocessError) as error:
        trace = error.__traceback__
        while trace is not None and trace.tb_next is not None:
            trace = trace.tb_next
        location = (
            f" at {Path(trace.tb_frame.f_code.co_filename).name}:{trace.tb_lineno}"
            if trace
            else ""
        )
        print(
            f"Academic demo failed ({type(error).__name__}{location}). "
            + (f"{error} " if type(error) is RuntimeError else "")
            + "Check the dedicated D: service logs and local prerequisites.",
            file=sys.stderr,
        )
        sys.exit(1)
