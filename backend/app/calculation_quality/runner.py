"""Run the versioned calculation suite offline and atomically publish its report."""

import argparse
import os
from datetime import UTC, datetime
from pathlib import Path
from tempfile import NamedTemporaryFile

from app.calculation_quality.checks import Evaluation
from app.calculation_quality.environment import REPORT_FILENAME, current_environment, load_manifest
from app.calculation_quality.models import (
    MAX_REPORT_BYTES,
    CaseView,
    Envelope,
    EvidenceReport,
    Report,
    canonical,
    sha256,
    summarize,
)


def evaluate(*, generated_at: datetime, git_commit: str | None = None) -> Envelope:
    manifest, fixture_digest = load_manifest()
    environment = current_environment()
    if fixture_digest != environment.fixture_sha256:
        raise ValueError("Fixture manifest changed during evaluation")
    cases = tuple(
        sorted(
            (
                *(
                    CaseView(
                        id=chart.id,
                        classification=chart.classification,
                        input=chart.input,
                        parameters=(
                            chart.ayanamsha.value,
                            chart.node.value,
                            "whole_sign",
                            str(chart.year_days),
                            chart.certainty,
                        ),
                        digest=sha256(canonical(chart)),
                    )
                    for chart in manifest.charts
                ),
                *(
                    CaseView(
                        id=probe.id,
                        classification=probe.classification,
                        parameters=probe.inputs,
                        digest=sha256(canonical(probe)),
                    )
                    for probe in manifest.probes
                ),
            ),
            key=lambda case: case.id,
        )
    )
    observations = Evaluation(manifest).run()
    evidence = EvidenceReport(
        environment=environment,
        fixture_version=manifest.version,
        references=manifest.references,
        cases=cases,
        observations=observations,
        summaries=summarize(observations),
    )
    report = Report(
        generated_at=generated_at,
        git_commit=git_commit,
        evidence_sha256=sha256(canonical(evidence)),
        evidence=evidence,
    )
    return Envelope(checksum=sha256(canonical(report)), report=report)


def write_report(envelope: Envelope, output_dir: Path) -> None:
    payload = canonical(envelope) + b"\n"
    if len(payload) > MAX_REPORT_BYTES:
        raise ValueError("Generated report exceeds the serving budget")
    output_dir.mkdir(parents=True, exist_ok=True)
    with NamedTemporaryFile(
        dir=output_dir, prefix="calculation-quality-", suffix=".tmp", delete=False
    ) as file:
        temporary = Path(file.name)
        try:
            file.write(payload)
            file.flush()
        except BaseException:
            file.close()
            temporary.unlink(missing_ok=True)
            raise
    try:
        temporary.replace(output_dir / REPORT_FILENAME)
    finally:
        temporary.unlink(missing_ok=True)


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument(
        "--output-dir", type=Path, default=Path("D:/DevCache/Kundali/calculation-quality")
    )
    parser.add_argument("--commit", help="Full Git SHA of the checkout baseline")
    args = parser.parse_args()
    destination = args.output_dir.resolve()
    if os.name == "nt" and destination.drive.upper() != "D:":
        parser.error("Evaluation artifacts must remain on D:")
    envelope = evaluate(generated_at=datetime.now(UTC), git_commit=args.commit)
    write_report(envelope, destination)
    rows = envelope.report.evidence.observations
    failed = sum(row.status == "failed" for row in rows)
    print(f"{len(rows)} observations, {failed} failed")
    print(f"Evidence SHA-256 {envelope.report.evidence_sha256}")
    return int(failed > 0)


if __name__ == "__main__":
    raise SystemExit(main())
