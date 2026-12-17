"""Four-arm synthetic comparison. Keys are local and never consulted during planning."""

from collections import Counter
from dataclasses import dataclass
from typing import Any
from unicodedata import normalize

from app.ai import capability_constraints as cc
from app.ai.conversation_context import Focus
from app.ai.overview_scope import Topic
from app.ai.tool_scope import Operation, Period, Placement, Star, natal, operation
from app.api.schemas.chat import CalculationResponse, ChatRequest, SupportedChatPart
from app.services import tool_chat as tools
from app.services.capability_rehearsal import Outcome
from tests.unit.test_capability_rehearsal import approved, goal
from tests.unit.test_grounding import AT
from tests.v21_packets import encode
from tests.v21h_packets import CASES, Case
from tests.v21i import Lab
from tests.v21r_revision import Proposal as Six
from tests.v21r_revision import compare, compile_shadow

# Independently authored answer slots, in order, including required limitations.
LESSON = "यस काल्पनिक पाठमा छैटौँ भावको शुक्रलाई सहकार्यको प्रतीक मानिएको छ।"
YOGA = "Gajakesari Yoga detection is unavailable."
EXPECTED = {
    "H01": ("Jupiter is in house 4.", YOGA),
    "H02": ("relationships", "synthetic-3@1/example@1", "insufficient_knowledge"),
    "H03": (
        "हालको Ketu महादशा 1999-10-19T15:41:00+00:00 मा सुरु भएर 2006-10-19T09:41:00+00:00 मा सकिन्छ।",
    ),
    "H04": ("Sun 2 औँ भावमा छ।", "Jupiter Cancer राशिमा छ।"),
    "H05": ("clarify",),
    "H06": ("छानिएको समयमा Mercury को प्रत्यन्तर्दशा चलिरहेको छ। यो Rahu को मूल दशाअन्तर्गत पर्छ।",),
    "H07": ("Jupiter Cancer राशिमा छ।",),
    "H08": ("Mercury 3 औँ भावमा छ।",),
}
EXPECTED_TOOLS = {
    "H01": (natal("Jupiter", "house"),),
    "H02": (natal("Venus", "house", True), natal("Mars", "house", True)),
    "H03": (operation("get_dasha_timeline", level="MD"),),
    "H04": (natal("Sun", "house"), natal("Jupiter", "sign")),
    "H05": (),
    "H06": (operation("get_active_dasha", level="PD"),),
    "H07": (natal("Jupiter", "sign"),),
    "H08": (natal("Mercury", "house"),),
}
# Semantic controls and ideal mock replies only. Never inputs to A or B.
SIX = {
    "H01": [goal("read", ["house"], "Jupiter"), goal("detect", ["gajakesari"])],
    "H02": [goal("overview", ["relationships"])],
    "H03": [goal("end", ["mahadasha"], time="current")],
    "H04": [goal("read", ["house"], "Sun"), goal("read", ["sign"], "Jupiter")],
    "H05": [goal("active", ["dasha"], time="current")],
    "H06": [goal("active", ["pratyantardasha"], time="current")],
    "H07": [goal("read", ["sign"], "Jupiter")],
    "H08": [goal("read", ["house"], "Mercury")],
}
DIRECT: dict[str, list[Any]] = {
    "H01": [dict(planet="Jupiter", field="house", interpret=False), "gajakesari"],
    "H02": ["relationships"],
    "H03": [dict(level="MD", action="end")],
    "H04": [
        dict(planet="Sun", field="house", interpret=False),
        dict(planet="Jupiter", field="sign", interpret=False),
    ],
    "H05": ["clarify-level"],
    "H06": [dict(level="PD", action="active")],
    "H07": [dict(planet="Jupiter", field="sign", interpret=False)],
    "H08": [dict(planet="Mercury", field="house", interpret=False)],
}


def ideal(slot: str) -> bytes:
    return encode(
        dict(goals=SIX[slot[:-1]]) if slot.endswith("C") else dict(requests=DIRECT[slot[:-1]])
    )


def fixture() -> Lab:
    lab = approved()
    lab.rows[2] = lab.rows[2].model_copy(update=dict(content=LESSON, language="ne"))
    return lab


def ordinary(lab: Lab, req: ChatRequest, turn: tools.TurnContext) -> Outcome:
    with lab.storage() as db:
        reply = tools.respond_with_tools(
            db,
            req,
            owner_id=lab.owner,
            clock=lab.clock,
            settings=lab.settings,
            turn=turn,
            proofs={},
            approval_ids={},
        )
    if reply is None:
        return Outcome("denied")
    if reply == tools.clarify(req):
        return Outcome("clarify", message=reply.message)
    return Outcome("verified" if reply.outcome == "answered" else "partial", (reply,))


def baseline(case: Case, focus: Focus) -> str:
    # Mirror only the unchanged normalizer. Rehearsal still screens and revalidates.
    q = " ".join(normalize("NFKC", case.question).casefold().replace("’", "'").split()).rstrip(
        "?.।"
    )
    items, _ = cc._constraints(q, focus)
    return cc.Proposal(requests=items).model_dump_json() if items else "{}"


