"""Offline V2.1K.1 review packet. No engine, publication or reviewer identities."""

import csv
import json
from collections import Counter
from pathlib import Path
from unittest.mock import MagicMock

from sqlalchemy.orm import Session

from app.ai.evidence_adequacy import is_reference_only
from app.ai.guardrails import passage_is_safe
from app.ai.intent import AuthorizedEvidence, general_question
from app.ai.response_planning import resolve_clauses, screen_question
from app.calc.houses import sign_name
from app.calc.nakshatra import NAKSHATRA_NAMES, nakshatra_of_stored
from app.knowledge.chunking import (
    Chunk,
    HouseGeneral,
    NakshatraRule,
    PlanetGeneral,
    PlanetInHouse,
    PlanetInSign,
)
from app.knowledge.ingestion import (
    citation_id,
    import_manifest,
    manifest_digest,
    parse_manifest,
    verify_offline_lineage,
)
from app.knowledge.retrieval import (
    Search,
    condition_status,
    interpretation_scope,
    match_candidate,
    matches_target,
    unsupported_factors,
)
from tests.unit.test_phase2_packet import PLANETS, example

PACKET = Path(__file__).resolve().parents[3] / "docs/architecture/assistant-v21k1"


def check_target(chunk: Chunk) -> Search:
    rule = chunk.applicability
    if isinstance(rule, (HouseGeneral, PlanetGeneral)):
        evidence = AuthorizedEvidence()
        question = general_question(rule)
        if chunk.language == "ne":
            question = (
                f"{rule.house} भावको अर्थ के हो?"
                if isinstance(rule, HouseGeneral)
                else f"{PLANETS[rule.planet]}को बारेमा बताउनुहोस्।"
            )
    else:
        evidence, question = example(chunk)
    clauses = screen_question(question)
    assert isinstance(clauses, tuple), question
    (resolved,) = resolve_clauses(clauses, evidence, candidate_limit=5)
    search = resolved.search
    assert search and search.targets == (rule,), question
    assert condition_status(rule, search) == "satisfied"
    if isinstance(rule, (HouseGeneral, PlanetGeneral)):
        assert not search.placements
        other = rule.model_copy(
            update={"house": 1} if isinstance(rule, HouseGeneral) else {"planet": "Rahu"}
        )
        assert not matches_target(rule, other)
        return search
    (fact,) = search.placements
    change: dict[str, object]
    if isinstance(rule, PlanetInHouse):
        change = {"house": 1}
    elif isinstance(rule, PlanetInSign):
        change = {"sign": "Gemini"}
    else:
        assert isinstance(rule, NakshatraRule)
        change = {"nakshatra": "Ashwini"}
        assert fact.sign == {"Ardra": "Gemini", "Ashlesha": "Cancer"}[rule.nakshatra]
        for pada in range(1, 5):
            longitude = (NAKSHATRA_NAMES.index(rule.nakshatra) + (pada - 0.5) / 4) * 360 / 27
            _, star, quarter = nakshatra_of_stored(round(longitude, 6))
            assert (star, quarter) == (rule.nakshatra, pada)
            assert sign_name(int(longitude // 30)) == fact.sign
    cases: list[tuple[dict[str, object], str]] = [
        (change, "contradicted"),
        ({"certainty": "uncertain"}, "unknown"),
    ]
    for override, expected in cases:
        altered = search.model_copy(update={"placements": (fact.model_copy(update=override),)})
        assert condition_status(rule, altered) == expected
    assert condition_status(rule, search.model_copy(update={"placements": ()})) == "unknown"
    return search


def test_review_packet() -> None:
    prose = (PACKET / "passages.md").read_text(encoding="utf8")
    with (PACKET / "decisions.csv").open(encoding="utf8", newline="") as sheet:
        rows = list(csv.DictReader(sheet))
    decisions = {row["candidate_citation"]: row for row in rows}
    assert len(decisions) == len(rows) == 48
    pairs: dict[str, Chunk] = {}
    counts: Counter[str] = Counter()
    targets: set[str] = set()
    for path in sorted((PACKET / "drafts").glob("*.json")):
        m = parse_manifest(path.read_bytes())
        verify_offline_lineage(m, ())
        pin = manifest_digest(m)
        src = m.source
        assert src.source_id == path.stem and path.stem.startswith("kundali-v21k1-")
        assert path.stem.endswith("-" + src.language)
        assert src.rights.status == "unresolved" and not src.rights.permitted_uses
        assert pin in prose and src.tier == 2
        session = MagicMock(spec=Session)
        session.get.return_value = None
        result = import_manifest(session, m)
        assert result.inserted and result.chunk_count == len(m.chunks)
        source = session.add.call_args.args[0]
        assert not source.enabled and source.published_at is None
        staged = {c.citation_id: c for c in session.add_all.call_args.args[0]}
        for c in m.chunks:
            cid = citation_id(src, c)
            row = decisions.pop(cid)
            assert c.revision == 1 and row["language"] == c.language and row["key"] == c.key
            assert src.source_id == f"kundali-v21k1-{row['batch']}-{c.language}"
            assert row["manifest_sha256"] == pin and row["sha256"] == c.content_sha256
            assert row["image_sha256"] == c.locator.image_sha256 and c.locator.canvas in prose
            assert row["rights"] == "unresolved" and row["external_processing"] == "no"
            assert not any(list(row.values())[-9:])
            assert f"`{cid}` · `{c.content_sha256}`\n\n{c.text}\n" in prose
            assert passage_is_safe(c.text) and not is_reference_only(c.text, c.applicability)
            assert staged[cid].editorial_status != "approved" and staged[cid].content == c.text
            assert (
                json.loads(row["rule"]) == staged[cid].applicability == c.applicability.model_dump()
            )
            scope = interpretation_scope(c.applicability, cid)
            assert row["scope"] == scope and row["unsupported_factors"] == ",".join(
                unsupported_factors(scope)
            )
            if c.language == "en":
                assert c.key not in pairs
                targets.add(row["rule"])
                pairs[c.key] = c
                counts[row["batch"]] += 1
            else:
                other = pairs.pop(c.key)
                assert c.language == "ne" and other.locator == c.locator
                assert other.applicability == c.applicability
                assert any(0x900 <= ord(ch) <= 0x97F for ch in c.text)
            search = check_target(c)
            assert match_candidate(staged[cid], source, search) is None
    assert not pairs and not decisions and len(targets) == 24
    assert counts == dict(house=3, placement=7, sign=5, moon=2, colour=7)
