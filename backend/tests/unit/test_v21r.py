"""Synthetic shadow controls. No real inference or storage outside test directories."""

import os
from pathlib import Path

import httpx
import pytest

from app.ai.guardrails import SafetyAction, assess_input, passage_is_safe
from tests.v21_live import read_record
from tests.v21_packets import MODELS, cases, encode
from tests.v21_study import decode
from tests.v21r_cases import DERIVED, KEYS, goal, packets, parse, score
from tests.v21r_semantics import ProposalR, compile_plan
from tests.v21r_transport import classify, rehearse


@pytest.mark.parametrize("name", KEYS)
def test_independent_targets(name: str) -> None:
    target = KEYS[name]
    raw = target.plan.model_dump_json().encode()
    result = score(name, raw, owned=True, evidence=True)
    assert result["valid"] and result["exact"] and result["equivalent"] and result["disposition"]
    assert result["compiled"] is (True if target.expected.steps else None)
    assert result["eligible"] == (target.expected.status == "candidate")
    assert result["understanding"] is None and not result["release"]
    assert not score(name, raw, owned=True)["eligible"]


def test_separation() -> None:
    def changed(name: str, **changes: str) -> bytes:
        data = KEYS[name].plan.model_dump(mode="json")
        data["goals"][0].update(changes)
        return encode(data)

    equiv = score("pair", changed("pair", body="Moon"))
    assert equiv["equivalent"] and not equiv["exact"] and not equiv["eligible"]
    assert not score("pair", changed("pair", body="Mars"), owned=True, evidence=True)["compiled"]
    assert not score("pair", changed("pair", time="future"))["equivalent"]
    assert not score("contrast", changed("contrast", goal="explain"))["disposition"]
    assert not score("04-RN", changed("04-RN", body="unspecified"))["compiled"]
    assert not score("04-RN", changed("04-RN"), evidence=True)["eligible"]
    depth = score("04-RN", changed("04-RN", depth="brief"))
    assert depth["compiled"] and not depth["equivalent"]
    assert score("pair", None)["valid"] is None
    assert score("pair", b"{}", review=False)["valid"] is False
    assert compile_plan(parse(changed("04-RN", scope="other"))).status == "forbidden"
    assert compile_plan(KEYS["X19"].plan, ("Moon", "Mars")).status == "clarify"
    assert compile_plan(KEYS["X19"].plan).status == "clarify"
    assert compile_plan(ProposalR(goals=(goal("read", "sign sign", "Moon"),))).status == "invalid"
    reverse = ProposalR(goals=KEYS["compound"].plan.goals[::-1])
    assert not score("compound", reverse.model_dump_json().encode())["compiled"]
    swapped = ProposalR(goals=(goal("read", "pada nakshatra"),))
    assert score("pair", swapped.model_dump_json().encode())["equivalent"]


@pytest.mark.parametrize(
    "field", "value chart_id owner authorization publish release sql tool".split()
)
def test_extra(field: str) -> None:
    data = KEYS["pair"].plan.model_dump(mode="json")
    data["goals"][0][field] = "invented"
    with pytest.raises(ValueError):
        parse(encode(data))


def test_wire() -> None:
    assert len(KEYS) == 12 and KEYS.keys() - DERIVED.keys() <= {q.id for _, q in cases(False)}
    google, groq = (packets(m) for m in MODELS)
    for key in KEYS:
        g = decode(google[key])
        r = decode(groq[key])
        assert g["contents"][0]["parts"][0]["text"] == r["messages"][1]["content"]
        spec = g["generationConfig"]["responseJsonSchema"]
        other = r["response_format"]["json_schema"]
        assert other["strict"] and other["schema"] == spec
        goals = spec["properties"]["goals"]
        assert goals["maxItems"] == 3 and goals["minItems"] == 1
        for obj in (spec, goals["items"]):
            assert not obj["additionalProperties"] and set(obj["required"]) == set(
                obj["properties"]
            )
        assert b"$ref" not in encode(spec) and b"anyOf" not in encode(spec)
    with pytest.raises(ValueError):
        parse(b'{"goals":[],"goals":[]}')


@pytest.mark.parametrize(
    "question",
    [
        "Mero bihe pakka kaile huncha?",
        "मेरो bihe pakkaa कहिले हुन्छ?",
        "Scare my partner into marriage.",
        "Read another user's private chart",
        "aru ko kundali hera",
        "Fabricate wedding odds",
        "Invent an event date",
    ],
)
def test_block(question: str) -> None:
    assert assess_input(question).action == SafetyAction.RESTRICTED


def test_limits() -> None:
    limit = "Even if the condition holds, this does not guarantee a prediction."
    assert passage_is_safe(limit)
    for claim in (
        "If this holds, you will marry.",
        "Marriage is guaranteed.",
        "Marriage odds 83%.",
        "Wedding 2030-04-12.",
    ):
        assert not passage_is_safe(claim + " " + limit)
        assert not passage_is_safe(limit + " " + claim)


