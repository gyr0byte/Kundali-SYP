"""Synthetic qualification through the authenticated multipart route with HTTP doubles."""

import json
from collections.abc import Callable
from datetime import UTC, datetime, timedelta
from pathlib import Path
from types import SimpleNamespace
from typing import Any
from uuid import UUID, uuid4

import httpx
import pytest
from pydantic import SecretStr, TypeAdapter, ValidationError

from app.ai.hosted_transport import RestAdapter
from app.ai.personalized import Draft, Proof, Unit, plan, question
from app.ai.personalized_study import Resolve, Trial, fingerprint, qualify_personalized, wire
from app.ai.provider_gateway import HostedGateway, HostedRegistration, Operation
from app.ai.reading_contract import CASES, MODEL
from app.ai.reading_semantics import KETU, PROPOSITIONS, supported
from app.api.schemas.chat import ChatRequest
from app.core.config import Settings
from app.knowledge.chunking import Applicability
from app.knowledge.provenance import canonical_bytes, sha256
from app.knowledge.retrieval import Match
from app.services import chat_service
from tests.unit.test_grounding import _rows
from tests.unit.test_reading_graph import passage
from tests.unit.test_reading_graph import run as run


@pytest.fixture
def synthetic(
    run: SimpleNamespace, tmp_path: Path, monkeypatch: pytest.MonkeyPatch, test_settings: Settings
) -> SimpleNamespace:
    control = run
    control.action = "ok"
    control.task = "moon"
    control.lang = "en"
    control.pins = {}
    control.owner = run.actor.id
    control.responses = []
    control.root = tmp_path / "phase3"
    control.root.mkdir()
    control.matches = {}
    for lang in ("en", "ne"):
        entries = {
            "aries": ("placements", "moon-aries"),
            "house": ("placements", "saturn-house-3"),
            "sign": ("placements", "venus-virgo"),
            "dignity": ("dignity", "venus-virgo-debilitated"),
            "period": ("periods", "sun-md"),
        }
        for key in ("F01", "15", "16", "17", *entries):
            code = key + "-" + lang
            if key in entries:
                section, name = entries[key]
                folder = Path(__file__).parents[3] / "docs/architecture/phase2/drafts"
                data = json.loads((folder / f"kundali-phase2-{section}-{lang}.json").read_bytes())
                chunk = next(c for c in data["chunks"] if c["key"] == name)
                target = chunk["applicability"]
                cid = f"kundali-phase2-{section}-{lang}@1/{name}@1"
                content = chunk["text"]
            else:
                target = CASES[code]["scope"]
                cid = CASES[code]["citation"]
                content = passage(code)
            rows: Callable[[dict[str, Any]], tuple[Any, Any]] = _rows
            source = rows(target)[1]
            match = Match(
                citation_id=cid,
                content=content,
                language=lang,
                tradition="test",
                topic=target["topic"],
                locator={},
                source_id=cid.split("@")[0],
                source_version=1,
                bibliography={"title": "Fixture"},
                rights=source.rights,
                tier=2,
                applicability=TypeAdapter(Applicability).validate_python(target),
                conditional=False,
                explanation_reviewed=True,
                display_approval_id=uuid4(),
            )
            control.matches[code] = match

    def matches(db: Any, search: Any, **kwargs: Any) -> list[Match]:
        return [
            m
            for m in control.matches.values()
            if m.applicability in search.targets
            and m.language == control.lang
            and control.active
            and m.topic != getattr(control, "omit", None)
        ]

    monkeypatch.setattr(chat_service, "approved_current_matches", matches)

    def send(req: httpx.Request) -> httpx.Response:
        control.calls.append(req.content)
        data = json.loads(json.loads(req.content)["messages"][1]["content"])
        action = control.action
        if action == "withdraw":
            control.active = False
        if action == "stale":
            monkeypatch.setattr(
                chat_service, "recheck_owned_snapshot_evidence", lambda *a, **k: (True, 3)
            )
        if action == "provider":
            return httpx.Response(400, json={"error": {"code": "json_validate_failed"}})
        if action == "limit":
            return httpx.Response(429, json={})
        claims: list[dict[str, Any]] = []
        for k, item in data["evidence"].items():
            unit = PROPOSITIONS.get(sha256(item["passage"].encode()))
            value = (
                unit.attributed_relation + " " + unit.qualification
                if unit
                else "A free paraphrase."
            )
            if k == "k1" and action == "drop":
                value = unit.attributed_relation if unit else value
            if k == "k2" and action == "synthesis":
                value = "Combined with Aries this means you are clever."
            if k == "k3" and action == "substitution":
                value = "यो चन्द्रचक्रको पहिलो चौथाइ हो।"
            if action == "predict":
                value = "You will become rich."
            if action == "number":
                value = value.replace("seven", "eight")
            if action == "attribution":
                value = value.replace("Iyer", "Another author")
            if hasattr(control, "prose"):
                value = control.prose[len(claims)]
            claims.append({"evidence": k, "text": value})
        if action == "wrong":
            claims[0]["evidence"] = "k3"
        if action == "extra":
            claims[0]["fact_ids"] = ["f1"]
        body = "{" if action == "decode" else json.dumps({"claims": claims}, ensure_ascii=False)
        body = getattr(control, "raw", body)
        return httpx.Response(
            200, json={"choices": [{"finish_reason": "stop", "message": {"content": body}}]}
        )

    adapter = RestAdapter("groq", MODEL, SecretStr("mock"), httpx.MockTransport(send), reading=True)
    gateway = HostedGateway((HostedRegistration(adapter, frozenset({Operation.PERSONALIZED})),), 2)
    control.mock_gateway = gateway
    trial = Trial(
        control.owner, control.pins, datetime.now(UTC) + timedelta(hours=1), control.root, gateway
    )
    monkeypatch.setattr("app.ai.personalized_study.dpapi", lambda data, protect: data[::-1])

    def qualify(request: ChatRequest, owner: UUID, resolve: Resolve, unlock: Any) -> Any:
        proofs: dict[str, Proof] = {}
        result = resolve({}, True, proofs)
        p = plan(control.task, request, result, proofs)
        if p:
            control.pins.setdefault(
                control.task + "-" + control.lang, (request.snapshot_id, fingerprint(p))
            )
            control.expected = wire(p)
            control.plan = p
        return qualify_personalized(trial, request, owner, resolve, unlock)

    control.app.state.qualify_reading = qualify

    def ask() -> dict[str, Any]:
        r = control.client.post(
            "/chat?format=parts-v1",
            headers={"origin": test_settings.KUNDALI_FRONTEND_ORIGIN},
            json=dict(
                question=question(control.task, control.lang),
                language=control.lang,
                snapshot_id=None
                if control.task == "sun" or getattr(control, "missing", False)
                else str(control.snapshot.snapshot_id),
            ),
        )
        assert r.status_code == 200
        return dict(r.json())

    control.post = ask
    return control


