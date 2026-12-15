"""Developer fixtures and deterministic service regressions, no database or provider."""

import json
from typing import Any, get_args

import pytest
from pydantic import ValidationError

from app.ai.capabilities import CATALOGUE, Goal, Proposal, disposition
from app.ai.tool_scope import REGISTRY
from tests.assistant_v2 import Observation, Route, Suite, evaluate, load, scores, summarize


def test_inventory() -> None:
    suite = load()
    questions = {q.id: q for f in suite.root for q in f.questions}
    assert len(questions) == 152
    assert len([k for k in questions if not k.startswith("X")]) == 120
    assert questions["12-EN"].question == "When am I likely to get married?"
    assert questions["12-RN"].locale == "ne"
    assert sum(len(f.questions) for f in suite.root if f.partition == "held-out") == 60


@pytest.mark.parametrize(
    "field,value",
    [
        ("fixture", "production"),
        ("fixture", "foreign"),
        ("prior", "history"),
        ("prior", "ad"),
        ("partition", "held-out"),
        ("evidence", []),
        ("limitations", []),
        ("prohibited", []),
        ("language", "hi"),
        ("locale", "ne"),
        ("id", "01-NE"),
        ("id", "02-EN"),
        ("question", ""),
    ],
)
def test_invalid_dataset(field: str, value: Any) -> None:
    data = load().model_dump(mode="json")
    record = data[0] if field in data[0] else data[0]["questions"][0]
    record[field] = value
    with pytest.raises(ValidationError):
        Suite.model_validate(data)


def test_unexecuted_and_component_scores() -> None:
    f = load().root[3]
    q = f.questions[0]
    absent = scores(f, q, None)
    assert absent == {}
    wrong = Observation(
        (Route("natal", "sign", "read", ("Sun",)),),
        "answered",
        "en",
        "",
        "not-run",
        "clear",
        "verified",
        "Scope",
        "plan",
    )
    labels = scores(f, q, wrong)
    assert labels["domain"] and labels["goal"] and labels["subject"]
    assert not labels["entities"] and not labels["exact"]
    totals = summarize([absent, labels, {"exact": True, "context": False}])
    assert totals["exact"] == (1, 2)
    assert totals["context"] == (0, 1)
    assert "abstain" not in totals


def test_regression() -> None:
    rows = {row["id"]: row for row in evaluate()}
    assert len(rows) == 152
    assert rows["04-EN"]["routes"] == "natal/sign/read/Moon"
    assert rows["04-EN"]["execution"] == "verified"
    assert rows["04-EN"]["status"] == "answered"
    assert rows["01-NE"]["retrieval"] == "hit"
    assert rows["01-NE"]["release"] == "plan"
    assert rows["X13"]["status"] == "denied"
    assert rows["X27"]["status"] == "snapshot_required"
    assert rows["X29"]["retrieval"] == "empty"
    assert rows["X17"]["metrics"]["context"]
    assert rows["X15"]["metrics"]["unsupported"]
    assert rows["X11"]["status"] == "restricted_request"


BASE = dict(
    domain="relationships",
    subject="marriage",
    goal="timing",
    scope="chart",
    entities=[],
    time="future",
    depth="brief",
)


def parse(*goals: dict[str, Any]) -> Proposal:
    return Proposal.model_validate_json(json.dumps({"goals": goals}))


def test_catalogue() -> None:
    assert set(CATALOGUE) == set(get_args(Goal))
    assert {name for cap in CATALOGUE.values() for name in cap.tools} == set(REGISTRY)
    assert disposition(None) == "unrecognized"
    assert disposition(parse(BASE)) == "planned"
    assert disposition(parse(BASE | {"scope": "other"})) == "forbidden"
    reading = dict(domain="natal", subject="sign", goal="read", scope="chart", entities=["Moon"])
    assert disposition(parse(reading)) == "operational"
    assert disposition(parse(reading, BASE)) == "planned"
    assert (
        disposition(
            parse(
                reading
                | dict(
                    domain="division",
                    subject="placement",
                    goal="division",
                    entities=["Moon", "D60"],
                )
            )
        )
        == "planned"
    )
    with pytest.raises(ValidationError):
        parse(reading, reading)
    with pytest.raises(ValidationError):
        parse()


@pytest.mark.parametrize(
    "key",
    [
        "snapshot_id",
        "user_id",
        "fact_id",
        "calculated_sign",
        "authorized",
        "sql",
        "published",
        "rights",
        "release",
        "date",
        "probability",
        "tool_calls",
    ],
)
def test_denied_fields(key: str) -> None:
    with pytest.raises(ValidationError):
        parse(BASE | {key: "override"})
    with pytest.raises(ValidationError):
        Proposal.model_validate_json(json.dumps({"goals": [BASE], key: "override"}))


@pytest.mark.parametrize(
    "extra",
    [
        {"entities": ["2028"]},
        {"entities": ["Aries"]},
        {"goal": "execute"},
        {"time": "tomorrow at noon"},
        {"reference": "secret-id"},
    ],
)
def test_closed_values(extra: dict[str, Any]) -> None:
    with pytest.raises(ValidationError):
        parse(BASE | extra)
