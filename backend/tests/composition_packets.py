"""Rehearse one fixed synthetic evaluation. No external input, credentials or transport."""

import hashlib
import json
from typing import Any

from app.ai.composition import evidence, packet
from app.api.schemas.chat import MultipartChatResponse
from tests.composition_lab import ask

ORDER = (
    (0, False),
    (1, False),
    (2, False),
    (3, False),
    (4, False),
    (5, False),
    (6, True),
    (7, True),
)
INSTRUCTION = (
    "Compose a concise conversational reply in the specified language. "
    "For each claim in order copy fact and source unchanged and copy exactly one of its "
    "sentences into text. Prefer fluent local wording, connect adjacent facts without "
    "repeating the introduction, and keep all uncertainty. No additions or translation. "
    "Sources are shown separately by the application."
)
ITEM = {
    "type": "object",
    "additionalProperties": False,
    "properties": {key: {"type": "string"} for key in ("fact", "source", "text")},
    "required": ["fact", "source", "text"],
}
SCHEMA = {
    "type": "object",
    "additionalProperties": False,
    "properties": {"claims": {"type": "array", "items": ITEM}},
    "required": ["claims"],
}


def rehearsal() -> tuple[bytes, ...]:
    bodies = []
    for index, approximate in ORDER:
        baseline = MultipartChatResponse.model_validate(ask(index, False, approximate))
        rows = evidence(baseline)
        if baseline.outcome != "answered" or not rows:
            raise ValueError("Missing synthetic evidence")
        request: dict[str, Any] = {
            "model": "openai/gpt-oss-120b",
            "messages": [
                {"role": "system", "content": INSTRUCTION},
                {"role": "user", "content": packet(baseline.language, rows)},
            ],
            "stream": False,
            "temperature": 0,
            "max_completion_tokens": 1024,
            "response_format": {
                "type": "json_schema",
                "json_schema": {"name": "composition", "strict": True, "schema": SCHEMA},
            },
        }
        body = json.dumps(
            request, ensure_ascii=False, sort_keys=True, separators=(",", ":")
        ).encode()
        if len(body) > 3072:
            raise ValueError("Oversize rehearsal")
        bodies.append(body)
    return tuple(bodies)


def digest(bodies: tuple[bytes, ...]) -> str:
    return hashlib.sha256(b"\n".join(bodies)).hexdigest()


if __name__ == "__main__":
    batch = rehearsal()
    print(digest(batch), list(map(len, batch)))
