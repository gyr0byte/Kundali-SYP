# SPDX-License-Identifier: GPL-3.0-only
"""Ordered scoring data adapted from Maitreya8 8.0.

Original files: src/jyotish/Partner.cpp and src/jyotish/Nakshatra.cpp.
Author: Martin Pettau. Copyright (C) 2003-2017 Martin Pettau.
Source revision: dc468ded92798638f36a318838fc34eaf8623640.

Upstream notice:
This program is free software; you can redistribute it and/or modify it
under the terms of the GNU General Public License as published by the
Free Software Foundation; either version 2 of the License,
or (at your option) any later version.

This program is distributed in the hope that it will be useful,
but WITHOUT ANY WARRANTY; without even the implied warranty
of MERCHANTABILITY or FITNESS FOR A PARTICULAR PURPOSE.
See the GNU General Public License for more details.

Kundali elects GPL version 3 for this adaptation. See licenses/GPL-3.0.txt and
docs/architecture/ashtakoota-maitreya-methodology.md for the license and provenance.

Modified 2026-12-10: transcribed the ordered tables into immutable Python tuples,
converted scores to integer half-points and exposed a bounded groom-first lookup.
"""

from app.calc.ashtakoota import TableComponent

VASHYA_SCORES = (
    (4, 2, 1, 0, 2),
    (0, 4, 2, 0, 2),
    (0, 2, 4, 0, 2),
    (1, 1, 2, 4, 0),
    (0, 2, 2, 0, 4),
)
YONI_SCORES = (
    (8, 0, 2, 4, 6, 4, 4, 2, 6, 4, 6, 6, 2, 6),
    (0, 8, 2, 4, 6, 4, 4, 4, 6, 4, 4, 4, 2, 6),
    (2, 2, 8, 0, 2, 4, 4, 4, 2, 2, 4, 2, 4, 2),
    (4, 6, 0, 8, 4, 4, 4, 4, 4, 4, 6, 4, 2, 4),
    (6, 6, 2, 4, 8, 0, 6, 2, 6, 4, 6, 4, 2, 6),
    (4, 4, 4, 4, 0, 8, 4, 2, 4, 4, 4, 4, 2, 4),
    (4, 4, 4, 4, 6, 4, 8, 0, 4, 2, 4, 4, 4, 4),
    (2, 4, 4, 4, 2, 2, 0, 8, 2, 2, 2, 2, 4, 2),
    (6, 4, 2, 4, 6, 4, 4, 2, 8, 0, 4, 4, 2, 4),
    (4, 4, 2, 4, 4, 4, 2, 2, 0, 8, 2, 2, 2, 2),
    (6, 4, 4, 6, 6, 4, 4, 2, 4, 2, 8, 0, 4, 4),
    (6, 4, 2, 4, 4, 4, 4, 2, 4, 2, 0, 8, 4, 4),
    (2, 2, 4, 2, 2, 2, 4, 4, 2, 2, 4, 4, 8, 0),
    (6, 6, 2, 4, 6, 4, 4, 2, 4, 2, 4, 4, 0, 8),
)
GANA_SCORES = (
    (12, 10, 2),
    (12, 12, 0),
    (0, 0, 12),
)
YONI_BY_STAR = (
    0,
    3,
    4,
    7,
    7,
    9,
    10,
    4,
    10,
    11,
    11,
    13,
    1,
    12,
    1,
    12,
    8,
    8,
    9,
    5,
    6,
    6,
    5,
    2,
    0,
    2,
    13,
    3,
)
GANA_BY_STAR = (0, 1, 2, 1, 0, 1, 0, 0, 2, 2, 1, 1, 0, 2, 0, 2, 0, 2, 2, 1, 1, 0, 2, 2, 1, 1, 0)


def maitreya_table_score(component: TableComponent, groom: int, bride: int) -> int | None:
    """Resolve native class IDs and return the ordered score in half-points."""
    if component == "yoni":
        if not (0 <= groom < len(YONI_BY_STAR) and 0 <= bride < len(YONI_BY_STAR)):
            return None
        return YONI_SCORES[YONI_BY_STAR[groom]][YONI_BY_STAR[bride]]
    if component == "gana":
        if not (0 <= groom < len(GANA_BY_STAR) and 0 <= bride < len(GANA_BY_STAR)):
            return None
        return GANA_SCORES[GANA_BY_STAR[groom]][GANA_BY_STAR[bride]]
    if 0 <= groom < len(VASHYA_SCORES) and 0 <= bride < len(VASHYA_SCORES):
        return VASHYA_SCORES[groom][bride]
    return None
