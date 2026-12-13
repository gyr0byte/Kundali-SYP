"""Synthetic acceptance cases for the bounded deterministic readings."""

from datetime import timedelta
from types import SimpleNamespace
from uuid import uuid4

import pytest

from app.calc.facts import ChartFactLagna
from app.core import dependencies
from app.core.clock import FrozenClock
from app.db.models.profile import TimeCertainty
from app.services import chat_service
from app.services.dasha_service import derive_snapshot_dasha
from tests.unit.test_conversation_context import chart as chart
from tests.unit.test_conversation_context import run as run
from tests.unit.test_conversation_context import synthetic as synthetic
from tests.unit.test_conversation_context import thread as thread
from tests.unit.test_grounding import AT, BIRTH


@pytest.fixture
def reading(thread: SimpleNamespace) -> SimpleNamespace:
    thread.snapshot.chart.facts.append(
        ChartFactLagna(
            sign="Aries", sign_index=0, degree=1, longitude=1, nakshatra="Ashwini", pada=1
        )
    )
    return thread


@pytest.mark.parametrize(
    "q,kind,expected",
    [
        ("Give me a birth chart overview", "birth", "Ashwini · Pada 1"),
        ("Planetary placement overview", "placements", "Venus · Virgo · house 6"),
        ("Explain the career-related part", "career", "Sign ruler Saturn · Capricorn · house 10"),
        ("mero padhai ko saransha", "education", "Sign ruler Moon · Aries"),
        ("Relationship exploration", "relationships", "Sign ruler Venus · Virgo"),
        ("Vimshottari period overview", "periods", "Pratyantardasha"),
        ("Planetary dignity overview", "dignity", "Jupiter · Cancer · house 4 · exalted"),
        ("What about my D9 chart?", "D9", "Jupiter · Leo"),
        ("मेरो D10 chart", "D10", "Jupiter · Aries"),
        ("Current transit overview", "transits", "Mercury"),
    ],
)
def test_scope(reading: SimpleNamespace, q: str, kind: str, expected: str) -> None:
    result = reading.ask(q)
    assert "overview" in result, result
    o = result["overview"]
    assert o["topic"]["kind"] == kind and expected in " ".join(o["lines"])
    assert bool(o["evaluated_at"]) == (kind in {"birth", "career", "periods", "transits"})
    if kind in {"D9", "D10", "transits"}:
        assert not result["parts"]
    if kind == "periods":
        assert "days left" in str(o) and "At birth" in str(o) and "365.25" in str(o)


def test_chain(reading: SimpleNamespace) -> None:
    ask = reading.ask
    assert "Saturn, Ketu" in str(ask("What about my tenth house?")["overview"])
    assert "Sign ruler Saturn" in str(ask("Where is its ruler?")["overview"])
    assert "own sign" in str(ask("Is that planet exalted?")["overview"])
    assert "शनि" in str(ask("नेपालीमा बुझाउनुहोस्।", "ne")["overview"])
    assert ask("Tell me more about my Moon")["overview"]["topic"]["planet"] == "Moon"
    assert "शुक्र" in str(ask("अनि मेरो शुक्र चाहिँ?", "ne")["overview"])


def test_binding(reading: SimpleNamespace) -> None:
    s = reading
    for lang in ("en", "ne"):
        r = s.ask("मेरो जन्म कुण्डलीको सारांश", lang)
        assert len(r["parts"]) == 2
        assert r["parts"][0]["citation"]["citation_id"] == s.matches["aries-" + lang].citation_id
        assert len({p["citation"]["citation_id"] for p in r["parts"]}) == 2
        second = s.ask("Explain the second part", lang)
        assert second["parts"][0]["citation"] == r["parts"][1]["citation"]
    s.active = False
    r = s.ask("birth chart overview")
    assert r["outcome"] == "partial" and all(p["disposition"] == "unavailable" for p in r["parts"])
    assert "overview" in r and "unverified" in r["overview"]["limitation"]
    assert not s.ask("Is that planet exalted?")["parts"]


