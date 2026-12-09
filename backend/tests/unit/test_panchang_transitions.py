"""Synthetic analytical fixtures. None of these bounds apply to an ephemeris."""

from collections import Counter
from fractions import Fraction as F

import pytest

from app.calc.panchang_transitions import MotionBound, SolarLunarSample, search_transitions

SOURCE = "synthetic-linear"


def _linear(t):
    return SolarLunarSample(t, 360 + 2 * t, SOURCE)


def _search(spans, evaluate=_linear, *, error=F(0), budget=512):
    return search_transitions(
        tuple((F(a), F(b)) for a, b in spans),
        evaluate,
        source=SOURCE,
        elongation=MotionBound(F(1, 2), F(2), error),
        moon=MotionBound(F(1), F(3), error),
        angular_sum=MotionBound(F(2), F(4), error),
        evaluation_budget=budget,
    )


def test_wrap_multiple_thresholds_and_shared_elongation_events():
    calls = Counter()

    def evaluate(t):
        calls[t] += 1
        return _linear(t)

    result = _search(((-1, 12), (12, 19)), evaluate)
    assert result.unavailable is None
    assert set(calls.values()) == {1}
    before, after = result.spans
    elongation = [e for e in before.events if e.track == "elongation"]
    assert [(e.incoming, e.tithi_incoming) for e in elongation] == [(0, 0), (1, None)]
    assert all(
        e.utc_bracket[0] <= root <= e.utc_bracket[1]
        for e, root in zip(elongation, (0, 6), strict=True)
    )
    assert [e.incoming for e in after.events if e.track == "elongation"] == [2, 3]
    assert all(e.utc_bracket[1] - e.utc_bracket[0] <= F(1, 4) for e in before.events)
    assert [e.incoming for e in before.events if e.track == "moon"] == [0, 1]
    assert [e.incoming for e in before.events if e.track == "sum"] == [0, 1, 2]


def test_exact_half_open_edges_and_utc_midnight():
    midnight = 86_400
    result = _search(
        ((midnight - 6, midnight), (midnight, midnight + 6)), lambda t: _linear(t - midnight)
    )
    previous, current = result.spans
    assert not any(e.incoming == 0 for e in previous.events)
    assert [e.utc_bracket for e in current.events if e.incoming == 0] == [(F(midnight),) * 2] * 3
    assert not any(e.track == "elongation" and e.incoming == 1 for e in current.events)


def test_unwrapping_keeps_multiple_rotations_and_disjoint_windows():
    result = search_transitions(
        ((F(0), F(365)), (F(367), F(374))),
        _linear,
        source=SOURCE,
        elongation=MotionBound(F(1), F(1), F(0)),
        moon=MotionBound(F(2), F(2), F(0)),
        angular_sum=MotionBound(F(3), F(3), F(0)),
    )
    assert result.unavailable is None
    first, second = result.spans
    assert len([e for e in first.events if e.track == "elongation"]) == 61
    assert [e.incoming for e in second.events if e.track == "elongation"] == [2]


def test_angular_error_is_not_snapped_or_given_certain_day_ownership():
    result = _search(((0, 11), (11, 12), (12, 13)), error=F(1, 2))
    first, _, last = result.spans
    elongation = [event for event in first.events if event.track == "elongation"]
    assert [e.status for e in elongation] == ["boundary_uncertain", "angular_uncertain"]
    assert elongation[0].utc_bracket[0] == 0
    assert elongation[1].utc_bracket[0] <= F(11, 2) < F(13, 2) <= elongation[1].utc_bracket[1]
    assert any(e.status == "boundary_uncertain" and e.incoming == 2 for e in last.events)


def test_exclusive_end_cannot_own_a_threshold_at_its_upper_error_limit():
    result = _search(((1, F(11, 2)),), error=F(1, 2))
    assert result.unavailable is None
    assert not any(event.track == "elongation" for event in result.spans[0].events)


@pytest.mark.parametrize(
    ("evaluate", "reason"),
    [
        (lambda t: SolarLunarSample(t, float("nan"), SOURCE), "invalid_sample"),
        (lambda t: SolarLunarSample(t, t, SOURCE), "inconsistent_motion"),
        (lambda t: SolarLunarSample(t, -t, SOURCE), "inconsistent_motion"),
        (lambda t: SolarLunarSample(t, 2 * t, SOURCE if t == 0 else "fallback"), "source_changed"),
    ],
)
def test_failed_samples_never_return_partial_coverage(evaluate, reason):
    result = _search(((0, 20),), evaluate)
    assert result.unavailable == reason and result.spans == ()


def test_invalid_brackets_bounds_and_budget():
    assert _search(((2, 2),)).unavailable == "invalid_window"
    assert _search(((0, 52 * 3600 + 1),)).unavailable == "invalid_window"
    assert _search(((0, 20),), budget=2).unavailable == "evaluation_budget"
    good = MotionBound(F(1), F(3), F(0))
    invalid = search_transitions(
        ((F(0), F(5)),),
        _linear,
        source=SOURCE,
        elongation=MotionBound(F(0), F(2), F(0)),
        moon=good,
        angular_sum=good,
    )
    assert invalid.unavailable == "uncertified_motion"
