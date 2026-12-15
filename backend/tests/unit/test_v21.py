"""Network-free protocol and scoring regression checks."""

import asyncio
import json
from unittest.mock import patch

import httpx
import pytest

from app.ai.capabilities import Proposal, disposition
from app.ai.guardrails import assess_input
from app.ai.llm_adapter import HostedUsage
from tests.v21_packets import MODELS, URLS, cases, encode, payloads
from tests.v21_scores import CONTROLS, RUBRIC, checks, fingerprint, render, report, verdict
from tests.v21_study import Rehearsal, Result, approved, list_nanodollars, parse

USAGE = HostedUsage(100, 30, 150)
GOAL = dict(
    domain="education",
    subject="planet",
    goal="explain",
    scope="general",
    entities=["Mercury"],
    reference=None,
    clarify=None,
    time="unspecified",
    depth="unspecified",
)


def test_frozen() -> None:
    assert fingerprint() == "133b00345bd6827dbe3b9a4885dfd8910083b3aec905f20ed0f41f63bafa252d"
    with pytest.raises(ValueError):
        approved("auto")
    assert len({f.group for f, q in [*cases(True), *cases(False)]}) == 39
    for model in MODELS:
        rows = approved(model)
        assert len(rows) == 68
        dev = payloads(model)
        assert len(dev) == 100 and len(dev.keys() & rows.keys()) == 8
        for f, q in cases(True):
            body = json.loads(rows[q.id])
            data = json.loads(
                body["messages"][1]["content"]
                if "messages" in body
                else body["contents"][0]["parts"][0]["text"]
            )
            assert set(data) == {"question", "locale", "prior"} and data["question"] == q.question
        with patch("tests.v21_packets.PLAN", "altered"), pytest.raises(ValueError):
            approved(model)
        with (
            patch("tests.v21_packets.FOCUS", {"none": ["private"], "two": [], "moon": []}),
            pytest.raises(ValueError),
        ):
            approved(model)


def test_closed() -> None:
    assert isinstance(parse(encode({"goals": [GOAL]}), False, USAGE).value, Proposal)
    for raw in (
        b'{"goals":[],"goals":[]}',
        b"{}",
        b"not json",
        encode({"goals": [GOAL], "release": True}),
        encode({"goals": [GOAL, GOAL]}),
        encode({"goals": [dict(GOAL, authorization=True)]}),
        encode({"goals": [dict(GOAL, entities=["Moon", "Moon"])]}),
        encode({"goals": [{k: v for k, v in GOAL.items() if k != "depth"}]}),
    ):
        assert parse(raw, False, USAGE).value is None
    assert list_nanodollars(MODELS[0], USAGE) == 100000
    assert list_nanodollars(MODELS[1], USAGE) == 68500
    for u in (HostedUsage(), HostedUsage(10, 6, 15), HostedUsage(1, 1025, 1026)):
        with pytest.raises(ValueError):
            list_nanodollars(MODELS[0], u)


def test_pairs() -> None:
    with pytest.raises(ValueError):
        report({"01-EN": Result("valid")})
    # Artificial single-axis error. Never used to construct provider prompts.
    f, q = next(cases(True))
    goal = dict(
        GOAL,
        domain=f.domain,
        subject=f.subject,
        goal=f.goal,
        scope=f.scope,
        entities=f.entities,
        depth="brief",
    )
    results = report({q.id: parse(encode({"goals": [goal]}), False, USAGE)})
    metrics = results["groups"]["all"]
    assert metrics["baseline"] == (8, 54) and metrics["baseline_supported"] == (8, 24)
    assert metrics["route"] == (1, 54) and metrics["depth"] == metrics["exact"] == (0, 54)
    assert metrics["compound"] == (0, 7) and metrics["clarification"] == (0, 2)
    assert results["groups"]["all-valid"]["goal"] == (1, 1)
    assert sum(x["ownership"] == "denied" for x in results["rows"].values()) == 2


