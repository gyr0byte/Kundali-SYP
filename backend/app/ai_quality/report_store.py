"""Read one bounded artifact. Request handling never imports the evaluator."""

from functools import lru_cache
from pathlib import Path

from pydantic import ValidationError

from app.ai_quality.models import Envelope, Freshness, Identity, View, inventory_digest
from app.calc.facts import ENGINE_VERSION
from app.calculation_quality.models import sha256, strict_json
from app.calculation_quality.report_store import _read_regular_file

REPORT_FILENAME = "ai-quality-v1.json"
ROOT = Path(__file__).resolve().parents[2]
DEFAULT_DIRECTORY = Path("D:/DevCache/Kundali/ai-quality")
FIXTURES = (
    "fixtures/assistant-baseline-v1.json",
    "fixtures/assistant-baseline-charts-v1.json",
    "fixtures/multilingual-retrieval-v1.json",
    "fixtures/retrieval-ranking-v1.json",
    "fixtures/evidence-adequacy-challenge-v1.json",
    "unit/test_response_planning_evaluation.py",
    "unit/test_grounding.py",
    "integration/test_conversations.py",
    "integration/test_chat_api.py",
    "knowledge_fixtures.py",
    "conftest.py",
)


def _digest(path: Path) -> str:
    raw = path.read_bytes()
    return sha256(raw.replace(b"\r\n", b"\n") if path.suffix == ".py" else raw)


@lru_cache(maxsize=1)
def current_environment() -> tuple[Identity, dict[str, str]]:
    app = ROOT / "app"
    paths = (
        *(
            p
            for folder in ("ai", "ai_quality", "calc", "knowledge")
            for p in (app / folder).glob("*.py")
        ),
        *(
            app / "services" / f"{name}.py"
            for name in (
                "chat_service",
                "conversation_service",
                "conversation_history",
                "dasha_service",
                "chart_service",
                "account_locks",
            )
        ),
        *(app / "api" / "v1" / f"{name}.py" for name in ("chat", "conversations")),
        *(
            app / "api" / "schemas" / f"{name}.py"
            for name in ("chat", "conversation", "chart", "dasha")
        ),
    )
    source = {p.relative_to(ROOT).as_posix(): _digest(p) for p in paths}
    fixtures = {
        Path(name).name: _digest(ROOT / "tests" / name)
        if (ROOT / "tests" / name).is_file()
        else "-"
        for name in FIXTURES
    }
    return Identity(
        serving="legacy-single-claim+parts-v1",
        engine=ENGINE_VERSION,
        code=inventory_digest(source),
        fixture=inventory_digest(fixtures),
    ), fixtures


def load_report(directory: str | None) -> View:
    if not directory:
        return View(status="missing")
    root = Path(directory)
    if not root.is_absolute() or (root.drive and root.drive.upper() != "D:"):
        return View(status="invalid")
    try:
        if root.is_file():
            return View(status="invalid")
        data = _read_regular_file(root / REPORT_FILENAME)
    except FileNotFoundError:
        return View(status="missing")
    except (OSError, ValueError):
        return View(status="invalid")
    try:
        raw = strict_json(data)
        if isinstance(raw, dict) and isinstance(report := raw.get("report"), dict):
            schema = report.get("schema_version")
            if type(schema) is int and schema != 1:
                return View(status="unsupported_version")
        envelope = Envelope.model_validate_json(data)
        current, _ = current_environment()
    except (OSError, ValueError, RuntimeError, RecursionError, ValidationError):
        return View(status="invalid")
    fields: tuple[Freshness, ...] = ("serving", "engine", "code", "fixture")
    stale = tuple(
        field
        for field in fields
        if getattr(envelope.report.identity, field) != getattr(current, field)
    )
    return View(status="stale" if stale else "current", report=envelope.report, stale_reasons=stale)
