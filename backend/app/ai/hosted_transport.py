"""REST adapters for the two reviewed, free-tier synthetic provider endpoints."""

import asyncio
import json
from dataclasses import dataclass
from datetime import UTC, datetime
from email.utils import parsedate_to_datetime
from typing import TYPE_CHECKING, Any

import httpx
from pydantic import SecretStr

from app.ai.llm_adapter import ProviderError, ProviderFailure
from app.ai.provider_gateway import HostedFailure, HostedUsage
from app.ai.validator import _invalid_constant, _unique_object
from app.knowledge.provenance import canonical_bytes

if TYPE_CHECKING:
    from app.ai.integrated_live import Ticket

GROQ_MODELS = ("qwen/qwen3.8-27b", "openai/gpt-oss-120b", "openai/gpt-oss-20b")
GEMINI_MODELS = ("gemini-3.5-flash-lite",)
_MAX_WIRE_BYTES = 32768
SELECTION_BYTES = 5120


def _retry_after(value: str) -> float:
    if value.isascii() and value.isdecimal() and len(value) <= 10:
        return float(value)
    try:
        return max(
            0.0, (parsedate_to_datetime(value).astimezone(UTC) - datetime.now(UTC)).total_seconds()
        )
    except (ValueError, TypeError, OverflowError):
        return 60.0


def _failure(status: int, headers: httpx.Headers, data: Any) -> ProviderError:
    if status == 429:
        return HostedFailure(
            ProviderFailure.RATE_LIMIT, _retry_after(headers.get("retry-after", ""))
        )
    if status in (401, 403):
        return ProviderError(ProviderFailure.CONFIGURATION)
    if status == 404:
        return ProviderError(ProviderFailure.RETIRED)
    if status in (500, 502, 503, 504, 498):
        return ProviderError(ProviderFailure.UNAVAILABLE)
    if status == 408:
        return ProviderError(ProviderFailure.TIMEOUT)
    error = data.get("error") if isinstance(data, dict) else None
    code = error.get("code") if isinstance(error, dict) else None
    if code in ("content_filter", "content_policy_violation"):
        return ProviderError(ProviderFailure.SAFETY_REFUSAL)
    if status == 400 and code == "json_validate_failed":
        return HostedFailure(ProviderFailure.INVALID_RESPONSE, detail="provider_schema")
    return ProviderError(ProviderFailure.INTEGRITY)


def _tokens(data: Any, key: str) -> int | None:
    value = data.get(key) if isinstance(data, dict) else None
    return value if type(value) is int and 0 <= value <= 2_000_000 else None


def _text(data: Any, groq: bool, native: bool = False) -> tuple[bytes, HostedUsage]:
    try:
        if groq:
            if len(data["choices"]) != 1:
                raise ValueError
            choice = data["choices"][0]
            message = choice["message"]
            if message.get("refusal") or choice["finish_reason"] == "content_filter":
                raise ProviderError(ProviderFailure.SAFETY_REFUSAL)
            if choice["finish_reason"] == "length":
                raise HostedFailure(ProviderFailure.INVALID_RESPONSE, detail="output_truncated")
            if native:
                if data["model"] != GROQ_MODELS[1] or message["role"] != "assistant":
                    raise ProviderError(ProviderFailure.INTEGRITY)
                return canonical_bytes(choice), HostedUsage(
                    *(
                        _tokens(data.get("usage"), k)
                        for k in ("prompt_tokens", "completion_tokens", "total_tokens")
                    )
                )
            if choice["finish_reason"] != "stop" or message.get("tool_calls"):
                raise ProviderError(ProviderFailure.INTEGRITY)
            result = message["content"]
            meta = data.get("usage")
            names = "prompt_tokens", "completion_tokens", "total_tokens"
        else:
            if data.get("promptFeedback", {}).get("blockReason"):
                raise ProviderError(ProviderFailure.SAFETY_REFUSAL)
            if len(data["candidates"]) != 1:
                raise ValueError
            choice = data["candidates"][0]
            if choice["finishReason"] in {
                "SAFETY",
                "BLOCKLIST",
                "PROHIBITED_CONTENT",
                "SPII",
                "RECITATION",
            }:
                raise ProviderError(ProviderFailure.SAFETY_REFUSAL)
            if choice["finishReason"] == "MAX_TOKENS":
                raise HostedFailure(ProviderFailure.INVALID_RESPONSE, detail="output_truncated")
            if choice["finishReason"] != "STOP":
                raise ProviderError(ProviderFailure.INTEGRITY)
            parts = choice["content"]["parts"]
            if len(parts) != 1 or parts[0].get("thought") or "functionCall" in parts[0]:
                raise ProviderError(ProviderFailure.INTEGRITY)
            result = parts[0]["text"]
            meta = data.get("usageMetadata")
            names = "promptTokenCount", "candidatesTokenCount", "totalTokenCount"
        if not isinstance(result, str) or not result.strip():
            raise ValueError
        return result.encode(), HostedUsage(*(_tokens(meta, key) for key in names))
    except (AttributeError, KeyError, IndexError, TypeError, ValueError):
        raise HostedFailure(ProviderFailure.INVALID_RESPONSE, detail="provider_envelope") from None