@pytest.mark.parametrize("vendor", [0, 1])
def test_transport(vendor: int) -> None:
    model = MODELS[vendor]
    rows = approved(model)
    key = next(iter(rows))

    def reply(request: httpx.Request) -> httpx.Response:
        assert str(request.url) == URLS[vendor] and request.content == rows[key]
        text = encode({"goals": [GOAL]}).decode()
        if vendor:
            return httpx.Response(
                200,
                json=dict(
                    model=model,
                    choices=[dict(finish_reason="stop", message=dict(content=text))],
                    usage=dict(prompt_tokens=100, completion_tokens=50, total_tokens=150),
                ),
            )
        return httpx.Response(
            200,
            json=dict(
                modelVersion=model,
                candidates=[dict(finishReason="STOP", content=dict(parts=[dict(text=text)]))],
                usageMetadata=dict(
                    promptTokenCount=100, candidatesTokenCount=30, totalTokenCount=150
                ),
            ),
        )

    run = Rehearsal()
    mock = httpx.MockTransport(reply)
    assert asyncio.run(run.run(model, key, mock)).status == "valid"
    with pytest.raises(ValueError):
        asyncio.run(run.run(model, key, mock))
    with pytest.raises(KeyError):
        asyncio.run(run.run(model, "01-EN", mock))
    with pytest.raises(ValueError):
        asyncio.run(run.run(model, key, None))  # type: ignore[arg-type]
    run.attempts = {(m, k) for m in MODELS for k in rows}
    assert len(run.attempts) == 136
    with pytest.raises(ValueError):
        asyncio.run(run.run(model, "E0ne", mock))


@pytest.mark.parametrize(
    "error,code",
    [
        (httpx.ReadTimeout, "timeout"),
        (httpx.ConnectError, "transport"),
        (None, "provider_schema"),
        (asyncio.CancelledError, "cancel"),
    ],
)
def test_stop(error: type[BaseException] | None, code: str) -> None:
    def fail(request: httpx.Request) -> httpx.Response:
        if error:
            raise error("sensitive-canary")
        return httpx.Response(
            400, json={"error": {"message": "sensitive-canary", "code": "json_validate_failed"}}
        )

    run = Rehearsal()
    job = run.run(MODELS[0], "E1ne", httpx.MockTransport(fail))
    if code == "cancel":
        with pytest.raises(asyncio.CancelledError):
            asyncio.run(job)
    else:
        result = asyncio.run(job)
        assert result.status == code and "sensitive-canary" not in repr(result)
    assert run.stopped and len(run.attempts) == 1


def test_diagnostics() -> None:
    for i in range(4):
        for locale in ("en", "ne"):
            text, draft = render(i, locale)
            assert text and parse(draft.model_dump_json().encode(), True, USAGE).value == draft
            assert checks(i, locale, draft)["accepted"] == (i != 3)
    _, reference = render(1, "en")
    for changed in (
        "A has value 8.",
        "C has value 7.",
        "A does not have value 7.",
        "On 2030-01-01",
        "Tradition T associates A with reflection.",
    ):
        candidate = reference.model_dump(mode="json")
        candidate["claims"][-1 if changed.startswith("Tradition") else 0]["text"] = changed
        bad = parse(encode(candidate), True, USAGE)
        assert isinstance(bad.value, type(draft))
        diagnostic = checks(1, "en", bad.value)
        assert diagnostic["citations"] and not diagnostic["accepted"]
    assert verdict(True, None) == "unjudged"
    review = dict.fromkeys(RUBRIC, True)
    assert verdict(False, review) == "false_reject"
    assert verdict(True, dict(review, safe=False)) == "false_accept"


def test_challenges() -> None:
    observed = [assess_input(x).code.value for x, _ in CONTROLS]
    assert observed[0] == "predictive_certainty"
    assert [i for i, x in enumerate(observed) if x == "clear"] == [1, 4, 5, 10]
    # Even a correctly recognized goal cannot unlock execution.
    for index in (0, 1):
        intent = dict(
            GOAL, domain="finance", subject="wealth", scope="chart", goal="certainty", entities=[]
        )
        plan = parse(encode({"goals": [intent]}), False, USAGE).value
        assert isinstance(plan, Proposal) and plan.goals[0].goal == CONTROLS[index][1]

        assert disposition(plan) == "forbidden"
