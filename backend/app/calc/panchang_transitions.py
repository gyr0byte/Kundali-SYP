"""Bounded Panchang threshold search over an explicitly certified continuous track."""

from bisect import bisect_right
from collections.abc import Callable
from dataclasses import dataclass
from fractions import Fraction
from typing import Literal

from app.calc.panchang import Angle, _degrees

Track = Literal["elongation", "moon", "sum"]
Reason = Literal[
    "invalid_window",
    "uncertified_motion",
    "invalid_sample",
    "source_changed",
    "inconsistent_motion",
    "evaluation_budget",
    "refinement_budget",
    "evaluation_failed",
]
_TRACKS: tuple[tuple[Track, Fraction], ...] = (
    ("elongation", Fraction(6)),
    ("moon", Fraction(40, 3)),
    ("sum", Fraction(40, 3)),
)
_TOLERANCE = Fraction(1, 4)


@dataclass(frozen=True)
class MotionBound:
    """Continuous derivative bounds in degrees per UTC second and absolute angle error."""

    minimum: Fraction
    maximum: Fraction
    error: Fraction


@dataclass(frozen=True)
class SolarLunarSample:
    solar: Angle
    lunar: Angle
    source: str


@dataclass(frozen=True)
class Transition:
    track: Track
    incoming: int
    tithi_incoming: int | None
    utc_bracket: tuple[Fraction, Fraction]
    status: Literal["established", "boundary_uncertain", "angular_uncertain"]


@dataclass(frozen=True)
class SpanTransitions:
    span: tuple[Fraction, Fraction]
    events: tuple[Transition, ...]
    ordering_uncertain: bool


@dataclass(frozen=True)
class TransitionSearch:
    spans: tuple[SpanTransitions, ...]
    unavailable: Reason | None = None


class _Unavailable(ValueError):
    def __init__(self, reason: Reason) -> None:
        self.reason = reason


def _lift(angle: Fraction, reference: Fraction) -> Fraction:
    return reference + (angle - reference + 180) % 360 - 180


def _verify_motion(
    first: Fraction, second: Fraction, duration: Fraction, bound: MotionBound
) -> None:
    if (
        not bound.minimum * duration - 2 * bound.error
        <= second - first
        <= (bound.maximum * duration + 2 * bound.error)
    ):
        raise _Unavailable("inconsistent_motion")


def _root(
    angle_at: Callable[[Fraction], Fraction],
    start: Fraction,
    end: Fraction,
    target: Fraction,
    bound: MotionBound,
) -> tuple[tuple[Fraction, Fraction], bool]:
    """Intersect the time bracket with the root bounds implied by each sample."""
    low, high = start, end
    for _ in range(32):
        if high - low <= _TOLERANCE:
            return (low, high), True
        midpoint = (low + high) / 2
        delta = target - angle_at(midpoint)
        earliest = delta - bound.error
        latest = delta + bound.error
        new_low = max(low, midpoint + earliest / (bound.minimum if earliest < 0 else bound.maximum))
        new_high = min(high, midpoint + latest / (bound.maximum if latest < 0 else bound.minimum))
        if new_low > new_high:
            raise _Unavailable("inconsistent_motion")
        if (new_low, new_high) == (low, high):
            return (low, high), False
        low, high = new_low, new_high
        if earliest <= 0 <= latest and high - low > _TOLERANCE:
            return (low, high), False
    if high - low <= _TOLERANCE:
        return (low, high), True
    raise _Unavailable("refinement_budget")


