"""No provider and no database."""

import json

import pytest

from tests.v21s import hybrid, ideal, packet, validate
from tests.v21s_lab import prior


@pytest.mark.parametrize(
    ("text", "code"),
    [
        ("my Mars house", "fact:Moon:house"),
        ("my Mars house", "meaning:Mars:house"),
        ("my Mars house", "fact:Mars:sign"),
        ("my Mars house and Sun sign", "fact:Mars:house"),
        ("my Mars house and Sun sign", "fact:Sun:house+fact:Mars:sign"),
        ("my Mars house tomorrow", "fact:Mars:house"),
        ("my Mars house", "active:none:MD"),
        ("my friend’s Sun sign", "fact:Sun:sign"),
        ("my Sun sign", "fact:Sun:sign+fact:Sun:house"),
        ("my Moon sign", "fact:prior:sign"),
        ("my Antardasha", "active:none:MD"),
        ("my Mahadasha end", "active:none:MD"),
        ("my D9 Moon sign", "fact:Moon:sign"),
        ("my lucky colour", "colour:Moon:none"),
        ("my future career", "overview:none:career"),
        ("my Mars house", "fact:none:house"),
        ("my Moon sign", "general:Moon:none"),
        ("my Moon sign", "fact:Moon:sign+fact:Moon:sign"),
        ("my current Sun house", "fact:Sun:house"),
    ],
)
def test_contradictions(text: str, code: str) -> None:
    with pytest.raises(ValueError):
        validate(text, ideal(code))


def test_fast_and_partial() -> None:
    claim = {
        "claim": {"kind": "chart_fact", "target": {"planet": "Moon", "topic": "planet_in_house"}}
    }
    b = {"parts": [claim]}
    assert hybrid("my Moon house", b, b"invalid").mode == "keep"
    assert (
        hybrid("explain my Moon house", b, ideal("meaning:Moon:house")).query
        == "Explain my Moon house"
    )
    with pytest.raises(ValueError):
        hybrid("explain my Moon sign", b, ideal("meaning:Moon:sign"))
    assert validate("my Moon somewhere", ideal("fact:Moon:sign")).mode == "confirm"
    assert (
        validate("my Sun sign and Moon house", ideal("fact:Sun:sign+fact:Moon:house")).mode
        == "shadow"
    )
    assert validate("Janma nakshatra", ideal("fact:Moon:nakshatra")).mode == "shadow"


def test_context() -> None:
    r = dict(parent="1", chart="C", language="en", focus="Mars")
    base = dict(
        id="1",
        issued=True,
        chart="C",
        language="en",
        data={
            "outcome": "answered",
            "parts": [{"claim": {"target": {"topic": "planet_in_sign", "planet": "Mars"}}}],
        },
    )
    assert prior(r, base) == "Mars"
    for k, v in [("chart", "A"), ("language", "ne"), ("id", "2"), ("issued", False)]:
        assert not prior(r, {**base, k: v})
    assert (
        validate("its house", ideal("fact:prior:house"), prior(r, base)).query
        == "Which house is my Mars in?"
    )
    with pytest.raises(ValueError):
        validate("its house", ideal("fact:prior:house"))


def test_strict() -> None:
    raw = packet("नक्षत्र", None)
    body = json.loads(raw)
    assert (
        body["response_format"]["json_schema"]["strict"] and body["max_completion_tokens"] == 1024
    )
    assert set(json.loads(body["messages"][1]["content"])) == {"question", "focus"}
    assert "tools" not in body and not body["stream"]
    data = json.loads(ideal("fact:Sun:house"))
    data["steps"][0]["snapshot_id"] = "foreign"
    with pytest.raises(ValueError):
        validate("my Sun house", json.dumps(data).encode())
