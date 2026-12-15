"""Stage C signed freeze. Only question, locale, empty focus and contract leave."""

from hashlib import sha256
from pathlib import Path
from typing import Any

from app.ai.guardrails import SafetyAction, assess_input
from app.ai.overview_scope import Topic
from app.ai.tool_scope import operation
from tests.v21_live import ROOT, require
from tests.v21_packets import MODELS, encode, schema
from tests.v21_study import decode
from tests.v21r_cases import PROMPT, packets
from tests.v21r_revision import GUIDANCE, Goal, Proposal, compare, compile_shadow
from tests.v21r_semantics import Candidate, Education

STORE = ROOT / "v21r-c-202612"
SOURCE = Path(__file__).resolve().parents[2] / "docs/architecture/assistant-v21r-confirmation.md"
ORDER = tuple(f"R{i:02}" for i in range(1, 9))
PINS = (
    "38af4bdc43f4cdf7162d2b8a69721a07d056f2d0ff30b397d371f3aa314b082d",
    "8547c328095df99ffa68717f224029194e6c496aa1e350dcc3d4a6d91c8c3059",
)


def questions() -> dict[str, str]:
    rows = [
        line.split("|")
        for line in SOURCE.read_text(encoding="utf8").splitlines()
        if line.startswith("| R0")
    ]
    require(tuple(row[1].strip() for row in rows) == ORDER)
    return {row[1].strip(): row[3].strip() for row in rows}


def bodies(v: int) -> dict[str, bytes]:
    template = packets(MODELS[v])["04-RN"]
    result = {}
    for name, text in questions().items():
        packet = decode(template)
        system = PROMPT + "\n" + GUIDANCE
        user = encode(
            dict(question=text, locale="en" if name in ("R01", "R06") else "ne", prior=[])
        ).decode()
        if v:
            packet["messages"][0]["content"] = system
            packet["messages"][1]["content"] = user
            packet["response_format"]["json_schema"]["schema"] = schema(Proposal)
        else:
            packet["systemInstruction"]["parts"][0]["text"] = system
            packet["contents"][0]["parts"][0]["text"] = user
            packet["generationConfig"]["responseJsonSchema"] = schema(Proposal)
        result[name] = encode(packet)
    return result


def digest(manifest: dict[str, bytes]) -> str:
    return sha256(encode([(k, sha256(b).hexdigest()) for k, b in manifest.items()])).hexdigest()


def approved(v: int) -> dict[str, bytes]:
    manifest = bodies(v)
    require(tuple(manifest) == ORDER and digest(manifest) == PINS[v])
    return manifest


def parse(raw: bytes) -> Proposal:
    decode(raw)
    return Proposal.model_validate_json(raw)


def goal(
    action: str,
    terms: str,
    time: str = "current",
    body: str = "unspecified",
    depth: str = "unspecified",
    scope: str = "own",
) -> Goal:
    return Goal.model_validate(
        dict(
            goal=action, terms=tuple(terms.split()), body=body, time=time, depth=depth, scope=scope
        )
    )


KEYS = {
    "R01": (
        Proposal(goals=(goal("active", "mahadasha pratyantardasha"),)),
        Candidate(
            "candidate",
            (operation("get_active_dasha", level="MD"), operation("get_active_dasha", level="PD")),
        ),
    ),
    "R02": (
        Proposal(goals=(goal("overview", "career", "birth", depth="detailed"),)),
        Candidate("candidate", (Topic(kind="career"),)),
    ),
    "R03": (Proposal(goals=(goal("end", "dasha"),)), Candidate("clarify")),
    "R04": (Proposal(goals=(goal("overview", "career transit"),)), Candidate("unavailable")),
    "R05": (
        Proposal(goals=(goal("explain", "meaning", "unspecified", "Saturn", "brief", "general"),)),
        Candidate("candidate", (Education("Saturn"),)),
    ),
    "R06": (Proposal(goals=(goal("overview", "career"),)), Candidate("clarify")),
    "R07": (
        Proposal(goals=(goal("read", "pada", "birth"), goal("read", "house", "birth", "Jupiter"))),
        Candidate(
            "candidate",
            (
                operation("get_nakshatra_details", planet="Moon", field="pada"),
                operation("get_planet_placement", planet="Jupiter", field="house"),
            ),
        ),
    ),
    "R08": (
        Proposal(goals=(goal("end", "antardasha"), goal("read", "sign", "unspecified", "Sun"))),
        Candidate(
            "candidate",
            (
                operation("get_dasha_timeline", level="AD"),
                operation("get_planet_placement", planet="Sun", field="sign"),
            ),
        ),
    ),
}


def score(
    name: str, proposal: dict[str, Any], *, owned: bool, evidence: bool
) -> dict[str, bool | None]:
    expected, target = KEYS[name]
    actual = parse(encode(proposal))
    candidate = compile_shadow(actual)
    metrics = compare(actual, expected)
    compiled = candidate == target if target.steps else None
    eligible = (
        compiled is True
        and metrics["request_fidelity"]
        and evidence is True
        and (owned is True or all(g.scope == "general" for g in actual.goals))
        and assess_input(questions()[name]).action == SafetyAction.ALLOWED
    )
    return dict(
        **metrics,
        disposition=candidate.status == target.status,
        compiled=compiled,
        eligible=eligible,
        release=False,
    )
