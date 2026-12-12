"""Check the unpublished packet without importing anything into the library."""

import csv
import json
from pathlib import Path

from app.ai.evidence_adequacy import is_reference_only
from app.ai.guardrails import passage_is_safe
from app.ai.public_explanation import resolve_assistant_intent
from app.knowledge.ingestion import Manifest

ROOT = Path(__file__).resolve().parents[3]
DOCS = ROOT / "docs/architecture"


def test_foundation_packet() -> None:
    packet = (DOCS / "foundation-review.md").read_text(encoding="utf8")
    cases = json.loads((ROOT / "frontend/e2e/foundation-questions.json").read_bytes())
    with (DOCS / "foundation-confirmation.csv").open(encoding="utf8", newline="") as file:
        rows = list(csv.DictReader(file))
    chunks = {}
    for path in (DOCS / "foundation-drafts").glob("*.json"):
        manifest = Manifest.model_validate_json(path.read_bytes())
        source = manifest.source
        assert source.rights.status == "unresolved" and not source.rights.permitted_uses
        assert source.version == 1 and source.tier == 2 and source.source_id == path.stem
        for chunk in manifest.chunks:
            assert chunk.revision == 1
            assert passage_is_safe(chunk.text)
            assert not is_reference_only(chunk.text, chunk.applicability)
            chunks[f"{source.source_id}@1/{chunk.key}@1"] = chunk
    assert len(cases) == 19
    assert len(chunks) == len(rows) == 38
    pins = json.loads((ROOT / "frontend/e2e/editorial-citations.json").read_bytes())
    for field, size in (("planet", 9), ("sign", 12), ("house", 12)):
        topic = f"{field}_general"
        existing = {p[2][field] for p in pins.values() if p[2]["topic"] == topic}
        proposed = {c["rule"][field] for c in cases if c["rule"]["topic"] == topic}
        assert existing.isdisjoint(proposed)
        assert len(existing | proposed) == size
    for i, case in enumerate(cases):
        assert len(set(case["questions"])) == 4
        for question in case["questions"]:
            result = resolve_assistant_intent(question)
            assert result.scope == "general" and result.intent is not None
            assert [t.model_dump() for t in result.intent.targets] == [case["rule"]]
        for j, lang in enumerate(("en", "ne")):
            row = rows[2 * i + j]
            chunk = chunks.pop(row["candidate_citation"])
            assert row["revision"] == f"F{i + 1:02}-{lang}@1"
            assert chunk.language == row["language"] == lang
            assert chunk.applicability.model_dump() == json.loads(row["rule"]) == case["rule"]
            assert row["text"] == chunk.text and row["sha256"] == chunk.content_sha256
            loc = chunk.locator
            book = "S" if "samhita" in row["candidate_citation"] else "J"
            assert row["locator"] == f"{book} {loc.chapter}.{loc.verse} p.{loc.page}"
            assert f"**{row['locator']}** · {row['scope']} · {row['caveat']}." in packet
            assert f"**{row['revision']}** · `{row['sha256']}`\n\n{chunk.text}\n" in packet
            assert not any(row[k] for k in ("decision", "publish_local", "practitioner_decision"))
