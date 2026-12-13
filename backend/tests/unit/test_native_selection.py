import json
from typing import Any

import httpx
import pytest
from langsmith import tracing_context
from pydantic import SecretStr

from app.ai.hosted_transport import RestAdapter
from app.ai.llm_adapter import HostedAttempt, Operation, ProviderError, ProviderFailure
from app.ai.native_selection import select
from app.ai.provider_gateway import HostedGateway, HostedRegistration
from app.ai.reading_contract import MODEL


def call(
    ident: str = "one", name: str = "get_active_dasha", raw: str = '{"level":"MD"}'
) -> dict[str, Any]:
    return dict(type="function", id=ident, function=dict(name=name, arguments=raw))


def envelope(calls: list[dict[str, Any]], content: str | None = None) -> dict[str, Any]:
    return dict(
        model=MODEL,
        choices=[
            dict(
                finish_reason="tool_calls" if calls else "stop",
                message=dict(role="assistant", tool_calls=calls, content=content),
            )
        ],
        usage=dict(prompt_tokens=900, completion_tokens=24, total_tokens=924),
    )


@pytest.mark.parametrize(
    "mode",
    [
        "ok",
        "unknown",
        "empty",
        "CLARIFY",
        "ABSTAIN",
        "refusal",
        "bad",
        "duplicate",
        "duplicate_id",
        "duplicate_key",
        "extra",
        "timeout",
        "rate",
        "many",
        "mixed",
        "malformed",
    ],
)
def test_transport(mode: str) -> None:
    reserved: list[int] = []
    attempts: list[HostedAttempt] = []

    def send(request: httpx.Request) -> httpx.Response:
        assert reserved == [1]
        data = json.loads(request.content)
        assert len(data["tools"]) == 9 and "response_format" not in data
        assert data["tool_choice"] == "auto" and data["max_completion_tokens"] == 1536
        if mode == "timeout":
            raise httpx.ReadTimeout("test")
        if mode == "rate":
            return httpx.Response(429)
        second = call("two", raw='{"level":"AD"}')
        rows: dict[str, list[dict[str, Any]]] = {
            "ok": [call(), second],
            "unknown": [call(name="execute")],
            "bad": [call(raw='{"level":1}')],
            "duplicate": [call(), call("two")],
            "duplicate_id": [call(), dict(second, id="one")],
            "duplicate_key": [call(raw='{"level":"PD","level":"AD"}')],
            "extra": [call(raw='{"level":"MD","owner":"other"}')],
            "many": [call()] * 4,
            "mixed": [call()],
            "malformed": [{}],
        }
        result = envelope(
            rows.get(mode, []), mode if mode in ("CLARIFY", "ABSTAIN", "mixed") else None
        )
        if mode == "refusal":
            result["choices"][0]["message"]["refusal"] = "refused"
        return httpx.Response(200, json=result)

    adapter = RestAdapter("groq", MODEL, SecretStr("mock"), httpx.MockTransport(send), True, True)
    gateway = HostedGateway((HostedRegistration(adapter, frozenset({Operation.SELECT_TOOLS})),), 1)

    def reserve() -> bool:
        reserved.append(1)
        return True

    with tracing_context(enabled=False):
        if mode in ("ok", "CLARIFY", "ABSTAIN", "empty"):
            result = select(gateway, b"{}", reserve, attempts)
            assert attempts[0].usage.total_tokens == 924
            if mode == "ok":
                assert [item["id"] for item in result.tool_calls] == ["one", "two"]
            else:
                assert result.content == mode.upper() and not result.tool_calls
        else:
            with pytest.raises(ProviderError) as exc:
                select(gateway, b"{}", reserve, attempts)
            assert exc.value.reason == {
                "timeout": ProviderFailure.TIMEOUT,
                "rate": ProviderFailure.RATE_LIMIT,
                "refusal": ProviderFailure.SAFETY_REFUSAL,
            }.get(mode, ProviderFailure.INVALID_RESPONSE)
    assert len(attempts) == gateway.attempts == 1