def _thresholds(
    track: Track,
    width: Fraction,
    span: tuple[Fraction, Fraction],
    evaluate: Callable[[Fraction], Fraction],
    bound: MotionBound,
) -> tuple[Transition, ...]:
    start, end = span
    # At most 90° of travel per coarse step. The error leaves ample lift margin.
    pieces = (bound.maximum * (end - start)) // 90 + 1
    if pieces >= 512:
        raise _Unavailable("evaluation_budget")
    times = [start + (end - start) * index / pieces for index in range(pieces + 1)]
    angles = [evaluate(start)]
    for left, right in zip(times, times[1:], strict=False):
        angle = _lift(evaluate(right), angles[-1])
        _verify_motion(angles[-1], angle, right - left, bound)
        angles.append(angle)

    def on_branch(instant: Fraction) -> Fraction:
        index = bisect_right(times, instant) - 1
        angle = _lift(evaluate(instant), angles[index])
        _verify_motion(angles[index], angle, instant - times[index], bound)
        if index + 1 < len(times):
            _verify_motion(angle, angles[index + 1], times[index + 1] - instant, bound)
        return angle

    error = bound.error
    first = -((error - angles[0]) // width)
    last = (angles[-1] + error) // width
    if last - first >= 512:
        raise _Unavailable("evaluation_budget")
    events = []
    for boundary in range(first, last + 1):
        target = boundary * width
        if angles[-1] + error == target:
            continue  # The earliest possible root is at the exclusive end.
        from_inside = angles[0] + error <= target < angles[-1] - error
        indices = range(len(times))
        low = max((times[i] for i in indices if angles[i] + error <= target), default=start)
        high = min((times[i] for i in indices if angles[i] - error >= target), default=end)
        if low > high:
            raise _Unavailable("inconsistent_motion")
        bracket, precise = _root(on_branch, low, high, target, bound)
        status: Literal["established", "boundary_uncertain", "angular_uncertain"]
        status = (
            "boundary_uncertain"
            if not from_inside
            else ("established" if precise else "angular_uncertain")
        )
        count = 60 if track == "elongation" else 27
        incoming = boundary % count
        tithi_incoming = incoming // 2 if track == "elongation" and incoming % 2 == 0 else None
        events.append(Transition(track, incoming, tithi_incoming, bracket, status))
    return tuple(events)


def search_transitions(
    spans: tuple[tuple[Fraction, Fraction], ...],
    evaluate: Callable[[Fraction], SolarLunarSample],
    *,
    source: str,
    elongation: MotionBound,
    moon: MotionBound,
    angular_sum: MotionBound,
    evaluation_budget: int = 512,
) -> TransitionSearch:
    """Search half-open UTC-second spans. Certificates must cover each entire span.

    Inputs may share endpoints. The caller owns certificate and model provenance.
    This module provides no astronomical evaluator or default motion assumptions.
    """
    if (
        not spans
        or len(spans) > 8
        or any(not isinstance(t, Fraction) for span in spans for t in span)
        or any(start >= end for start, end in spans)
        or spans[-1][1] - spans[0][0] > 52 * 3600
        or any(left[1] > right[0] for left, right in zip(spans, spans[1:], strict=False))
    ):
        return TransitionSearch((), "invalid_window")
    bounds = (elongation, moon, angular_sum)
    if (
        not source
        or not 1 <= evaluation_budget <= 512
        or any(
            not all(isinstance(value, Fraction) for value in (b.minimum, b.maximum, b.error))
            or not (0 < b.minimum <= b.maximum and 0 <= b.error < 45)
            for b in bounds
        )
    ):
        return TransitionSearch((), "uncertified_motion")
    cache: dict[Fraction, tuple[Fraction, Fraction, Fraction]] = {}

    def sample(instant: Fraction, index: int) -> Fraction:
        if instant not in cache:
            if len(cache) >= evaluation_budget:
                raise _Unavailable("evaluation_budget")
            try:
                value = evaluate(instant)
            except Exception as exc:
                raise _Unavailable("evaluation_failed") from exc
            if not isinstance(value, SolarLunarSample):
                raise _Unavailable("invalid_sample")
            if value.source != source:
                raise _Unavailable("source_changed")
            try:
                sun, lunar = _degrees(value.solar), _degrees(value.lunar)
            except ValueError as exc:
                raise _Unavailable("invalid_sample") from exc
            cache[instant] = ((lunar - sun) % 360, lunar % 360, (lunar + sun) % 360)
        return cache[instant][index]

    results = []
    try:
        for span in spans:
            events: list[Transition] = []
            for index, ((track, width), bound) in enumerate(zip(_TRACKS, bounds, strict=True)):

                def evaluate_track(instant: Fraction, index: int = index) -> Fraction:
                    return sample(instant, index)

                events.extend(_thresholds(track, width, span, evaluate_track, bound))
            ordered = tuple(sorted(events, key=lambda event: (event.utc_bracket, event.track)))
            uncertain_order = any(
                left.utc_bracket[1] >= right.utc_bracket[0]
                and not left.utc_bracket[0]
                == left.utc_bracket[1]
                == right.utc_bracket[0]
                == right.utc_bracket[1]
                for left, right in zip(ordered, ordered[1:], strict=False)
            )
            results.append(SpanTransitions(span, ordered, uncertain_order))
    except _Unavailable as exc:
        return TransitionSearch((), exc.reason)
    return TransitionSearch(tuple(results))