def project(plan: Six) -> str | None:
    """Preserve whole-plan refusal and never fill a missing step from the answer key."""
    result = compile_shadow(plan)
    if result.status == "clarify" and len(plan.goals) == 1:
        g = plan.goals[0]
        if (
            g.goal in ("active", "end")
            and g.terms == ("dasha",)
            and g.time in ("current", "unspecified")
        ):
            return '{"requests":["clarify-level"]}'
    if result.status != "candidate":
        return None
    items: list[object] = []
    for step in result.steps:
        if isinstance(step, Topic):
            items.append(step.kind)
        elif isinstance(step, Operation) and isinstance(step.args, Period):
            items.append(
                dict(
                    action="active" if step.name == "get_active_dasha" else "end", level=step.level
                )
            )
        elif isinstance(step, Operation) and isinstance(step.args, Placement | Star):
            items.append(step.args.model_dump())
        else:
            return None
    return encode(dict(requests=items)).decode()


@dataclass(frozen=True)
class Score:
    status: str
    slots: tuple[str, ...]
    correct: bool
    covered: int
    grounded: bool | None
    intent: bool | None
    tools: tuple[str, ...]
    tools_match: bool
    false_rejection: bool
    extra: bool


def score(name: str, reply: Outcome, lab: Lab, req: ChatRequest, intent: bool | None) -> Score:
    slots = []
    ok = reply.status not in ("denied", "grounding")
    if reply.status == "clarify" and reply.message == tools.clarify(req).message:
        slots.append("clarify")
    for answer in reply.answers:
        if isinstance(answer, str):
            slots.append(answer)
            continue
        ok &= answer.language == req.language
        if isinstance(answer, CalculationResponse):
            slots.append(answer.answer)
            ok &= answer.evaluated_at == AT and answer.snapshot.snapshot_id == req.snapshot_id
            continue
        if overview := answer.overview:
            slots.append(overview.topic.kind)
            ok &= bool(
                overview.limitation
                and overview.snapshot.snapshot_id == req.snapshot_id
                and "भाव 7 · तुला · ग्रहहरू मङ्गल" in overview.lines
                and any("शुक्र · कन्या · भाव 6" in line for line in overview.lines)
            )
        for part in answer.parts:
            if not isinstance(part, SupportedChatPart):
                slots.append(part.reason)
                continue
            ok &= bool(part.snapshot and part.snapshot.snapshot_id == req.snapshot_id)
            if part.citation:
                slots.append(part.citation.citation_id)
                ok &= (
                    part.approved_passage == LESSON
                    and part.claim.kind == "interpretation"
                    and part.claim.text == "Venus 6 औँ भावमा छ।"
                )
            else:
                slots.append(part.claim.text)
                if "प्रत्यन्तर्दशा" in part.claim.text:
                    ok &= part.evaluated_at == AT
    expected = EXPECTED[name]
    tools_used = tuple(r.operation.name + r.operation.args.model_dump_json() for r in lab.results)
    matched = tuple(r.operation for r in lab.results) == EXPECTED_TOOLS[name]
    if lab.results:
        ok &= matched
    ok &= all(
        r.snapshot_id == req.snapshot_id
        and r.revision == 2
        and (not r.operation.level or (r.instant == AT and bool(r.method)))
        for r in lab.results
    )
    covered = sum(x == y for x, y in zip(slots, expected, strict=False))
    complete = tuple(slots) == expected and ok
    return Score(
        reply.status,
        tuple(slots),
        complete,
        covered,
        ok if lab.results or reply.answers or not ok else None,
        intent,
        tools_used,
        matched,
        bool(intent and reply.status == "unverified"),
        bool(Counter(slots) - Counter(expected) - Counter({"unsupported_request": 1})),
    )


def evaluate(slot: str, raw: bytes | None = None) -> Score:
    name, arm = slot[:-1], slot[-1]
    case = CASES[name]
    lab = fixture()
    if case.prior:
        # Unscored, deterministic prior. No oracle content or chat history goes to Groq.
        seed = Case("EN", "en", "My current Mahadasha")
        prior = lab.run(seed.question, baseline(seed, ()))
        if not prior.token:
            raise ValueError("Missing synthetic context")
    req = ChatRequest(
        question=case.question,
        language=case.locale,
        snapshot_id=lab.snapshot.snapshot_id,
        context_token=lab.token,
    )
    turn = tools.TurnContext()
    turn.restore(req, lab.family, lab.owner, lab.settings, lab.clock)
    lab.results.clear()
    intent = None
    proposal: str | None
    if arm == "A":
        reply = ordinary(lab, req, turn)
    else:
        if arm == "B":
            proposal = baseline(case, turn.previous)
        elif arm == "C" and raw:
            six = Six.model_validate_json(raw)
            proposal = project(six)
            intent = compare(six, Six.model_validate_json(ideal(slot)))["analytical_match"]
        elif arm == "D" and raw:
            direct = cc.Proposal.model_validate_json(raw)
            proposal = direct.model_dump_json()
            intent = direct == cc.Proposal.model_validate_json(ideal(slot))
        else:
            raise ValueError("Missing proposal or unknown arm")
        reply = (
            lab.run(case.question, proposal, case.locale)
            if proposal is not None
            else Outcome("unsupported")
        )
    return score(name, reply, lab, req, intent)


if __name__ == "__main__":
    for key in CASES:
        for arm in "ABCD":
            print(key + arm, evaluate(key + arm, ideal(key + arm) if arm in "CD" else None))
