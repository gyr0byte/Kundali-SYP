"""Reference method, report contract and admin inspection on synthetic data."""

import json
from datetime import UTC, datetime, timedelta
from pathlib import Path

import pytest
from pydantic import ValidationError

from app.calculation_quality import report_store
from app.calculation_quality.environment import MANIFEST_PATH, REPORT_FILENAME, load_manifest
from app.calculation_quality.models import (
    MAX_REPORT_BYTES,
    Envelope,
    Manifest,
    Observation,
    canonical,
    numeric_error,
    sha256,
    summarize,
)
from app.calculation_quality.runner import evaluate, write_report
from app.core.permissions import Permission, UserRole, has_permission
from tests.integration.test_privacy_export import headers

GENERATED = datetime(2026, 12, 10, 9, 0, tzinfo=UTC)
API = "/api/v1/admin/calculation-quality"


@pytest.fixture(scope="module")
def evaluated():
    return evaluate(generated_at=GENERATED)


def test_manifest_structure_independence_and_budget():
    current, digest = load_manifest()
    assert len(current.charts) == 24
    assert (
        len({(row.input.date, row.input.time, row.input.timezone) for row in current.charts}) >= 20
    )
    assert digest == sha256(MANIFEST_PATH.read_bytes())
    assert sum(chart.baseline is not None for chart in current.charts) == 3
    source = next(ref for ref in current.references if ref.id == "horizons-de441")
    assert source.category == "independent" and source.artifact_sha256 and source.url

    for invalid in (
        "no_reference_url",
        "duplicate",
        "unknown_reference",
        "invalid_args",
        "fake_category",
        "budget",
        "version",
    ):
        data = json.loads(MANIFEST_PATH.read_bytes())
        if invalid == "no_reference_url":
            next(ref for ref in data["references"] if ref["id"] == "horizons-de441")["url"] = None
        elif invalid == "duplicate":
            data["charts"][1]["id"] = data["charts"][0]["id"]
        elif invalid == "unknown_reference":
            data["probes"][0]["reference"] = "unknown"
        elif invalid == "invalid_args":
            data["probes"][0]["inputs"] = []
        elif invalid == "fake_category":
            data["probes"][0]["classification"] = "account_chart"
        elif invalid == "budget":
            ingress = next(probe for probe in data["probes"] if probe["operation"] == "ingress")
            data["probes"].append({**ingress, "id": "sixth-ingress"})
        else:
            data["version"] = True
        with pytest.raises(ValidationError):
            Manifest.model_validate_json(json.dumps(data))


def test_circular_temporal_error_and_exact_tolerance_boundary():
    assert numeric_error(359.999, 0.001, "degrees") == 0.002
    assert numeric_error(0.001, 359.999, "degrees") == 0.002
    assert numeric_error(-5, 355, "degrees") == 0
    assert numeric_error("2026-06-01T05:45:00+05:45", "2026-06-01T00:01:00Z", "seconds") == 60
    with pytest.raises(ValueError, match="Explicit UTC offset"):
        numeric_error("2026-06-01T05:45:00", "2026-06-01T00:01:00Z", "seconds")
    boundary = Observation(
        case_id="wrap",
        metric="longitude",
        reference="mathematical",
        module="houses",
        evidence="mathematical",
        convention="Degrees on a circle",
        unit="degrees",
        expected=359.999,
        actual=0.001,
        tolerance=0.002,
        error=0.002,
        status="passed",
        detail="within_tolerance",
    )
    with pytest.raises(ValidationError, match="Outcome does not match"):
        Observation.model_validate({**boundary.model_dump(), "tolerance": 0.0019})
    pending = boundary.model_copy(
        update={"status": "inconclusive", "detail": "boundary_overlap", "error": None}
    )
    result = summarize((boundary, pending))[0]
    assert result.comparable == 1 and result.counts.inconclusive == 1
    assert result.mean_error == result.median_error == result.max_error == 0.002
    only_uncertain = summarize((pending,))[0]
    assert only_uncertain.comparable == 0 and only_uncertain.mean_error is None


