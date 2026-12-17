"""Fresh development paraphrases and deterministic changes to synthetic evidence."""

import json
from dataclasses import replace
from datetime import timedelta
from typing import Any
from unittest.mock import patch
from uuid import UUID

import pytest

from app.ai.capability_constraints import validate_request
from app.ai.overview_scope import Topic
from app.ai.tool_scope import Operation, Period, Placement, Star
from app.api.schemas.chat import MultipartChatResponse, SupportedChatPart
from app.db.models.profile import TimeCertainty
from app.knowledge.chunking import PlanetInHouse
from app.services import capability_rehearsal as service
from app.services import tool_chat
from tests.unit.test_v21i import (
    AD,
    BOTH,
    CAREER,
    END,
    FOLLOW,
    HOUSE,
    MD,
    MOON,
    PRIOR,
    REL,
    SIGN,
    STAR,
    TIMELINE,
    VENUS,
    YOGA,
    active,
    read,
    visible,
    wire,
)
from tests.v21i import Lab
from tests.v21r_revision import Proposal, compile_shadow

EXPLAIN = "Explain my Moon sign"
MEANING = dict(SIGN, interpret=True)


def approved() -> Lab:
    lab = Lab()
    for index, (planet, house, word) in enumerate(
        [("Venus", 6, "cooperation"), ("Saturn", 10, "patience")], 3
    ):
        rule = PlanetInHouse.model_validate(
            dict(planet=planet, house=house, topic="planet_in_house")
        )
        row = lab.rows[1].model_copy(
            update=dict(
                citation_id=f"synthetic-{index}@1/example@1",
                source_id=f"synthetic-{index}",
                applicability=rule,
                topic=rule.topic,
                display_approval_id=UUID(int=index),
                content=f"This synthetic lesson links {planet} in house {house} with {word}.",
            )
        )
        lab.rows.append(row)
    return lab


@pytest.mark.parametrize(
    "question,items,values",
    [
        ("Please show my Moon's sign", [SIGN], ["Moon is in Aries"]),
        ("What sign contains my Moon?", [SIGN], ["Moon is in Aries"]),
        ("Which house is my Mercury in?", [read("house", "Mercury")], ["Mercury is in house 3"]),
        ("Can you locate the house occupied by my natal Sun?", [read("house", "Sun")], ["house 2"]),
        ("मेरो शुक्र कुन राशिमा छ?", [read("sign", "Venus")], ["Venus is in Virgo"]),
        ("Mero Surya kun bhav ma cha?", [read("house", "Sun")], ["Sun is in house 2"]),
        ("मेरो Saturn कुन sign मा छ?", [read("sign", "Saturn")], ["Saturn is in Capricorn"]),
        ("Show my Venus sign and house", [read("sign", "Venus"), HOUSE], ["Virgo", "house 6"]),
        ("Show my Moon sign and show my Venus house", [SIGN, HOUSE], ["Aries", "house 6"]),
        (
            "My current Antardasha and my current Mahadasha",
            [active("AD"), active("MD")],
            ["Rahu is the Antardasha", "Ketu is the Mahadasha"],
        ),
        (
            "Show my Moon sign? मेरो हालको अन्तर्दशा कहिले सकिन्छ?",
            [SIGN, TIMELINE],
            ["Aries", "2003-10-07T11:29"],
        ),
        ("What constellation of the zodiac holds my Moon?", [SIGN], []),
        ("Where in the houses does my Venus sit?", [HOUSE], []),
    ],
)
def test_variation(question: str, items: list[object], values: list[str]) -> None:
    lab = Lab()
    result = lab.run(question, wire(*items))
    assert len(lab.results) == len(values)
    if not values:
        assert result.status == "unverified" and not result.answers
        return
    assert result.status == "verified"
    for answer, value in zip(result.answers, values, strict=True):
        assert value in visible(answer)


@pytest.mark.parametrize(
    "question,proposal,word,conditional",
    [
        (EXPLAIN, MEANING, "reflection", False),
        (EXPLAIN, MEANING, "reflection", True),
        (REL, "relationships", "cooperation", False),
        (CAREER, "career", "patience", False),
    ],
)
def test_personal(question: str, proposal: object, word: str, conditional: bool) -> None:
    lab = approved()
    if conditional:
        lab.snapshot.time_certainty = TimeCertainty.APPROXIMATE
        lab.rows[1] = lab.rows[1].model_copy(update={"conditional": True})
    result = lab.run(question, wire(proposal))
    (answer,) = result.answers
    assert isinstance(answer, MultipartChatResponse)
    assert result.status == ("partial" if answer.overview else "verified")
    supported = [p for p in answer.parts if isinstance(p, SupportedChatPart)]
    (part,) = supported
    assert part.snapshot and part.citation and part.approved_passage
    assert part.claim.conditional == conditional and word in part.approved_passage
    assert part.citation.citation_id == part.claim.citation_id
    assert part.claim.kind == ("conditional_interpretation" if conditional else "interpretation")
    if answer.overview:
        assert answer.overview.limitation and len(answer.parts) == 2
    print(question, part.claim.kind, part.approved_passage, part.citation.citation_id)


