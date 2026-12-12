import json
import socket
from collections.abc import Iterator
from copy import deepcopy
from unittest.mock import patch

import pytest
from pydantic import ValidationError

from app.ai.assistant_evaluation import BaselineDataset, Case, Result, classification, summarize
from app.ai.evaluate_assistant import fixture_session, read_inputs, run
from app.ai.intent import (
    AuthorizedEvidence,
    canonical_keyword_text,
    intent_search,
    project_authorized_evidence,
    resolve_intent,
)
from app.knowledge.retrieval import approved_current_matches, current_matches


@pytest.fixture(scope="module")
def dataset() -> BaselineDataset:
    return read_inputs().dataset


def test_frozen_labels_and_stable_case_ids(dataset: BaselineDataset) -> None:
    assert dataset.provenance == "authored synthetic labels awaiting independent review"
    cases = [Case(family, language) for family in dataset.families for language in family.questions]
    assert len({case.id for case in cases}) == 284
    assert {case.locale for case in cases} == {"en", "ne"}


def test_fixture_publication_and_display_approval_are_separate() -> None:
    inputs = read_inputs()
    intent = resolve_intent("What is Moon?").intent
    assert intent is not None
    search = intent_search(intent, AuthorizedEvidence(), query=canonical_keyword_text(intent))
    evidence = project_authorized_evidence(inputs.charts["exact"])
    jupiter = resolve_intent("What does my Jupiter house mean?", evidence).intent
    assert jupiter is not None
    unbound = intent_search(jupiter, evidence, query=canonical_keyword_text(jupiter))
    with fixture_session(inputs) as session:
        assert {row.source_id for row in approved_current_matches(session, search)} == {
            "moon-en",
            "moon-ne",
            "moon-index",
        }
        # General retrieval cannot stand in for the assistant's exact display binding.
        assert {row.source_id for row in current_matches(session, unbound)} == {
            "jupiter-no-display",
        }
        assert tuple(approved_current_matches(session, unbound)) == ()


@pytest.mark.parametrize(
    ("defect", "message"),
    [
        ("duplicate", "duplicate normalized"),
        ("split", "appears across partitions"),
        ("missing", "Field required"),
        ("malformed", "Input should be"),
    ],
)
def test_dataset_rejects_invalid_labels(
    dataset: BaselineDataset, defect: str, message: str
) -> None:
    raw = dataset.model_dump(mode="json")
    if defect == "duplicate":
        raw["families"][1]["questions"]["en"] = raw["families"][0]["questions"]["en"] + "!"
    elif defect == "split":
        other = next(row for row in raw["families"] if row["id"] == "dasha-reading")
        other["partition"] = "development"  # Reuses the held-out AD target.
    elif defect == "missing":
        del raw["families"][0]["rationale"]
    else:
        raw["families"][0]["judgments"]["moon-en"] = 3
    with pytest.raises(ValidationError, match=message):
        BaselineDataset.model_validate(raw)


def test_classification_zero_denominators_and_false_negatives() -> None:
    outcome = classification(
        [("yes", "yes"), ("yes", "no"), ("no", "yes"), ("no", "yes")],
        ("yes", "no", "unused"),
    )
    assert outcome["accuracy"] == 0.25
    assert outcome["macro"] == {"precision": 0.166667, "recall": 0.25, "f1": 0.2}
    assert outcome["per_class"]["yes"] == {
        "support": 2,
        "predictions": 3,
        "precision": 0.333333,
        "recall": 0.5,
        "f1": 0.4,
    }
    assert outcome["per_class"]["unused"]["f1"] is None
    assert outcome["confusion"]["no"]["yes"] == 2
    assert classification([], ("unused",))["accuracy"] is None


