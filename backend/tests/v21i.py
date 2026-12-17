"""Synthetic-only execution lab. No provider, application wiring or live storage."""

from collections.abc import Iterator
from contextlib import contextmanager
from dataclasses import dataclass, field
from datetime import timedelta
from typing import Any
from unittest.mock import Mock, patch
from uuid import UUID

from cryptography.fernet import Fernet
from fastapi import HTTPException

from app.ai.chart_tools import Result, run_tools
from app.ai.schemas import Locale
from app.api.schemas.chat import ChatRequest
from app.core.clock import FrozenClock
from app.core.config import Settings
from app.knowledge.retrieval import Match, Search
from app.services import chat_service as chat
from app.services import tool_chat as tools
from app.services.capability_rehearsal import Outcome, Rehearsal
from app.services.capability_rehearsal import Response as Response
from app.services.chart_service import SnapshotEvidenceStamp
from tests.assistant_v2 import candidates, chart
from tests.unit.test_grounding import AT

OWNER, SESSION = UUID(int=10), UUID(int=11)


@dataclass
class Lab:
    snapshot: Any = field(default_factory=chart)
    settings: Settings = field(
        default_factory=lambda: Settings.model_construct(
            ENCRYPTION_KEY=Fernet.generate_key().decode()
        )
    )
    stamp: SnapshotEvidenceStamp = SnapshotEvidenceStamp(UUID(int=12), 2, 1, "fixture", bytes(32))
    owner: UUID = OWNER
    token: str | None = None
    rows: list[Match] = field(default_factory=lambda: candidates("en"))
    results: list[Result] = field(default_factory=list)
    unchanged: bool = True
    checks: int = 0
    clock: FrozenClock = field(default_factory=lambda: FrozenClock(AT))
    family: UUID = SESSION
    active: bool = True

    def account(self, db: Any, owner_id: UUID) -> None:
        if owner_id != OWNER or not self.active:
            raise HTTPException(401)

    def read(self, db: Any, key: UUID, *, owner_id: UUID, app_settings: Settings) -> Any:
        if owner_id == OWNER and key == self.snapshot.snapshot_id:
            return self.snapshot, self.stamp
        return None

    def check(
        self, db: Any, key: UUID, *, owner_id: UUID, expected: SnapshotEvidenceStamp
    ) -> tuple[bool, int] | None:
        self.checks += 1
        if owner_id != OWNER or key != self.snapshot.snapshot_id:
            return None
        return self.unchanged and expected == self.stamp, 2

    def matches(self, db: Any, search: Search, **kw: Any) -> list[Match]:
        return [
            m
            for m in self.rows
            if m.applicability in search.targets
            and m.citation_id in kw.get("citation_ids", (m.citation_id,))
        ]

    @contextmanager
    def storage(self) -> Iterator[Mock]:
        self.results.clear()
        self.checks = 0
        db = Mock(info={"chat_session": self.family, "chat_admin_token": False})
        db.in_transaction.return_value = False
        db.scalar.return_value = AT + timedelta(days=180)

        def revisions(db: Any, key: UUID, *, owner_id: UUID) -> tuple[int, int] | None:
            if self.read(db, key, owner_id=owner_id, app_settings=self.settings):
                return self.stamp.profile_revision, self.stamp.profile_revision
            return None

        def capture(*args: Any, **kwargs: Any) -> tuple[Result, ...]:
            results = run_tools(*args, **kwargs)
            self.results.extend(results)
            return results

        with (
            patch.multiple(
                chat,
                read_owned_snapshot_evidence=self.read,
                get_owned_snapshot_revisions=revisions,
                recheck_owned_snapshot_evidence=self.check,
                recheck_chat_account=self.account,
                lock_knowledge_shared=Mock(),
                approved_current_matches=self.matches,
            ),
            patch.object(tools, "run_tools", capture),
        ):
            yield db

    def run(self, question: str, raw: str, language: Locale = "en") -> Outcome:
        request = ChatRequest(
            question=question,
            language=language,
            snapshot_id=self.snapshot.snapshot_id,
            context_token=self.token,
        )
        with self.storage() as db:
            result = Rehearsal(db, self.owner, self.family, self.settings, self.clock).run(
                request, raw
            )
        self.token = result.token
        return result

    def ask(self, question: str, raw: str, language: Locale = "en") -> tuple[Response | str, ...]:
        return self.run(question, raw, language).answers
