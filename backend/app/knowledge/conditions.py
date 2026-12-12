"""Closed outcomes for a required interpretation condition."""

from enum import StrEnum


class ConditionStatus(StrEnum):
    SATISFIED = "satisfied"
    CONTRADICTED = "contradicted"
    UNKNOWN = "unknown"
    UNSUPPORTED = "unsupported"


class InterpretationScope(StrEnum):
    GENERAL = "general_education"
    HOUSE = "house_motif"
    SIGN = "sign_motif"
    LUNAR = "birth_moon_motif"
    SUBDIVISION = "subdivision"
    DIGNITY = "dignity_classification"
    PERIOD = "active_period"
    OPENING = "opening_balance"


class UnsupportedFactor(StrEnum):
    PLANET = "planet_strength"
    SIGN = "sign_strength"
    SIGN_LORD = "sign_lord_strength"
    HOUSE = "house_strength"
    HOUSE_LORD = "house_lord_strength"
    COMBUSTION = "combustion"
    WEIGHTING = "tradition_weighting"
    MOON = "lunar_strength"
