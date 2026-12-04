"""Whole Sign mapping from snapshot anchors, including the zodiac wrap."""

import pytest

from app.api.schemas.transit import TransitPositionResponse
from app.calc.ephemeris import CelestialBody
from app.calc.transits import Motion
from app.services.transit_service import _house_overlay


@pytest.mark.parametrize("anchor", range(12))
def test_house_mapping_for_each_anchor_and_transit_sign(anchor: int) -> None:
    positions = tuple(
        TransitPositionResponse(
            body=CelestialBody.SATURN,
            longitude=sign * 30.0,
            sign_index=sign,
            speed=0.1,
            motion=Motion.DIRECT,
            ephemeris_source="swieph",
        )
        for sign in range(12)
    )
    overlay = _house_overlay(positions, (anchor,), conditional=False)
    assert overlay.status == "established"
    (possibility,) = overlay.possibilities
    assert possibility.reference_sign_index == anchor
    houses = [item.house for item in possibility.houses]
    assert houses[anchor:] + houses[:anchor] == list(range(1, 13))
