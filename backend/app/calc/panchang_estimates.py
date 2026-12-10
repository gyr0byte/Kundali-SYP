"""Sampled Panchang transitions for the academic demo, without a coverage certificate."""

from collections.abc import Callable
from dataclasses import dataclass
from fractions import Fraction
from typing import Literal

from app.calc.panchang import _degrees
from app.calc.panchang_transitions import SolarLunarSample, Track

METHOD = "civil-grid-bisection-v1"
GRID_SECONDS = 1800
ROOT_SECONDS = Fraction(1, 4)
_EDGE_SECONDS = 1
_MAX_EVALUATIONS = 256
# Reject implausible observed steps. This screen does not certify motion between samples.
_STEP_RATE = Fraction(24, 86_400)
_TRACKS: tuple[tuple[Track, Fraction, int], ...] = (
    ("elongation", Fraction(6), 60),
    ("moon", Fraction(40, 3), 27),
    ("sum", Fraction(40, 3), 27),
)

EstimateFailure = Literal["invalid_window", "evaluation_budget", "sampled_motion_unavailable"]


@dataclass(frozen=True)
class EstimatedTransition:
    track: Track
    incoming: int
    tithi_incoming: int | None
    utc_bracket: tuple[Fraction, Fraction]


@dataclass(frozen=True)
class Estimates:
    events: tuple[EstimatedTransition, ...] = ()
    unavailable: EstimateFailure | None = None
    boundary_uncertain: bool = False
    ordering_uncertain: bool = False


class _EstimateUnavailable(ValueError):
    def __init__(self, reason: EstimateFailure) -> None:
        self.reason = reason


def _lift(angle: Fraction, reference: Fraction) -> Fraction:
    return reference + (angle - reference + 180) % 360 - 180


def _refine(
    value: Callable[[Fraction], Fraction],
    left: Fraction,
    right: Fraction,
    first: Fraction,
    last: Fraction,
    threshold: Fraction,
) -> tuple[Fraction, Fraction]:
    # The largest starting bracket is 1800 seconds. Fourteen halvings suffice.
    for _ in range(14):
        if right - left <= ROOT_SECONDS:
            return left, right
        mid = (left + right) / 2
        angle = _lift(value(mid), first)
        if not first <= angle <= last:
            raise _EstimateUnavailable("sampled_motion_unavailable")
        if angle >= threshold:
            right, last = mid, angle
        else:
            left, first = mid, angle
    raise _EstimateUnavailable("evaluation_budget")


def estimate_transitions(
    spans: tuple[tuple[int, int], ...],
    evaluate: Callable[[Fraction], SolarLunarSample],
    *,
    evaluation_budget: int = _MAX_EVALUATIONS,
) -> Estimates:
    if (
        not spans
        or len(spans) > 6
        or any(start >= end for start, end in spans)
        or any(left[1] > right[0] for left, right in zip(spans, spans[1:], strict=False))
        or spans[-1][1] - spans[0][0] > 52 * 3600
        or not 1 <= evaluation_budget <= _MAX_EVALUATIONS
    ):
        return Estimates(unavailable="invalid_window")
    cache: dict[Fraction, tuple[Fraction, Fraction, Fraction]] = {}

    def tracks(instant: Fraction) -> tuple[Fraction, Fraction, Fraction]:
        if instant not in cache:
            if len(cache) >= evaluation_budget:
                raise _EstimateUnavailable("evaluation_budget")
            sample = evaluate(instant)
            if sample.source != "swieph":
                raise _EstimateUnavailable("sampled_motion_unavailable")
            sun, moon = _degrees(sample.solar), _degrees(sample.lunar)
            cache[instant] = (moon - sun) % 360, moon % 360, (moon + sun) % 360
        return cache[instant]

    events: list[EstimatedTransition] = []
    boundary_uncertain = False
    try:
        for start, end in spans:
            times = [Fraction(second) for second in range(start, end, GRID_SECONDS)] + [
                Fraction(end)
            ]
            for index, (track, width, bins) in enumerate(_TRACKS):

                def value(instant: Fraction, index: int = index) -> Fraction:
                    return tracks(instant)[index]

                for instant in (times[0], times[-1]):
                    remainder = value(instant) % width
                    if min(remainder, width - remainder) <= _STEP_RATE * _EDGE_SECONDS:
                        boundary_uncertain = True
                first = value(times[0])
                for left, right in zip(times, times[1:], strict=False):
                    last = _lift(value(right), first)
                    if not 0 < last - first <= _STEP_RATE * (right - left):
                        raise _EstimateUnavailable("sampled_motion_unavailable")
                    boundary = first // width + 1
                    if boundary * width <= last:
                        bracket = _refine(value, left, right, first, last, boundary * width)
                        if bracket[0] <= start + _EDGE_SECONDS or bracket[1] >= end - _EDGE_SECONDS:
                            boundary_uncertain = True
                        else:
                            incoming = boundary % bins
                            tithi = (
                                incoming // 2
                                if track == "elongation" and incoming % 2 == 0
                                else None
                            )
                            events.append(EstimatedTransition(track, incoming, tithi, bracket))
                    first = last
    except _EstimateUnavailable as exc:
        return Estimates(unavailable=exc.reason)
    ordered = tuple(sorted(events, key=lambda event: (event.utc_bracket, event.track)))
    return Estimates(
        ordered,
        boundary_uncertain=boundary_uncertain,
        ordering_uncertain=any(
            left.utc_bracket[1] >= right.utc_bracket[0]
            for left, right in zip(ordered, ordered[1:], strict=False)
        ),
    )
