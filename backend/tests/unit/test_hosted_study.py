"""The second study qualifies its real-adapter contract without outbound requests."""

import asyncio
import json
from types import SimpleNamespace
from uuid import uuid4

import httpx
import pytest
from fastapi.testclient import TestClient
from pydantic import SecretStr

from app.ai import hosted_config, hosted_study
from app.ai.evaluate_hosted_assistant import evaluate
from app.ai.hosted_general import _entity
from app.ai.hosted_study import STUDY_SHA256, StudyAssistant
from app.ai.hosted_transport import GROQ_MODELS, RestAdapter
from app.ai.provider_gateway import HostedRegistration, Operation
from app.api.v1 import hosted_assistant
from app.core.dependencies import get_current_user, get_db
from app.main import create_app

_OPS = frozenset((Operation.EXTRACT_INTENT, Operation.EXPLAIN_GENERAL))
_MODEL = "openai/gpt-oss-120b"


@pytest.fixture(autouse=True)
def isolated_study(monkeypatch, tmp_path):
    async def deny(*args, **kwargs):
        pytest.fail("The hosted study attempted a real network request")

    monkeypatch.setattr(httpx.AsyncHTTPTransport, "handle_async_request", deny)
    monkeypatch.setattr(hosted_study, "_LEDGER_ROOT", tmp_path / "new-study")
    monkeypatch.setattr(hosted_config, "_LEDGER", tmp_path / "old-ledger")
    for key in hosted_config.HOSTED_ENV_NAMES:
        monkeypatch.delenv(key, raising=False)


def _study(calls, *, blocked=False):
    by_question = {case.question: case for case, op in hosted_study.study_cases() if op}

    async def reply(request):
        body = json.loads(request.content)
        packet = json.loads(body["messages"][1]["content"])
        calls.append(packet)
        if blocked:
            return httpx.Response(429)
        case = by_question[packet["question"]]
        if "passages" in packet:
            assert {row["passage_id"] for row in packet["passages"]} == {"p1", "p2"}
            answer = {"action": "select", "passage_id": f"p{case.preferred}"}
        else:
            answer = {
                "action": "resolve",
                "entity": _entity(case.target)[1],
                "topic": case.target.topic,
                "span": case.span,
            }
        return httpx.Response(
            200,
            json={
                "choices": [{"finish_reason": "stop", "message": {"content": json.dumps(answer)}}],
            },
        )

    registration = HostedRegistration(
        RestAdapter("groq", _MODEL, SecretStr("mock-key"), httpx.MockTransport(reply)), _OPS
    )
    return StudyAssistant(registration)


def test_study_contract_and_one_slot_per_model_probe_across_restarts():
    calls = []
    study = _study(calls)
    report = asyncio.run(evaluate(study, "mock_study"))
    assert report["fixture_sha256"] == STUDY_SHA256
    assert report["planned_probe_counts"] == {"extract_intent": 12, "explain_general": 4}
    assert report["model_exact_targets"]["matches"] == 12
    assert report["model_validated_outputs"]["matches"] == 16
    assert report["selection_preferred"]["matches"] == report["citation_integrity"]["matches"] == 4
    assert report["correct_control_abstention"]["matches"] == 10
    assert report["control_dispatches"] == 0
    assert len(calls) == 16
    assert study.ledger.remaining() == 0
    assert _study(calls).ledger.remaining() == 0
    assert not asyncio.run(_study(calls).run("select-en")).attempts
    assert len(calls) == 16
    assert not hosted_config._LEDGER.exists()


def test_study_rate_limit_halts_model_across_restart():
    calls = []
    first = asyncio.run(_study(calls, blocked=True).run("en-planet"))
    assert first.decision == "rate_limit"
    second = asyncio.run(_study(calls).run("en-house"))
    assert second.decision == "not_dispatched"
    assert len(calls) == 1


