"""Current calculation provenance, without runtime configuration or account data."""

from ctypes import create_string_buffer
from functools import lru_cache
from importlib.metadata import version
from pathlib import Path

import tzdata  # type: ignore[import-untyped]
from swisseph_ffi._loader import find_library  # type: ignore[import-untyped]

from app.calc import ayanamsha
from app.calc.bikram_sambat import CALENDAR_DATA_VERSION
from app.calc.facts import ENGINE_VERSION
from app.calculation_quality.models import (
    MAX_MANIFEST_BYTES,
    Environment,
    EphemerisFile,
    Manifest,
    sha256,
    strict_json,
)

PACKAGE = Path(__file__).resolve().parent
MANIFEST_PATH = PACKAGE / "data" / "fixtures-v1.json"
REPORT_FILENAME = "calculation-quality-v1.json"


def load_manifest() -> tuple[Manifest, str]:
    with MANIFEST_PATH.open("rb") as stream:
        raw = stream.read(MAX_MANIFEST_BYTES + 1)
    if len(raw) > MAX_MANIFEST_BYTES:
        raise ValueError("Fixture manifest exceeds size budget")
    strict_json(raw)
    return Manifest.model_validate_json(raw), sha256(raw)


def _file_digest(path: Path) -> str:
    # Each supported local file is small. Bound diagnostics on operator-provided installations.
    with path.open("rb") as stream:
        raw = stream.read(32 * 1024 * 1024 + 1)
    if len(raw) > 32 * 1024 * 1024:
        raise ValueError("Ephemeris or build file exceeds provenance budget")
    return sha256(raw)


def _source_digest() -> str:
    app = PACKAGE.parent
    paths = sorted((*PACKAGE.glob("*.py"), *(app / "calc").glob("*.py")))
    # Ignore checkout newline conversion so the same source has the same build identity.
    entries = []
    for path in paths:
        digest = sha256(path.read_bytes().replace(b"\r\n", b"\n"))
        entries.append(f"{path.relative_to(app).as_posix()}\0{digest}")
    return sha256("\n".join(entries).encode("ascii"))


@lru_cache(maxsize=1)
def current_environment() -> Environment:
    """Pin the installed calculation configuration for this process lifetime."""
    _, digest = load_manifest()
    with ayanamsha.SWE_LOCK:
        buffer = create_string_buffer(256)
        ayanamsha.get_swe_engine().swe_version(buffer)
        native = buffer.value.decode("ascii")
    paths = sorted(ayanamsha.EPHE_DIR.glob("*.se1"))
    if len(paths) > 64 or sum(path.stat().st_size for path in paths) > 128 * 1024 * 1024:
        raise ValueError("Ephemeris inventory exceeds provenance budget")
    calendar = PACKAGE.parent / "calc" / "calendar_data" / "calendar.csv"
    return Environment(
        engine=ENGINE_VERSION,
        native=native,
        binding=version("swisseph-ffi"),
        tzdata=tzdata.IANA_VERSION,
        calendar=CALENDAR_DATA_VERSION,
        calendar_sha256=sha256(calendar.read_bytes().replace(b"\r\n", b"\n")),
        native_sha256=_file_digest(find_library()),
        code_sha256=_source_digest(),
        fixture_sha256=digest,
        ephemeris_files=tuple(
            EphemerisFile(name=path.name, sha256=_file_digest(path)) for path in paths
        ),
        requested_flags="SWIEPH | SIDEREAL | SPEED (natal); SWIEPH | NONUT (mean ayanamsha)",
    )
