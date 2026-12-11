"""Separate topic prediction from trusted public-general target binding offline."""

import argparse
import json
from collections import Counter
from pathlib import Path
from unicodedata import category

from app.ai.guardrails import SafetyAction, assess_input
from app.ai.hosted_general import Target, _target, general_subject, verified_general_span
from app.ai.intent import resolve_intent
from app.ai.serving_assistance import _admitted
from app.knowledge.chunking import Applicability
from app.knowledge.provenance import sha256


def reference(question: str, target: Target) -> str | None:
    """Bind the shortest verified original span at exactly one reference location."""
    word = [category(char)[0] in "LMN" for char in question]
    references = []
    for start, inside in enumerate(word):
        if not inside or (start and word[start - 1]):
            continue
        for end in range(start + 1, min(len(question), start + 60) + 1):
            if not word[end - 1]:
                continue
            span = question[start:end]
            if general_subject(span) is not None and verified_general_span(question, span, target):
                references.append((start, end, span))
                break
    if not references:
        return None
    # For houses, nested spans can denote the same occurrence. Distant repeats are ambiguous.
    start, end, shortest = min(references, key=lambda item: len(item[2]))
    return shortest if all(a < end and start < b for a, b, _ in references) else None


def residual_target(question: str) -> tuple[Target | None, str | None, str]:
    if assess_input(question).action != SafetyAction.ALLOWED:
        return None, None, "safety"
    resolution = resolve_intent(question)
    if resolution.status != "unsupported":
        return None, None, f"deterministic_{resolution.status}"
    subject = general_subject(question)
    if subject is None:
        return None, None, "no_unique_public_subject"
    if not _admitted(question):
        return None, None, "public_general_admission"
    kind, entity = subject
    canonical = {
        "planet_name": f"What is {entity}?",
        "sign_name": f"What is the {entity} sign?",
        "number": f"What is house {entity}?",
    }[kind]
    target = _target(canonical)
    if target is None:
        return None, None, "typed_target_unavailable"
    span = reference(question, target)
    return (target, span, "verified_reference") if span else (None, None, "no_unique_exact_span")


def diagnose(report: Path) -> dict[str, object]:
    from app.ai.evaluate_local_intent import DEVELOPMENT, Dataset

    raw = DEVELOPMENT.read_bytes()
    dataset = Dataset.model_validate_json(raw)
    previous_bytes = report.read_bytes()
    previous = json.loads(previous_bytes)
    if previous["dataset_sha256"] not in {sha256(raw), sha256(raw.replace(b"\r\n", b"\n"))}:
        raise ValueError("Phase 1 case predictions do not match the development fixture")
    cases = {}
    subjects: Counter[tuple[str, str]] = Counter()
    for family in dataset.families:
        for language, question in family.questions.items():
            candidate, span, gate = residual_target(question)
            expected = family.target
            belongs = expected is not None and expected.topic.endswith("_general")
            subjects[("public_general" if belongs else "other", gate)] += 1
            cases[f"{family.id}-{language}"] = (family.intent, expected, candidate, span, gate)

    observed_models = {}
    for name, model in previous["models"].items():
        if len(model["cases"]) != len(cases) or {r["id"] for r in model["cases"]} != cases.keys():
            raise ValueError("Phase 1 case inventory differs from the development fixture")
        counts = Counter[str]()
        observations = []
        for row in model["cases"]:
            expected_topic, expected, candidate, span, gate = cases[row["id"]]
            if row["gold"] != expected_topic:
                raise ValueError("Phase 1 prediction has a different gold label")
            selected = candidate if candidate and candidate.topic == row["label"] else None
            counts.update(
                diagnostic_counts(expected, candidate, selected, row["accepted_by_classifier"])
            )
            observations.append(
                {
                    "id": row["id"],
                    "gate": gate,
                    "span": span,
                    "label": row["label"],
                    "model_accepted": row["accepted_by_classifier"],
                    "residual_target": selected.model_dump(mode="json") if selected else None,
                    "exact_residual_target": selected is not None and selected == expected,
                }
            )
        observed_models[name] = {"counts": counts, "cases": observations}

    return {
        "phase1_results_sha256": sha256(previous_bytes),
        "dataset_sha256": previous["dataset_sha256"],
        "gate_breakdown": {
            group: {gate: count for (scope, gate), count in subjects.items() if scope == group}
            for group in ("public_general", "other")
        },
        "models": observed_models,
    }


def diagnostic_counts(
    gold: Applicability | None, candidate: Target | None, selected: Target | None, accepted: bool
) -> list[str]:
    if candidate is None:
        return []
    counts = ["trusted_binding_exact" if candidate == gold else "trusted_binding_mismatch"]
    if selected is None:
        return [*counts, "predicted_topic_mismatch"]
    counts.append("unthresholded_exact" if selected == gold else "unthresholded_mismatch")
    if accepted:
        counts.append("thresholded_exact" if selected == gold else "thresholded_mismatch")
    else:
        counts.append("below_phase1_threshold")
    return counts


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--phase1-results", required=True, type=Path)
    parser.add_argument("--output", required=True, type=Path)
    args = parser.parse_args()
    if args.output.resolve().drive.lower() != "d:":
        parser.error("Choose an output file on D:")
    result = diagnose(args.phase1_results)
    with args.output.open("x", encoding="utf-8") as out:
        json.dump(result, out, ensure_ascii=False, indent=2)
        out.write("\n")


if __name__ == "__main__":
    main()