def test_real_report_confirms_corrected_boundaries_and_separates_evidence(evaluated):
    evidence = evaluated.report.evidence
    assert len(evidence.cases) == 24 + 63
    assert not any(row.status == "failed" for row in evidence.observations)
    corrected_probes = {
        "pada-bharani-exact-edge": "1/3",
        "pada-mrigashira-exact-edge": "4/3",
    }
    observed_probes = {
        row.case_id: (row.actual, row.expected, row.status, row.evidence)
        for row in evidence.observations
        if row.case_id in corrected_probes
    }
    assert observed_probes == {
        case: (expected, expected, "passed", "mathematical")
        for case, expected in corrected_probes.items()
    }
    assert any(
        row.metric == "lagna_sign" and row.status == "inconclusive" for row in evidence.observations
    )
    assert {row.evidence for row in evidence.observations if row.metric == "horizons_moon"} == {
        "independent"
    }
    assert {row.evidence for row in evidence.observations if row.metric == "ingress_time"} == {
        "same_engine"
    }
    assert {row.module for row in evidence.observations if row.status == "unqualified"} == {
        "milan",
        "panchang",
    }
    assert all(
        item.comparable == item.counts.passed + item.counts.failed for item in evidence.summaries
    )


def test_report_checksums_and_reproducible_order(evaluated):
    later = evaluate(generated_at=GENERATED + timedelta(minutes=5))
    assert evaluated.checksum != later.checksum
    assert evaluated.report.evidence_sha256 == later.report.evidence_sha256
    assert Envelope.model_validate_json(canonical(evaluated)) == evaluated


def _write_changed(path: Path, evaluated, change):
    artifact = evaluated.model_dump(mode="json")
    change(artifact)

    def dump(value):
        return json.dumps(value, sort_keys=True, separators=(",", ":"), ensure_ascii=False).encode(
            "utf-8"
        )

    artifact["report"]["evidence_sha256"] = sha256(dump(artifact["report"]["evidence"]))
    artifact["checksum"] = sha256(dump(artifact["report"]))
    path.write_bytes(dump(artifact))


def test_artifact_missing_current_stale_invalid_or_unsupported(evaluated, tmp_path, monkeypatch):
    directory = str(tmp_path)
    path = tmp_path / REPORT_FILENAME
    assert report_store.load_report(None).status == "missing"
    assert report_store.load_report(directory).status == "missing"
    assert report_store.load_report("relative-path").status == "invalid"
    write_report(evaluated, tmp_path)
    assert report_store.load_report(directory).status == "current"
    with monkeypatch.context() as patch:
        original = evaluated.report.evidence.environment
        patch.setattr(
            report_store,
            "current_environment",
            lambda: original.model_copy(
                update={"engine": "different-build", "fixture_sha256": "0" * 64},
            ),
        )
        view = report_store.load_report(directory)
        assert view.status == "stale" and view.stale_reasons == ("engine", "fixture")
        assert view.report == evaluated.report

    path.write_text('{"report":{"schema_version":2}}', encoding="utf-8")
    assert report_store.load_report(directory).status == "unsupported_version"
    path.write_text('{"report":{},"report":{}}', encoding="utf-8")
    assert report_store.load_report(directory).status == "invalid"
    path.write_bytes(b" " * (MAX_REPORT_BYTES + 1))
    assert report_store.load_report(directory).status == "invalid"
    path.write_bytes(canonical(evaluated).replace(evaluated.checksum.encode(), b"0" * 64))
    assert report_store.load_report(directory).status == "invalid"
    _write_changed(
        path,
        evaluated,
        lambda data: data["report"]["evidence"]["summaries"][0].update(comparable=999),
    )
    assert report_store.load_report(directory).status == "invalid"
    _write_changed(path, evaluated, lambda data: data["report"].update(schema_version=True))
    assert report_store.load_report(directory).status == "invalid"


def test_admin_report_permission_and_isolated_artifact(
    client, user_factory, test_settings, evaluated, tmp_path
):
    assert has_permission(UserRole.ADMIN, Permission.ADMIN_CALCULATION_QUALITY_READ)
    assert client.get(API).status_code == 401
    for role in (UserRole.USER, UserRole.ASTROLOGER):
        user = user_factory(email=f"quality-{role}@example.test", role=role)
        response = client.get(API, headers=headers(user, test_settings))
        assert response.status_code == 403
        assert response.headers["cache-control"] == "no-store"
    admin = user_factory(email="quality-admin@example.test", role=UserRole.ADMIN)
    auth = headers(admin, test_settings)
    assert client.get(API, headers=auth).json()["status"] == "missing"
    test_settings.CALCULATION_QUALITY_REPORT_DIR = str(tmp_path)
    write_report(evaluated, tmp_path)
    response = client.get(API, params={"path": "does-not-control-report"}, headers=auth)
    assert response.status_code == 200 and response.headers["cache-control"] == "no-store"
    assert response.json()["status"] == "current"
    assert response.json()["report"]["evidence_sha256"] == evaluated.report.evidence_sha256
    assert str(tmp_path) not in response.text and "quality-admin@example.test" not in response.text
    assert client.post(API, headers=auth).status_code == 405
