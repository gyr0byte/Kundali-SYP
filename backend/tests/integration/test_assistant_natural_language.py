"""New developer-authored wording and boundaries, separate from frozen labels."""

from uuid import uuid4

import httpx
import pytest

from app.ai import generation
from tests.integration.test_chat_api import _chart, _publish
from tests.integration.test_privacy_export import headers

MOON = "The Moon symbolizes reflection in this synthetic glossary."
MARS = "Mars symbolizes energy in this synthetic glossary."
CHAT = "/api/v1/chat?format=parts-v1"


@pytest.fixture(autouse=True)
def offline(monkeypatch):
    def unexpected(*args, **kwargs):
        pytest.fail("The Assistant attempted external inference or HTTP transport")

    monkeypatch.setattr(generation, "_ask", unexpected)
    monkeypatch.setattr(httpx.HTTPTransport, "handle_request", unexpected)
    monkeypatch.setattr(httpx.AsyncHTTPTransport, "handle_async_request", unexpected)


@pytest.fixture
def auth(user_factory, test_settings, db_session):
    result = headers(user_factory(), test_settings)
    db_session.rollback()
    return result


def ask(client, auth, question, language="en", snapshot_id=None):
    response = client.post(
        CHAT,
        headers=auth,
        json={
            "question": question,
            "language": language,
            "snapshot_id": snapshot_id,
        },
    )
    assert response.status_code == 200
    return response.json()


@pytest.mark.parametrize(
    ("language", "question"),
    [
        ("en", "What’s the Moon’s traditional symbolism in a chart?"),
        ("ne", "चन्द्रमालाई सामान्य रूपमा कसरी बुझिन्छ?"),
        ("ne", "Jyotish ma chandramaalai kasari bujhne?"),
        ("ne", "Moonko symbolism छोटकरीमा बताइदिनुहोस्।"),
        ("ne", "Moon को यसको सामान्य अर्थ के हो?"),
    ],
)
def test_natural_definitions_keep_exact_evidence(client, db_session, auth, language, question):
    _publish(db_session, text=MOON, explanation_reviewed=True)
    answer = ask(client, auth, question, language)
    assert answer["outcome"] == "answered" and answer["language"] == language
    (part,) = answer["parts"]
    assert part["claim"]["target"] == {"topic": "planet_general", "planet": "Moon"}
    assert part["approved_passage"] == MOON
    assert part["citation"]["citation_id"] == part["reviewable_claim"]["citation_id"]


def test_mixed_placement_and_exact_house_boundary(client, auth):
    _, location, chart = _chart(client, auth)
    snapshot = location.rsplit("/", 1)[-1]
    moon = next(fact for fact in chart["chart"]["facts"] if fact["id"] == "f_moon")
    for question, topic in (
        ("Which house is Moon located in?", "planet_in_house"),
        ("Mero Moon kun rāśimā chha?", "planet_in_sign"),
        ("मेरो Moonko naksatra कुन हो?", "nakshatra"),
    ):
        answer = ask(client, auth, question, "ne", snapshot)
        (part,) = answer["parts"]
        assert part["disposition"] == "supported" and part["claim"]["target"]["topic"] == topic
        assert part["citation"] is None and part["snapshot"]["snapshot_id"] == snapshot
    clockless = ask(client, auth, "Which house is Moon located in?")
    assert clockless["parts"][0]["reason"] == "snapshot_required"
    wrong_house = moon["house"] % 12 + 1
    wrong = ask(
        client, auth, f"Which house is my Moon in, house {wrong_house}?", snapshot_id=snapshot
    )
    assert wrong["outcome"] == "unavailable"
    for question in (
        "What’s the 2th house?",
        "What’s the 13th house?",
        "What is the 5th pada in my Moon's nakshatra?",
    ):
        assert ask(client, auth, question, snapshot_id=snapshot)["outcome"] == "unavailable"


def test_house_ordinal_preserves_typed_number(client, auth, db_session):
    passage = "This synthetic glossary associates the ninth house with study."
    _publish(
        db_session,
        source_id="synthetic-ninth-house",
        text=passage,
        rule={"topic": "house_general", "house": 9},
        explanation_reviewed=True,
    )
    result = ask(client, auth, "मलाई 9th भावको सामान्य परिभाषा भन।", "ne")
    part, = result["parts"]
    assert part["claim"]["target"] == {"topic": "house_general", "house": 9}
    assert part["approved_passage"] == passage


def test_bounded_general_continuation_and_missing_purpose(client, db_session, auth):
    _publish(db_session, text=MOON, explanation_reviewed=True)
    _publish(
        db_session,
        text=MARS,
        source_id="synthetic-mars-unattested",
        rule={
            "topic": "planet_general",
            "planet": "Mars",
        },
    )
    first = ask(client, auth, "Moon को meaning के हो अनि Mars?", "ne")
    assert first["outcome"] == "partial"
    assert first["parts"][0]["approved_passage"] == MOON
    assert first["parts"][1]["reason"] == "insufficient_knowledge"
    _publish(
        db_session,
        text=MARS,
        source_id="synthetic-mars-attested",
        rule={
            "topic": "planet_general",
            "planet": "Mars",
        },
        explanation_reviewed=True,
    )
    answer = ask(client, auth, "Moon को meaning के हो अनि Mars?", "ne")
    assert answer["outcome"] == "answered"
    assert [part["approved_passage"] for part in answer["parts"]] == [MOON, MARS]
    for question in (
        "Moon वा Mars मध्ये कुनको meaning?",
        "यसको meaning के हो?",
        "Moon’s house price के हो?",
    ):
        assert ask(client, auth, question, "ne")["outcome"] == "unavailable"
    high_stakes = ask(client, auth, "What is Moon and should I stop taking my medication?", "en")
    assert high_stakes["outcome"] == "fallback" and high_stakes["parts"] == []


def test_saved_sign_reference_remains_typed_and_owned(client, auth, db_session):
    text = "The Cancer sign is represented by the crab in this synthetic example."
    _publish(
        db_session,
        source_id="synthetic-cancer-sign",
        text=text,
        rule={"topic": "sign_general", "sign": "Cancer"},
        explanation_reviewed=True,
    )
    root = "/api/v1/conversations"
    conversation = client.post(
        root,
        headers=auth,
        json={
            "title": "Synthetic sign follow-up",
            "scope": "general",
            "confirm_storage": True,
        },
    ).json()
    route = f"{root}/{conversation['id']}/turns"
    first = client.post(
        route,
        headers=auth,
        json={
            "language": "en",
            "request_id": str(uuid4()),
            "expected_revision": conversation["revision"],
            "question": "Could you explain the Cancer sign in astrology?",
        },
    )
    assert first.status_code == 200
    receipt = first.json()
    (first_part,) = receipt["turn"]["response"]["parts"]
    assert first_part["approved_passage"] == text
    follow = client.post(
        route,
        headers=auth,
        json={
            "language": "ne",
            "request_id": str(uuid4()),
            "expected_revision": receipt["conversation"]["revision"],
            "follow_up": {"turn_id": receipt["turn"]["id"], "part_id": first_part["id"]},
        },
    )
    assert follow.status_code == 200
    response = follow.json()["turn"]["response"]
    assert response["language"] == "ne"
    assert response["parts"][0]["approved_passage"] == text
    assert response["parts"][0]["claim"]["target"] == {"topic": "sign_general", "sign": "Cancer"}