@pytest.mark.parametrize("lang", ["en", "ne"])
def test_connected(synthetic: SimpleNamespace, lang: str) -> None:
    s = synthetic
    s.lang = lang
    result = s.post()
    assert result.get("generation") == "personalized", result.get("outcome")
    assert len(result["explanations"]) == 3
    assert s.post() == result
    assert s.calls == [s.expected]
    assert str(s.snapshot.snapshot_id).encode() not in s.expected
    assert question("moon", lang).encode() not in s.expected
    assert len(s.expected) <= 5120


@pytest.mark.parametrize("action", ["synthesis", "substitution", "attribution", "drop"])
def test_independent_partial(synthetic: SimpleNamespace, action: str) -> None:
    s = synthetic
    s.action = action
    if action == "substitution":
        s.lang = "ne"
    result = s.post()
    assert len(result["explanations"]) == 2
    assert all(x not in str(result) for x in ("clever", "चन्द्रचक्र", "Another author"))


@pytest.mark.parametrize(
    "action", ["wrong", "extra", "number", "drop", "predict", "ok", "provider", "decode", "limit"]
)
def test_opening(synthetic: SimpleNamespace, action: str) -> None:
    s = synthetic
    s.task = "opening"
    s.action = action
    result = s.post()
    assert len(s.calls) == 1
    data = json.loads(json.loads(s.calls[0])["messages"][1]["content"])
    assert data["facts"]["f4"] == {"opening_lord": "Ketu"}
    if action == "limit":
        assert (s.root / "halt").is_file()
    else:
        assert result.get("generation") == ("personalized" if action == "ok" else "fallback")
        metrics = json.loads((s.root / "opening-en/metrics.json").read_bytes())
        assert metrics["attempts"][0]["detail"] == {
            "provider": "provider_schema",
            "decode": "json_decode",
            "extra": "output_schema",
            "wrong": "reference_rejection",
        }.get(action)