@dataclass(frozen=True, slots=True, repr=False)
class RestAdapter:
    provider_id: str
    model_id: str
    key: SecretStr
    mock: httpx.MockTransport | None = None
    reading: bool = False
    native: bool = False
    require_model: bool = False
    ticket: "Ticket | None" = None

    def _request(
        self, instruction: str, packet: bytes, schema: dict[str, object]
    ) -> tuple[str, dict[str, str], bytes]:
        token = self.key.get_secret_value()
        message = packet.decode("utf-8")
        if self.provider_id == "groq" and self.model_id in GROQ_MODELS:
            headers = {"authorization": f"Bearer {token}"}
            body: dict[str, object] = {
                "model": self.model_id,
                "max_completion_tokens": 1536 if self.reading else 384,
                "reasoning_effort": "none" if self.model_id == GROQ_MODELS[0] else "low",
                "messages": [
                    {"role": "system", "content": instruction},
                    {"role": "user", "content": message},
                ],
                "response_format": {
                    "type": "json_schema",
                    "json_schema": {
                        "name": "kundali_synthetic",
                        "strict": True,
                        "schema": schema,
                    },
                },
            }
            url = "https://api.groq.com/openai/v1/chat/completions"
        elif self.provider_id == "gemini" and self.model_id in GEMINI_MODELS:
            headers = {"x-goog-api-key": token}
            body = {
                "systemInstruction": {"parts": [{"text": instruction}]},
                "contents": [{"role": "user", "parts": [{"text": message}]}],
                "generationConfig": {
                    "maxOutputTokens": 384,
                    "responseMimeType": "application/json",
                    "responseJsonSchema": schema,
                    "thinkingConfig": {"thinkingLevel": "MINIMAL"},
                },
            }
            url = f"https://generativelanguage.googleapis.com/v1beta/models/{self.model_id}:generateContent"
        else:
            raise ProviderError(ProviderFailure.NOT_AUTHORIZED)
        if self.native:
            if not self.reading or set(schema) != {"tools"}:
                raise ProviderError(ProviderFailure.NOT_AUTHORIZED)
            del body["response_format"]
            body.update(tools=schema["tools"], tool_choice="auto")
        encoded = canonical_bytes(body)
        limit = SELECTION_BYTES if self.native else 5120
        if self.reading and (self.model_id != "openai/gpt-oss-120b" or len(encoded) > limit):
            raise ProviderError(ProviderFailure.NOT_AUTHORIZED)
        return url, headers, encoded

    async def send(
        self, instruction: str, packet: bytes, schema: dict[str, object], deadline: float
    ) -> tuple[bytes, HostedUsage]:
        if self.ticket is not None:
            from app.ai.integrated_live import Ticket

            if type(self.ticket) is not Ticket or self.mock is not None or not self.require_model:
                raise ProviderError(ProviderFailure.NOT_AUTHORIZED)
        elif self.native and type(self.mock) is not httpx.MockTransport:
            raise ProviderError(ProviderFailure.DISABLED)
        url, headers, body = self._request(instruction, packet, schema)
        left = deadline - asyncio.get_running_loop().time()
        if left <= 0:
            raise ProviderError(ProviderFailure.TIMEOUT)
        headers.update({"content-type": "application/json", "accept-encoding": "identity"})
        try:
            transport = self.mock or httpx.AsyncHTTPTransport(retries=0, trust_env=False)
            async with httpx.AsyncClient(
                transport=transport, trust_env=False, follow_redirects=False
            ) as client:
                timeout = httpx.Timeout(left, connect=min(2.0, left))
                if self.ticket is not None:
                    self.ticket.consume(url, body)
                async with client.stream(
                    "POST", url, headers=headers, content=body, timeout=timeout
                ) as response:
                    if self.ticket is not None:
                        self.ticket.observe(response)
                    if response.headers.get("content-encoding", "identity").lower() != "identity":
                        raise ProviderError(ProviderFailure.INTEGRITY)
                    if response.status_code not in (200, 400, 422):
                        raise _failure(response.status_code, response.headers, None)
                    raw = bytearray()
                    async for chunk in response.aiter_bytes():
                        if len(raw) + len(chunk) > _MAX_WIRE_BYTES:
                            raise ProviderError(ProviderFailure.INTEGRITY)
                        raw.extend(chunk)
                    try:
                        data = json.loads(
                            raw, object_pairs_hook=_unique_object, parse_constant=_invalid_constant
                        )
                    except (UnicodeError, ValueError, RecursionError):
                        reason = (
                            ProviderFailure.INVALID_RESPONSE
                            if response.status_code == 200
                            else ProviderFailure.INTEGRITY
                        )
                        raise HostedFailure(reason, detail="provider_json") from None
                    if response.status_code != 200:
                        raise _failure(response.status_code, response.headers, data)
                    if self.require_model and (
                        not isinstance(data, dict) or data.get("model") != self.model_id
                    ):
                        raise ProviderError(ProviderFailure.INTEGRITY)
                    return _text(data, self.provider_id == "groq", self.native)
        except (httpx.ConnectError, httpx.ConnectTimeout):
            raise ProviderError(ProviderFailure.TRANSPORT) from None
        except httpx.TimeoutException:
            raise ProviderError(ProviderFailure.TIMEOUT) from None
        except httpx.HTTPError:
            raise ProviderError(ProviderFailure.TRANSPORT_UNCERTAIN) from None
