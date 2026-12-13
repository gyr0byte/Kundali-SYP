"""Opt-in rehearsal on a fresh TLS cluster only. No operator credentials in pytest output."""

import os
import secrets
import subprocess
import sys
from collections.abc import Iterator
from concurrent.futures import ThreadPoolExecutor
from datetime import UTC, datetime
from pathlib import Path
from time import perf_counter
from typing import Any
from uuid import uuid4

import psycopg
import pytest
from cryptography.fernet import Fernet
from fastapi.testclient import TestClient
from sqlalchemy import Engine, select, text
from sqlalchemy.orm import Session

from app.core.clock import FrozenClock
from app.core.config import Settings, get_settings
from app.core.dependencies import get_clock, get_db
from app.core.permissions import UserRole
from app.core.security import hash_password
from app.db.connection import postgres_engine, postgres_url
from app.db.models import AstrologerProfile, AstrologerStatus, KnowledgeDisplayApproval, User
from app.knowledge.chunking import PlanetGeneral
from app.main import create_app
from app.recovery import offline
from app.recovery.journal import Journal, RecoveryError, dpapi
from app.recovery.offline import Local, recover
from app.recovery.replay import inventory
from app.services import knowledge_publication_service as publication
from tests.integration import (
    test_chat_api as chat,
)
from tests.integration import (
    test_conversations as history,
)
from tests.integration import (
    test_moderation as moderation,
)
from tests.integration.test_privacy_export import profile

API = "/api/v1"


def cli(*args: str) -> str:
    env = dict(os.environ)
    if args[0] != "backup":
        env.pop("ENCRYPTION_KEY", None)
    proc = subprocess.run(
        [sys.executable, "-B", "-m", "app.recovery.offline", *args],
        capture_output=True,
        timeout=200,
        env=env,
        check=True,
    )
    return proc.stdout.decode().strip()


