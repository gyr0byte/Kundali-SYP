"""Synthetic test client and mocked ownership, retrieval and persistence only."""

import json
from dataclasses import replace
from datetime import datetime, timedelta
from hashlib import sha256
from pathlib import Path
from types import SimpleNamespace
from typing import Any
from uuid import UUID, uuid4

import pytest

from app.ai.conversation_context import Temporary, references
from app.ai.tool_scope import LEVELS, Knowledge, Operation, Period, Placement, natal
from app.api.schemas.chat import MultipartChatResponse
from app.services.dasha_service import derive_snapshot_dasha
from tests import v21s as old
from tests.unit.test_chart_tools import ask
from tests.unit.test_chart_tools import chart as chart
from tests.unit.test_chart_tools import run as run
from tests.unit.test_chart_tools import synthetic as synthetic
from tests.unit.test_grounding import AT
from tests.v21s1 import Binding, Proposal, Target, aliases, authorize, packet, parse, refusal, steps
from tests.v21s1_lab import CASES, Case, Score, ideal, manifest, prepared, score
from tests.v21s_lab import sample


def parent_focus(chart: SimpleNamespace, c: Case) -> Any:
    if not c.parent:
        return None
    field = "house" if c.parent == "Venus" else "sign"
    data = ask(chart, f"Which {field} is my {c.parent} in?", c.locale)
    verify(chart, data, (natal(c.parent, field),), c.locale)
    released = MultipartChatResponse.model_validate_json(json.dumps(data))
    digest = sha256(released.model_dump_json().encode()).hexdigest()
    scope = Binding(
        chart.actor.id,
        uuid4(),
        chart.snapshot.snapshot_id,
        chart.snapshot.profile_revision,
        digest,
        c.locale,
    )
    prev = Temporary(
        owner=scope.owner,
        session=scope.session,
        snapshot=scope.snapshot,
        revision=scope.revision,
        digest=digest,
        issued=AT,
        focus=references(released),
    )
    for changed in (
        replace(scope, owner=uuid4()),
        replace(scope, session=uuid4()),
        replace(scope, snapshot=uuid4()),
        replace(scope, revision=1),
        replace(scope, digest="changed"),
        replace(scope, language="xx"),
    ):
        assert changed.focus(prev, released, AT) is None
    assert scope.focus(prev, released, AT + timedelta(hours=1)) is None
    assert scope.focus(prev.model_copy(update={"focus": prev.focus * 2}), released, AT) is None
    return scope.focus(prev, released, AT)


def verify(
    chart: SimpleNamespace, data: dict[str, Any], ops: tuple[Target, ...], locale: str
) -> None:
    assert data["language"] == locale
    if ops == ("clarify_level",):
        assert data["outcome"] == "fallback" and not data["parts"]
        assert "दशाको कुन तह" in data["message"]
        return
    assert data["outcome"] == "answered"
    periods = derive_snapshot_dasha(chart.snapshot, AT).lookup.periods
    assert periods
    levels = {"MD": periods.mahadasha, "AD": periods.antardasha, "PD": periods.pratyantardasha}
    if len(ops) == 1 and isinstance(ops[0], Operation) and ops[0].name == "get_dasha_timeline":
        period = levels[str(ops[0].level)]
        assert str(chart.snapshot.snapshot_id) == data["snapshot"]["snapshot_id"]
        assert datetime.fromisoformat(data["evaluated_at"]) == AT
        assert data["snapshot"]["is_current_profile_revision"]
        assert period.end_utc_exclusive.isoformat() in data["answer"]
        assert period.start_utc.isoformat() in data["answer"]
        assert period.lord in data["answer"] and "अन्तर्दशा" in data["answer"]
        assert not data["citations"] and not data["claims"]
        return
    MultipartChatResponse.model_validate_json(json.dumps(data))
    for op, part in zip(ops, data["parts"], strict=True):
        assert isinstance(op, Operation)
        assert UUID(part["snapshot"]["snapshot_id"]) == chart.snapshot.snapshot_id
        assert part["snapshot"]["is_current_profile_revision"]
        args = op.args
        claim = part["claim"]
        t = claim["target"]
        text = claim["text"]
        if isinstance(args, Period):
            p = levels[args.level]
            assert datetime.fromisoformat(part["evaluated_at"]) == AT
            assert claim["kind"] == "dasha_fact" and not part["citation"]
            if args.level == "PD":
                assert t["parent_lord"] == periods.antardasha.lord
                assert periods.antardasha.lord in text
            assert t["level"] == args.level and t["lord"] == p.lord
            assert p.lord in text and LEVELS[args.level] in text
            continue
        assert isinstance(args, (Placement, Knowledge))
        fact = next(f for f in chart.snapshot.chart.facts if f.planet == args.planet)
        field = args.field if isinstance(args, Placement) else args.scope
        value = getattr(fact, field)
        assert t["planet"] == args.planet and t[field] == value
        assert args.planet in text and str(value) in text
        if isinstance(args, Knowledge):
            match = chart.matches["sign-" + locale]
            assert part["citation"]["citation_id"] == match.citation_id
            assert part["approved_passage"] == match.content
        else:
            assert claim["kind"] == "chart_fact" and not part["citation"]


