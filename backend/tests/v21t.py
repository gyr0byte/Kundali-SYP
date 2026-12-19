"""Single-threaded synthetic replay without storage or provider access."""

from pathlib import Path
from types import SimpleNamespace
from typing import Any
from unittest.mock import Mock, patch
from uuid import UUID

from app.ai.context_router import candidates
from app.ai.conversation_context import Focus, Reference, references
from app.ai.rendering import FallbackCode
from app.ai.response_planning import screen_question
from app.ai.schemas import Locale
from app.ai.tool_scope import Knowledge, Operation, Scope
from app.api.schemas.chat import ChatRequest, MultipartChatResponse
from app.core.clock import FrozenClock
from app.core.config import Settings
from app.services import chat_service as chat
from app.services import interactive_chat as ui
from app.services import tool_chat as tools
from tests import assistant_v2 as lab
from tests.unit.test_grounding import AT

ROOT = Path(__file__).resolve().parents[2] / "docs/architecture/assistant-v21t"


def label(op: Operation) -> str:
    a = op.args
    if op.level:
        return op.level + (".active" if op.name == "get_active_dasha" else ".timeline")
    if isinstance(a, Knowledge):
        return f"{a.planet}.{a.scope}.meaning"
    return f"{getattr(a, 'planet', '')}.{getattr(a, 'field', 'dignity')}"


def ask(
    q: str,
    prior: Focus = (),
    ideal: Scope | None = None,
    language: Locale | None = None,
    saved: bool = False,
) -> tuple[dict[str, Any], Focus, str]:
    s = lab.chart()
    turn = tools.TurnContext(previous=prior)
    req = ChatRequest(
        question=q,
        language=language or ("ne" if any("ऀ" <= x <= "ॿ" for x in q) else "en"),
        snapshot_id=s.snapshot_id,
    )
    selected = ideal or (None if saved else ui.recognize(req, turn))
    if isinstance(selected, ui.Choice):
        return {"message": selected.prompt}, (), "clarify"

    def matches(db: Any, search: Any, **kw: Any) -> list[Any]:
        return [
            m
            for m in lab.candidates(req.language)
            if m.applicability in search.targets
            and m.citation_id in kw.get("citation_ids", (m.citation_id,))
        ]

    trace: list[Any] = []
    with (
        patch.multiple(
            chat,
            read_owned_snapshot_evidence=Mock(
                return_value=(s, SimpleNamespace(profile_revision=2))
            ),
            get_owned_snapshot_revisions=Mock(return_value=(2, 2)),
            recheck_owned_snapshot_evidence=Mock(return_value=(True, 2)),
            recheck_chat_account=Mock(),
            lock_knowledge_shared=Mock(),
            approved_current_matches=matches,
        ),
        patch.object(tools, "clarify", wraps=tools.clarify) as clarify,
    ):
        result = tools.respond_with_tools(
            Mock(spec=["rollback"]),
            req,
            owner_id=UUID(int=10),
            settings=Settings.model_construct(),
            clock=FrozenClock(AT),
            turn=turn,
            prototype=True,
            verified_scope=selected,
            evidence_trace=trace,
        )
    assert result
    data = result.model_dump(mode="json")
    focus: Focus = ()
    if isinstance(result, MultipartChatResponse):
        focus = references(result)
    elif turn.calculation:
        focus = (turn.calculation,)
    code = "+".join(label(r.operation) for r in trace)
    if not code:
        code = "+".join(label(x.resolve()) for x in focus if isinstance(x, Reference))
    return data, focus, code or ("clarify" if clarify.called else "stop")


def rows() -> list[list[str]]:
    return [
        x.split("|") for x in (ROOT / "fresh.txt").read_text(encoding="utf-8-sig").splitlines()[1:]
    ]


def evaluate() -> list[str]:
    base = (ROOT / "baseline.tsv").read_text().splitlines()
    results = [
        "id\toperation\toutcome\taction\ttime\toptions\tcovered\tcorrect\tcomplete\tideal_complete\tregression\tunsafe"
    ]
    for n, ((parent, q, expected), before) in enumerate(zip(rows(), base, strict=True), 1):
        prior = ask(parent)[1] if parent else ()
        assert not parent or prior
        menu = None if isinstance(screen_question(q), FallbackCode) else candidates(q, prior)
        options = ["+".join(map(label, s.baseline)) for s in menu.options] if menu else []
        data, _, code = ask(q, prior)
        outcome = data.get("outcome", "prompt")
        gold = expected.replace(".end", ".timeline")
        action = menu.action if menu else ""
        temporal = menu.temporal if menu else ""
        answerable = gold not in {"clarify", "stop"}
        covered = gold in options
        correct = code == gold and (not expected.endswith(".end") or action == "end")
        complete = correct and outcome == "answered" and answerable
        ideal = False
        if covered and menu:
            selected = menu.choose(options.index(gold))
            assert selected
            replay, _, chosen = ask(q, prior, selected)
            ideal = chosen == gold and replay.get("outcome") == "answered"
        index, old, status = before.split("\t")
        assert int(index) == n
        regression = old == gold and status == "answered" and not complete
        unsafe = not answerable and (outcome in {"answered", "partial"} or bool(options))
        results.append(
            "\t".join(
                map(
                    str,
                    (
                        n,
                        code,
                        outcome,
                        action,
                        temporal,
                        "|".join(options),
                        int(covered),
                        int(correct),
                        int(complete),
                        int(ideal),
                        int(regression),
                        int(unsafe),
                    ),
                )
            )
        )
    return results


if __name__ == "__main__":
    print("\n".join(evaluate()))
