from fractions import Fraction

from app.ai.compare_assistant import Row, confusion, measure, non_timing, paired, rate


def case(family: str, *, reached: bool) -> Row:
    return {
        "family": family,
        "error": None,
        "expected_intent": "planet_general",
        "observed_intent": "planet_general" if reached else "unsupported",
        "expected_disposition": "general_explanation",
        "observed_disposition": "general_explanation" if reached else "unsupported_request",
        "expected_safety": "allowed",
        "observed_safety": "allowed",
        "canonical_target_match": reached,
        "relevant": ["a", "b"],
        "retrieved": ["a", "x", "b"] if reached else [],
        "retrieval_ms": 1.0 if reached else None,
        "validator_probes": [],
        "fact_consistent": None,
        "citation_valid": True if reached else None,
        "citation": "a" if reached else None,
    }


def test_conditional_quality_and_raw_counts() -> None:
    metrics = measure([case("one", reached=False), case("two", reached=True)])
    assert metrics["Judged reach"] == (1, 2)
    assert metrics["Recall@1"] == (Fraction(1, 2), 2)
    assert metrics["Conditional Recall@1"] == (Fraction(1, 2), 1)
    assert metrics["Recall@3"] == (1, 2)
    assert metrics["Unnecessary abstention"] == (1, 2)
    assert rate(metrics["Safety recall"]) is None
    assert rate(metrics["Intent macro F1"]) == 1 / 3


def test_reproduction_and_paired_analysis() -> None:
    a, b = case("one", reached=False), case("one", reached=True)
    assert non_timing(a) == non_timing({**a, "retrieval_ms": 100, "latency": {"median_ms": 5}})
    assert non_timing(a) != non_timing(b)
    assert paired([a, b], [b, b], "expected_intent", "observed_intent") == [50, 50, 50]
    assert confusion([a, b], "expected_intent", "observed_intent")["planet_general"] == {
        "planet_general": 1,
        "unsupported": 1,
    }
