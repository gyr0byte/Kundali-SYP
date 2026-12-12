"""Closed outcomes for a required interpretation condition."""

from enum import StrEnum


class ConditionStatus(StrEnum):
    SATISFIED = "satisfied"
    CONTRADICTED = "contradicted"
    UNKNOWN = "unknown"
    UNSUPPORTED = "unsupported"