def test_fresh_release(reading: SimpleNamespace, monkeypatch: pytest.MonkeyPatch) -> None:
    s = reading
    s.ask("Explore my career")
    s.snapshot.snapshot_id = uuid4()
    assert "overview" not in s.ask("Where is its ruler?")
    s.ask("Explore my career")
    s.stamp.ciphertext_sha256 = b"b" * 32
    assert "overview" not in s.ask("Where is its ruler?")
    monkeypatch.setattr(chat_service, "recheck_owned_snapshot_evidence", lambda *a, **kw: (True, 3))
    assert s.ask("Birth chart overview")["fallback_code"] == "grounding_failed"


def test_inconsistent_house(reading: SimpleNamespace) -> None:
    reading.snapshot.chart.facts[0].house = 12
    assert reading.ask("My tenth house")["fallback_code"] == "grounding_failed"


def test_nested_periods(reading: SimpleNamespace) -> None:
    s = reading
    periods = derive_snapshot_dasha(s.snapshot, AT).lookup.periods
    assert periods
    lines = s.ask("Dasha overview")["overview"]["lines"]
    for line, p in zip(
        lines[:3], (periods.mahadasha, periods.antardasha, periods.pratyantardasha), strict=True
    ):
        assert f"[{p.start_utc.isoformat()}, {p.end_utc_exclusive.isoformat()})" in line
        assert f"{(p.end_utc_exclusive - AT).total_seconds() / 86400:.6g} days left" in line
    assert "nominal 7 years" in lines[0]
    assert f"{periods.antardasha.lord} → {periods.pratyantardasha.lord}" in lines[2]
    s.app.dependency_overrides[dependencies.get_clock] = lambda: FrozenClock(
        BIRTH - timedelta(days=1)
    )
    # Moving the clock before token issuance invalidates the follow-up first.
    assert s.ask("Again")["fallback_code"] == "unsupported_request"
    assert s.ask("Dasha overview")["fallback_code"] == "dasha_unavailable"


def test_suggestions(reading: SimpleNamespace) -> None:
    ask = reading.ask
    for q, kind in (
        ("मेरो पेसा", "career"),
        ("यसको स्वामी कहाँ छ?", "ruler"),
        ("त्यो ग्रह उच्च छ?", "ruler_dignity"),
        ("मेरो चन्द्रमाबारे बताउनुहोस्।", "planet"),
        ("विंशोत्तरी दशाको सारांश", "periods"),
    ):
        assert ask(q, "ne")["overview"]["topic"]["kind"] == kind
    assert "महादशा" in ask("यो महादशा कहिले सकिन्छ?", "ne")["answer"]


def test_current(reading: SimpleNamespace) -> None:
    s = reading
    s.snapshot.time_certainty = TimeCertainty.APPROXIMATE
    for code, match in s.matches.items():
        s.matches[code] = match.model_copy(update={"conditional": True})
    first = s.ask("current transits")["overview"]
    assert first["snapshot"]["time_certainty"] == "approximate"
    s.app.dependency_overrides[dependencies.get_clock] = lambda: FrozenClock(
        AT + timedelta(minutes=1)
    )
    assert first["evaluated_at"] != s.ask("Again")["overview"]["evaluated_at"]
    d = s.ask("Dasha overview")
    assert "overview" in d, d
    assert d["parts"][0]["claim"]["conditional"]
    assert d["parts"][0]["citation"]["citation_id"] == s.matches["17-en"].citation_id
    answer = s.ask("When does this Mahadasha end?")
    assert "ends at" in answer.get("answer", ""), answer


@pytest.mark.parametrize(
    "q",
    [
        "My Moon is in Leo, give me a chart reading",
        "Confirm my Raja Yoga",
        "Does Mars aspect my Moon?",
        "Combine conflicting strength rules",
        "Guarantee wealth from career",
        "Guarantee my marriage",
        "Did Ketu open because it is active?",
        "Predict marriage from D9",
        "Is my Moon powerful from Ashwini alone?",
    ],
)
def test_abstain(reading: SimpleNamespace, q: str) -> None:
    r = reading.ask(q)
    assert "overview" not in r and r["outcome"] in {"fallback", "unavailable"}
