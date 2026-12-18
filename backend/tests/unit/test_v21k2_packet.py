"""Bind the preliminary worksheet to immutable prior and unpublished draft passages."""

import csv
import json
from collections import Counter
from unittest.mock import MagicMock

from sqlalchemy.orm import Session

from app.ai.evidence_adequacy import is_reference_only
from app.ai.guardrails import passage_is_safe
from app.ai.intent import general_continuation, general_question, resolve_intent
from app.knowledge.chunking import Chunk, PlanetGeneral
from app.knowledge.evidence_purpose import explains_rule, explanation_reference
from app.knowledge.ingestion import (
    citation_id,
    import_manifest,
    manifest_digest,
    parse_manifest,
    verify_offline_lineage,
)
from app.knowledge.retrieval import interpretation_scope, unsupported_factors
from tests.unit.test_phase2_packet import PLANETS
from tests.unit.test_v21k1_packet import PACKET, check_target

CURRENT = PACKET.with_name("assistant-v21k2")


def test_preliminary_packet() -> None:
    with (CURRENT / "decisions.csv").open(encoding="utf8", newline="") as sheet:
        rows = list(csv.DictReader(sheet))
    assert Counter(r["preliminary"] for r in rows) == dict(ready=20, revise=6, compare=6, hold=16)
    prose = (CURRENT / "passages.md").read_text(encoding="utf8")
    prior: dict[str, tuple[Chunk, str]] = {}
    revised: dict[str, tuple[Chunk, str]] = {}
    for directory, index in [(PACKET, prior), (CURRENT, revised)]:
        for path in (directory / "drafts").glob("*.json"):
            manifest = parse_manifest(path.read_bytes())
            verify_offline_lineage(manifest, ())
            source = manifest.source
            assert source.source_id == path.stem
            assert source.rights.status == "unresolved" and not source.rights.permitted_uses
            session = MagicMock(spec=Session)
            session.get.return_value = None
            assert import_manifest(session, manifest).inserted
            assert not session.add.call_args.args[0].enabled
            staged = {c.citation_id: c for c in session.add_all.call_args.args[0]}
            for chunk in manifest.chunks:
                cid = citation_id(source, chunk)
                assert staged[cid].editorial_status != "approved"
                assert staged[cid].applicability == chunk.applicability.model_dump()
                assert cid not in index
                index[cid] = (chunk, manifest_digest(manifest))
    assert len(prior) == 48 and len(revised) == 22 and prior.keys().isdisjoint(revised)
    assert {r["prior_citation"] for r in rows} == prior.keys()
    changes = {"venus-house-7", "venus-libra", "mercury-libra", "house-7-study"}
    for row in rows:
        old, old_pin = prior[row["prior_citation"]]
        assert row["prior_sha256"] == old.content_sha256
        cid = row["candidate_citation"]
        if old.key in changes or row["batch"] == "colour":
            c, pin = revised.pop(cid)
        else:
            assert cid == row["prior_citation"]
            c, pin = old, old_pin
        assert row["manifest_sha256"] == pin and row["sha256"] == c.content_sha256
        assert row["key"] == c.key == old.key and row["language"] == c.language == old.language
        assert c.locator == old.locator and row["image_sha256"] == c.locator.image_sha256
        assert cid in prose and c.text in prose and passage_is_safe(c.text)
        rule = c.applicability
        assert not is_reference_only(c.text, rule)
        assert json.loads(row["rule"]) == rule.model_dump()
        scope = interpretation_scope(rule, cid)
        assert row["scope"] == scope and row["unsupported_factors"] == ",".join(
            unsupported_factors(scope)
        )
        assert row["rights"] == "unresolved" and row["external_processing"] == "no"
        assert not any(list(row.values())[-9:])
        if row["batch"] == "moon":
            assert row["classification"] == "educational zodiac division only"
        if row["batch"] == "colour":
            assert row["preliminary"] == "hold" and old.text == c.text
            assert isinstance(rule, PlanetGeneral) and rule.association == "colour"
            assert not explains_rule(rule, explanation_reference(old.applicability, "fixture"))
            q = (
                general_question(rule)
                if c.language == "en"
                else f"{PLANETS[rule.planet]}को रङ के हो?"
            )
            intent = resolve_intent(q).intent
            assert intent and intent.targets == (rule,)
        else:
            assert rule == old.applicability
            check_target(c)
    assert not revised


def test_colour_conjunction() -> None:
    q = general_continuation("Mercury colour", "Venus")
    assert q and resolve_intent(q) == resolve_intent("Venus colour")
    assert resolve_intent(q) != resolve_intent("What does Venus represent?")
