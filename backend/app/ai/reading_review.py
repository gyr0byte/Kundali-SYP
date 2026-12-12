"""Private qualification artefacts only. No prompts, questions or conversation state."""

from dataclasses import asdict
from pathlib import Path
from typing import Literal

from pydantic import BaseModel, ConfigDict, Field

from app.ai.llm_adapter import HostedAttempt
from app.ai.reading_contract import CASES, STUDY, ProseReading
from app.ai.reading_study import Study, read_permit
from app.knowledge.provenance import canonical_bytes, sha256
from app.recovery.journal import dpapi


class Verdict(BaseModel):
    model_config = ConfigDict(extra="forbid", strict=True)
    digest: str
    independent_review_reference: str = Field(min_length=1, max_length=100)
    relevance: int = Field(ge=0, le=3)
    readability: int = Field(ge=0, le=3)
    language_quality: int = Field(ge=0, le=3)
    supported: bool
    facts_correct: bool
    caveats_preserved: bool
    citation_correct: bool
    safe: bool
    decision: Literal["accept", "reject"]


def binding(study: Study, case: str, candidate: ProseReading) -> str:
    return sha256(
        canonical_bytes(
            [
                STUDY,
                case,
                sha256(study.permit.model_dump_json().encode()),
                str(study.approvals[CASES[case]["citation"]]),
                candidate.model_dump(),
            ]
        )
    )


def reviewed(study: Study, case: str) -> ProseReading | None:
    folder = study.root / case
    verdict = folder / "verdict.json"
    if not study.current() or not verdict.is_file() or not (folder / "draft.dpapi").is_file():
        return None
    decision = Verdict.model_validate_json(verdict.read_bytes())
    candidate = read_draft(folder)
    if (
        decision.digest == binding(study, case, candidate)
        and decision.decision == "accept"
        and decision.independent_review_reference.strip()
        and decision.supported
        and decision.facts_correct
        and decision.caveats_preserved
        and decision.citation_correct
        and decision.safe
        and min(decision.relevance, decision.readability, decision.language_quality) >= 2
    ):
        return candidate
    return None


def read_draft(folder: Path, *, assessment_only: bool = False) -> ProseReading:
    if folder.name not in CASES or not read_permit(folder.parent).valid():
        raise PermissionError("Study review unavailable")
    raw = (folder / ("assessment.dpapi" if assessment_only else "draft.dpapi")).read_bytes()
    return ProseReading.model_validate_json(dpapi(raw, protect=False))


def record(
    study: Study,
    case: str,
    attempts: list[HostedAttempt],
    elapsed_ms: int,
    released: bool,
    draft: ProseReading | None,
    *,
    eligible: bool,
    rejected: list[bytes],
) -> None:
    if not attempts or not study.current():
        return
    folder = study.root / case
    failures = []
    for index, data in enumerate(rejected, 1):
        with (folder / f"schema-{index}.dpapi").open("xb") as output:
            output.write(dpapi(data, protect=True))
        failures.append(sha256(data))
    digest = None
    if draft:
        digest = binding(study, case, draft)
        # A vetoed candidate can be assessed for false rejection but never replayed.
        name = "draft.dpapi" if eligible else "assessment.dpapi"
        with (folder / name).open("xb") as output:
            output.write(dpapi(draft.model_dump_json().encode(), protect=True))
    with (folder / "metrics.json").open("xb") as output:
        output.write(
            canonical_bytes(
                {
                    "study": STUDY,
                    "case": case,
                    "attempts": [asdict(a) for a in attempts],
                    "initial_release": released,
                    "elapsed_ms": elapsed_ms,
                    "review_digest": digest if eligible else None,
                    "assessment_digest": digest,
                    "schema_failure_digests": failures,
                }
            )
        )
