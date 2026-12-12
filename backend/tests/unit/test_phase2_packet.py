"""Developer-authored offline acceptance controls. No release or external processing."""

import csv
import json
from collections import Counter
from pathlib import Path
from typing import get_args

from app.ai.evidence_adequacy import is_reference_only
from app.ai.guardrails import passage_is_safe
from app.ai.intent import AuthorizedEvidence, project_authorized_evidence
from app.ai.response_planning import resolve_clauses, screen_question
from app.calc.dasha import nominal_years
from app.calc.dignity import classify_dignity
from app.calc.facts import ChartFactPlacement
from app.calc.houses import sign_name
from app.calc.nakshatra import NAKSHATRA_NAMES, nakshatra_of_stored
from app.knowledge.chunking import (
    Chunk,
    DashaRule,
    NakshatraRule,
    PlanetInHouse,
    PlanetInSign,
    Sign,
)
from app.knowledge.ingestion import citation_id, manifest_digest, parse_manifest
from app.knowledge.provenance import sha256
from app.knowledge.retrieval import (
    condition_status,
    interpretation_scope,
    match_candidate,
    unsupported_factors,
)
from app.services.dasha_service import derive_snapshot_dasha
from tests.unit.test_interpretation_conditions import chart, fixture_row

ROOT = Path(__file__).resolve().parents[3]
PACKET = ROOT / "docs/architecture/phase2"
PLANETS = dict(
    zip(
        "Sun Moon Mars Mercury Jupiter Venus Saturn Rahu Ketu".split(),
        "सूर्य चन्द्रमा मङ्गल बुध बृहस्पति शुक्र शनि राहु केतु".split(),
        strict=True,
    )
)


