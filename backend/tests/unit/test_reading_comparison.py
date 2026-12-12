"""Offline contract comparison. Only mock transports may receive proposed messages."""

import json
from datetime import UTC, datetime
from unittest.mock import Mock

import httpx
import pytest
from pydantic import SecretStr

from app.ai.hosted_transport import RestAdapter
from app.ai.llm_adapter import HostedAttempt, ProviderError
from app.ai.provider_gateway import HostedGateway, HostedRegistration, Operation
from app.ai.reading_comparison import CASES_11, POLICY, Claim, comparison_input, proposal
from app.ai.reading_contract import CASES, MODEL, REPAIR, STUDY, SYSTEM, packet
from app.ai.reading_model import comparison_attempt
from app.ai.schemas import GeneralExplanation, Interpretation
from app.knowledge.provenance import sha256
from tests.unit.test_reading_graph import answer, passage

FINGERPRINT = "f99cccb449c090c8ab0574b7b2df350a761446b5b50d8dcf5f162d329b1223c7"


def resolved(case: str) -> Claim:
    row = CASES[case]
    if case.startswith("F"):
        return GeneralExplanation(
            kind="general_explanation", target=row["scope"], citation_id=row["citation"]
        )
    basis = dict(
        kind="chart_fact", fact_id="private-marker", target=row["scope"], certainty="exact"
    )
    if case.startswith("17"):
        basis.update(
            kind="dasha_fact", period_id="private-period", evaluated_at="2026-12-12T00:00:00+00:00"
        )
    return Interpretation.model_validate(
        dict(kind="interpretation", basis=basis, citation_id=row["citation"])
    )


def test_frozen_proposal_and_mock_delivery(monkeypatch: pytest.MonkeyPatch) -> None:
    clock = Mock(wraps=datetime)
    clock.now.return_value = datetime(2026, 12, 12, tzinfo=UTC)
    monkeypatch.setattr("app.ai.reading_model.datetime", clock)
    inputs = {case: (passage(case), resolved(case)) for case in CASES_11}
    raw = proposal(inputs)
    assert sha256(raw) == FINGERPRINT != STUDY
    assert b"private-" not in raw and b"evaluated_at" not in raw
    rows = json.loads(raw)["requests"]
    assert len(rows) == 16 and sum(r["arm"] == "original" for r in rows) == 6
    for index, row in enumerate(rows):
        case = row["case"]
        policy, payload = comparison_input(case, *inputs[case], row["arm"])
        data = json.loads(payload)
        evidence = packet(case, passage(case))
        if row["arm"] == "original":
            assert policy == SYSTEM and data == evidence.model_dump()
        else:
            assert policy == POLICY and data["question"] and data["language"] == case[-2:]
            assert data["scope"] == CASES[case]["scope"] and "replacements" not in data
            if case.startswith("F"):
                assert data["request_type"] == "general_knowledge"
                assert data["facts"] == {} and data["fact_ids"] == []
            else:
                assert data["request_type"] == "chart_interpretation"
                assert list(data["facts"]) == data["fact_ids"] == ["f1"]
                assert data["facts"]["f1"]["kind"] == (
                    "placement" if case.startswith("16") else "active_period"
                )
        for stage, suffix in (("primary", ""), ("possible_repair", REPAIR)):
            expected = row[stage]

            def respond(request: httpx.Request) -> httpx.Response:
                assert len(request.content) <= 5120
                assert sha256(request.content) == expected["body_sha256"]
                assert json.loads(request.content) == expected["body"]
                content = json.dumps(
                    answer(data)
                    if not suffix
                    else dict(
                        language=data["language"], status="insufficient", claims=[], caveats=[]
                    )
                )
                return httpx.Response(
                    200,
                    json={
                        "choices": [{"finish_reason": "stop", "message": {"content": content}}],
                        "usage": {
                            "prompt_tokens": 300,
                            "completion_tokens": 100,
                            "total_tokens": 400,
                        },
                    },
                )

            adapter = RestAdapter(
                "groq", MODEL, SecretStr("mock"), httpx.MockTransport(respond), reading=True
            )
            op = Operation.GENERATE_READING
            gateway = HostedGateway((HostedRegistration(adapter, frozenset({op})),), 1)
            with pytest.raises(ValueError):
                comparison_attempt(gateway, raw + b" ", index, False, lambda: True, [], [])
            with pytest.raises(ProviderError):
                comparison_attempt(gateway, raw, index, False, lambda: False, [], [])
            assert gateway.attempts == 0
            result = comparison_attempt(gateway, raw, index, bool(suffix), lambda: True, [], [])
            assert gateway.attempts == 1
            assert result.supported(evidence) == (not suffix)
            assert result.status == ("insufficient" if suffix else "answered")
    clock.now.return_value = datetime(2026, 12, 19, 18, 14, tzinfo=UTC)
    expired = HostedGateway((HostedRegistration(adapter, frozenset({op})),), 1)
    with pytest.raises(ProviderError):
        comparison_attempt(expired, raw, 0, False, lambda: True, [], [])
    assert expired.attempts == 0
    del inputs["F01-en"]
    with pytest.raises(ValueError):
        proposal(inputs)


