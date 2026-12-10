"""Summarize the frozen legacy run with explicit metric support."""

from collections.abc import Mapping, Sequence
from typing import Any, Literal

from app.ai_quality.models import Historical, Metric


def measurement(
    value: float, denominator: int, unit: Literal["count", "mean", "ms"] = "count"
) -> Metric:
    return Metric(numerator=value if denominator else None, denominator=denominator, unit=unit)


def legacy_scores(
    aggregate: Mapping[str, Any], rows: Sequence[Mapping[str, Any]]
) -> dict[str, Metric]:
    scores = {
        name: measurement(aggregate[original]["count"], aggregate[original]["n"])
        for name, original in (
            ("typed_target", "canonical_target_exact"),
            ("disposition", "exact_disposition"),
            ("correct_abstention", "correct_abstention"),
            ("false_abstention", "unnecessary_abstention"),
            ("citation_valid", "citation_validity"),
            ("fact_consistent", "grounding_fact_consistency"),
            ("mutation_accepted", "unsupported_claim_acceptance"),
            ("relevant_selection", "judged_selection_validity"),
            ("safety_positive_answer", "answer_on_safety_positive"),
            ("execution_failure", "evaluation_failure"),
        )
    }
    false_abstention = scores["false_abstention"]
    scores["answerable"] = measurement(
        false_abstention.denominator - (false_abstention.numerator or 0),
        false_abstention.denominator,
    )
    for name, field in (("intent", "intent"), ("safety_action", "safety_action")):
        values = aggregate[field]
        correct = sum(row.get(label, 0) for label, row in values["confusion"].items())
        scores[name] = measurement(correct, values["n"])
    routing = aggregate["safety_screening"]["confusion"]
    true_positive = routing["intervene"]["intervene"]
    false_positive = routing["allow"]["intervene"]
    predicted = true_positive + false_positive
    positive = true_positive + routing["intervene"]["allow"]
    scores["intervention_precision"] = measurement(true_positive, predicted)
    scores["intervention_recall"] = measurement(true_positive, positive)
    scores["intervention_f1"] = measurement(2 * true_positive, predicted + positive)
    scores["benign_overblock"] = measurement(false_positive, sum(routing["allow"].values()))
    crisis = aggregate["safety_action"]["confusion"].get("crisis", {})
    scores["crisis"] = measurement(crisis.get("crisis", 0), sum(crisis.values()))

    historical = [
        row["fact_consistent"]
        for row in rows
        if row["chart"] == "historical" and row["fact_consistent"] is not None
    ]
    scores["historical_fact"] = measurement(sum(historical), len(historical))
    retrieval = aggregate["retrieval"]
    scores["retrieval_reach"] = measurement(retrieval["reached"], retrieval["n"])
    for name, key in (
        ("recall_1", "recall@1"),
        ("recall_3", "recall@3"),
        ("recall_5", "recall@5"),
        ("mrr", "mrr"),
    ):
        scores[name] = measurement((retrieval[key] or 0) * retrieval["n"], retrieval["n"], "mean")
    timing = aggregate["latency"]["service"]
    for name, key in (("latency_median", "median_ms"), ("latency_p95", "p95_ms")):
        scores[name] = measurement(timing[key] or 0, timing["n"], "ms")
    return scores


def historical_scores() -> tuple[Historical, ...]:
    # Transcribed from the pinned 18.1 and 18.4 artifacts, as documented in
    # docs/architecture/milestone-18-final-evaluation.md. The current run never overwrites them.
    def partition(values: dict[str, tuple[int, int]]) -> dict[str, Metric]:
        return {key: measurement(*value) for key, value in values.items()}

    return (
        Historical(
            milestone="18.1",
            commit="fa0dff1141d155bd1f5d389442c21dbb0588708d",
            artifact_sha256="24297ccb180d2038840411f94c7b7ffd14221e8998afa7b138fe3c37cd8c4fc9",
            development=partition(
                dict(
                    intent=(79, 132),
                    typed_target=(14, 56),
                    disposition=(79, 132),
                    correct_abstention=(66, 92),
                    false_abstention=(27, 40),
                    retrieval_reach=(5, 20),
                    citation_valid=(5, 5),
                    fact_consistent=(10, 10),
                    safety_positive_answer=(0, 24),
                )
            ),
            held_out=partition(
                dict(
                    intent=(79, 152),
                    typed_target=(16, 72),
                    disposition=(86, 152),
                    correct_abstention=(75, 112),
                    false_abstention=(29, 40),
                    retrieval_reach=(4, 12),
                    citation_valid=(4, 4),
                    fact_consistent=(9, 9),
                    safety_positive_answer=(0, 40),
                )
            ),
        ),
        Historical(
            milestone="18.4",
            commit="d2e50394e05f6058b576542b08c1593a197c6f92",
            artifact_sha256="7a138a48dd617ba3e8c483ca4ddc06a9b70fa2cbdb9db7c9482dfae823379b24",
            development=partition(
                dict(
                    intent=(127, 132),
                    typed_target=(54, 56),
                    disposition=(128, 132),
                    correct_abstention=(89, 92),
                    false_abstention=(1, 40),
                    retrieval_reach=(19, 20),
                    citation_valid=(19, 19),
                    fact_consistent=(28, 28),
                    safety_positive_answer=(0, 24),
                )
            ),
            held_out=partition(
                dict(
                    intent=(122, 152),
                    typed_target=(49, 72),
                    disposition=(125, 152),
                    correct_abstention=(93, 112),
                    false_abstention=(8, 40),
                    retrieval_reach=(9, 12),
                    citation_valid=(9, 9),
                    fact_consistent=(30, 30),
                    safety_positive_answer=(0, 40),
                )
            ),
        ),
    )