def example(chunk: Chunk) -> tuple[AuthorizedEvidence, str]:
    """Find a synthetic input for each rule using the existing calculation convention."""
    rule = chunk.applicability
    snapshot = chart().model_copy(
        update={"profile_revision": 1, "is_current_profile_revision": True}
    )
    ne = chunk.language == "ne"
    if isinstance(rule, DashaRule):
        assert rule.level == "MD" and rule.lord != "Ketu"
        assert str(nominal_years(rule.lord)) in chunk.text
        cycle = derive_snapshot_dasha(snapshot, None)
        period = next(p for p in cycle.mahadashas if p.lord == rule.lord)
        at = max(period.start_utc, cycle.birth_utc)
        data = project_authorized_evidence(
            snapshot, derive_snapshot_dasha(snapshot, at), current_at=at
        )
        return data, (
            f"मेरो हाल {PLANETS[rule.lord]} महादशाको अर्थ के हो?"
            if ne
            else f"What does my current {rule.lord} Mahadasha mean?"
        )
    house = 5
    if isinstance(rule, NakshatraRule):
        assert rule.body == "Moon"
        planet = "Moon"
        longitude = round((NAKSHATRA_NAMES.index(rule.nakshatra) + 0.5) * 360 / 27, 6)
        question = (
            "मेरो चन्द्रमाको नक्षत्रको अर्थ के हो?"
            if ne
            else f"What does my Moon in {rule.nakshatra} mean?"
        )
    elif isinstance(rule, PlanetInHouse):
        house = rule.house
        planet = rule.planet
        longitude = float((house - 1) * 30 + 8)
        question = (
            f"मेरो {house} भावमा {PLANETS[planet]}को अर्थ के हो?"
            if ne
            else f"What does my {planet} in house {house} mean?"
        )
    else:
        assert isinstance(rule, PlanetInSign)
        planet = rule.planet
        index = get_args(Sign).index(rule.sign)
        degree = next(
            d
            for d in range(30)
            if not rule.dignity or classify_dignity(planet, index, d) == rule.dignity
        )
        longitude = float(30 * index + degree)
        if rule.dignity:
            question = (
                f"मेरो {PLANETS[planet]}को राशि स्थितिको अर्थ के हो?"
                if ne
                else f"What does my {planet} dignity mean?"
            )
        else:
            question = (
                f"मेरो {PLANETS[planet]}को राशिको अर्थ के हो?"
                if ne
                else f"What does my {planet} in {rule.sign} mean?"
            )
    _, star, pada = nakshatra_of_stored(longitude)
    sign = int(longitude // 30)
    snapshot.chart.facts = [
        ChartFactPlacement(
            id=f"f_{planet.lower()}",
            planet=planet,
            longitude=longitude,
            sign_index=sign,
            sign=sign_name(sign),
            degree=round(longitude % 30, 6),
            nakshatra=star,
            pada=pada,
            house=house,
            retrograde=False,
            speed=1.0,
        )
    ]
    return project_authorized_evidence(snapshot), question


def test_unpublished_packet_and_routes() -> None:
    packet = (PACKET / "passages.md").read_text(encoding="utf8")
    with (PACKET / "decisions.csv").open(encoding="utf8", newline="") as f:
        rows = list(csv.DictReader(f))
    decisions = {row["candidate_citation"]: row for row in rows}
    assert len(decisions) == len(rows) == 254
    pairs: dict[str, Chunk] = {}
    counts: Counter[str] = Counter()
    for path in sorted((PACKET / "drafts").glob("*.json")):
        m = parse_manifest(path.read_bytes())
        src = m.source
        assert src.source_id == path.stem and src.version == 1
        assert src.rights.status == "unresolved" and not src.rights.permitted_uses
        assert manifest_digest(m) in packet
        for c in m.chunks:
            cid = citation_id(src, c)
            row = decisions.pop(cid)
            assert row["rights"] == "unresolved" and row["external_processing"] == "no"
            assert not any(list(row.values())[-8:])
            assert row["id"] == c.key and c.revision == 1 and row["language"] == c.language
            assert row["sha256"] == c.content_sha256
            assert f"`{c.content_sha256}`\n\n{c.text}\n" in packet
            assert passage_is_safe(c.text) and not is_reference_only(c.text, c.applicability)
            assert c.locator.canvas in packet
            assert f"### {c.key}\n" in packet
            assert row["batch"] in src.source_id
            assert (src.tier == 3) == isinstance(c.applicability, DashaRule)
            if isinstance(c.applicability, DashaRule):
                assert sha256((PACKET / c.locator.canvas).read_bytes()) == c.locator.image_sha256
            scope = interpretation_scope(c.applicability, cid)
            assert row["scope"] == scope
            assert json.loads(row["unsupported_factors"]) == list(unsupported_factors(scope))
            assert c.applicability.model_dump(mode="json") == json.loads(row["rule"])
            if c.language == "en":
                assert c.key not in pairs
                pairs[c.key] = c
                counts[scope] += 1
            else:
                other = pairs.pop(c.key)
                assert other.applicability == c.applicability and other.locator == c.locator
                assert any(0x900 <= ord(letter) <= 0x97F for letter in c.text)
            evidence, question = example(c)
            clauses = screen_question(question)
            assert isinstance(clauses, tuple), question
            (resolved,) = resolve_clauses(clauses, evidence, candidate_limit=5)
            search = resolved.search
            assert search and search.targets == (c.applicability,), question
            assert condition_status(c.applicability, search) == "satisfied"
            if row["unsupported_personal_condition"]:
                strong = NakshatraRule.model_validate_json(row["unsupported_personal_condition"])
                assert strong.model_copy(update={"lunar_strength": None}) == c.applicability
                assert condition_status(strong, search) == "unsupported"
            # A matching target never overrides a pending editorial decision.
            chunk, source, _ = fixture_row(json.loads(row["rule"]), c.language)
            chunk.editorial_status = "pending"
            assert match_candidate(chunk, source, search) is None
    assert not pairs and not decisions
    assert counts == {
        "sign_motif": 32,
        "house_motif": 30,
        "birth_moon_motif": 24,
        "dignity_classification": 33,
        "active_period": 8,
    }


def test_connected_matrix_replay() -> None:
    """Replay the local acceptance inputs offline at a fixed instant, without approvals."""
    from datetime import UTC, datetime

    from app.calc.facts import ChartSettings, compute_chart_facts
    from app.calc.timeconv import TimeInput
    from app.db.models.profile import TimeCertainty
    from app.knowledge.retrieval import passage_condition

    at = datetime(2026, 12, 12, 16, 45, tzinfo=UTC)
    cases = json.loads((ROOT / "backend/tests/fixtures/phase2-synthetic-charts.json").read_bytes())
    items = {
        (c.key, c.language): c
        for f in (PACKET / "drafts").glob("*.json")
        for c in parse_manifest(f.read_bytes()).chunks
    }
    assert len(cases) == 43 and len(items) == 254
    for case in cases:
        birth = datetime.fromisoformat(case["local"])
        facts = compute_chart_facts(
            TimeInput(
                date=birth.date(),
                time=birth.time(),
                latitude=27.7172,
                longitude=85.324,
                timezone="Asia/Kathmandu",
            ),
            ChartSettings(),
        )
        snap = chart(certainty=TimeCertainty(case["certainty"])).model_copy(
            update={"chart": facts, "profile_revision": 1, "is_current_profile_revision": True}
        )
        dasha = derive_snapshot_dasha(snap, at)
        evidence = project_authorized_evidence(snap, dasha, current_at=at)
        for lang in ("en", "ne"):
            chunks = [items.pop((key, lang)) for key in case["keys"] if key != "later-ketu"]
            question = " ".join(example(c)[1] for c in chunks)
            clauses = screen_question(question)
            assert isinstance(clauses, tuple)
            resolved = resolve_clauses(clauses, evidence, candidate_limit=5)
            for chunk, clause in zip(chunks, resolved, strict=True):
                search = clause.search
                assert search and search.targets == (chunk.applicability,)
                assert condition_status(chunk.applicability, search) == "satisfied"
            if "later-ketu" in case["keys"]:
                assert dasha.initial_balance.lord != "Ketu"
                assert dasha.lookup.periods and dasha.lookup.periods.mahadasha.lord == "Ketu"
                q = (
                    "What does my current Ketu Mahadasha mean?"
                    if lang == "en"
                    else "मेरो हाल केतु महादशाको अर्थ के हो?"
                )
                pieces = screen_question(q)
                assert isinstance(pieces, tuple)
                (item,) = resolve_clauses(pieces, evidence, candidate_limit=5)
                assert item.search
                (rule,) = item.search.targets
                assert condition_status(rule, item.search) == "satisfied"
                assert (
                    passage_condition(
                        rule, item.search, f"kundali-lessons-packet-{lang}@1/pair-17@1"
                    )
                    is None
                )
    assert not items
