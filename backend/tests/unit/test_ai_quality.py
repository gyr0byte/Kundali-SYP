"""Check report invariants, public boundary isolation and the frozen legacy run."""

from datetime import UTC, datetime
from pathlib import Path
from typing import Any

import pytest
from fastapi.testclient import TestClient
from pydantic import ValidationError

from app.ai.evaluate_assistant import PINS
from app.ai_quality import report_store, runner
from app.ai_quality.models import Envelope, Metric, Report
from app.ai_quality.scores import measurement
from app.calculation_quality.models import canonical, sha256
from app.core.config import Settings
from app.core.permissions import Permission, UserRole, has_permission
from tests.integration.test_privacy_export import headers

API = "/api/v1/admin/ai-quality"


@pytest.fixture(scope="module")
def evaluated() -> Report:
    # The standalone runner runs these named HTTP checks. This fixture evaluates
    # the legacy and planner rows while holding the HTTP outcome input fixed.
    with pytest.MonkeyPatch.context() as patch:
        patch.setattr(runner, "_integration_checks", dict)
        return runner.evaluate(datetime(2026, 12, 10, tzinfo=UTC), "0" * 40)


def test_current_evaluator_pins_denominators_and_language_counts(evaluated: Report) -> None:
    report = evaluated
    assert {path.name: report.fixture_hashes[path.name] for path in PINS} == {
        path.name: digest for path, digest in PINS.items()
    }
    assert report.legacy["intent"] == Metric(numerator=255, denominator=284, unit="count")
    # Phase 3 requires explanation-purpose evidence absent from the frozen inventory.
    assert report.legacy["citation_valid"] == measurement(0, 0)
    assert report.legacy["false_abstention"] == measurement(36, 80)
    assert report.legacy["fact_consistent"] == measurement(44, 44)
    assert report.legacy["mutation_accepted"] == measurement(0, 99)
    assert report.legacy["execution_failure"] == Metric(numerator=0, denominator=284, unit="count")
    assert report.compound["fixture_attestations"].numerator == 0
    assert report.compound["fixture_attestations"].denominator > 0
    assert report.compound["clause_agreement"] == measurement(38, 38)
    assert report.compound["fact_consistent"] == measurement(22, 22)
    assert report.compound["citation_valid"] == measurement(5, 5)
    held_out = {
        group.input_language: group for group in report.languages if group.partition == "held-out"
    }
    assert {language: group.requests for language, group in held_out.items()} == dict.fromkeys(
        ("en", "ne", "roman-ne", "mixed"), 38
    )
    assert held_out["mixed"].metrics["disposition"].numerator == 24
    assert report.retrieval["ndcg_5"].denominator > 0
    assert len(report.failures) == 48 < report.failure_total
    assert all(group.exact.denominator > 0 for group in report.compound_languages)
    raw = canonical(report)
    for forbidden in (b'"question"', b'"snapshot_id"', b'"payload_enc"', b'"approved_passage"'):
        assert forbidden not in raw


def test_zero_denominator_and_malformed_metrics() -> None:
    assert measurement(0, 0).numerator is None
    assert measurement(0, 5).numerator == 0
    for numerator, denominator, unit in (
        (0, 0, "count"),
        (None, 1, "count"),
        (2, 1, "count"),
        (0.5, 1, "count"),
        (float("nan"), 1, "mean"),
        (1, -1, "count"),
    ):
        with pytest.raises(ValidationError):
            Metric.model_validate(dict(numerator=numerator, denominator=denominator, unit=unit))


def test_report_integrity_and_freshness(
    evaluated: Report, tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    directory = str(tmp_path)
    path = tmp_path / report_store.REPORT_FILENAME
    assert report_store.load_report(None).status == "missing"
    assert report_store.load_report(directory).status == "missing"
    assert report_store.load_report("relative").status == "invalid"
    runner.write_report(evaluated, tmp_path)
    initial = path.read_bytes()
    assert report_store.load_report(directory).status == "current"
    with monkeypatch.context() as patch:
        current, hashes = report_store.current_environment()
        patch.setattr(
            report_store,
            "current_environment",
            lambda: (
                current.model_copy(update={"engine": "older-build", "code": "1" * 64}),
                hashes,
            ),
        )
        stale = report_store.load_report(directory)
        assert stale.status == "stale" and stale.stale_reasons == ("engine", "code")
        assert stale.report == evaluated
    path.write_bytes(b'{"report":{"schema_version":2}}')
    assert report_store.load_report(directory).status == "unsupported_version"
    path.write_bytes(b'{"report":{},"report":{}}')
    assert report_store.load_report(directory).status == "invalid"
    assert report_store.load_report(str(path)).status == "invalid"
    path.write_bytes(initial.replace(evaluated.git_commit.encode(), b"f" * 40, 1))
    assert report_store.load_report(directory).status == "invalid"
    with pytest.raises(ValidationError, match="reconcile"):
        Report.model_validate(
            evaluated.model_dump()
            | {"legacy": evaluated.legacy | {"intent": measurement(248, 284)}}
        )
    with pytest.raises(ValidationError, match="inventory digest"):
        Report.model_validate(
            evaluated.model_dump()
            | {"identity": evaluated.identity.model_copy(update={"fixture": "f" * 64})}
        )
    with pytest.raises(ValidationError, match="checksum"):
        Envelope(report=evaluated, checksum=sha256(b"x"))


def test_admin_only_read_of_the_single_configured_report(
    client: TestClient,
    user_factory: Any,
    test_settings: Settings,
    evaluated: Report,
    tmp_path: Path,
) -> None:
    assert has_permission(UserRole.ADMIN, Permission.ADMIN_AI_QUALITY_READ)
    assert client.get(API).status_code == 401
    for role in (UserRole.USER, UserRole.ASTROLOGER):
        member = user_factory(email=f"ai-quality-{role}@example.test", role=role)
        denied = client.get(API, headers=headers(member, test_settings))
        assert denied.status_code == 403
        assert denied.headers["cache-control"] == "no-store"
    admin = user_factory(email="ai-quality-admin@example.test", role=UserRole.ADMIN)
    auth = headers(admin, test_settings)
    assert client.get(API, headers=auth).json()["status"] == "missing"
    test_settings.AI_QUALITY_REPORT_DIR = str(tmp_path)
    runner.write_report(evaluated, tmp_path)
    response = client.get(API, headers=auth, params={"path": "../ignored"})
    assert response.status_code == 200
    assert response.headers["cache-control"] == "no-store"
    assert response.json()["status"] == "current"
    assert response.json()["report"]["git_commit"] == evaluated.git_commit
    assert "ai-quality-admin@example.test" not in response.text
    assert client.post(API, headers=auth).status_code == 405
