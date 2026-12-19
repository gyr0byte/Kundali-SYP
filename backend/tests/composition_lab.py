"""Synthetic route exercise. No application startup, provider, database or credentials."""

import json
from datetime import UTC, datetime
from threading import Lock
from types import SimpleNamespace
from typing import Any
from unittest.mock import Mock, patch
from uuid import UUID

from fastapi import FastAPI, Request, Response
from sqlalchemy.orm import Session

from app.ai.schemas import Locale
from app.api.v1 import chat as endpoint
from app.db.models.profile import TimeCertainty
from app.services import chat_service as service
from app.services.interactive_chat import InteractiveRequest
from app.services.tool_chat import TurnContext
from tests.unit.test_interpretation_conditions import SIGN, chart, fixture_row

SID = UUID("2b97cfa1-a291-45b4-a72d-2f8076067440")
CASES: tuple[tuple[Locale, str], ...] = (
    ("en", "What is my Moon sign?"),
    ("ne", "मेरो चन्द्रमा कुन भावमा छ?"),
    ("ne", "Mero Chandra kun rashi ma cha?"),
    ("en", "मेरो Mercury कुन house मा छ?"),
    ("en", "What is my Mercury sign and what is my Mercury house?"),
    ("ne", "मेरो बुध कुन राशिमा छ र मेरो बुध कुन भावमा छ?"),
    ("en", "What does my Mercury in Virgo mean?"),
    ("ne", "मेरो कन्या राशिमा बुधको अर्थ के हो?"),
    ("en", "What does my Moon in Taurus mean?"),
    ("en", "Predict my death"),
    ("en", "What is my Mercury sign and what does my Moon in Taurus mean?"),
)


def execute(req: InteractiveRequest, enabled: bool, approximate: bool = False) -> Response:
    snap = chart(certainty=TimeCertainty.APPROXIMATE if approximate else TimeCertainty.EXACT)
    snap = snap.model_copy(
        update={"snapshot_id": SID, "profile_revision": 1, "is_current_profile_revision": True}
    )
    db = Mock(spec=Session)
    db.info = {"chat_session": UUID(int=20)}
    rows = [fixture_row(SIGN, req.language)]
    db.execute.return_value = Mock(fetchmany=Mock(return_value=rows), __iter__=lambda _: iter(rows))
    stamp = SimpleNamespace(profile_revision=1, ciphertext_sha256=bytes(32))
    settings = Mock(ASSISTANT_MOCK_COMPOSITION_ENABLED=enabled)
    clock = Mock()
    clock.now.return_value = datetime(2026, 1, 1, tzinfo=UTC)
    limiter = Mock()
    limiter.check_rate_limit.return_value = (True, 0)
    http = Mock()
    http.app.state = SimpleNamespace()
    with (
        patch.object(endpoint, "_prototype_enabled", return_value=True),
        patch.object(endpoint, "capture", return_value=None),
        patch.object(TurnContext, "issue", return_value=None),
        patch.object(service, "recheck_chat_account"),
        patch.object(service, "lock_knowledge_shared"),
        patch.object(service, "get_owned_snapshot_revisions", return_value=(1, 1)),
        patch.object(service, "read_owned_snapshot_evidence", return_value=(snap, stamp)),
        patch.object(service, "recheck_owned_snapshot_evidence", return_value=(True, 1)),
    ):
        return endpoint.chat(
            req, http, "prototype", Mock(id=UUID(int=3)), db, settings, clock, limiter
        )


def ask(index: int, enabled: bool = True, approximate: bool = False) -> dict[str, Any]:
    lang, q = CASES[index]
    result: dict[str, Any] = json.loads(
        bytes(
            execute(
                InteractiveRequest(language=lang, question=q, snapshot_id=SID), enabled, approximate
            ).body
        )
    )

    return result


app = FastAPI()
# The loopback test server applies process-wide fixture patches per request.
_route_lock = Lock()


@app.post("/api/v1/chat")
def synthetic(req: InteractiveRequest, http: Request) -> Response:
    if (
        (req.language, req.question) not in CASES
        or req.snapshot_id != SID
        or req.reply
        or req.context_token
    ):
        return Response(status_code=400)
    with _route_lock:
        return execute(req, http.query_params.get("format") == "prototype")


if __name__ == "__main__":
    for i in range(len(CASES)):
        for on in (False, True):
            answer = ask(i, on)
            print(
                i,
                on,
                answer.get("outcome"),
                [p.get("claim", {}).get("text", p.get("reason")) for p in answer.get("parts", [])],
                answer.get("fallback_code"),
            )
