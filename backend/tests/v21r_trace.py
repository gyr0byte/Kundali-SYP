"""Private trace of an equivalent development read and a separate offline fixture run."""

from typing import Any
from unittest.mock import patch

from app.services import tool_chat as tools
from tests.assistant_v2 import observe
from tests.v21_live import require
from tests.v21_packets import cases, encode
from tests.v21r_cases import KEYS, parse, score
from tests.v21r_review import records
from tests.v21r_semantics import compile_plan, normalize


def deterministic(name: str) -> tuple[str, list[str]]:
    family, question = next((f, q) for f, q in cases(False) if q.id == name)
    answers: list[str] = []
    original = tools.respond_with_tools

    def capture(*args: Any, **kwargs: Any) -> Any:
        result = original(*args, **kwargs)
        if result is not None and hasattr(result, "answer"):
            answers.append(result.answer)
        else:
            answers.extend(
                p.claim.text for p in getattr(result, "parts", ()) if hasattr(p, "claim")
            )
        return result

    with patch.object(tools, "respond_with_tools", capture):
        observation = observe(family, question)
    require(observation.execution == "verified" and observation.status == "answered" and answers)
    return question.question, answers


def trace() -> None:
    for row in records():
        name = row["name"]
        if name not in ("04-RN", "05-MX") or "proposal" not in row:
            continue
        raw = encode(row["proposal"])
        if not score(name, raw, owned=True, evidence=True)["eligible"]:
            continue
        question, answers = deterministic(name)
        plan = parse(raw)
        steps = compile_plan(plan, KEYS[name].focus).steps
        print(question, raw.decode(), normalize(plan), steps, sep="\n")
        print("Requires an authenticated owner, selected current owned snapshot, valid natal")
        print("placement evidence, deterministic calculation and release rechecks.")
        print("Separate synthetic deterministic response, no hosted execution", *answers)
        return
    print("No eligible matched development placement.")


if __name__ == "__main__":
    trace()