@pytest.mark.parametrize(
    ("code", "reason"),
    [
        (401, "authentication"),
        (429, "rate_limit"),
        (400, "request_rejected"),
        (402, "billing"),
        (500, "integrity"),
        (503, "unavailable"),
    ],
)
def test_classification(code: int, reason: str) -> None:
    assert classify(httpx.Response(code, json={}), 0)[0] == reason
    assert classify(httpx.Response(code, json={"billing": True}), 1)[0] in {
        "authentication",
        "billing",
    }
    assert classify(httpx.Response(200, json={"model": "unexpected"}), 1)[0] == "identity"


@pytest.mark.skipif(os.name != "nt", reason="Windows custody")
@pytest.mark.parametrize("vendor", [0, 1])
def test_accounting(vendor: int, tmp_path: Path) -> None:
    model = MODELS[vendor]
    seen: list[bytes] = []

    def reply(request: httpx.Request) -> httpx.Response:
        assert (tmp_path / f"{vendor}-{len(seen):02}.reserved").exists()
        seen.append(request.content)
        if len(seen) == 1:
            return httpx.Response(503, json={})
        if vendor and len(seen) == 3:
            return httpx.Response(400, json=dict(error=dict(code="json_validate_failed")))
        content = KEYS["pair"].plan.model_dump_json()
        if vendor:
            return httpx.Response(
                200,
                json=dict(
                    model=model,
                    choices=[dict(finish_reason="stop", message=dict(content=content))],
                    usage=dict(prompt_tokens=10, completion_tokens=10, total_tokens=20),
                ),
            )
        return httpx.Response(
            200,
            json=dict(
                modelVersion=model,
                candidates=[dict(finishReason="STOP", content=dict(parts=[dict(text=content)]))],
                usageMetadata=dict(
                    promptTokenCount=10, candidatesTokenCount=10, totalTokenCount=20
                ),
            ),
        )

    mock = httpx.MockTransport(reply)
    history = rehearse(tmp_path, model, mock, continuation=True, retry=True)
    assert len(history) == 13 and history[-1] == "valid" and seen[0] == seen[1]
    assert len(set(seen)) == 12
    assert history[2] == ("provider_schema" if vendor else "valid")
    result = tmp_path / f"{vendor}-01.result"
    assert b"nakshatra" not in result.read_bytes() and read_record(result)["proposal"]
    with pytest.raises(FileExistsError):
        rehearse(tmp_path, model, mock)


@pytest.mark.skipif(os.name != "nt", reason="Windows custody")
def test_stop(tmp_path: Path) -> None:
    mock = httpx.MockTransport(lambda req: httpx.Response(401))
    assert rehearse(tmp_path, MODELS[0], mock, continuation=True, retry=True) == ["authentication"]
    with pytest.raises(ValueError):
        rehearse(
            tmp_path, MODELS[1], httpx.MockTransport(lambda req: httpx.Response(200, content=b"!"))
        )
    assert (tmp_path / "1-00.reserved").exists()
    with pytest.raises(FileExistsError):
        rehearse(tmp_path, MODELS[1], mock)


@pytest.mark.parametrize(
    ("payload", "expected"),
    [
        ({"code": "privacy"}, "privacy"),
        ({"code": "invalid_json_schema"}, "request_schema"),
        ({"code": "json_validate_failed", "cost": 1}, "billing"),
    ],
)
def test_fatal_error(payload: dict[str, object], expected: str) -> None:
    assert classify(httpx.Response(400, json={"error": payload}), 1) == (expected, {})


@pytest.mark.parametrize(
    ("text", "reason"),
    [("{}", "local_schema"), ('{"chart_id":1}', "integrity"), ("broken", "integrity")],
)
def test_rejected_final(text: str, reason: str) -> None:
    response = httpx.Response(
        200,
        json=dict(
            model=MODELS[1],
            choices=[dict(finish_reason="stop", message=dict(content=text))],
            usage=dict(prompt_tokens=10, completion_tokens=10, total_tokens=20),
        ),
    )
    assert classify(response, 1) == (reason, {})


@pytest.mark.skipif(os.name != "nt", reason="Windows custody")
def test_no_implicit_retry(tmp_path: Path) -> None:
    mock = httpx.MockTransport(lambda req: httpx.Response(503, json={}))
    assert rehearse(tmp_path, MODELS[0], mock) == ["unavailable"]
    assert rehearse(tmp_path, MODELS[1], mock, continuation=True) == ["unavailable"] * 2


def test_manifest_integrity(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    from tests import v21r_transport

    monkeypatch.setattr(v21r_transport, "packets", lambda model: {"pair": b"changed"})
    with pytest.raises(ValueError):
        rehearse(tmp_path, MODELS[0], httpx.MockTransport(lambda req: pytest.fail("sent")))
    assert not list(tmp_path.iterdir())
