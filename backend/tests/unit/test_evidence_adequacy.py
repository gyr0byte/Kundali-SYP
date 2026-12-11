import asyncio

import pytest

from app.ai.evaluate_evidence_adequacy import compare, load_challenge, summarize
from app.ai.evidence_adequacy import is_reference_only
from app.calc.dasha import DashaLord
from app.knowledge.chunking import DashaRule, PlanetGeneral, PlanetInHouse, SignGeneral

MOON = PlanetGeneral(topic="planet_general", planet="Moon")


@pytest.mark.parametrize(
    ("text", "blocked"),
    [
        ("Ｍｏｏｎ · MOON\nmoon", True),
        ("चन्द्रमा / चन्द्र", True),
        ("Index: Moon — p. 90", True),
        ("अनुक्रमणिका: चन्द्र — पृष्ठ ३४", True),
        ("— • —", True),
        ("९९", True),
        ("Moon: emotional responsiveness", False),
        ("चन्द्र: दैनिक लय", False),
        ("Moon\nThe passage treats daily routines as a symbol of familiarity.", False),
        ("Moon is the label on a vacant binder.", False),
    ],
)
def test_reference_forms_and_prose_boundary(text: str, blocked: bool) -> None:
    assert is_reference_only(text, MOON) is blocked


def test_label_rule_supports_typed_numeric_and_period_aliases() -> None:
    natal = PlanetInHouse(topic="planet_in_house", planet="Moon", house=7)
    period = DashaRule(
        topic="dasha",
        method="vimshottari-v1",
        level="AD",
        lord=DashaLord.VENUS,
        parent_lord=DashaLord.SATURN,
    )
    assert is_reference_only("चन्द्रमा / भाव ७", natal)
    assert is_reference_only("Saturn/Venus Antardasha", period)
    assert not is_reference_only(
        "Venus Antardasha: reciprocity under established commitments.", period
    )


def test_public_sign_headings_are_references_but_explanations_are_not() -> None:
    aquarius = SignGeneral(topic="sign_general", sign="Aquarius")
    taurus = SignGeneral(topic="sign_general", sign="Taurus")
    assert is_reference_only("कुम्भ राशि", aquarius)
    assert is_reference_only("Taurus Sign", taurus)
    assert is_reference_only("अनुक्रमणिका: वृष राशि — पृष्ठ ८", taurus)
    assert not is_reference_only("Taurus sign is associated with fixed earth.", taurus)
    assert not is_reference_only("Taurus sign", aquarius)


def test_challenge_keeps_true_coverage_and_exposes_remaining_failures() -> None:
    challenge = load_challenge()
    assert challenge.independent_review == "pending"
    rows = asyncio.run(compare(challenge.cases))
    original = summarize(rows, hardened=False)
    hardened = summarize(rows, hardened=True)
    assert len(rows) == 14 and all(not any(row.violations.values()) for row in rows)
    assert hardened["direct"] > original["direct"]
    assert hardened["irrelevant"] < original["irrelevant"]
    assert hardened["abstained_on_directly_relevant"] == 0
    assert hardened["abstained_on_empty"] == 1
    by_case = {row.case: row for row in rows}
    assert by_case["partial-prose"].hardened_grade == 1
    assert by_case["irrelevant-index-prose"].hardened_grade == 0
    assert by_case["index-entry"].hardened is None
    # Different source traditions remain separate choices. The selector releases one citation.
    conflicting = by_case["distinct-traditions"]
    assert len(conflicting.offered_rank) == 2
    assert conflicting.hardened == conflicting.original
    assert conflicting.hardened_grade == 2
