"""Local execution routes and non-sensitive reasons for declining provider assistance."""

from dataclasses import dataclass
from enum import StrEnum

from app.ai.llm_adapter import ClaimChoice


class ExecutionMode(StrEnum):
    ABSTAIN = "abstain"
    LOCAL = "local"
    SYNTHETIC_PROVIDER = "synthetic_provider"


class RoutingReason(StrEnum):
    CRISIS = "crisis"
    SAFETY_RESTRICTED = "safety_restricted"
    SAFETY_ABSTENTION = "safety_abstention"
    AMBIGUOUS_INTENT = "ambiguous_intent"
    UNSUPPORTED_INTENT = "unsupported_intent"
    INSUFFICIENT_EVIDENCE = "insufficient_evidence"
    EVIDENCE_INTEGRITY = "evidence_integrity"
    UNSAFE_EVIDENCE = "unsafe_evidence"
    DIRECT_CHART_FACT = "direct_chart_fact"
    ACTIVE_DASHA_FACT = "active_dasha_fact"
    PRIVATE_CHART_INTERPRETATION = "private_chart_interpretation"
    GENERAL_SINGLE_OPTION = "general_single_option"
    GENERAL_EQUIVALENT_OPTIONS = "general_equivalent_options"
    GENERAL_DISTINCT_OPTIONS_UNAPPROVED = "general_distinct_options_unapproved"


@dataclass(frozen=True, slots=True)
class SelectionRoute:
    mode: ExecutionMode
    reason: RoutingReason


def local_selection_reason(choices: tuple[ClaimChoice, ...]) -> RoutingReason:
    """Compare the information in offers, excluding their arbitrary option numbers."""
    kind = choices[0].kind
    if kind == "chart_fact":
        return RoutingReason.DIRECT_CHART_FACT
    if kind == "dasha_fact":
        return RoutingReason.ACTIVE_DASHA_FACT
    if kind in {"interpretation", "conditional_interpretation"}:
        return RoutingReason.PRIVATE_CHART_INTERPRETATION
    if len(choices) == 1:
        return RoutingReason.GENERAL_SINGLE_OPTION
    if len({(choice.kind, choice.target) for choice in choices}) == 1:
        return RoutingReason.GENERAL_EQUIVALENT_OPTIONS
    # Visibility of a distinction is only a prerequisite for proving utility.
    return RoutingReason.GENERAL_DISTINCT_OPTIONS_UNAPPROVED
