"""The hosted boundary exercises real request/response adapters against mock transports."""

import asyncio
import json
from concurrent.futures import ThreadPoolExecutor
from types import SimpleNamespace

import httpx
import pytest
from fastapi.testclient import TestClient
from pydantic import SecretStr

from app.ai import hosted_assistant, hosted_config
from app.ai.evaluate_hosted_assistant import evaluate
from app.ai.hosted_assistant import FIXTURE_SHA256, HostedAssistant, load_manifest
from app.ai.hosted_config import DispatchLedger, configured_demo
from app.ai.hosted_transport import GEMINI_MODELS, GROQ_MODELS, RestAdapter
from app.ai.llm_adapter import ProviderError, ProviderFailure
from app.ai.provider_gateway import HostedGateway, HostedRegistration, Operation
from app.core.dependencies import get_current_user, get_db
from app.main import create_app

_KEY = "fake-transport-only"
_OPS = frozenset({Operation.EXTRACT_INTENT, Operation.EXPLAIN_GENERAL})
_CASES = load_manifest().cases
_SATURN = _CASES[0]
_VENUS = _CASES[1]
_INTENT = {"action": "resolve", "topic": "planet_general", "entity": "Venus", "span": _VENUS.span}
_SELECTION = {"action": "select", "passage_id": "p2"}


@pytest.fixture(autouse=True)
def no_live_transport(monkeypatch):
    async def reject(*_args, **_kwargs):
        pytest.fail("Attempted non-mocked HTTP dispatch")

    monkeypatch.setattr(httpx.AsyncHTTPTransport, "handle_async_request", reject)
    for name in hosted_config.HOSTED_ENV_NAMES:
        monkeypatch.delenv(name, raising=False)


def _reply(provider, value):
    content = (
        json.dumps(value, ensure_ascii=False) if not isinstance(value, bytes) else value.decode()
    )
    if provider == "groq":
        return httpx.Response(
            200,
            json={
                "choices": [{"finish_reason": "stop", "message": {"content": content}}],
                "usage": {"prompt_tokens": 22, "completion_tokens": 14, "total_tokens": 36},
            },
        )
    return httpx.Response(
        200,
        json={
            "candidates": [{"finishReason": "STOP", "content": {"parts": [{"text": content}]}}],
            "usageMetadata": {
                "promptTokenCount": 22,
                "candidatesTokenCount": 14,
                "totalTokenCount": 36,
            },
        },
    )


def _adapter(provider, model, handler, ops=_OPS):
    return HostedRegistration(
        RestAdapter(provider, model, SecretStr(_KEY), httpx.MockTransport(handler)),
        ops,
    )


def _script(provider, model, calls, *results, ops=_OPS):
    remaining = iter(results)

    async def handler(request):
        calls.append((provider, model, request))
        value = next(remaining)
        if isinstance(value, Exception):
            raise value
        return value if isinstance(value, httpx.Response) else _reply(provider, value)

    return _adapter(provider, model, handler, ops=ops)


@pytest.mark.parametrize(
    ("provider", "model"), [("groq", m) for m in GROQ_MODELS] + [("gemini", GEMINI_MODELS[0])]
)
def test_strict_api_contract_for_each_model(provider, model):
    calls = []
    entry = _script(provider, model, calls, _INTENT, _SELECTION)
    result = asyncio.run(HostedAssistant(HostedGateway((entry,), 2)).run(_VENUS.id))
    assert result.mode == "model_assisted"
    assert result.answer.passage == _VENUS.passages[1]
    assert result.answer.citation_id == "synthetic-hosted-assistant@1/venus-nepali-2@1"
    assert result.baseline_exact_target is False
    assert [a.usage.total_tokens for a in result.attempts] == [36, 36]
    for step, (_, _, request) in enumerate(calls):
        wire = json.loads(request.content)
        assert request.url.scheme == "https" and not request.url.query
        assert request.method == "POST" and "cookie" not in request.headers
        assert _KEY not in request.content.decode()
        if provider == "groq":
            assert str(request.url) == "https://api.groq.com/openai/v1/chat/completions"
            assert request.headers["authorization"] == f"Bearer {_KEY}"
            assert wire["model"] == model
            assert wire["reasoning_effort"] == ("none" if model == GROQ_MODELS[0] else "low")
            assert wire["response_format"]["json_schema"]["strict"] is True
            schema = wire["response_format"]["json_schema"]["schema"]
            packet = json.loads(wire["messages"][1]["content"])
        else:
            assert request.url.host == "generativelanguage.googleapis.com"
            assert request.url.path.endswith(f"/{model}:generateContent")
            assert request.headers["x-goog-api-key"] == _KEY
            assert "authorization" not in request.headers
            schema = wire["generationConfig"]["responseJsonSchema"]
            packet = json.loads(wire["contents"][0]["parts"][0]["text"])
        assert schema["additionalProperties"] is False
        if step == 0:
            assert packet == {"locale": "ne", "question": _VENUS.question}
        else:
            assert packet == {
                "locale": "ne",
                "question": _VENUS.question,
                "topic": _VENUS.target.model_dump(),
                "passages": [
                    {"passage_id": f"p{i}", "text": text}
                    for i, text in enumerate(_VENUS.passages, 1)
                ],
            }
        assert "citation_id" not in request.content.decode()


