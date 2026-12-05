"""Whole Sign mapping from snapshot anchors, including the zodiac wrap."""

import pytest

from app.calc.ephemeris import CelestialBody
from app.services.transit_service import _house_overlay


@pytest.mark.parametrize("anchor", range(12))
def test_house_mapping_for_each_anchor_and_transit_sign(anchor: int) -> None:
    houses = [
        _house_overlay({CelestialBody.SATURN: sign * 30.0}, (anchor,), conditional=False)
        for sign in range(12)
    ]
    assert all(overlay.status == "established" for overlay in houses)
    assert all(overlay.possibilities[0].reference_sign_index == anchor for overlay in houses)
    values = [overlay.possibilities[0].houses[0].house for overlay in houses]
    assert values[anchor:] + values[:anchor] == list(range(1, 13))
