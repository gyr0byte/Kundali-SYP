"""Supervise one disposable run. Invoke through unified-v2.ps1 only."""

import json
import os
import shutil
import socket
import subprocess
import sys
import time
from contextlib import ExitStack
from pathlib import Path
from urllib.error import URLError
from urllib.request import ProxyHandler, build_opener

from cryptography.fernet import Fernet
from sqlalchemy import text
from sqlalchemy.orm import Session
from v2k_cluster import ADMIN, EDITORIAL, MAIN, REPO, ROOT, RUNTIME, Cluster

WEB = "http://127.0.0.1:3271"
API = "http://127.0.0.1:8471"
FEATURES = (
    "GROWTH_DEMO",
    "MARKETPLACE_DEMO",
    "ANALYTICS_DEMO",
    "REVIEW_AGREEMENT_ENABLED",
    "QUALITY_TELEMETRY_ENABLED",
    "ASSISTANT_PROTOTYPE_ENABLED",
)


def frontend(home):
    # A separate source snapshot keeps Next's caches and generated types off the working tree.
    source = REPO / "frontend"
    web = ROOT / "web"
    web.mkdir(exist_ok=True)
    if web.resolve() != web or any(web.glob(".env*")):
        raise RuntimeError("Invalid frontend root")
    modules = web / "node_modules"
    stamp = web / "dependencies"
    import hashlib

    digest = hashlib.sha256((source / "package-lock.json").read_bytes()).hexdigest()
    if modules.resolve() != modules:
        raise RuntimeError("Invalid module root")
    if not stamp.exists() or stamp.read_text() != digest:
        if modules.exists():
            raise RuntimeError("Unverified dependencies in web cache")
        shutil.copytree(
            source / "node_modules",
            modules,
            copy_function=os.link,
            ignore=shutil.ignore_patterns(".cache"),
        )
        stamp.write_text(digest)
    site = web / home.name
    site.mkdir()
    for name in ("src", "public"):
        shutil.copytree(source / name, site / name)
    for name in ("package.json", "tsconfig.json", "next.config.ts"):
        shutil.copyfile(source / name, site / name)
    shutil.copyfile(source / "package-lock.json", web / "package-lock.json")
    return site


def stop(child):
    # Popen retains the Windows process handle, so PID reuse cannot redirect termination.
    if child.poll() is None:
        child.terminate()
        child.wait(timeout=15)