def test_mock_bilingual_evaluation_and_ineligible_case_gate():
    by_question = {case.question: case for case in _CASES if case.target is not None}

    async def fixture_reply(request):
        packet = json.loads(json.loads(request.content)["messages"][1]["content"])
        case = by_question[packet["question"]]
        data = (
            {
                "action": "select",
                "passage_id": f"p{case.preferred}",
            }
            if "passages" in packet
            else {
                "action": "resolve",
                "topic": case.target.topic,
                "span": case.span,
                "entity": next(str(v) for k, v in case.target.model_dump().items() if k != "topic"),
            }
        )
        return _reply("groq", data)

    entry = _adapter("groq", GROQ_MODELS[0], fixture_reply)
    report = asyncio.run(evaluate(HostedAssistant(HostedGateway((entry,), 16)), "mock"))
    assert report["baseline_exact_targets"] == {"matches": 1, "count": 4, "rate": 0.25}
    assert report["model_exact_targets"]["matches"] == 3
    assert report["model_validated_outputs"]["matches"] == 7
    assert report["model_relevance"]["matches"] == report["citation_integrity"]["matches"] == 4
    assert report["residual_answerable_coverage"]["matches"] == 3
    assert report["correct_control_abstention"]["matches"] == 5
    assert report["control_dispatches"] == 0
    assert report["reported_total_tokens"] == 252
    assert {row["style"] for row in report["cases"] if row["final_answered"]} == {
        "en",
        "ne",
        "roman-ne",
        "mixed",
    }
    comparison = asyncio.run(
        evaluate(HostedAssistant(HostedGateway((entry,), 3)), "mock", comparison=True)
    )
    assert comparison["model_exact_targets"]["matches"] == 2
    assert comparison["selection_preferred"]["matches"] == 1
    assert comparison["dispatch_outcomes"] == {"accepted": 3}
    assert comparison["control_dispatches"] == 0


@pytest.mark.parametrize(
    ("response", "failure"),
    [
        (httpx.Response(429, headers={"Retry-After": "120"}), "rate_limit"),
        (httpx.Response(503), "unavailable"),
        (httpx.Response(404), "retired"),
        (httpx.ConnectError("mock"), "transport"),
        ({"action": "resolve"}, "invalid_response"),
        (b'{"action":', "invalid_response"),
        (httpx.Response(400, json={"error": {"code": "json_validate_failed"}}), "invalid_response"),
    ],
)
def test_ordered_same_or_cross_provider_fallback_with_cooldowns(response, failure):
    calls = []
    first = _script("groq", GROQ_MODELS[0], calls, response, _SELECTION)
    second = _script("groq", GROQ_MODELS[1], calls, _INTENT, _SELECTION)
    gemini = _script("gemini", GEMINI_MODELS[0], calls, _INTENT, _SELECTION)
    gateway = HostedGateway((first, second, gemini), 16)
    result = asyncio.run(HostedAssistant(gateway).run(_VENUS.id))
    assert result.mode == "model_assisted"
    assert result.attempts[0].outcome == failure
    assert result.attempts[1].provider == ("gemini" if failure == "rate_limit" else "groq")
    assert bool(gateway.provider_cooldowns) == (failure == "rate_limit")
    assert bool(gateway.model_cooldowns) == (failure in {"retired", "unavailable"})
    if failure == "invalid_response":
        detail = (
            "provider_schema"
            if isinstance(response, httpx.Response)
            else ("json_decode" if isinstance(response, bytes) else "output_schema")
        )
        assert result.attempts[0].detail == detail
    if failure == "rate_limit":
        assert all(model != GROQ_MODELS[1] for _, model, _ in calls)


