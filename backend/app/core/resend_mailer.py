"""Resend REST transport. Provider data stays inside this module."""

import json
from uuid import UUID

import httpx

from app.core.mailer import DeliveryResult, DeliveryState, EmailMessage

_SEND_EMAIL_URL = "https://api.resend.com/emails"
_MAX_RESPONSE_BYTES = 8192


def _response_object(response: httpx.Response) -> dict[str, object]:
    data = bytearray()
    for chunk in response.iter_bytes(chunk_size=4096):
        data.extend(chunk)
        if len(data) > _MAX_RESPONSE_BYTES:
            return {}
    try:
        parsed = json.loads(data)
    except (ValueError, RecursionError):
        return {}
    return parsed if isinstance(parsed, dict) else {}


def _retry_after(response: httpx.Response) -> int | None:
    for name in ("Retry-After", "ratelimit-reset"):
        value = response.headers.get(name, "").strip()
        if value.isascii() and value.isdecimal():
            # Larger waits exceed every eligible job lifetime.
            return int(value) if len(value) <= 6 else 86400
    return None


class ResendMailer:
    def __init__(
        self, *, api_key: str, timeout_seconds: float, transport: httpx.BaseTransport | None = None
    ) -> None:
        self._client = httpx.Client(
            headers={"Authorization": f"Bearer {api_key}"},
            timeout=httpx.Timeout(timeout_seconds),
            verify=True,
            follow_redirects=False,
            trust_env=False,
            transport=transport,
        )

    def close(self) -> None:
        self._client.close()

    def send(self, message: EmailMessage, delivery_id: UUID) -> DeliveryResult:
        if not message.sender:
            return DeliveryResult(DeliveryState.REJECTED)
        payload: dict[str, str | list[str]] = {
            "from": message.sender,
            "to": [message.recipient],
            "subject": message.subject,
            "text": message.text,
            "html": message.html,
        }
        if message.reply_to:
            payload["reply_to"] = message.reply_to
        try:
            with self._client.stream(
                "POST",
                _SEND_EMAIL_URL,
                headers={"Idempotency-Key": f"kundali/{delivery_id}"},
                json=payload,
            ) as response:
                if response.status_code == 429:
                    return DeliveryResult(DeliveryState.THROTTLED, _retry_after(response))
                if response.status_code in {408, 425} or response.status_code >= 500:
                    return DeliveryResult(DeliveryState.RETRY, _retry_after(response))
                if response.status_code == 409:
                    if _response_object(response).get("name") == "concurrent_idempotent_requests":
                        return DeliveryResult(DeliveryState.RETRY, _retry_after(response))
                if response.is_success:
                    identifier = _response_object(response).get("id")
                    if isinstance(identifier, str) and 0 < len(identifier.strip()) <= 128:
                        return DeliveryResult(DeliveryState.ACCEPTED)
                    return DeliveryResult(DeliveryState.RETRY)
        except httpx.HTTPError:
            return DeliveryResult(DeliveryState.RETRY)
        return DeliveryResult(DeliveryState.REJECTED)
