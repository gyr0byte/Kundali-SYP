"""Run the existing in-app transit job twice on the active academic prototype."""

import json
import os
import secrets
import sys
from pathlib import Path

from academic_demo import demo_lock, http_ready
from check_db import QUALITY_SCHEMA, inspect_database
from sqlalchemy import URL

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "backend"))

from app.core.config import Settings
from app.db.connection import postgres_engine, postgres_url
from app.jobs.scheduler import run_in_app_pair

HOME = Path("D:/DevCache/Kundali/academic-demo-v21u")
DATABASE = "kundali_tier1_unified"


def prototype_settings() -> Settings:
    private = json.loads(os.environ.pop("KUNDALI_LOCAL_DEMO_PRIVATE"))
    oid = private["oid"]
    if (
        type(oid) is not int
        or oid <= 0
        or HOME.resolve() != HOME
        or (HOME / "provisioned").read_text().strip() != DATABASE
        or (HOME / "stop.request").exists()
        or Path(".env").exists()
        or any(key.upper().startswith("PG") for key in os.environ)
    ):
        raise ValueError("Invalid prototype configuration")
    with demo_lock(HOME / "running.lock") as acquired:
        if acquired or not http_ready("http://127.0.0.1:8426/health", 5):
            raise RuntimeError("Start the prototype first")
    url = URL.create(
        "postgresql+psycopg",
        username="kundali_dev_app",
        password=private["runtime"],
        host="127.0.0.1",
        port=56607,
        database=DATABASE,
    )
    os.environ["TIER1_ACADEMIC_DEMO_DATABASE"] = f"{DATABASE}:{oid}"
    return Settings(
        ENVIRONMENT="dev",
        JWT_SECRET=secrets.token_urlsafe(48),
        DATABASE_URL=url.render_as_string(hide_password=False),
        KUNDALI_DB_CA_FILE=str(HOME / "ca.crt"),
        ENCRYPTION_KEY=private["fernet"],
        TRANSIT_SCHEDULER_ENABLED=True,
        TRANSIT_SCHEDULER_INTERVAL_SECONDS=30,
        TRANSIT_SCHEDULER_CATCH_UP_HOURS=48,
        TRANSIT_EMAIL_ENABLED=False,
        MAIL_PROVIDER="disabled",
    )


def main() -> None:
    settings = prototype_settings()
    engine = postgres_engine(
        postgres_url(settings.DATABASE_URL, settings.KUNDALI_DB_CA_FILE)
    )
    try:
        if inspect_database(engine)[0] != QUALITY_SCHEMA:
            raise RuntimeError("Prototype is not ready")
        print(
            "Prototype verified. Scheduling two in-app passes, 30s apart.", flush=True
        )
        run_in_app_pair(engine, settings)
        print("Two in-app passes completed. Scheduler stopped.", flush=True)
    finally:
        engine.dispose()


if __name__ == "__main__":
    try:
        main()
    except (OSError, KeyError, ValueError, RuntimeError, TypeError) as exc:
        print(
            f"Academic demo failed during transit processing ({type(exc).__name__}).",
            file=sys.stderr,
        )
        sys.exit(1)