def test_disposable_recovery(monkeypatch: pytest.MonkeyPatch, tmp_path: Path) -> None:
    if os.environ.get("KUNDALI_RUN_RECOVERY_TEST") != "1":
        pytest.skip("Dedicated empty 0020 recovery test cluster required")
    source = Local(int(os.environ["KUNDALI_RECOVERY_PORT"]), "kundali_test_0017")
    nonce = os.environ["KUNDALI_RECOVERY_NONCE"]
    with source.connect() as db:
        if not nonce or db.execute("""SELECT shobj_description(oid,'pg_database')
            FROM pg_database WHERE datname=current_database()
            AND NOT EXISTS(SELECT FROM public.users)
            AND NOT EXISTS(SELECT FROM public.knowledge_sources)""").fetchall() != [(nonce,)]:
            pytest.fail("Disposable source identity failed")
    target = Local(source.port, "kundali_restore_" + uuid4().hex)
    clock = FrozenClock(datetime.now(UTC))
    for name in ("vault", "copy"):
        (tmp_path / name).mkdir()
    j = Journal(tmp_path / "copy", tmp_path / "vault")
    ca = os.environ["KUNDALI_DB_CA_FILE"]

    def engine(role: str) -> Engine:
        url = postgres_url(os.environ["KUNDALI_RECOVERY_" + role], ca)
        if (url.host, url.port, url.database) != ("127.0.0.1", source.port, source.name):
            pytest.fail("Role target mismatch")
        return postgres_engine(url)

    password = secrets.token_urlsafe(26) + "aA1!"
    settings = Settings(
        ENVIRONMENT="test",
        DATABASE_URL=os.environ["KUNDALI_RECOVERY_RUNTIME"],
        JWT_SECRET=secrets.token_urlsafe(48),
        ENCRYPTION_KEY=Fernet.generate_key().decode(),
        MAIL_PROVIDER="console",
        MAIL_OUTBOX_KEY=Fernet.generate_key().decode(),
        KUNDALI_FRONTEND_ORIGIN="https://example.invalid",
        KUNDALI_DB_CA_FILE=ca,
    )

    def client_for(runtime: Engine) -> TestClient:
        app = create_app(settings)

        def session() -> Iterator[Session]:
            with Session(runtime, expire_on_commit=False, autoflush=False) as db:
                yield db

        app.dependency_overrides[get_db] = session
        app.dependency_overrides[get_clock] = lambda: clock
        app.dependency_overrides[get_settings] = lambda: settings
        return TestClient(app)

    def login(client: TestClient, key: str) -> dict[str, str]:
        result = client.post(
            API + "/auth/login", json={"email": key + "@example.com", "password": password}
        )
        assert result.status_code == 200
        return {"Authorization": "Bearer " + result.json()["access_token"]}

    roles = {
        "owner": UserRole.USER,
        "erase": UserRole.USER,
        "password": UserRole.USER,
        "disable": UserRole.USER,
        "role": UserRole.USER,
        "admin": UserRole.ADMIN,
        "practitioner": UserRole.ASTROLOGER,
    }
    ids = {k: uuid4() for k in roles}
    runtime = engine("RUNTIME")
    with Session(runtime) as session:
        for k, role in roles.items():
            session.add(
                User(
                    id=ids[k],
                    email=k + "@example.com",
                    role=role,
                    password_hash=hash_password(password, for_testing=True),
                    is_active=True,
                )
            )
        session.flush()
        session.add(
            AstrologerProfile(
                user_id=ids["practitioner"],
                display_name="Fixture",
                credentials="Synthetic",
                tradition="Synthetic",
                status=AstrologerStatus.APPROVED,
                approved_at=clock.now(),
            )
        )
        session.commit()
    passage = "The Moon symbolizes reflection in this synthetic glossary."
    # Fixture seeding is privileged and restricted to the verified, empty database.
    with Session(engine("SEED")) as seed:
        publish: Any = chat._publish
        publish(seed, text=passage, explanation_reviewed=True)
        for planet in ("Mars", "Sun"):
            publish(
                seed,
                source_id="fixture-" + planet.lower(),
                rule={"topic": "planet_general", "planet": planet},
                text=f"The {planet} represents vitality in this synthetic glossary.",
                explanation_reviewed=True,
            )
    with client_for(runtime) as client:
        auth = {k: login(client, k) for k in roles}
        for k in ("owner", "erase"):
            pid = profile(client, auth[k], "Synthetic profile")
            chart = client.post(API + "/profiles/" + pid + "/chart", headers=auth[k], json={})
            assert chart.status_code == 200
            if k == "owner":
                snapshot_id = chart.headers["Location"].rsplit("/", 1)[1]
        create: Any = history.create
        send: Any = history.send
        thread = create(client, auth["owner"], snapshot_id=snapshot_id).json()
        expected = {}
        for question in ("Where is Jupiter transiting now?", "Birth chart overview"):
            receipt = send(client, auth["owner"], thread, question).json()
            thread = receipt["conversation"]
            answer = receipt["turn"]["response"]

            expected[question] = answer
        assert expected["Where is Jupiter transiting now?"]["calculation"] == "get_transit_details"
        assert expected["Birth chart overview"]["overview"]["limitation"]
        assert send(client, auth["erase"], create(client, auth["erase"]).json()).json()["turn"]
        saved = create(client, auth["owner"]).json()
        turn = send(client, auth["owner"], saved).json()["turn"]
        pick = {
            "kind": "saved",
            "conversation_id": saved["id"],
            "turn_id": turn["id"],
            "part_id": "part-1",
        }
        submit: Any = moderation.submit
        draft: Any = moderation.draft
        submit(client, auth["owner"], draft(pick, scope="citation"))
        claim = turn["response"]["parts"][0]["reviewable_claim"]
        rid = client.post(
            API + "/reviews",
            headers=auth["owner"],
            json={
                "consent_granted": True,
                "submission_reason": "user_requested",
                "language": "en",
                "claim": claim,
            },
        ).json()["review_id"]
        url = API + "/review/" + rid
        review = client.post(url + "/claim", headers=auth["practitioner"]).json()
        assert (
            client.post(
                url + "/decide",
                headers=auth["practitioner"],
                json={
                    "expected_evidence_sha256": review["evidence_sha256"],
                    "decision": "verified",
                    "reviewer_note": "Synthetic reviewer note.",
                },
            ).status_code
            == 200
        )
        assert (
            client.post(
                API + "/alerts/subscribe",
                headers=auth["owner"],
                json={"opt_in": True, "event_type": "ingress", "bodies": ["moon"]},
            ).status_code
            == 201
        )
        assert (
            client.post(
                API + "/auth/forgot-password", json={"email": "owner@example.com"}
            ).status_code
            == 202
        )
    with source.connect() as db:
        original = inventory(db)
        assert len(original) == 3
        assert db.execute("SELECT count(*) FROM email_outbox").fetchone() == (1,)
    monkeypatch.setenv("KUNDALI_RECOVERY_DIR", str(j.directory))
    monkeypatch.setenv("KUNDALI_RECOVERY_CUSTODY", str(j.custody))
    monkeypatch.setenv("ENCRYPTION_KEY", settings.ENCRYPTION_KEY)
    address = f"127.0.0.1:{source.port}/"
    print(
        cli(
            "backup",
            "--confirm",
            address + source.name,
            "--writer",
            "kundali_dev_app",
            "--writer",
            "kundali_dev_editorial",
        )
    )
    monkeypatch.delenv("ENCRYPTION_KEY")
    runtime = engine("RUNTIME")

    def disable(key: str) -> None:
        with runtime.begin() as conn:
            conn.execute(text("UPDATE users SET is_active=false WHERE id=:id"), {"id": ids[key]})

    with source.connect() as db:
        with pytest.raises(psycopg.errors.RaiseException):
            db.execute("UPDATE users SET is_active=false WHERE id=%s", (ids["owner"],))
    with monkeypatch.context() as m:

        def fail(*args: object, **kwargs: object) -> None:
            raise OSError("simulated storage failure")

        m.setattr("app.recovery.journal.persist", fail)
        with pytest.raises(RecoveryError):
            disable("owner")
    with source.connect() as db:
        assert db.execute(
            "SELECT is_active FROM users WHERE id=%s", (ids["owner"],)
        ).fetchone() == (True,)
    with client_for(runtime) as client:
        assert (
            client.post(
                API + "/reviews/" + rid + "/withdraw-consent", headers=auth["owner"]
            ).status_code
            == 200
        )
        assert (
            client.request(
                "DELETE",
                API + "/me",
                headers=auth["erase"],
                json={"password": password, "confirm": True},
            ).status_code
            == 204
        )
        assert (
            client.post(
                API + "/auth/change-password",
                headers=auth["password"],
                json={"old_password": password, "new_password": secrets.token_urlsafe(27) + "Aa4!"},
            ).status_code
            == 204
        )

    def change_role() -> None:
        with runtime.begin() as conn:
            conn.execute(
                text("UPDATE users SET role='astrologer' WHERE id=:id"), {"id": ids["role"]}
            )

    with ThreadPoolExecutor(2) as pool:
        futures = [pool.submit(disable, "disable"), pool.submit(change_role)]
        for future in futures:
            future.result(timeout=20)
    with Session(engine("EDITORIAL"), expire_on_commit=False) as editor:
        current = editor.scalars(
            select(KnowledgeDisplayApproval).where(
                KnowledgeDisplayApproval.source_id == "fixture-mars"
            )
        ).one()
        publication.review_passage_explanation(
            editor,
            citation_id=current.citation_id,
            expected_approval_id=current.id,
            expected_content_sha256=current.content_sha256,
            expected_language=current.language,
            expected_source_version=current.source_version,
            expected_applicability=PlanetGeneral(topic="planet_general", planet="Mars"),
            attest=False,
            actor_id=ids["admin"],
            review_reference="Synthetic attestation removal",
            clock=clock,
        )
        publication.revoke_passage_display(
            editor,
            citation_id="chat-fixture@1/moon-general@1",
            actor_id=ids["admin"],
            reason="Synthetic display revocation",
            clock=clock,
        )
        publication.withdraw_source_release(
            editor,
            source_id="chat-fixture",
            version=1,
            actor_id=ids["admin"],
            reason="Synthetic rights withdrawal",
            clock=clock,
            rights_withdrawn=True,
        )
    pin = cli("seal").split()[-1]
    with source.connect() as db:
        assert db.execute("SELECT head FROM recovery.anchor").fetchone() == (j.read()[2],)
        print(
            "Sealed restrictions verified UTC",
            db.execute("SELECT clock_timestamp()").fetchall()[0][0],
        )
    assert {"erase", "password", "disable", "role", "review", "consent", "approval", "source"} <= {
        e[0] for e in j.validate(pin)[1]
    }
    with pytest.raises(RecoveryError):
        disable("owner")
    # Every failed preflight must leave this exact name free for the real restore.
    key_file = j.custody / "archive.dpapi"
    good = key_file.read_bytes()
    for substitute in (None, good[:12], dpapi(Fernet.generate_key(), protect=True)):
        if substitute is None:
            key_file.unlink()
        else:
            key_file.write_bytes(substitute)
        with pytest.raises(subprocess.CalledProcessError) as failure:
            cli("restore", "--confirm", address + target.name, "--pin", pin)
        assert failure.value.stdout.strip() == b"Recovery operation failed. Keep serving closed."
    key_file.write_bytes(good)
    with pytest.raises(RecoveryError):
        recover(target, j, "0" * 64, create=True)
    hidden = j.log.with_suffix(".offline")
    j.log.rename(hidden)
    with pytest.raises(FileNotFoundError):
        recover(target, j, pin, create=True)
    hidden.rename(j.log)
    start = perf_counter()
    print(cli("restore", "--confirm", address + target.name, "--pin", pin))
    print(f"Fresh process restored and reconciled in {perf_counter() - start:.3f}s")
    print(cli("replay", "--confirm", address + target.name, "--pin", pin))
    with target.connect() as db:
        assert not db.execute("SELECT FROM users WHERE id=%s", (ids["erase"],)).fetchone()
        assert db.execute("SELECT count(*) FROM users WHERE NOT is_active").fetchone() == (3,)
        assert db.execute("SELECT count(*) FROM birth_profiles").fetchone() == (1,)
        assert db.execute("SELECT count(*) FROM chart_snapshots").fetchone() == (1,)
        assert db.execute("SELECT count(*) FROM moderation_report_evidence").fetchone() == (0,)
        assert db.execute(
            "SELECT evidence_payload IS NULL AND consent_withdrawn_at IS NOT NULL "
            "FROM review_items WHERE id=%s",
            (rid,),
        ).fetchone() == (True,)
        assert db.execute(
            "SELECT reviewer_note IS NULL FROM review_decisions WHERE review_item_id=%s", (rid,)
        ).fetchone() == (True,)
        remaining = inventory(db)
        assert len(remaining) == 1 and remaining.items() <= original.items()
        assert db.execute(
            "SELECT source_id FROM knowledge_display_approvals WHERE status='active'"
        ).fetchall() == [("fixture-sun",)]
        assert db.execute(
            "SELECT enabled,rights_clearance_status FROM knowledge_sources "
            "WHERE source_id='chat-fixture'"
        ).fetchone() == (False, "withdrawn")
    interrupted = Local(source.port, "kundali_restore_" + uuid4().hex)
    with monkeypatch.context() as m:

        def interrupt(db: Any, events: list[list[str]]) -> None:
            db.execute("DELETE FROM refresh_tokens")
            raise InterruptedError

        m.setattr(offline, "reconcile", interrupt)
        with pytest.raises(InterruptedError):
            recover(interrupted, j, pin, create=True)
    with interrupted.connect() as db:
        offline.isolated(db)
        assert inventory(db) == original
        assert db.execute("SELECT 1 FROM refresh_tokens LIMIT 1").fetchone() == (1,)
        assert db.execute("SELECT reconciled FROM quarantine.restore").fetchone() == (None,)
    with interrupted.connect() as db:
        db.execute(
            "UPDATE knowledge_display_approvals SET approved_by=%s WHERE source_id='fixture-sun'",
            (ids["owner"],),
        )
    with pytest.raises(RecoveryError):
        recover(interrupted, j, pin, create=False)
    with interrupted.connect() as db:
        db.execute(
            "UPDATE knowledge_display_approvals SET approved_by=NULL WHERE source_id='fixture-sun'"
        )
    recover(interrupted, j, pin, create=False)
    with interrupted.connect() as db:
        assert inventory(db) == remaining
    # Exercise API reads under SET ROLE without opening the database to runtime connections.
    monkeypatch.delenv("KUNDALI_RECOVERY_DIR")
    settings.ENCRYPTION_KEY = dpapi(
        (j.custody / "profile.dpapi").read_bytes(), protect=False
    ).decode()
    url = postgres_url(os.environ["KUNDALI_RECOVERY_SEED"], ca).set(database=target.name)
    restored = postgres_engine(url)
    from sqlalchemy import event

    @event.listens_for(restored, "connect")
    def assume_role(conn: Any, _record: Any) -> None:
        conn.execute("SET ROLE kundali_dev_app")
        conn.commit()

    with client_for(restored) as client:
        assert client.get(API + "/me", headers=auth["owner"]).status_code == 401
        assert (
            client.post(
                API + "/auth/login", json={"email": "erase@example.com", "password": password}
            ).status_code
            == 401
        )
        for key in ("password", "disable", "role"):
            denied = client.post(
                API + "/auth/login", json={"email": key + "@example.com", "password": password}
            )
            assert denied.status_code == 401
        live = login(client, "owner")
        exported = client.get(API + "/me/export", headers=live).json()
        assert exported["birth_profiles"][0]["label"] == "Synthetic profile"
        assert len(exported["chart_snapshots"]) == 1
        assert len(exported["conversations"]) == 2
        page = client.get(API + "/conversations/" + thread["id"] + "/turns", headers=live).json()
        assert {item["question"]: item["response"] for item in page["items"]} == expected
        assert passage not in str(exported)
        for planet in ("Moon", "Mars", "Sun"):
            result = client.post(
                API + "/chat?format=parts-v1",
                headers=live,
                json={"language": "en", "question": f"What is {planet}?"},
            )
            assert result.status_code == 200
            assert (result.json()["parts"][0]["disposition"] == "supported") == (planet == "Sun")