@pytest.mark.parametrize(
    "action", ["stale", "withdraw", "foreign", "missing", "approximate", "trace"]
)
def test_fail_closed(
    synthetic: SimpleNamespace, action: str, monkeypatch: pytest.MonkeyPatch
) -> None:
    s = synthetic
    s.action = action
    if action == "foreign":
        s.actor.id = uuid4()
    if action == "missing":
        s.missing = True
    if action == "approximate":
        s.snapshot.time_certainty = "approximate"
    if action == "trace":
        monkeypatch.setenv("LANGSMITH_TRACING", "true")
    assert "explanations" not in s.post()
    assert len(s.calls) == int(action in ("stale", "withdraw"))


def test_general(synthetic: SimpleNamespace) -> None:
    s = synthetic
    s.task = "sun"
    assert s.post()["generation"] == "personalized"
    assert json.loads(json.loads(s.calls[0])["messages"][1]["content"])["facts"] == {}


def test_partial_availability(synthetic: SimpleNamespace) -> None:
    synthetic.omit = "nakshatra"
    result = synthetic.post()
    assert result["outcome"] == "partial"
    assert [r["part_id"] for r in result["explanations"]] == ["part-1", "part-3"]


@pytest.mark.parametrize(
    "value", ["https://example.org", "www.example.org", "f1", "k1", "abc@2/test", "x" * 501]
)
def test_metadata(value: str) -> None:
    with pytest.raises(ValidationError):
        Draft.model_validate({"claims": [{"evidence": "k1", "text": value}]})


@pytest.mark.parametrize("digest", list(PROPOSITIONS))
def test_complete_proposition_required(digest: str) -> None:
    prop = PROPOSITIONS[digest]
    unit = Unit("part-1", "fixture", uuid4(), digest, prop.scope, "qualification", "binding")
    text = prop.attributed_relation + " " + prop.qualification
    assert supported(unit, text)
    assert supported(unit, prop.qualification + " " + prop.attributed_relation)
    assert not supported(unit, prop.attributed_relation)
    assert not supported(unit, text + " You will be rich.")
    if "27°" in text:
        assert not supported(unit, text.replace("27°", "25°"))
    if "debilitation" in text:
        assert not supported(unit, text.replace("debilitation", "exaltation"))


def test_composed_balance() -> None:
    unit = Unit(
        "part-1",
        "fixture",
        uuid4(),
        CASES["17-en"]["digest"],
        PROPOSITIONS[CASES["17-en"]["digest"]].scope,
        "condition",
        "binding",
    )
    sentence = "The remaining balance depends on the Moon’s progress through the birth "
    sentence += "Nakshatra when Ketu is the opening lord at birth."
    text = f"{sentence} {KETU.nominal} {KETU.convention}"
    assert supported(unit, text)
    for wrong in (
        text.replace("opening", "active"),
        text.replace("seven", "nine"),
        text.replace("depends", "does not depend"),
        text.split(" when")[0] + ".",
    ):
        assert not supported(unit, wrong)


def test_rights_binding_has_stable_sealed_order(synthetic: SimpleNamespace) -> None:
    s = synthetic
    s.task = "sun"
    match = s.matches["F01-en"]
    uses = ["adapt", "reproduce", "redistribute"]
    rights = match.rights.model_copy(update={"permitted_uses": frozenset(uses)})
    s.matches["F01-en"] = match.model_copy(update={"rights": rights})
    s.post()
    expected = rights.model_dump(mode="json")
    expected["permitted_uses"] = uses
    assert s.plan.units["k1"].binding == sha256(
        canonical_bytes([expected, match.source_version, match.tradition, "None", None])
    )
    changed = rights.model_copy(
        update={"permitted_uses": frozenset([*uses, "third_party_processing"])}
    )
    s.matches["F01-en"] = match.model_copy(update={"rights": changed})
    assert "generation" not in s.post()
    assert len(s.calls) == 1
