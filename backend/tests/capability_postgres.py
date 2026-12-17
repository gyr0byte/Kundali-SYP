"""Explicit disposable-cluster probe. No configured database lookup or pytest discovery."""

from datetime import timedelta
from typing import Any
from unittest.mock import patch
from uuid import UUID

from sqlalchemy import inspect, text
from sqlalchemy.engine import Engine
from sqlalchemy.exc import OperationalError
from sqlalchemy.orm import Session

from app.api.schemas.chart import ChartCalculationResponse
from app.api.schemas.chat import ChatRequest
from app.db.base import Base
from app.db.models import (
    BirthProfile,
    ChartSnapshot,
    InputCalendar,
    KnowledgeChunk,
    KnowledgeDisplayApproval,
    KnowledgeSource,
    RefreshToken,
    TimeCertainty,
    User,
)
from app.services import capability_rehearsal as service
from app.services.account_locks import lock_knowledge_exclusive, lock_user
from app.services.chart_service import persist_chart_snapshot
from tests.integration.test_chat_api import _publish
from tests.unit.test_grounding import AT
from tests.unit.test_v21i import END, TIMELINE, wire
from tests.v21i import OWNER, SESSION, Lab


def exercise(engine: Engine) -> None:
    if (
        engine.url.host != "127.0.0.1"
        or engine.url.database != "kundali_test_0017"
        or inspect(engine).get_table_names()
    ):
        raise RuntimeError("Requires an empty isolated loopback test database")
    tables = [
        User,
        RefreshToken,
        BirthProfile,
        ChartSnapshot,
        KnowledgeSource,
        KnowledgeChunk,
        KnowledgeDisplayApproval,
    ]
    Base.metadata.create_all(engine, tables=[Base.metadata.tables[m.__tablename__] for m in tables])
    lab = Lab()
    profile = UUID(int=81)
    with Session(engine) as db:
        db.add(User(id=OWNER, email="synthetic@example.invalid", password_hash="disabled"))
        db.flush()
        db.add(
            RefreshToken(
                user_id=OWNER,
                family_id=SESSION,
                token_hash="0" * 64,
                expires_at=AT + timedelta(days=30),
            )
        )
        db.add(
            BirthProfile(
                id=profile,
                owner_id=OWNER,
                revision=2,
                input_calendar=InputCalendar.AD,
                time_certainty=TimeCertainty.EXACT,
                label_enc=b"x",
                entered_date_enc=b"x",
                date_ad_enc=b"x",
                time_local_enc=b"x",
                place_name_enc=b"x",
                latitude_enc=b"x",
                longitude_enc=b"x",
                timezone_enc=b"x",
            )
        )
        db.commit()
        result = ChartCalculationResponse(
            profile_id=profile,
            profile_updated_at=AT,
            input_calendar=InputCalendar.AD,
            time_certainty=TimeCertainty.EXACT,
            chart=lab.snapshot.chart,
        )
        key = persist_chart_snapshot(
            db, result, profile_revision=2, owner_id=OWNER, app_settings=lab.settings
        )
        seed: Any = _publish
        seed(
            db,
            text=lab.rows[1].content,
            rule=lab.rows[1].applicability.model_dump(),
            explanation_reviewed=True,
        )

    request = ChatRequest(question="Explain my Moon sign? " + END, snapshot_id=key)
    raw = wire(dict(planet="Moon", field="sign", interpret=True), TIMELINE)

    def run() -> service.Outcome:
        with Session(engine, info=dict(chat_session=SESSION, chat_admin_token=False)) as reader:
            return service.Rehearsal(reader, OWNER, SESSION, lab.settings, lab.clock).run(
                request, raw
            )

    # A second connection must contend during the last supported sibling.
    verify = service._current_parts
    blocked = []

    def contend(*args: Any) -> bool:
        ok = verify(*args)
        if not args[1].proofs:
            for target in ("publication", "profile", "session"):
                try:
                    with Session(engine) as other:
                        other.execute(text("SET LOCAL lock_timeout='250ms'"))
                        if target == "publication":
                            lock_knowledge_exclusive(other)
                        elif target == "profile":
                            lock_user(other, OWNER)
                        else:
                            other.execute(text("UPDATE refresh_tokens SET revoked_at=now()"))
                except OperationalError as exc:
                    assert getattr(exc.orig, "sqlstate", None) == "55P03"
                    blocked.append(target)
        return ok

    with patch.object(service, "_current_parts", contend):
        answer = run()
        assert answer.status == "verified" and len(answer.answers) == 2, answer.status
    assert blocked == ["publication", "profile", "session"], blocked
    print("Contending transactions blocked:", blocked)

    original = service.Rehearsal._release
    changes = [
        ("birth_profiles", "revision=3", "revision=2"),
        ("users", "is_active=false", "is_active=true"),
        ("users", "deleted_at=now()", "deleted_at=null"),
        ("refresh_tokens", "revoked_at=now()", "revoked_at=null"),
        ("knowledge_chunks", "content=content || 'x'", "content=left(content,-1)"),
        (
            "knowledge_chunks",
            "applicability=jsonb_set(applicability,'{sign}',to_jsonb('Taurus'::text))",
            "applicability=jsonb_set(applicability,'{sign}',to_jsonb('Aries'::text))",
        ),
        ("knowledge_sources", "enabled=false", "enabled=true"),
        (
            "knowledge_display_approvals",
            "status='revoked', revoked_at=now(), revocation_reason='fixture'",
            "status='active', revoked_at=null, revocation_reason=null",
        ),
        ("chart_snapshots", "payload_enc='changed'", None),
    ]
    for table, mutation, undo in changes:

        def apply_change(values: str) -> None:
            with Session(engine) as writer, writer.begin():
                if table.startswith("knowledge"):
                    lock_knowledge_exclusive(writer)
                else:
                    lock_user(writer, OWNER)
                writer.execute(text(f"UPDATE {table} SET {values}"))

        def race(self: service.Rehearsal, *args: Any) -> service.Outcome:
            apply_change(mutation)
            return original(self, *args)

        with patch.object(service.Rehearsal, "_release", race):
            denied = run()
        assert denied.status in ("grounding", "denied") and not denied.answers, table
        print("Withheld:", table, denied.status)
        if undo:
            apply_change(undo)
            assert run().status == "verified"