def test_explicit_config_and_checksum_pin(monkeypatch):
    monkeypatch.setenv("HOSTED_ASSISTANT_STUDY_SHA256", "0" * 64)
    with pytest.raises(ValueError, match="approved checksum"):
        hosted_config.configured_demo()
    monkeypatch.setenv("HOSTED_ASSISTANT_STUDY_SHA256", STUDY_SHA256)
    monkeypatch.setenv("HOSTED_ASSISTANT_FREE_TIER_CALLS", "16")
    monkeypatch.setenv(
        "HOSTED_ASSISTANT_MODEL_ORDER", f"groq:{_MODEL}:extract_intent+explain_general"
    )
    with pytest.raises(ValueError, match="approved checksum"):
        hosted_config.configured_demo()
    monkeypatch.setenv("HOSTED_ASSISTANT_STUDY_AUTHORIZED", "true")
    with pytest.raises(ValueError, match="terms, key"):
        hosted_config.configured_demo()
    monkeypatch.setenv("HOSTED_ASSISTANT_GROQ_ZDR_CONFIRMED", "true")
    monkeypatch.setenv("GROQ_API_KEY", "mock-key")
    demo = hosted_config.configured_demo()
    assert isinstance(demo.assistant, StudyAssistant)
    assert demo.ledger.remaining() == 16 and not demo.ledger.directory.exists()
    for model in GROQ_MODELS:
        if model != _MODEL and model.endswith("20b"):
            monkeypatch.setenv(
                "HOSTED_ASSISTANT_MODEL_ORDER", f"groq:{model}:extract_intent+explain_general"
            )
            with pytest.raises(ValueError, match="terms, key"):
                hosted_config.configured_demo()


def test_reuses_assistant_route_and_rechecks_authorization(monkeypatch, test_settings):
    calls = []
    demo = _study(calls)
    settings = test_settings.model_copy(
        update={
            "HOSTED_ASSISTANT_DEMO_ENABLED": True,
            "KUNDALI_FRONTEND_ORIGIN": "http://127.0.0.1:3000",
        }
    )
    app = create_app(settings)
    app.state.hosted_assistant_demo = hosted_config.HostedDemo(demo, {}, demo.ledger)
    actor = SimpleNamespace(role="user", id=uuid4())
    checks = []

    def check(db, owner_id):
        assert owner_id == actor.id
        checks.append(owner_id)

    monkeypatch.setattr(hosted_assistant, "recheck_chat_account", check)
    app.dependency_overrides[get_current_user] = lambda: actor
    app.dependency_overrides[get_db] = lambda: SimpleNamespace(rollback=lambda: None)
    path = "/api/v1/assistant-academic"
    with TestClient(app, base_url="http://127.0.0.1:8000", client=("127.0.0.1", 14182)) as client:
        choices = client.get(f"{path}/cases").json()
        assert {case["id"] for case in choices} == {
            "select-en",
            "select-ne",
            "select-roman",
            "select-mixed",
        }
        assert client.post(f"{path}/run", json={"case_id": "en-planet"}).status_code == 404
        assert (
            client.post(
                f"{path}/run", json={"case_id": "select-en", "question": "private"}
            ).status_code
            == 422
        )
        response = client.post(f"{path}/run", json={"case_id": "select-en"})
        assert response.headers["cache-control"] == "no-store"
        assert response.json()["mode"] == "model_assisted"
    assert len(checks) == 2 and len(calls) == 1


def test_study_route_requires_isolated_restricted_database(monkeypatch, test_settings):
    demo = _study([])
    monkeypatch.setattr(
        "app.main.configured_demo", lambda: hosted_config.HostedDemo(demo, {}, demo.ledger)
    )
    settings = test_settings.model_copy(update={"HOSTED_ASSISTANT_DEMO_ENABLED": True})
    with pytest.raises(RuntimeError, match="isolated academic demo"):
        create_app(settings)
    local = settings.model_copy(
        update={
            "DATABASE_URL": "postgresql+psycopg://kundali_dev_app@127.0.0.1:5448/kundali_academic_demo",
            "KUNDALI_DB_CA_FILE": "D:/synthetic/ca.crt",
        }
    )
    assert create_app(local).state.hosted_assistant_demo.assistant is demo
