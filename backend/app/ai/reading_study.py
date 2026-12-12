"""One closed-by-default local generation study. No reusable inference allowance."""

import json
from dataclasses import dataclass
from datetime import UTC, datetime
from pathlib import Path
from uuid import UUID

from pydantic import AwareDatetime, BaseModel, ConfigDict, Field, SecretStr
from sqlalchemy.engine import make_url

from app.ai.hosted_config import DispatchLedger
from app.ai.hosted_transport import RestAdapter
from app.ai.provider_gateway import HostedGateway, HostedRegistration, Operation
from app.ai.reading_contract import CASES, MODEL, STUDY
from app.core.config import Settings
from app.knowledge.provenance import sha256

ROOT = Path("D:/DevSecrets/Kundali/reading-phase1")
INVENTORY = Path("D:/DevCache/Kundali/editorial-nepal/inventory-72.json")
INVENTORY_HASH = "3cd984e9d0dbf42cdc4d28af46cc3cf3bf207769ffe71c5298b9ca4519b5a2a5"


class Permit(BaseModel):
    model_config = ConfigDict(extra="forbid", strict=True, frozen=True)
    study: str
    synthetic_reader: UUID
    synthetic_snapshot: UUID
    expires: AwareDatetime
    processing_grants: dict[str, str]
    independent_review_authorized: bool
    groq_zdr_confirmed: bool
    free_tier_confirmed: bool
    retry_limit: int = Field(ge=0, le=4)

    def valid(self) -> bool:
        return (
            self.study == STUDY
            and self.expires > datetime.now(UTC)
            and self.processing_grants == {r["citation"]: r["digest"] for r in CASES.values()}
            and self.independent_review_authorized
            and self.groq_zdr_confirmed
            and self.free_tier_confirmed
        )


@dataclass(frozen=True, repr=False)
class Study:
    permit: Permit
    approvals: dict[str, UUID]
    gateway: HostedGateway
    root: Path

    def current(self) -> bool:
        try:
            return self.permit.valid() and read_permit(self.root) == self.permit
        except (OSError, ValueError):
            return False

    def reserve(self, case: str, retry: bool) -> bool:
        if case not in CASES or not self.current() or (self.root / "halt").exists():
            return False
        if retry:
            return DispatchLedger(self.root / "repairs", self.permit.retry_limit).reserve()
        return DispatchLedger(self.root / case, 1).reserve()


def read_permit(root: Path) -> Permit:
    return Permit.model_validate_json((root / "permit.json").read_bytes())


def configured_reading(settings: Settings) -> Study | None:
    try:
        if (
            settings.ENVIRONMENT != "dev"
            or settings.HOSTED_ASSISTANT_DEMO_ENABLED
            or settings.KUNDALI_FRONTEND_ORIGIN != "http://127.0.0.1:3198"
            or not settings.KUNDALI_DB_CA_FILE
            or not ROOT.is_absolute()
        ):
            return None
        url = make_url(settings.DATABASE_URL)
        if (
            url.drivername != "postgresql+psycopg"
            or url.host != "127.0.0.1"
            or url.database != "kundali_editorial_nepal"
            or url.username != "kundali_dev_app"
            or not url.port
            or url.query
        ):
            return None
        permit = read_permit(ROOT)
        if not permit.valid():
            return None
        raw = INVENTORY.read_bytes()
        if sha256(raw) != INVENTORY_HASH:
            return None
        approvals = {c: UUID(a) for c, _, a in json.loads(raw)}
        from app.recovery.journal import dpapi

        key = dpapi((ROOT / "groq.dpapi").read_bytes(), protect=False).decode("ascii")
        if not 0 < len(key) <= 512 or not all(33 <= ord(c) <= 126 for c in key):
            return None
        adapter = RestAdapter("groq", MODEL, SecretStr(key), reading=True)
        entry = HostedRegistration(adapter, frozenset({Operation.GENERATE_READING}))
        return Study(permit, approvals, HostedGateway((entry,), 24 + permit.retry_limit), ROOT)
    except Exception:
        return None
