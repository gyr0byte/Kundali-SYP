"""Pin each ordered cell and test the native scorer using real feasible classes."""

import hashlib
import json
from itertools import product

import pytest

from app.calc.ashtakoota import score_milan
from app.calc.ashtakoota_maitreya_data import (
    GANA_BY_STAR,
    GANA_SCORES,
    VASHYA_SCORES,
    YONI_BY_STAR,
    YONI_SCORES,
    maitreya_table_score,
)
from app.calc.milan_geometry import classify_moon


@pytest.mark.parametrize(
    ("data", "digest"),
    [
        (VASHYA_SCORES, "05dbd7892795d210206be9625de0287dcaedbee1fca086eae3e4ca581e977c23"),
        (YONI_SCORES, "0360acac8840fe1fe2024a08bff2036ae58554947175c2f05a3c344be1438659"),
        (GANA_SCORES, "75093a929e934163bc0734bda487c61ddb2bbc6b7c2a868148beedb4e059c20d"),
        (YONI_BY_STAR, "042d373ae9d6900c00803c074386a3f12b0e5d5808492db1f790b3ba215d0cd0"),
        (GANA_BY_STAR, "e968242c31c384994c3708ed728f3feb0da12d24482cc640c14574783fdd9d15"),
    ],
)
def test_pin_preserves_native_ordered_cells_and_assignments(data, digest):
    # Compact JSON of the arrays independently extracted from the pinned C++ files.
    payload = json.dumps(data, separators=(",", ":")).encode()
    assert hashlib.sha256(payload).hexdigest() == digest


def test_every_directed_lookup_uses_groom_row_and_bride_column():
    for groom, bride in product(range(5), repeat=2):
        assert maitreya_table_score("vashya", groom, bride) == VASHYA_SCORES[groom][bride]
    for groom, bride in product(range(28), repeat=2):
        assert (
            maitreya_table_score("yoni", groom, bride)
            == YONI_SCORES[YONI_BY_STAR[groom]][YONI_BY_STAR[bride]]
        )
    for groom, bride in product(range(27), repeat=2):
        assert (
            maitreya_table_score("gana", groom, bride)
            == GANA_SCORES[GANA_BY_STAR[groom]][GANA_BY_STAR[bride]]
        )
    assert maitreya_table_score("vashya", -1, 0) is None
    assert maitreya_table_score("yoni", 0, 28) is None
    assert maitreya_table_score("gana", 27, 0) is None


def test_actual_tables_aggregate_invariant_windows_and_withhold_ambiguous_scores():
    groom = classify_moon((5, 6), None)  # Both Padas within the same standard and native stars.
    bride = classify_moon((49, 50), None)
    result = score_milan(bride=bride, groom=groom, approximate=True, tables=maitreya_table_score)
    assert result.certainty == "conditional"
    assert result.total_half_points == 43
    assert next(part for part in result.components if part.id == "bhakoot").half_points == 0

    bride = classify_moon((84,), None)  # First Shravana Pada crosses the Abhijit boundary.
    groom = classify_moon((8,), None)
    result = score_milan(bride=bride, groom=groom, approximate=True, tables=maitreya_table_score)
    yoni = next(part for part in result.components if part.id == "yoni")
    assert (yoni.half_points, yoni.reason, result.total_half_points) == (None, "ambiguous", None)

    bride = classify_moon((107,), None)
    result = score_milan(bride=bride, groom=groom, approximate=True, tables=maitreya_table_score)
    yoni = next(part for part in result.components if part.id == "yoni")
    assert (yoni.half_points, yoni.reason, result.total_half_points) == (
        None,
        "invalid_classification",
        None,
    )
