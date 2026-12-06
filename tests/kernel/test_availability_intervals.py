# SPDX-License-Identifier: MPL-2.0
"""RIG-02 causal admission: uncertain delivery is never an exact past input."""

from dataclasses import replace
from decimal import Decimal as D

import pytest

from empirical_lawhood.science.evidence.evidence import OutcomeAccess
from empirical_lawhood.science.models.time import (
    CausalPhase, ClockCoordinate, ClockLabelSemantics, ClockSpec,
    CoordinateOrigin, HoldSemantics, InformationCutoff, IntervalCutoffStatus,
    SamplingSemantics, assess_availability_interval,
)


CLOCK = ClockSpec(
    "clock.arrival.generation-1", "Actor channel arrival", "s", "process-boot-1",
    SamplingSemantics.EVENT_DRIVEN, HoldSemantics.NONE, ClockLabelSemantics.EVENT,
)
CUTOFF = InformationCutoff("decision.1", CLOCK.clock_id, CausalPhase.PRE_ACTION, D(10))


def coordinate(value):
    return ClockCoordinate(CLOCK.clock_id, D(value), "s", CLOCK.coordinate_frame,
                           CoordinateOrigin.ABSOLUTE)


def assess(lower, upper, *, cutoff=CUTOFF, **changes):
    kwargs = dict(
        earliest=None if lower is None else coordinate(lower),
        latest=None if upper is None else coordinate(upper),
        clock=CLOCK, phase=CausalPhase.PRE_ACTION,
        outcome_access=OutcomeAccess.OUTCOME_BLIND,
    )
    kwargs.update(changes)
    return assess_availability_interval(cutoff, **kwargs)


@pytest.mark.parametrize(("lower", "upper", "expected"), [
    (9, 9, "ADMITTED"), (9, 10, "ADMITTED"), (10, 10, "ADMITTED"),
    (9, 11, "UNRESOLVED"), (10, 11, "UNRESOLVED"),
    (11, 12, "AFTER_CUTOFF"), (None, None, "UNRESOLVED"),
])
def test_inclusive_cutoff_uses_upper_bound(lower, upper, expected):
    assert assess(lower, upper) is IntervalCutoffStatus(expected)


@pytest.mark.parametrize(("lower", "upper", "expected"), [
    (9, 9, "ADMITTED"), (9, 10, "UNRESOLVED"),
    (10, 10, "AFTER_CUTOFF"), (10, 11, "AFTER_CUTOFF"),
])
def test_exclusive_cutoff_does_not_admit_a_tie(lower, upper, expected):
    assert assess(lower, upper, cutoff=replace(CUTOFF, includes_coordinate=False)) is IntervalCutoffStatus(expected)


def test_preparation_label_cannot_make_future_delivery_available():
    assert assess(11, 12, phase=CausalPhase.PREPARATION) is IntervalCutoffStatus.AFTER_CUTOFF
    assert assess(9, 9, phase=CausalPhase.ACTION_APPLIED) is IntervalCutoffStatus.INELIGIBLE
    assert assess(9, 9, outcome_access=OutcomeAccess.PRIVILEGED_TRUTH) is IntervalCutoffStatus.INELIGIBLE
    assert assess(None, None, outcome_access=OutcomeAccess.EVALUATION_SEALED) is IntervalCutoffStatus.INELIGIBLE


@pytest.mark.parametrize("changes", [
    {"time_unit": "ms"}, {"coordinate_frame": "another-process"},
    {"clock_id": "clock.arrival.generation-2"},
])
def test_incompatible_units_origin_frame_and_generation_refuse(changes):
    with pytest.raises(ValueError, match="clock semantics"):
        assess(9, 9, latest=replace(coordinate(9), **changes))


def test_mixed_origins_reversed_partial_unknown_and_wrong_cutoff_refuse():
    with pytest.raises(ValueError, match="origins"):
        assess(9, 9, latest=replace(coordinate(9), origin=CoordinateOrigin.EPISODE_RELATIVE))
    with pytest.raises(ValueError, match="reversed"):
        assess(10, 9)
    with pytest.raises(ValueError, match="both endpoints"):
        assess(9, None)
    with pytest.raises(ValueError, match="selected clock"):
        assess(9, 9, cutoff=replace(CUTOFF, clock_id="clock.other"))
    assert assess(9, 9, cutoff=replace(CUTOFF, coordinate=None)) is IntervalCutoffStatus.UNRESOLVED


def test_expiry_uses_same_conservative_boundary_without_midpoint_rounding():
    # This interval's midpoint precedes expiry, but its upper end does not.
    assert assess("9.00000000000000000001", "10.00000000000000000001") is IntervalCutoffStatus.UNRESOLVED
    assert assess("9.99999999999999999999", "10") is IntervalCutoffStatus.ADMITTED


def test_later_arrival_correction_does_not_change_a_frozen_cutoff():
    prior = assess(11, 11)
    assert prior is IntervalCutoffStatus.AFTER_CUTOFF
    later_cutoff = replace(CUTOFF, cutoff_id="decision.2", coordinate=D(12))
    assert assess(11, 11, cutoff=later_cutoff) is IntervalCutoffStatus.ADMITTED
    assert assess(11, 11) is prior


def test_clock_projection_preserves_bounds_and_out_of_domain_unknown():
    from tests.kernel.test_time_validation import _coordinate, _transport
    projection = _transport().project(_coordinate())
    lower, upper = projection.bounds()
    assert (lower.coordinate, upper.coordinate) == (D("10.99"), D("11.01"))
    assert lower.time_unit == upper.time_unit == "s"
    assert _transport().project(replace(_coordinate(), coordinate=D(11))).bounds() == (None, None)