def serve(control):
    import secrets

    from app.core.security import hash_password
    from app.services.astrologer_service import apply_for_astrologer

    if (
        control.parent != ROOT
        or not control.name.startswith("session-")
        or not __debug__
    ):
        raise RuntimeError("Invalid session")
    accounts = json.loads(os.environ.pop("V2K_ACCOUNTS"))
    for port in (3271, 8471):
        with socket.socket() as check:
            check.bind(("127.0.0.1", port))
    cluster = Cluster()
    site = frontend(cluster.home)
    flags = {key: "true" for key in FEATURES}
    public = {"NEXT_PUBLIC_" + k: v for k, v in flags.items()}
    with cluster.managed(), ExitStack() as stack:
        engine = cluster.engine(ADMIN)
        with engine.begin() as db:
            for role, password in accounts.items():
                db.execute(
                    text("""INSERT INTO users
                  (id,email,password_hash,role,language,is_active,failed_login_attempts,created_at,updated_at)
                  VALUES (gen_random_uuid(),:email,:hash,:role,'en',true,0,now(),now())"""),
                    {
                        "email": "demo-" + role + "@example.com",
                        "hash": hash_password(password),
                        "role": "admin" if role == "admin" else "user",
                    },
                )
        engine.dispose()
        with Session(cluster.engine(RUNTIME)) as db:
            uid = db.scalar(
                text("SELECT id FROM users WHERE email='demo-astrologer@example.com'")
            )
            apply_for_astrologer(
                db,
                uid,
                "Tara",
                "Synthetic application for workflow tests only",
                "Synthetic",
            )
        common = dict(cluster.env, KUNDALI_FRONTEND_ORIGIN=WEB)
        backend = dict(
            common,
            **flags,
            ENVIRONMENT="test",
            JWT_SECRET=secrets.token_urlsafe(48),
            ENCRYPTION_KEY=Fernet.generate_key().decode(),
            DATABASE_URL=cluster.url(RUNTIME, MAIN),
            KUNDALI_EDITORIAL_DATABASE_URL=cluster.url(EDITORIAL, MAIN),
            KUNDALI_DB_CA_FILE=cluster.ca,
            UNIFIED_V2_DEMO="true",
            BILLING_SANDBOX="true",
            SUBSCRIPTION_DEMO="true",
            CALCULATION_QUALITY_REPORT_DIR=str(ROOT.parent / "calculation-quality"),
            AI_QUALITY_REPORT_DIR=str(ROOT.parent / "ai-quality"),
            QUALITY_SYNTHETIC_DATA="true",
            MAIL_PROVIDER="disabled",
            HOSTED_ASSISTANT_DEMO_ENABLED="false",
            MILAN_ACADEMIC_DEMO_ENABLED="true",
            PANCHANG_ACADEMIC_DEMO_ENABLED="true",
            CORS_ALLOWED_ORIGINS=json.dumps([WEB]),
        )
        front = dict(
            common,
            **public,
            KUNDALI_API_BASE_URL=API + "/api/v1",
            NEXT_PUBLIC_API_BASE_URL=API + "/api/v1",
            NEXT_TELEMETRY_DISABLED="1",
            NODE_ENV="development",
            TURBOPACK="1",
            __NEXT_DEV_SERVER="1",
            USERPROFILE=str(cluster.home),
            LOCALAPPDATA=str(cluster.home),
            APPDATA=str(cluster.home),
        )

        def launch(cmd, env, cwd):
            child = subprocess.Popen(
                cmd,
                env=env,
                cwd=cwd,
                stdin=subprocess.DEVNULL,
                stdout=subprocess.DEVNULL,
                stderr=subprocess.DEVNULL,
                creationflags=subprocess.CREATE_NO_WINDOW,
            )
            stack.callback(stop, child)
            return child

        api = launch(
            [
                sys.executable,
                "-m",
                "uvicorn",
                "app.main:create_app",
                "--factory",
                "--host",
                "127.0.0.1",
                "--port",
                "8471",
                "--no-access-log",
                "--no-proxy-headers",
            ],
            backend,
            REPO / "backend",
        )
        node = launch(
            [
                "node",
                "-e",
                """
                const app = require('next')({dev:true, turbopack:true, hostname:'127.0.0.1', port:3271});
                app.prepare().then(() => {
                    const handle = app.getRequestHandler();
                    require('http').createServer((req, res) => {
                        if (req.headers.host !== '127.0.0.1:3271' ||
                            (req.headers.origin && req.headers.origin !== 'http://127.0.0.1:3271') ||
                            Object.keys(req.headers).some(k => k === 'forwarded' || k.startsWith('x-forwarded-'))) {
                            res.writeHead(403).end();
                            return;
                        }
                        handle(req, res);
                    }).listen(3271, '127.0.0.1');
                });
                """,
            ],
            front,
            site,
        )
        opener = build_opener(ProxyHandler({}))

        def alive():
            if any(child.poll() is not None for child in (api, node, cluster.server)):
                raise RuntimeError("Service exited")
            return not (control / "stop").exists()

        deadline = time.monotonic() + 300
        for url in (API + "/health", WEB + "/manifest.webmanifest", WEB + "/login"):
            while alive():
                if time.monotonic() > deadline:
                    raise RuntimeError("Readiness timed out")
                try:
                    with opener.open(url, timeout=12) as response:
                        if response.status == 200:
                            break
                except (URLError, TimeoutError):
                    time.sleep(1)
            else:
                return
        (control / "starting").write_text(
            json.dumps([api.pid, node.pid, cluster.server.pid, cluster.port])
        )
        (control / "starting").rename(control / "ready")
        while alive():
            time.sleep(0.5)
        stack.close()
        if (control / "verify-restore").exists():
            cluster.verify_restore()


if __name__ == "__main__":
    folder = Path(sys.argv[1]).resolve()
    try:
        serve(folder)
        (folder / "stopped").touch()
    except Exception as exc:  # noqa: BLE001 - redact driver and configuration details
        print(
            "Launch failed",
            type(exc).__name__,
            getattr(exc.__traceback__, "tb_lineno", 0),
            flush=True,
        )
        import traceback

        for frame in traceback.extract_tb(exc.__traceback__):
            print(Path(frame.filename).name, frame.lineno, flush=True)
        sys.exit(1)
