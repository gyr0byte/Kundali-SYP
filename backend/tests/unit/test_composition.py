"""Paired route checks and independent expected strings for the closed language."""

import asyncio
import json
from unittest.mock import patch

import pytest

from app.ai.composition import compose, evidence, mock_composer, packet
from app.api.schemas.chat import MultipartChatResponse
from tests.composition_lab import SID, ask
from tests.composition_packets import digest, rehearsal

MOON = "In your chart, the Moon is in Taurus."
VIRGO = "In your chart, Mercury is in Virgo."
BUDHA = "तपाईंको कुण्डलीमा बुध कन्या राशिमा छ।"
EXPECTED = (
    [MOON],
    ["तपाईंको कुण्डलीमा चन्द्रमा पाँचौँ भावमा छ।"],
    ["तपाईंको कुण्डलीमा चन्द्रमा वृष राशिमा छ।"],
    ["In your chart, Mercury is in house 9."],
    [VIRGO, "Mercury is also in house 9."],
    [BUDHA, "बुध नवौँ भावमा पनि छ।"],
    [VIRGO],
    [BUDHA],
)


@pytest.mark.parametrize("index", range(8))
def test_route(index: int) -> None:
    before = ask(index, False)
    after = ask(index)
    assert before["outcome"] == after["outcome"] == "answered"
    assert [p["claim"]["text"] for p in after["parts"]] == EXPECTED[index]
    for old, new in zip(before["parts"], after["parts"], strict=True):
        assert bool(old["citation"]) == (index in (6, 7))
        assert old["claim"]["text"] != new["claim"]["text"]
        old["claim"]["text"] = new["claim"]["text"]
    assert before == after


@pytest.mark.parametrize(
    "index,expected",
    [
        (0, "Based on the approximate birth time, the Moon is in Taurus."),
        (7, "अनुमानित जन्मसमयअनुसार बुध कन्या राशिमा छ।"),
    ],
)
def test_uncertainty(index: int, expected: str) -> None:
    before = ask(index, False, True)
    after = ask(index, True, True)
    assert before["parts"][0]["claim"]["conditional"]
    before["parts"][0]["claim"]["text"] = expected
    assert after == before


def test_partial() -> None:
    before = ask(10, False)
    after = ask(10)
    assert before["outcome"] == "partial"
    assert before["parts"][1]["reason"] == "insufficient_knowledge"
    before["parts"][0]["claim"]["text"] = VIRGO
    assert after == before


def test_bypass() -> None:
    with patch("app.ai.composition.compose") as composer:
        ask(0, False)
        composer.assert_not_called()
    for index, reason in [(8, "insufficient_knowledge"), (9, "restricted_request")]:
        raw = ask(index, False)
        assert raw == ask(index)
        assert reason in json.dumps(raw)
        assert not evidence(MultipartChatResponse.model_validate(raw))


@pytest.mark.parametrize(
    "fault",
    [
        "timeout",
        "exception",
        "invalid",
        "oversized",
        "duplicate",
        "citation",
        "fact",
        "value",
        "prediction",
        "interpretation",
        "operation",
        "missing",
        "extra",
        "order",
    ],
)
def test_rejection(fault: str) -> None:
    answer = MultipartChatResponse.model_validate(ask(4 if fault == "order" else 6, False))

    async def broken(bundle: str) -> str:
        if fault == "timeout":
            await asyncio.sleep(2)
        if fault == "exception":
            raise RuntimeError()
        if fault == "invalid":
            return "{"
        if fault == "oversized":
            return " " * 8192 + await mock_composer(bundle)
        if fault == "duplicate":
            return '{"claims":[],' + (await mock_composer(bundle))[1:]
        data = json.loads(await mock_composer(bundle))
        claims = data["claims"]
        if fault == "missing":
            claims.clear()
        elif fault == "extra":
            claims.append(claims[0])
        elif fault == "order":
            claims.reverse()
        else:
            claims[0].update(
                {
                    "citation": {"source": "source-part-2"},
                    "fact": {"fact": "part-2"},
                    "value": {"text": VIRGO.replace("Virgo", "Taurus")},
                    "prediction": {"text": VIRGO + " Success is guaranteed."},
                    "interpretation": {"text": VIRGO + " This implies wisdom."},
                    "operation": {"operation": "get_planet_placement"},
                }[fault]
            )
        return json.dumps(data)

    assert asyncio.run(compose(answer, broken)) is answer


def test_frozen_synthetic_batch() -> None:
    bodies = rehearsal()
    assert len(bodies) == 8
    assert digest(bodies) == "7812e244da2f9a2c74947c44a2a1c5b7913eb28726d5c0ed32c931839f7f559a"
    for body in bodies:
        content = json.loads(body)["messages"][1]["content"]
        assert set(json.loads(content)) == {"language", "claims"}
        assert not any(key in content for key in (str(SID), "fixture", "synthetic@", "question"))


def test_projection() -> None:
    answer = MultipartChatResponse.model_validate(ask(7, False))
    wire = packet("ne", evidence(answer))
    assert str(SID) not in wire
    assert json.loads(wire) == {
        "language": "ne",
        "claims": [
            {
                "fact": "part-1",
                "source": "source-part-1",
                "sentences": ["Mercury Virgo राशिमा छ।", BUDHA],
            }
        ],
    }
