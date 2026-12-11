"""Run the provisioned local-only academic demonstration until stopped."""

import json
import os
import socket
import subprocess
import sys
import time
from pathlib import Path
from urllib.error import URLError
from urllib.request import ProxyHandler, build_opener

from sqlalchemy import URL

REPO = Path(__file__).resolve().parents[1]
HOME = Path("D:/DevCache/Kundali/academic-demo-0017")
DATA = HOME / "cluster"
PG = Path("D:/PostgreSQL/bin")
REPORTS = HOME.with_name("readiness-c8d8ede")
AI_REPORTS = HOME.with_name("tier1-qualification") / "ai-quality"
OPERATIONAL_AI_REPORTS = HOME.with_name("operational-quality") / "ai-quality"
ASSISTANT_AI_REPORTS = HOME.with_name("assistant-quality-improvement") / "candidate"
HOSTED_AI_REPORTS = HOME.with_name("hosted-assistant") / "regression"
HOST = "127.0.0.1"
WEB = f"http://{HOST}:3000"
API = f"http://{HOST}:8000"
DATABASE = "kundali_academic_demo"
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


def wait_until(process, ready, seconds):
    deadline = time.monotonic() + seconds
    while time.monotonic() < deadline and process.poll() is None:
        if (HOME / "stop.request").is_file():
            raise InterruptedError
        if ready():
            return
        time.sleep(0.25)
    raise RuntimeError("Service did not become ready. Inspect the logs on D:.")


def postgres_ready(process, port):
    pid_file = DATA / "postmaster.pid"
    if not pid_file.is_file():
        return False
    lines = pid_file.read_text().splitlines()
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


def http_ready(url):
    try:
        with DIRECT_HTTP.open(url, timeout=4) as result:
            return result.status == 200
    except (OSError, URLError):
        return False


def main():
    private = json.loads(os.environ.pop("KUNDALI_LOCAL_DEMO_PRIVATE", ""))
    port = private["port"]
    if type(port) is not int or not 1024 <= port <= 65535:
        raise ValueError("Invalid dedicated PostgreSQL port.")
    if (
        HOME.resolve() != HOME
        or DATA.resolve() != DATA
        or (HOME / "provisioned").read_text().strip() != DATABASE
    ):
        raise ValueError("Invalid dedicated cluster path or marker.")
    if (DATA / "postmaster.pid").exists():
        raise RuntimeError(
            "The dedicated PostgreSQL cluster already has a postmaster PID file."
        )
    for service_port in (port, 3000, 8000):
        with socket.socket() as probe:
            probe.bind((HOST, service_port))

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
        CORS_ALLOWED_ORIGINS=json.dumps([WEB]),
        KUNDALI_FRONTEND_ORIGIN=WEB,
        MILAN_ACADEMIC_DEMO_ENABLED="true",
        PANCHANG_ACADEMIC_DEMO_ENABLED="true",
        MAIL_PROVIDER="disabled",
        TRANSIT_EMAIL_ENABLED="false",
        TRANSIT_SCHEDULER_ENABLED="false",
        CALCULATION_QUALITY_REPORT_DIR=str(REPORTS / "calculation"),
        AI_QUALITY_REPORT_DIR=str(next(
            (folder for folder in (HOSTED_AI_REPORTS, ASSISTANT_AI_REPORTS, OPERATIONAL_AI_REPORTS, AI_REPORTS)
             if (folder / "ai-quality-v1.json").is_file()), REPORTS / "ai",
        )),
    )
    frontend_env = dict(
        env,
        NEXT_TELEMETRY_DISABLED="1",
        KUNDALI_FRONTEND_ORIGIN=WEB,
        KUNDALI_API_BASE_URL=f"{API}/api/v1",
        NEXT_PUBLIC_API_BASE_URL=f"{API}/api/v1",
    )
    hosted_enabled = os.environ.get("HOSTED_ASSISTANT_DEMO_ENABLED") == "true"
    if hosted_enabled:
        frontend_env["NEXT_PUBLIC_HOSTED_ASSISTANT_DEMO_ENABLED"] = "true"

    postgres = api = web = None
    try:
        postgres = start(
            [PG / "postgres.exe", "-D", DATA, "-h", HOST, "-p", str(port)],
            HOME,
            env,
            "postgres.log",
        )
        wait_until(postgres, lambda: postgres_ready(postgres, port), 25)
        subprocess.run(
            [sys.executable, "-B", REPO / "scripts/check_db.py"],
            cwd=backend,
            env=api_env,
            check=True,
            timeout=15,
        )
        if hosted_enabled:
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
        api = start(
            [
                sys.executable,
                "-B",
                "-m",
                "uvicorn",
                "app.main:create_app",
                "--factory",
                "--host",
                HOST,
                "--port",
                "8000",
                "--no-proxy-headers",
                "--no-access-log",
            ],
            backend,
            api_env,
            "api.log",
        )
        web = start(
            [
                "node.exe",
                frontend / "node_modules/next/dist/bin/next",
                "dev",
                "--hostname",
                HOST,
                "--port",
                "3000",
            ],
            frontend,
            frontend_env,
            "frontend.log",
        )
        wait_until(api, lambda: http_ready(f"{API}/health"), 30)
        wait_until(web, lambda: http_ready(f"{WEB}/login"), 100)
        print(
            f"Kundali demo ready at {WEB}. Use Ctrl+C or academic-demo.ps1 Stop to stop it.",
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
            for process in (web, api):
                if process is not None and process.poll() is None:
                    subprocess.run(
                        ["taskkill.exe", "/PID", str(process.pid), "/T", "/F"],
                        env=env,
                        stdout=subprocess.DEVNULL,
                        timeout=15,
                        check=True,
                    )
                    process.wait(timeout=10)
        finally:
            if postgres is not None and postgres.poll() is None:
                subprocess.run(
                    [
                        PG / "pg_ctl.exe",
                        "-D",
                        DATA,
                        "-m",
                        "fast",
                        "-w",
                        "-t",
                        "25",
                        "stop",
                    ],
                    env=env,
                    check=True,
                    timeout=30,
                )
                postgres.wait(timeout=10)
        print("Demo services stopped. Synthetic database retained on D:.", flush=True)


if __name__ == "__main__":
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
            "Check the dedicated D: service logs and local prerequisites.",
            file=sys.stderr,
        )
        sys.exit(1)