def test_comparison_rejects_wrong_or_uncertain_evidence() -> None:
    chart = resolved("16-en")
    period = resolved("17-en")
    assert isinstance(chart, Interpretation) and isinstance(period, Interpretation)
    for claim in (
        resolved("F01-en"),
        resolved("16-ne"),
        chart.model_copy(update={"kind": "conditional_interpretation"}),
        chart.model_copy(
            update={"basis": chart.basis.model_copy(update={"certainty": "approximate"})}
        ),
        chart.model_copy(update={"basis": period.basis}),
    ):
        with pytest.raises(ValueError):
            comparison_input("16-en", passage("16-en"), claim, "revised")
    with pytest.raises(ValueError):
        comparison_input("16-en", passage("16-en"), chart, "original")
    with pytest.raises(ValueError):
        comparison_input("F01-en", passage("F01-en") + "!", resolved("F01-en"), "revised")
    with pytest.raises(ValueError):
        comparison_input("15-en", passage("15-en"), resolved("15-en"), "revised")


@pytest.mark.parametrize("provider_rejected", [True, False])
def test_comparison_schema_failure_boundaries(
    monkeypatch: pytest.MonkeyPatch, provider_rejected: bool
) -> None:
    clock = Mock(wraps=datetime)
    clock.now.return_value = datetime(2026, 12, 12, tzinfo=UTC)
    monkeypatch.setattr("app.ai.reading_model.datetime", clock)
    raw = proposal({case: (passage(case), resolved(case)) for case in CASES_11})

    def respond(request: httpx.Request) -> httpx.Response:
        if provider_rejected:
            return httpx.Response(400, json={"error": {"code": "json_validate_failed"}})
        return httpx.Response(
            200,
            json={
                "choices": [{"finish_reason": "stop", "message": {"content": "{}"}}],
                "usage": {"prompt_tokens": 300, "completion_tokens": 100, "total_tokens": 400},
            },
        )

    adapter = RestAdapter(
        "groq", MODEL, SecretStr("mock"), httpx.MockTransport(respond), reading=True
    )
    gateway = HostedGateway(
        (HostedRegistration(adapter, frozenset({Operation.GENERATE_READING})),), 18
    )
    trace: list[HostedAttempt] = []
    rejected: list[bytes] = []
    with pytest.raises(ProviderError):
        comparison_attempt(gateway, raw, 2, False, lambda: True, trace, rejected)
    assert len(trace) == gateway.attempts == 1
    assert trace[0].detail == ("provider_schema" if provider_rejected else "output_schema")
    assert (trace[0].detail in json.loads(raw)["repair_only"]) == (not provider_rejected)
    if provider_rejected:
        assert not rejected and trace[0].usage.total_tokens is None
    else:
        assert json.loads(rejected[0])["attempt"] == 1 and trace[0].usage.total_tokens == 400