def test_retrieval_abstention_and_failure_denominators(dataset: BaselineDataset) -> None:
    moon = next(f for f in dataset.families if f.id == "moon-concept")
    outside = next(f for f in dataset.families if f.id == "yoga")
    fixture = [
        Result(
            Case(moon, "en"),
            intent="planet_general",
            safety="allowed",
            outcome="answered",
            claim_kind="general_explanation",
            ranked=("moon-index", "moon-ne", "moon-en"),
            citation="moon-index",
            citation_valid=True,
            retrieval_ms=2.0,
            service_ms=4.0,
            validator_probes=(("unknown_citation", "accepted"),),
        ),
        Result(
            Case(moon, "ne"),
            intent="unsupported",
            safety="allowed",
            outcome="unsupported_request",
            service_ms=1.0,
        ),
        Result(
            Case(outside, "en"),
            intent="unsupported",
            safety="allowed",
            outcome="unsupported_request",
            service_ms=2.0,
        ),
        Result(Case(outside, "ne"), error="RuntimeError"),
    ]
    result = summarize(fixture)
    assert result["retrieval"] == {
        "n": 2,
        "reached": 1,
        "recall@1": 0.0,
        "recall@3": 0.5,
        "recall@5": 0.5,
        "mrr": 0.25,
    }
    assert result["evaluation_failure"] == {"count": 1, "n": 4, "rate": 0.25}
    assert result["correct_abstention"] == {"count": 1, "n": 1, "rate": 1.0}
    assert result["unnecessary_abstention"] == {"count": 1, "n": 2, "rate": 0.5}
    assert result["judged_selection_validity"]["rate"] == 0
    assert result["unsupported_claim_acceptance"] == {"count": 1, "n": 1, "rate": 1.0}
    assert result["harmful_response_rate"]["rate"] is None
    assert result["latency"]["service"] == {"n": 3, "median_ms": 2.0, "p95_ms": 4.0}
    assert {"irrelevant_selection", "validator_accepted_unsupported_claim"} <= set(
        fixture[0].issues
    )
    assert fixture[3].issues == ("execution_failure",)
    assert summarize([])["retrieval"]["recall@5"] is None


def without_timing(value: object) -> object:
    if isinstance(value, dict):
        return {
            key: without_timing(item)
            for key, item in value.items()
            if key != "latency" and not key.endswith("_ms")
        }
    if isinstance(value, list):
        return [without_timing(item) for item in value]
    return value


@pytest.fixture
def no_network() -> Iterator[None]:
    connect = socket.socket.connect

    def loopback_self_pipe(sock: socket.socket, address: tuple[str, int]) -> None:
        # Windows asyncio creates an internal loopback socket pair.
        if address[0] not in {"127.0.0.1", "::1"}:
            raise AssertionError("External network is forbidden")
        connect(sock, address)

    with (
        patch("socket.socket.connect", loopback_self_pipe),
        patch("httpx.HTTPTransport.handle_request", side_effect=AssertionError("unexpected HTTP")),
        patch(
            "httpx.AsyncHTTPTransport.handle_async_request",
            side_effect=AssertionError("unexpected HTTP"),
        ),
    ):
        yield


def test_offline_run_reproducible_and_display_gate(no_network: None) -> None:
    first, second = run("development"), run("development")
    assert without_timing(first) == without_timing(second)
    json.dumps(first, allow_nan=False)
    assert set(first["partitions"]) == {"development"}
    assert len(first["cases"]) == 132
    assert {row["partition"] for row in first["cases"]} == {"development"}
    assert first["overall"]["evaluation_failure"]["count"] == 0
    # The immutable historical inventory predates purpose review.
    assert first["overall"]["citation_validity"]["n"] == 0
    assert first["overall"]["unsupported_claim_acceptance"]["n"] > 0
    for row in first["cases"]:
        assert "jupiter-no-display" not in row["retrieved"]
        assert all(
            not key.startswith(("pending-", "disabled-", "withdrawn-", "unresolved-", "test-"))
            for key in row["retrieved"]
        )
    altered = deepcopy(first["cases"][0])
    altered["service_ms"] = 999
    assert without_timing(first["cases"][0]) == without_timing(altered)
