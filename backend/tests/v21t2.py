"""Synthetic rehearsal. The application never receives a provider key."""

import json
from collections.abc import Callable
from hashlib import sha256
from pathlib import Path
from threading import Lock

from fastapi import FastAPI

from app.ai.conversation_context import Reference
from app.ai.hosted_selector import MODEL, GroqSelector, adapt_selector, packet
from app.ai.semantic_fallback import options
from app.ai.tool_scope import natal
from app.ai.validator import decode_response
from app.knowledge.provenance import canonical_bytes
from app.main import create_app

CASES = Path(__file__).with_name("fixtures") / "v21t2.json"

# Fixed successful fast-path parents. Bind only the subject and property.
PARENTS = {1: ("Jupiter", "house"), 4: ("Mars", "sign")}


def packets() -> dict[int, bytes]:
    if sha256(CASES.read_text(encoding="utf8").encode()).hexdigest() != (
        "062a670d1235096002174c0dc073df3cdde5b8fcd68821879991df49682a9f48"
    ):
        raise ValueError("Frozen cases changed")
    result = {}
    for i, (_, text, parent, _) in enumerate(json.loads(CASES.read_bytes()), 1):
        if i not in (2, 5, *range(6, 17)):
            continue
        focus = (Reference.capture(natal(*PARENTS[parent])),) if parent else ()
        menu = options(text, focus)
        if not menu or not menu.operations:
            raise ValueError(f"No menu for slot {i}")
        result[i] = packet(menu.request(text))
    digest = sha256(b"\n".join(result.values())).hexdigest()
    if digest != "e20832913eb50ed0c1290a570b2917c28ea972089be1dc4281bf384583435dc0":
        raise ValueError("Synthetic batch changed")
    return result


class FrozenBatch:
    """One sequential pass. The separately authorized operator must reserve before I/O."""

    def __init__(self, exchange: Callable[[bytes], bytes]):
        bodies = tuple(packets().values())
        self._remaining = iter(bodies)
        self._lock = Lock()
        self._halted = False
        self._selector = GroqSelector(exchange, frozenset(sha256(b).hexdigest() for b in bodies))

    def __call__(self, packet: bytes) -> bytes:
        with self._lock:
            if self._halted or next(self._remaining, None) != packet:
                self._halted = True
                raise ValueError("Unexpected or repeated slot")
            self._halted = True
            content = self._selector(packet)
            choices = json.loads(packet)["response_format"]["json_schema"]["schema"]["properties"]
            allowed = choices["choice"]["enum"]
            _, result = decode_response(content)
            if (
                not isinstance(result, dict)
                or set(result) != {"choice"}
                or result["choice"] not in allowed
            ):
                raise ValueError("Invalid choice")
            self._halted = False
            return content


def mock_exchange(body: bytes) -> bytes:
    """Simulate a cooperative selector, without reading answer keys or chart facts."""
    packet = json.loads(body)
    labels = packet["response_format"]["json_schema"]["schema"]["properties"]["choice"]["enum"]
    question = json.loads(packet["messages"][1]["content"])["question"].lower()
    choice = labels[0]
    if "dates" in labels and any(word in question for word in ("left", "sakin", "almost")):
        choice = "dates"
    return canonical_bytes(
        {
            "model": MODEL,
            "choices": [
                {"finish_reason": "stop", "message": {"content": json.dumps({"choice": choice})}}
            ],
        }
    )


def mock_app() -> FastAPI:
    app = create_app()
    # Additional development turns remain local to the mock. Never add them to packets().
    development = [
        ("Actually, swap that for Saturn", (Reference.capture(natal("Moon", "sign")),)),
        ("Is my AD almost over?", ()),
    ]
    bodies = list(packets().values())
    for question, focus in development:
        menu = options(question, focus)
        if menu:
            bodies.append(packet(menu.request(question)))
    pinned = frozenset(sha256(body).hexdigest() for body in bodies)
    app.state.semantic_selector = adapt_selector(GroqSelector(mock_exchange, pinned))
    return app
