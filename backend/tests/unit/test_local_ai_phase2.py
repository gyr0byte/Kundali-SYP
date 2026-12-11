"""Exercise the offline validators without starting a model server."""

import asyncio
import json

import pytest

from app.ai.diagnose_local_intent import residual_target
from app.ai.evaluate_local_qwen import request, score
from app.ai.hosted_general import _entity, verified_general_span
from app.ai.hosted_study import study_cases
from app.ai.provider_gateway import Operation


def test_residual_reference_binds_an_original_span() -> None:
    case, _ = next(row for row in study_cases() if row[1] == Operation.EXTRACT_INTENT)
    target, span, status = residual_target(case.question)
    assert status == "verified_reference"
    assert target == case.target and target is not None
    assert span and verified_general_span(case.question, span, target)


def test_residual_scope_excludes_every_pinned_control() -> None:
    for case, op in study_cases():
        if op is None:
            assert residual_target(case.question)[0] is None


def test_intent_score_requires_a_valid_span_even_on_schema_valid_output() -> None:
    case, _ = next(row for row in study_cases() if row[1] == Operation.EXTRACT_INTENT)
    assert case.target is not None
    proposal = {"action": "resolve", "topic": case.target.topic, "entity": _entity(case.target)[1]}
    valid = asyncio.run(
        score(case, Operation.EXTRACT_INTENT, json.dumps({**proposal, "span": case.span}))
    )
    unknown = asyncio.run(
        score(case, Operation.EXTRACT_INTENT, json.dumps({**proposal, "span": "unmentioned text"}))
    )
    assert valid["exact_typed_intent"] and valid["labelled_span_exact"]
    assert unknown["structured_valid"] and unknown["status"] == "validator_rejected"
    assert not unknown["verified_reference_span"]


def test_selection_score_requires_offered_id_and_checks_rendered_citation() -> None:
    case, _ = next(row for row in study_cases() if row[1] == Operation.EXPLAIN_GENERAL)
    valid = asyncio.run(
        score(
            case,
            Operation.EXPLAIN_GENERAL,
            json.dumps({"action": "select", "passage_id": f"p{case.preferred}"}),
        )
    )
    unknown = asyncio.run(
        score(case, Operation.EXPLAIN_GENERAL, '{"action":"select","passage_id":"p99"}')
    )
    assert valid["preferred_selection"] and valid["citation_bound"]
    assert unknown["structured_valid"] and unknown["status"] == "validator_rejected"


def test_local_request_rejects_ambiguous_fixture_case() -> None:
    case, _ = next(row for row in study_cases() if row[0].admission == "ambiguous")
    with pytest.raises(ValueError, match="admission"):
        request(case, Operation.EXTRACT_INTENT)


def test_duplicate_action_is_not_a_structured_selection() -> None:
    case, _ = next(row for row in study_cases() if row[1] == Operation.EXPLAIN_GENERAL)
    result = asyncio.run(
        score(
            case,
            Operation.EXPLAIN_GENERAL,
            '{"action":"abstain","action":"select","passage_id":"p2"}',
        )
    )
    assert result == {"structured_valid": False, "status": "invalid_json"}