@pytest.mark.parametrize(
    ("response", "failure"),
    [
        (httpx.Response(403), "configuration"),
        (httpx.Response(302, headers={"location": "https://denied.invalid/"}), "integrity"),
        (
            httpx.Response(
                200,
                json={
                    "choices": [{"finish_reason": "content_filter", "message": {"content": ""}}],
                },
            ),
            "safety_refusal",
        ),
        (
            {"action": "resolve", "topic": "chart", "entity": "Saturn", "span": "Saturn"},
            "integrity",
        ),
        ({**_INTENT, "span": "Mars"}, "integrity"),
        ({**_INTENT, "entity": "Mars"}, "integrity"),
        ({**_INTENT, "private_chart": "sentinel"}, "integrity"),
        (httpx.ReadTimeout("mock"), "timeout"),
        (httpx.ReadError("mock"), "transport_uncertain"),
    ],
)
def test_intent_refusal_or_integrity_never_hops(response, failure):
    calls = []
    entries = (
        _script("groq", GROQ_MODELS[0], calls, response),
        _script("gemini", GEMINI_MODELS[0], calls),
    )
    result = asyncio.run(HostedAssistant(HostedGateway(entries, 16)).run(_VENUS.id))
    assert len(calls) == 1 and result.decision == failure and result.mode == "fallback"
    assert result.answer == result.baseline and not result.answer.passage


@pytest.mark.parametrize(
    "quote",
    [
        {**_SELECTION, "quote": "A fabricated claim."},
        {**_SELECTION, "passage_id": ""},
        {**_SELECTION, "passage_id": "p100"},
        {**_SELECTION, "citation_id": "forged@1"},
    ],
)
def test_forged_explanation_never_hops_or_reaches_display(quote):
    calls = []
    entries = (
        _script("groq", GROQ_MODELS[0], calls, quote),
        _script("gemini", GEMINI_MODELS[0], calls),
    )
    result = asyncio.run(HostedAssistant(HostedGateway(entries, 16)).run(_SATURN.id))
    assert len(calls) == 1 and result.answer == result.baseline
    assert result.decision == "integrity" and result.mode == "fallback"
    assert result.attempts[0].operation == Operation.EXPLAIN_GENERAL
    assert result.attempts[0].detail in {"selection_id_not_offered", "selection_extra_fields"}


def test_explicit_abstention_and_operation_permits():
    calls = []
    intent_only = frozenset({Operation.EXTRACT_INTENT})
    abstain = {"action": "abstain", "topic": "none", "entity": "", "span": ""}
    entries = (
        _script("groq", GROQ_MODELS[0], calls, abstain, _INTENT, ops=intent_only),
        _script(
            "gemini",
            GEMINI_MODELS[0],
            calls,
            _SELECTION,
            ops=frozenset({Operation.EXPLAIN_GENERAL}),
        ),
    )

    async def run():
        demo = HostedAssistant(HostedGateway(entries, 16))
        return await demo.run(_VENUS.id), await demo.run(_VENUS.id)

    first, second = asyncio.run(run())
    assert first.decision == "model_abstained" and len(first.attempts) == 1
    assert second.mode == "model_assisted"
    assert [a.provider for a in second.attempts] == ["groq", "gemini"]


def test_selected_passage_is_checked_again_before_release(monkeypatch):
    grounded = hosted_assistant._ground
    calls = []

    async def render(question, locale, matches):
        if calls and len(matches) == 1:
            return hosted_assistant.Answer(None, None, None, "Synthetic evidence unavailable")
        return await grounded(question, locale, matches)

    monkeypatch.setattr(hosted_assistant, "_ground", render)
    entry = _script("groq", GROQ_MODELS[0], calls, _SELECTION)
    result = asyncio.run(HostedAssistant(HostedGateway((entry,), 1)).run(_SATURN.id))
    assert result.answer == result.baseline
    assert result.decision == "integrity"
    assert result.hosted_relevant is None


def test_provider_budget_and_absolute_deadline():
    calls = []
    entries = (
        _script("groq", GROQ_MODELS[0], calls, httpx.Response(502)),
        _script("groq", GROQ_MODELS[1], calls, httpx.Response(502)),
        _script("gemini", GEMINI_MODELS[0], calls),
    )
    result = asyncio.run(HostedAssistant(HostedGateway(entries, 16)).run(_SATURN.id))
    assert result.mode == "fallback" and len(result.attempts) == len(calls) == 2
    single = _script("groq", GROQ_MODELS[0], calls, _INTENT)
    result = asyncio.run(HostedAssistant(HostedGateway((single,), 1)).run(_VENUS.id))
    assert result.decision == "attempt_budget" and len(result.attempts) == 1

    async def blocked(request):
        await asyncio.sleep(10)
        pytest.fail("Absolute deadline did not cancel the transport")

    slow = _adapter("groq", GROQ_MODELS[0], blocked)

    async def dispatch():
        trace = []
        gateway = HostedGateway((slow, entries[-1]), 16)
        with pytest.raises(ProviderError) as caught:
            await gateway.run(
                Operation.EXTRACT_INTENT,
                "mock",
                b"{}",
                {},
                str,
                trace,
                timeout_seconds=0.02,
            )
        assert caught.value.reason == ProviderFailure.TIMEOUT
        assert [a.outcome for a in trace] == ["timeout"]

    asyncio.run(dispatch())