def test_fact_without_source() -> None:
    result = Lab(rows=[]).run(EXPLAIN, wire(MEANING))
    (answer,) = result.answers
    assert result.status == "partial" and isinstance(answer, MultipartChatResponse)
    assert "Moon is in Aries" in visible(answer) and answer.parts[-1].disposition == "unavailable"
    assert not result.token


@pytest.mark.parametrize("which,value", [("first", "house 1"), ("second", "house 6")])
def test_compound_selection(which: str, value: str) -> None:
    lab = Lab()
    result = lab.run("Show my Moon sign and show my Venus sign", wire(SIGN, read("sign", "Venus")))
    assert result.token
    assert lab.run(FOLLOW, wire(PRIOR)).status == "clarify"
    lab.token = result.token
    follow = lab.run(f"What about the {which} planet's house?", wire(read("house", which)))
    assert follow.status == "verified" and value in visible(follow.answers[0])


def test_period_reference_and_partial() -> None:
    lab = Lab()
    assert lab.run(MOON + " " + AD, wire(SIGN, active("AD"))).token
    assert "2003-10-07T11:29" in visible(lab.ask("When does it end?", wire(TIMELINE))[0])
    result = lab.run(MOON + " " + YOGA, wire(SIGN, "gajakesari"))
    assert result.status == "partial" and not result.token and len(result.answers) == 2
    assert lab.run(FOLLOW, wire(PRIOR)).status == "clarify"


@pytest.mark.parametrize("change", ["family", "expired", "revision", "snapshot", "owner"])
def test_replay(change: str) -> None:
    lab = Lab()
    token = lab.run(MOON + " " + AD, wire(SIGN, active("AD"))).token
    assert token
    for _ in range(2):
        lab.token = token
        assert lab.run(FOLLOW, wire(PRIOR)).status == "verified"
    lab.token = token
    if change == "family":
        lab.family = UUID(int=777)
    elif change == "expired":
        lab.clock.advance(timedelta(minutes=15))
    elif change == "snapshot":
        lab.snapshot.snapshot_id = UUID(int=78)
    elif change == "owner":
        lab.owner = UUID(int=89)
    else:
        lab.stamp = replace(lab.stamp, profile_revision=3)
        lab.snapshot.profile_revision = 3
    assert lab.run(FOLLOW, wire(PRIOR)).status == "clarify" and not lab.results


@pytest.mark.parametrize(
    "fault",
    [
        "approval",
        "withdrawn",
        "content",
        "applicability",
        "account",
        "digest",
        "revision",
        "time",
        "engine",
        "method",
    ],
)
def test_after_siblings(fault: str) -> None:
    lab = approved()
    release = service.Rehearsal._release

    def change(self: service.Rehearsal, *args: Any) -> service.Outcome:
        assert len(lab.results) == 2 and lab.checks == 2
        if fault == "account":
            lab.active = False
        elif fault == "withdrawn":
            lab.rows.clear()
        elif fault == "digest":
            lab.stamp = replace(lab.stamp, ciphertext_sha256=b"b" * 32)
            lab.unchanged = False
        elif fault == "revision":
            lab.unchanged = False
        elif fault == "time":
            lab.clock.advance(timedelta(days=8))
        elif fault in ("engine", "method"):
            evidence = args[-1][-1]
            evidence.results = (replace(evidence.results[0], **{fault: "conflict"}),)
        else:
            updates: dict[str, dict[str, Any]] = {
                "approval": dict(display_approval_id=UUID(int=93)),
                "content": dict(content="Different synthetic content."),
                "applicability": dict(applicability=lab.rows[2].applicability),
            }
            lab.rows[1] = lab.rows[1].model_copy(update=updates[fault])
        return release(self, *args)

    with patch.object(service.Rehearsal, "_release", change):
        result = lab.run(EXPLAIN + "? " + END, wire(MEANING, TIMELINE))
    assert result.status in ("denied", "grounding") and not result.answers and not result.token


def test_between_siblings() -> None:
    lab = Lab()
    original = tool_chat.respond_with_tools

    def replaced(*args: Any, **kwargs: Any) -> Any:
        result = original(*args, **kwargs)
        lab.stamp = replace(lab.stamp, ciphertext_sha256=b"d" * 32)
        return result

    with patch.object(tool_chat, "respond_with_tools", replaced):
        result = lab.run(MOON + " " + VENUS, wire(SIGN, HOUSE))
    assert result.status == "grounding" and not result.answers


def test_final_deadline() -> None:
    lab = Lab()
    check = service._current_parts

    def delayed(*args: Any) -> bool:
        valid = check(*args)
        lab.clock.advance(timedelta(days=8))
        return valid

    with patch.object(service, "_current_parts", delayed):
        assert lab.run(END, wire(TIMELINE)).status == "grounding"


