"""Read a single operator-provisioned report. This module never imports the runner."""

import os
import stat
from pathlib import Path
from typing import Literal

from pydantic import Field, ValidationError

from app.calculation_quality.environment import REPORT_FILENAME, current_environment
from app.calculation_quality.models import MAX_REPORT_BYTES, Envelope, Record, Report, strict_json

Freshness = Literal[
    "engine", "native", "binding", "timezone", "calendar", "code", "fixture", "ephemeris", "flags"
]
Condition = Literal["current", "stale", "missing", "invalid", "unsupported_version"]


class QualityReportView(Record):
    status: Condition
    report: Report | None = None
    stale_reasons: tuple[Freshness, ...] = Field(default=(), max_length=9)


def _read_regular_file(path: Path) -> bytes:
    flags = os.O_RDONLY | getattr(os, "O_BINARY", 0) | getattr(os, "O_NONBLOCK", 0)
    flags |= getattr(os, "O_NOFOLLOW", 0)
    if path.is_symlink():
        raise ValueError("Report must be a regular file")
    with os.fdopen(os.open(path, flags), "rb") as stream:
        metadata = os.fstat(stream.fileno())
        if not stat.S_ISREG(metadata.st_mode) or metadata.st_size > MAX_REPORT_BYTES:
            raise ValueError("Report is not a bounded regular file")
        payload = stream.read(MAX_REPORT_BYTES + 1)
    if len(payload) > MAX_REPORT_BYTES:
        raise ValueError("Report exceeds size budget")
    return payload


def load_report(directory: str | None) -> QualityReportView:
    if not directory:
        return QualityReportView(status="missing")
    root = Path(directory)
    if not root.is_absolute() or (os.name == "nt" and root.drive.upper() != "D:"):
        return QualityReportView(status="invalid")
    try:
        payload = _read_regular_file(root / REPORT_FILENAME)
    except FileNotFoundError:
        return QualityReportView(status="missing")
    except (OSError, ValueError):
        return QualityReportView(status="invalid")
    try:
        raw = strict_json(payload)
        if isinstance(raw, dict) and isinstance(report := raw.get("report"), dict):
            schema = report.get("schema_version")
            if type(schema) is int and schema != 1:
                return QualityReportView(status="unsupported_version")
        envelope = Envelope.model_validate_json(payload)
        installed = current_environment()
    except (OSError, ValueError, RuntimeError, RecursionError, ValidationError):
        return QualityReportView(status="invalid")
    previous = envelope.report.evidence.environment
    checks: tuple[tuple[Freshness, bool], ...] = (
        ("engine", previous.engine == installed.engine),
        (
            "native",
            (previous.native, previous.native_sha256)
            == (installed.native, installed.native_sha256),
        ),
        ("binding", previous.binding == installed.binding),
        ("timezone", previous.tzdata == installed.tzdata),
        (
            "calendar",
            (previous.calendar, previous.calendar_sha256)
            == (installed.calendar, installed.calendar_sha256),
        ),
        ("code", previous.code_sha256 == installed.code_sha256),
        ("fixture", previous.fixture_sha256 == installed.fixture_sha256),
        ("ephemeris", previous.ephemeris_files == installed.ephemeris_files),
        ("flags", previous.requested_flags == installed.requested_flags),
    )
    changes = tuple(key for key, matches in checks if not matches)
    return QualityReportView(
        status="stale" if changes else "current", report=envelope.report, stale_reasons=changes
    )
