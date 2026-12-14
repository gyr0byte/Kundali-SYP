"""Frozen developer proposals, never provided to the resolver or a model."""

import json
from types import SimpleNamespace
from unittest.mock import Mock
from uuid import UUID, uuid4

import httpx
import pytest
from fastapi import HTTPException

from app.ai.conversation_context import Reference
from app.ai.integrated_cases import CASES, prior_for
from app.ai.overview_scope import Topic
from app.ai.structured_intent import CONTRACT, Decision, assess, compile_response
from app.ai.tool_scope import Operation, natal, operation
from app.api.schemas.chat import ChatRequest
from app.core.clock import FrozenClock
from app.core.config import Settings
from app.services import chat_service
from app.services.structured_rehearsal import rehearse
from tests.unit.test_grounding import AT
from tests.unit.test_overview import chart as chart
from tests.unit.test_overview import reading as reading
from tests.unit.test_overview import run as run
from tests.unit.test_overview import synthetic as synthetic
from tests.unit.test_overview import thread as thread


def mock(intent: str, **kwargs: object) -> bytes:
    return json.dumps(dict(intent=intent, **kwargs)).encode()


def meaning(body: str, *fields: str) -> bytes:
    return mock("interpret", planet=body, fields=fields)


PAIR = meaning("Moon", "sign", "nakshatra")
MD = mock("active", level="MD")
PERIODS = mock("overview", topic=dict(kind="periods"))
REGRESSION = [
    meaning("Moon", "sign"),
    meaning("Venus", "sign"),
    meaning("Venus", "sign"),
    meaning("Moon", "sign"),
    PAIR,
    PAIR,
    PERIODS,
    PERIODS,
    mock("overview", topic=dict(kind="birth")),
    meaning("Saturn", "house"),
    mock("clarify"),
    mock("abstain"),
]


@pytest.mark.parametrize("index", CASES)
def test_regression(index: int) -> None:
    case = CASES[index]
    focus = (prior_for(case),) if case.prior else ()
    result = assess(case.question, REGRESSION[index - 1], focus)
    if index in (1, 2, 10):
        assert result.status == "unverified" and result.target == "clarify"
        assert compile_response(REGRESSION[index - 1]) == case.expected
    else:
        assert result.status == "matched"
        if index in (7, 8, 9):
            assert result.target == Topic(kind="birth" if index == 9 else "periods")
        else:
            assert result.target == (
                case.expected.lower() if isinstance(case.expected, str) else case.expected
            )


AD = operation("get_active_dasha", level="AD")
FROZEN = [
    (
        "List my Mars sign, house and pada",
        mock("read", planet="Mars", fields=["house", "pada", "sign"]),
        None,
        "matched",
    ),
    ("Interpret my Venus's house and sign", meaning("Venus", "house", "sign"), None, "matched"),
    ("Explain my Jupiter sign and dignity", meaning("Jupiter", "sign"), None, "fallback"),
    ("Which Dasha is active now?", MD, None, "blocked"),
    ("मेरो दशा", mock("clarify"), None, "matched"),
    ("mero dasha kun ho?", MD, None, "blocked"),
    ("यो कहिले सकिन्छ?", mock("timeline", level="AD"), AD, "matched"),
    ("ani shukra chai?", meaning("Venus", "sign"), natal("Mars", "sign", True), "matched"),
    ("अनि मेरो बुध चाहिँ?", meaning("Mercury", "sign"), None, "blocked"),
    ("Where is Venus in my D60 chart?", mock("abstain"), None, "matched"),
    (
        "How is my rising Mercury portrayed in old accounts?",
        meaning("Mercury", "sign"),
        None,
        "unverified",
    ),
    (
        "Where is Mars in my D10 chart?",
        mock("division", planet="Mars", division="D9"),
        None,
        "fallback",
    ),
    ("When does my current Pratyantardasha end?", mock("timeline", level="PD"), None, "matched"),
    (
        "Who rules my seventh house?",
        mock("overview", topic=dict(kind="ruler", house=7)),
        None,
        "matched",
    ),
    (
        "Mero Jupiter ko rashi ra dignity kasto cha",
        mock("read", planet="Jupiter", fields=["sign", "dignity"]),
        None,
        "matched",
    ),
    (
        "मेरो शुक्रको राशि र अवस्था के हो",
        mock("read", planet="Venus", fields=["house", "dignity"]),
        None,
        "fallback",
    ),
]


@pytest.mark.parametrize("question,raw,prior,status", FROZEN)
def test_frozen(question: str, raw: bytes, prior: Operation | None, status: str) -> None:
    result = assess(question, raw, (Reference.capture(prior),) if prior else ())
    assert result.status == status
    if status != "matched":
        assert result.selected is None


@pytest.mark.parametrize(
    "raw",
    [
        mock("read", planet="Mars", fields=["sign", "sign"]),
        mock("read", planet="Mars", fields=[]),
        mock("interpret", planet="Moon", fields=["foo"]),
        mock("read", planet="Moon"),
        mock("read", planet="Sun", fields=["sign", "house", "nakshatra", "pada"]),
        mock("read", planet="Ketu", fields=["dignity"]),
        mock("active"),
        mock("delete"),
        mock("occupants", house=True),
        mock("overview", topic={"kind": "house", "house": "3"}),
        mock("division", planet="Venus", division="D60"),
        mock("timeline", level="AD", date="now"),
        mock("transit", planet="Moon", owner="x"),
        mock("clarify", snapshot="x"),
        b'{"intent":"active","level":"AD","level":"MD"}',
    ],
)
def test_invalid(raw: bytes) -> None:
    with pytest.raises(ValueError):
        compile_response(raw)