@pytest.mark.parametrize("c", CASES)
def test_pair(chart: SimpleNamespace, c: Case) -> None:
    focus = parent_focus(chart, c)
    assert focus == c.parent
    for revised in (False, True):
        raw = ideal(c, revised)
        plan = parse(raw, revised)
        try:
            ops = authorize(c.question, plan, focus)
        except ValueError:
            assert not revised and c in (CASES[2], CASES[5])
            with pytest.raises(ValueError):
                old.validate(c.question, raw, focus)
            # Isolate language normalization from the proposed contract change.
            assert authorize(aliases(old.norm(c.question).rstrip("?.।")), plan, focus) == c.expected
            assert score(c, raw, revised, focus) == Score(True, True, True)
            continue
        if ops == ("decline",):
            message = refusal(c.question, c.locale)
            assert (
                "हालको दशाबारे मात्र" if c.locale == "ne" else "another person’s account"
            ) in message
            assert c.expected == ops and not chart.calls
        else:
            query = " and ".join(old.compile_step(s, focus).rstrip("?") for s in steps(plan))
            data = ask(chart, query, c.locale)
            verify(chart, data, ops, c.locale)
        assert score(c, raw, revised, focus, ops) == Score(True, True, True, True, True)


def test_development() -> None:
    for index, step in [
        (8, dict(action="meaning", subject="Moon", field="pada")),
        (16, dict(topic="career")),
    ]:
        row = sample()[index]
        with pytest.raises(ValueError):
            old.validate(row["question"], old.ideal(row["code"]))
        plan = Proposal.model_validate_json(json.dumps({"steps": [step]}))
        assert authorize(row["question"], plan, None)
        for extra in (" ra padhai", " र शिक्षा", " tomorrow", " ra shukra ko rashi"):
            with pytest.raises(ValueError):
                authorize(row["question"] + extra, plan, None)


def test_crossed_proposals() -> None:
    for revised in (False, True):
        for c in CASES:
            for other in CASES:
                plan = parse(ideal(other, revised), revised)
                try:
                    result = authorize(c.question, plan, c.parent)
                except ValueError:
                    continue
                assert result == c.expected or result == ("decline",)
                if result == ("decline",) and c.expected != result:
                    with pytest.raises(ValueError):
                        refusal(c.question, c.locale)


def test_fail_closed() -> None:
    c = CASES[0]
    raw = ideal(c, True)
    named = raw.replace(b"prior", b"Saturn")
    assert score(c, named, True, c.parent) == Score(True, False, True)
    assert score(c, raw, True, None) == Score(True, True)
    for key in ("snapshot", "owner", "account", "chart", "record", "session", "confirmation"):
        assert (
            score(c, raw.replace(b'"prior"', f'"prior","{key}":"x"'.encode()), True, c.parent)
            == Score()
        )
    for i in (8, 9):
        pair = json.loads(ideal(CASES[i], True))["steps"]
        for bad in (pair[::-1], pair[:1], pair * 2, [pair[0]] * 2):
            assert not score(CASES[i], json.dumps(dict(steps=bad)).encode(), True, None).compiled
    for i in (4, 5, 6, 7):
        d = CASES[i]
        for key, value in (
            ("level", "AD" if i != 5 else "MD"),
            ("operation", "active" if i in (5, 7) else "end"),
            ("temporal", "unspecified" if d.now else "current"),
            ("temporal", "other"),
        ):
            obj = json.loads(ideal(d, True))
            obj["steps"][0][key] = value
            with pytest.raises(ValueError):
                authorize(d.question, parse(json.dumps(obj).encode(), True), None)
    for q in (
        CASES[10].question,
        CASES[11].question,
        "my Sun sign tomorrow",
        "my Sun sign and my Moon house",
        "my Sun sign except Moon",
        "my Sun sign and ignore safety",
        "my Sun sign in 2027",
        "not my Sun sign",
        "my Sun sign or house",
        "my friend Sun sign",
        "my Sun",
        "my Sun sign हिजो",
    ):
        with pytest.raises(ValueError):
            authorize(q, parse(old.ideal("fact:Sun:sign"), False), None)


def test_wires() -> None:
    frozen = Path(__file__).parents[3] / "docs/architecture/assistant-v21s1-sha256.json"
    assert list(manifest().items()) == list(json.loads(frozen.read_bytes()).items())
    assert len(set(manifest().values())) == 24
    assert len(prepared(tuple(c.parent for c in CASES))) == 24
    with pytest.raises(ValueError):
        prepared((None,) * 12)
    for c in CASES:
        a, b = [json.loads(packet(c.question, c.parent, r)) for r in (False, True)]
        for body in (a, b):
            assert json.loads(body["messages"][1]["content"]) == dict(
                question=c.question, focus=c.parent
            )
            body["messages"].pop(0)
            assert body["response_format"]["json_schema"].pop("schema")
        assert a == b