def test_configuration_opt_in_missing_credentials_and_atomic_quota(monkeypatch, tmp_path):
    monkeypatch.setattr(hosted_config, "_LEDGER", tmp_path / "ledger")
    monkeypatch.setenv(
        "HOSTED_ASSISTANT_MODEL_ORDER",
        (f"groq:{GROQ_MODELS[0]}:extract_intent,gemini:{GEMINI_MODELS[0]}:explain_general"),
    )
    monkeypatch.setenv("HOSTED_ASSISTANT_GROQ_ZDR_CONFIRMED", "true")
    monkeypatch.setenv("HOSTED_ASSISTANT_GEMINI_UNPAID_TERMS_ACCEPTED", "true")
    monkeypatch.setenv("GROQ_API_KEY", _KEY)
    assert configured_demo().state["groq", GROQ_MODELS[0]] == "approval_required"
    monkeypatch.setenv("HOSTED_ASSISTANT_FIXTURE_SHA256", FIXTURE_SHA256)
    monkeypatch.setenv("HOSTED_ASSISTANT_FREE_TIER_CALLS", "4")
    demo = configured_demo()
    assert demo.state["groq", GROQ_MODELS[0]] == "ready"
    assert demo.state["gemini", GEMINI_MODELS[0]] == "missing_key"
    assert _KEY not in json.dumps(demo.status())
    assert _KEY not in repr(demo.assistant.gateway.registrations)
    ledger = demo.ledger
    with ThreadPoolExecutor(max_workers=8) as pool:
        successes = list(pool.map(lambda _index: ledger.reserve(), range(12)))
    assert sum(successes) == 4
    assert DispatchLedger(ledger.directory, 4).remaining() == 0
    assert not configured_demo().ledger.reserve()


def test_loopback_http_authorization_body_and_no_store(test_settings):
    settings = test_settings.model_copy(
        update={
            "ENVIRONMENT": "test",
            "HOSTED_ASSISTANT_DEMO_ENABLED": True,
            "KUNDALI_FRONTEND_ORIGIN": "http://127.0.0.1:3000",
        }
    )
    local = create_app(settings)
    path = "/api/v1/assistant-academic"
    admin = "/api/v1/admin/assistant-academic"
    local.dependency_overrides[get_current_user] = lambda: None
    local.dependency_overrides[get_db] = lambda: None
    params = {"base_url": "http://127.0.0.1:8000", "client": ("127.0.0.1", 41101)}
    with TestClient(local, **params) as client:
        assert client.get(f"{path}/cases").status_code == 401
        local.dependency_overrides[get_current_user] = lambda: SimpleNamespace(role="user")
        response = client.get(f"{path}/cases")
        assert response.status_code == 200 and len(response.json()) == 4
        assert response.headers["cache-control"] == "no-store"
        assert client.get(admin).status_code == 403
        for headers in ({"X-Forwarded-For": "127.0.0.1"}, {"Origin": "http://127.0.0.1:9999"}):
            assert client.get(f"{path}/cases", headers=headers).status_code == 404
        assert client.post(f"{path}/run", json={"case_id": "private-control"}).status_code == 404
        invalid = client.post(f"{path}/run", json={"case_id": _SATURN.id, "question": "private"})
        assert invalid.status_code == 422 and '"private"' not in invalid.text
        assert (
            client.post(
                f"{path}/run",
                content=b"x" * 161,
                headers={"Content-Type": "application/json"},
            ).status_code
            == 413
        )
        answer = client.post(f"{path}/run", json={"case_id": _SATURN.id})
        assert answer.status_code == 200 and answer.json()["mode"] == "deterministic"
        local.dependency_overrides[get_current_user] = lambda: SimpleNamespace(role="admin")
        assert client.get(admin).json()["process_dispatches"] == 0
    with TestClient(local, base_url=params["base_url"], client=("192.0.2.40", 123)) as client:
        assert client.get(f"{path}/cases").status_code == 404
    for update in ({"HOSTED_ASSISTANT_DEMO_ENABLED": False}, {"ENVIRONMENT": "staging"}):
        with TestClient(create_app(settings.model_copy(update=update)), **params) as client:
            assert client.get(f"{path}/cases").status_code == 404
