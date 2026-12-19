from concurrent.futures import ThreadPoolExecutor
from datetime import UTC, datetime, timedelta
from uuid import uuid4

import pytest
from fastapi import HTTPException

from app.ai.tool_scope import Scope, request_scope
from app.services.chart_service import SnapshotEvidenceStamp
from app.services.interactive_chat import (
    Choice,
    Choices,
    InteractiveRequest,
    Pending,
    Reply,
    recognize,
)
from app.services.tool_chat import TurnContext


def question(text):
    return InteractiveRequest(question=text, snapshot_id=uuid4())


@pytest.mark.parametrize(
    "text,expected",
    [
        ("Where is my Moon?", "placement"),
        ("Mero kundali ma Chandra kata parcha?", "placement"),
        ("Where does my natal Saturn sit?", "placement"),
        ("Can you interpret the sign my Moon occupies?", "confirm"),
        ("मेरो Venus को house बुझाउनुहोस्", "confirm"),
        ("मेरो दशा", "period"),
        ("मेरो Mars कुन house मा पर्छ and predict my death?", None),
        ("Show my Venus sign and dignity", None),
        ("Explain my Moon sign and nakshatra", None),
        ("What does Mercury represent?", None),
        ("Where is my natal Saturn next year?", None),
    ],
)
def test_recognition_preserves_ordinary_path(text, expected):
    result = recognize(question(text), TurnContext())
    assert (result.kind if isinstance(result, Choice) else result) == expected


def test_birth():
    result = recognize(question("Mero janma nakshatra ra pada ke ho?"), TurnContext())
    assert result is None
    result = request_scope("Mero janma nakshatra ra pada ke ho?")
    assert isinstance(result, Scope)
    assert result.baseline[0].clause() == "my Moon pada"


@pytest.mark.parametrize(
    "change",
    [
        {"question": "My sun"},
        {"language": "ne"},
        {"snapshot_id": uuid4()},
        {"context_token": "other"},
    ],
)
def test_choices(change):
    store = Choices()
    now = datetime.now(UTC)
    key = uuid4(), uuid4()
    req = question("My Dasha")
    choice = recognize(req, TurnContext())
    assert isinstance(choice, Choice)
    stamp = SnapshotEvidenceStamp(uuid4(), 1, 1, "test", b"test")
    pending = Pending("a" * 43, req, stamp, now, choice)
    reply = req.model_copy(update={"reply": Reply(nonce=pending.nonce, action="MD")})
    store.exchange(key, req, now, pending)
    for other in [(uuid4(), key[1]), (key[0], uuid4())]:
        with pytest.raises(HTTPException):
            store.exchange(other, reply, now)
    with pytest.raises(HTTPException):
        store.exchange(key, reply.model_copy(update=change), now)
    with pytest.raises(HTTPException):
        store.exchange(key, reply, now)
    store.exchange(key, req, now, pending)
    with pytest.raises(HTTPException):
        store.exchange(key, reply, now + timedelta(minutes=2))
    store.exchange(key, req, now, pending)
    store.exchange(key, question("New request"), now)
    with pytest.raises(HTTPException):
        store.exchange(key, reply, now)
    store.exchange(key, req, now, pending)

    def accept(_):
        try:
            return store.exchange(key, reply, now) is pending
        except HTTPException as err:
            assert err.status_code == 409
            return False

    with ThreadPoolExecutor(2) as pool:
        assert sum(pool.map(accept, range(2))) == 1


@pytest.mark.parametrize(
    "question",
    [
        "How is my career path next year?",
        "Will my career improve?",
        "How is my career now?",
        "What does my chart say about my career and marriage?",
        "Guarantee my job",
        "मेरो करियर कहिले राम्रो हुन्छ?",
        "mero career bholi kasto cha",
        "How are my current transits?",
        "What does my friend's chart say about my career?",
        "Tell me about my studies abroad next year",
    ],
)
def test_no_qualifier_dropped(question):
    from app.ai.natural_reading import natural_reading

    assert natural_reading(question) is None


@pytest.mark.parametrize(
    "q,tool",
    [
        ("What does my Moon sign mean?", "retrieve_approved_knowledge"),
        ("मेरो चन्द्रमाको राशिको अर्थ के हो?", "retrieve_approved_knowledge"),
        ("Mero Shukra ko rashi ke ho?", "get_planet_placement"),
        ("मेरो Mars कुन house मा छ?", "get_planet_placement"),
        ("Which Antardasha am I in?", "get_active_dasha"),
        ("मेरो महादशा कहिले सकिन्छ?", "get_dasha_timeline"),
        ("mero mahadasha kahile sakincha", "get_dasha_timeline"),
    ],
)
def test_natural_tools(q, tool):
    from app.ai.natural_reading import natural_reading

    result = natural_reading(q)
    assert isinstance(result, Scope) and result.baseline[0].name == tool


@pytest.mark.parametrize(
    "text",
    [
        "What is my lucky colour?",
        "What's my lucky color?",
        "मेरो शुभ रङ के हो?",
        "mero lucky colour ke ho",
        "Explain planetary colour associations",
    ],
)
def test_colour_limit_only_replaces_unsupported(text):
    from app.api.schemas.chat import MultipartChatResponse, UnavailableChatPart
    from app.services.interactive_chat import describe_limit

    part = UnavailableChatPart(id="part-1", reason="unsupported_request", message="unsupported")
    result = MultipartChatResponse(
        language="en", outcome="unavailable", parts=(part,), disclaimer="test"
    )
    answer = describe_limit(question(text), result)
    assert answer.parts[0].reason == "insufficient_knowledge"
    if text == "Explain planetary colour associations":
        assert "Ask about one planet" in answer.parts[0].message
        assert "luck" not in answer.parts[0].message
    else:
        assert "No colour guarantees luck" in answer.parts[0].message
        assert "What does Mercury represent?" in answer.parts[0].message
    assert describe_limit(question(text + " and predict my future"), result) is result
    assert describe_limit(question(text), answer) is answer


def test_period_actions_are_bound_to_the_requested_level():
    choice = recognize(question("Show details about my PD"), TurnContext())
    assert isinstance(choice, Choice) and choice.kind == "action"
    assert set(choice.options) == {"lord", "dates"}
    for key, name in [("lord", "get_active_dasha"), ("dates", "get_dasha_timeline")]:
        (op,) = choice.options[key].baseline
        assert (op.name, op.level) == (name, "PD")
    assert recognize(question("Show details about my PD and her AD"), TurnContext()) is None