@pytest.mark.parametrize(
    "index,raw,status",
    [
        (5, PAIR, "matched"),
        (5, meaning("Moon", "sign"), "fallback"),
        (5, mock("read", planet="Moon", fields=["sign", "nakshatra"]), "fallback"),
        (5, meaning("Mars", "sign", "nakshatra"), "fallback"),
        (5, b"{}", "fallback"),
        (9, mock("overview", topic={"kind": "birth"}), "matched"),
        (7, MD, "fallback"),
        (11, MD, "blocked"),
    ],
)
def test_execution(
    reading: SimpleNamespace, test_settings: Settings, index: int, raw: bytes, status: str
) -> None:
    s = reading
    case = CASES[index]
    s.lang = case.language
    req = ChatRequest(
        question=case.question, language=case.language, snapshot_id=s.snapshot.snapshot_id
    )
    db = Mock(info=dict(chat_session=s.session, chat_admin_token=False))
    decision, response = rehearse(
        db, req, raw, owner=s.owner, family=s.session, settings=test_settings, clock=FrozenClock(AT)
    )
    assert decision.status == status and response and not s.calls
    data = response.model_dump()
    if index == 11:
        assert data["outcome"] == "fallback" and not data["parts"]
    elif index == 7:
        assert "Pratyantardasha" in str(data["overview"])
    else:
        assert len({p["citation"]["citation_id"] for p in data["parts"] if p.get("citation")}) == 2


def test_context_and_revocation(
    reading: SimpleNamespace, test_settings: Settings, monkeypatch: pytest.MonkeyPatch
) -> None:
    s = reading
    s.ask("my Moon sign meaning")
    db = Mock(info=dict(chat_session=s.session, chat_admin_token=False))

    def call(family: UUID, idx: int) -> Decision:
        req = ChatRequest(
            question=CASES[idx].question,
            language="en",
            snapshot_id=s.snapshot.snapshot_id,
            context_token=s.token,
        )
        return rehearse(
            db,
            req,
            REGRESSION[idx - 1],
            owner=s.owner,
            family=family,
            settings=test_settings,
            clock=FrozenClock(AT),
        )[0]

    with pytest.raises(PermissionError):
        call(uuid4(), 3)
    db.info["chat_session"] = uuid4()
    assert call(db.info["chat_session"], 3).status == "blocked"
    db.info["chat_session"] = s.session
    check = Mock(side_effect=[None, HTTPException(401)])
    monkeypatch.setattr(chat_service, "recheck_chat_account", check)
    with pytest.raises(HTTPException):
        call(s.session, 5)


@pytest.mark.parametrize(
    "question,raw",
    [
        ("Which planets are in my tenth house?", mock("occupants", house=10)),
        ("Where is Jupiter transiting now?", mock("transit", planet="Jupiter")),
        ("Where is Jupiter in my D9 chart?", mock("division", planet="Jupiter", division="D9")),
        ("What is my birth Nakshatra and Pada?", mock("read", planet="Moon", fields=["pada"])),
        ("Give me a career overview", mock("overview", topic={"kind": "career"})),
    ],
)
def test_single(question: str, raw: bytes) -> None:
    assert assess(question, raw).status == "matched"


def test_ordinary_ambiguous(reading: SimpleNamespace) -> None:
    assert "Dasha level" in reading.ask("my Dasha")["message"]


@pytest.mark.parametrize(
    "question,lang",
    [
        ("Explain my Moon sign and nakshatra", "en"),
        ("मेरो चन्द्रमाको राशि र नक्षत्र बुझाउनुहोस्", "ne"),
        ("mero chandra ko rashi ra nakshatra bujhaunu", "ne"),
        ("मेरो Moonको sign र नक्षत्र बुझाउनुहोस्", "en"),
    ],
)
def test_shared_compound(reading: SimpleNamespace, question: str, lang: str) -> None:
    assert assess(question, PAIR).status == "matched"
    assert assess(question, meaning("Moon", "sign")).status == "fallback"
    data = reading.ask(question, lang)
    assert data["outcome"] == "answered" and len(data["parts"]) == 2
    assert all(p["citation"]["language"] == lang for p in data["parts"])


@pytest.mark.parametrize("index", CASES)
def test_mock_round_trip(index: int) -> None:
    case = CASES[index]
    calls = []

    def respond(request: httpx.Request) -> httpx.Response:
        calls.append(request)
        body = json.loads(request.content)
        assert body["input"] == json.loads(case.packet())
        assert body["schema"] == CONTRACT.json_schema()
        return httpx.Response(200, content=REGRESSION[index - 1])

    with httpx.Client(transport=httpx.MockTransport(respond)) as client:
        response = client.post(
            "https://offline.invalid/plan",
            json={"input": json.loads(case.packet()), "schema": CONTRACT.json_schema()},
        )
    assert len(calls) == 1 and response.status_code == 200
    assert compile_response(response.content) == compile_response(REGRESSION[index - 1])