def test_normal_outcomes() -> None:
    lab = Lab()
    lab.active = False
    assert lab.run(MOON, wire(SIGN)).status == "denied" and not lab.results
    for q, raw, status in [
        ("Which Dasha am I in?", wire("clarify-level"), "clarify"),
        ("What about my career next year?", wire("future-career"), "unsupported"),
        (END, wire(active("AD")), "contradiction"),
        (EXPLAIN, wire(SIGN), "contradiction"),
        (MOON, wire(dict(SIGN, answer="Aries")), "invalid"),
        ("My partner's Moon sign", wire(SIGN), "unverified"),
    ]:
        result = lab.run(q, raw, "ne")
        assert result.status == status and result.message and not result.answers


def goal(
    action: str, terms: list[str], body: str = "unspecified", time: str = "unspecified"
) -> dict[str, object]:
    return dict(goal=action, scope="own", terms=terms, body=body, time=time, depth="unspecified")


@pytest.mark.parametrize(
    "question,goals,direct",
    [
        (MOON, [goal("read", ["sign"], "Moon")], [SIGN]),
        (BOTH, [goal("read", ["nakshatra", "pada"])], [STAR]),
        ("What is the Pada of my birth Nakshatra?", [goal("read", ["pada"])], [read("pada")]),
        (
            AD + " " + MD,
            [goal("active", ["antardasha", "mahadasha"])],
            [active("AD"), active("MD")],
        ),
        (
            MOON + " " + END,
            [goal("read", ["sign"], "Moon"), goal("end", ["antardasha"])],
            [SIGN, TIMELINE],
        ),
        (REL, [goal("overview", ["relationships"])], ["relationships"]),
        (FOLLOW, [goal("read", ["house"], "prior")], [PRIOR]),
        ("Which Dasha am I in?", [goal("active", ["dasha"])], ["clarify-level"]),
        (
            "What about my career next year?",
            [goal("overview", ["career"], time="future")],
            ["future-career"],
        ),
    ],
)
def test_reference(question: str, goals: list[dict[str, object]], direct: list[object]) -> None:
    reference = compile_shadow(
        Proposal.model_validate_json(json.dumps(dict(goals=goals))),
        ("Moon",) if question == FOLLOW else (),
    )
    lab = approved()
    if reference.status != "candidate":
        assert reference.status in ("clarify", "unavailable")
        assert validate_request(question, wire(*direct)).status == (
            "clarify" if reference.status == "clarify" else "unsupported"
        )
        return
    translated: list[object] = []
    for step in reference.steps:
        if isinstance(step, Topic):
            translated.append(step.kind)
        else:
            assert isinstance(step, Operation)
            arg = step.args
            if isinstance(arg, Period):
                translated.append(
                    dict(
                        level=arg.level,
                        action="active" if step.name == "get_active_dasha" else "end",
                    )
                )
            else:
                assert isinstance(arg, Placement | Star)
                translated.append(read(arg.field, arg.planet))
    if question == FOLLOW:
        lab.ask(MOON, wire(SIGN))
    prior = lab.token
    first = lab.run(question, wire(*translated))
    lab.token = prior
    second = lab.run(question, wire(*direct))
    assert first.status in ("verified", "partial") and first.answers == second.answers


def test_supported_unavailable_comparison() -> None:
    goals = [goal("read", ["sign"], "Moon"), goal("detect", ["gajakesari"])]
    reference = compile_shadow(Proposal.model_validate_json(json.dumps(dict(goals=goals))))
    assert reference.status == "unavailable" and not reference.steps
    direct = Lab().run(MOON + " " + YOGA, wire(SIGN, "gajakesari"))
    assert direct.status == "partial" and "Aries" in visible(direct.answers[0])
    assert "unavailable" in visible(direct.answers[1]) and not direct.token


def test_two_independent_citations() -> None:
    lab = approved()
    question = EXPLAIN + "? Explain my Venus house"
    result = lab.run(question, wire(MEANING, dict(HOUSE, interpret=True)))
    assert result.status == "verified"
    assert [visible(a) for a in result.answers] == [r.content for r in lab.rows[1:3]]

    def change_last(*args: Any, **kw: Any) -> bool:
        ok = original(*args, **kw)
        if "reflection" in visible(args[1].answer):
            lab.rows.pop(2)
        return ok

    original = service._current_parts
    with patch.object(service, "_current_parts", change_last):
        changed = lab.run(question, wire(MEANING, dict(HOUSE, interpret=True)))
    assert changed.status == "grounding" and not changed.answers


def test_inconsistent_time() -> None:
    lab = Lab()
    dispatch = tool_chat.respond_with_tools

    def conflict(*args: Any, **kwargs: Any) -> Any:
        answer = dispatch(*args, **kwargs)
        assert answer is not None
        return answer.model_copy(update={"evaluated_at": lab.clock.now() + timedelta(hours=1)})

    with patch.object(tool_chat, "respond_with_tools", conflict):
        assert lab.run(END, wire(TIMELINE)).status == "grounding"


def test_storage_exception_is_not_a_disposition() -> None:
    lab = Lab()
    with (
        patch.object(lab, "read", side_effect=RuntimeError("unavailable storage")),
        pytest.raises(RuntimeError, match="unavailable storage"),
    ):
        lab.run(MOON, wire(SIGN))
