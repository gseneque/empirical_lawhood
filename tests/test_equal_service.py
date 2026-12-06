# SPDX-License-Identifier: MPL-2.0
"""Independent accounting examples and causal scope boundaries."""
from dataclasses import replace
from decimal import Decimal as D
import pytest

from empirical_lawhood.methods.equal_service.extension import (
    Acquisition, COMPARISON, ComparisonConfig, Delivery, METRICS, MeasuredCost,
    MetricBound, PairedCase, PolicyRequest, Service, compare,
)
from empirical_lawhood.science.identity.provenance import ObjectIdentity


def ref(name):
    from hashlib import sha256
    return ObjectIdentity(name, "empirical-lawhood/test/observed-source", "1.0.0", sha256(name.encode()).hexdigest())


def fixture():
    service = Service("service.joint", "receiver.joint", ("i95m.met1", "i95m.val1", "wt.met1", "wt.val1"),
        ("source.common",), ("log-s", "log-t"), (D(".068"), D(".320")), D(".95"), D(1), "stop.joint", "QUANTITATIVE_FORECAST")
    delivery = tuple(Delivery(p, ref("assessment." + p), True, (D(".01"), D(".1")), D(1), D(".95"), "DELIVERED", overhead=Acquisition("overhead." + p, "overhead-result." + p, 20, ref("overhead-cost." + p), tuple(MeasuredCost(m, D(0)) for m in METRICS), "RETURNED"))
                     for p in ("policy.el", "policy.reference"))
    cases = (PairedCase("case.first", "root.one", 1, 0, service, delivery),)
    acq = tuple(Acquisition(a, "result." + a, 10, ref("cost." + a),
        tuple(MeasuredCost(m, D(value)) for m in METRICS), "RETURNED") for a, value in (("acq.common", 2), ("acq.extra", 3)))
    requests = (PolicyRequest("request.el", "case.first", "policy.el", 1, (), ("acq.common",), (), None, ref("issue.el")),
                PolicyRequest("request.reference", "case.first", "policy.reference", 1, (), ("acq.common", "acq.extra"), (), None, ref("issue.reference")))
    return ComparisonConfig("comparison.test", "clock.ordered-events", ("policy.el", "policy.reference"), (), cases,
        acq, requests, tuple(MetricBound(m, None) for m in METRICS), evidence_scope="EXPOSED_TEST_FIXTURE")


@pytest.mark.numerical(oracle="one shared $2 purchase plus a $3 reference-only purchase")
def test_actual_bill_and_each_standalone_policy():
    result = COMPARISON(fixture())["result"]
    row = next(r for r in result.metrics if r.metric == "BILLED_USD" and r.use_index == 0)
    assert row.policy_costs == (D(2), D(5))
    assert row.actual_cost == D(5)
    assert row.mean_second_minus_first == D(3)
    assert row.percent_of_second == D(60)
    assert row.interval is None
    assert row.disposition == "DESCRIPTIVE_ONLY"


def test_future_or_other_policy_result_is_not_visible():
    config = fixture()
    bad = replace(config.requests[0], available_result_ids=("result.acq.extra",))
    with pytest.raises(ValueError, match="future, unrequested"):
        compare(replace(config, requests=(bad, config.requests[1])))


def test_unpriced_cost_is_not_zero():
    config = fixture()
    acq = replace(config.acquisitions[0], costs=tuple(MeasuredCost(m, None) for m in METRICS))
    row = compare(replace(config, acquisitions=(acq, config.acquisitions[1]))).metrics[0]
    assert row.actual_cost is None
    assert row.mean_second_minus_first is None
    assert row.disposition == "UNPRICED"


def test_capped_policy_keeps_spend_and_censors_completion():
    config = fixture()
    old = config.cases[0]
    case = replace(old, deliveries=(replace(old.deliveries[0], disposition="CAPPED"), old.deliveries[1]))
    row = compare(replace(config, cases=(case,))).metrics[0]
    assert row.policy_costs == (D(2), D(5))
    assert row.mean_second_minus_first is None
    assert row.disposition == "UNMATCHED_OR_CENSORED"


@pytest.mark.numerical(oracle="a second service reuses the original $2 observation without buying it again")
def test_second_use_preserves_dependence_and_zero_incremental_purchase():
    config = fixture()
    second = replace(config.cases[0], case_id="case.second", use_index=2, selected_at_index=11,
                     deliveries=tuple(replace(d, reused_acquisition_ids=("acq.common",),
                         overhead=replace(d.overhead, source=ref("second-overhead." + d.policy_id)))
                         for d in config.cases[0].deliveries))
    result = compare(replace(config, cases=(*config.cases, second)))
    row = next(r for r in result.metrics if r.metric == "BILLED_USD" and r.use_index == 0)
    assert row.independent_roots == 1
    assert row.assigned_cases == 2
    assert row.policy_costs == (D(2), D(5))
    later = next(r for r in result.metrics if r.metric == "BILLED_USD" and r.use_index == 2)
    assert later.policy_costs == (D(0), D(0))
    assert later.percent_of_second is None
    assert result.repeated_use_observed


def test_incomplete_service_precision_prevents_saving_claim():
    config = fixture()
    old = config.cases[0]
    case = replace(old, deliveries=(replace(old.deliveries[0], half_widths=(D(".2"), D(".1"))), old.deliveries[1]))
    assert compare(replace(config, cases=(case,))).unmatched_case_ids == ("case.first",)


def test_cost_ceiling_is_a_real_interval_assumption():
    config = replace(fixture(), metric_bounds=tuple(MetricBound(m, D(4)) for m in METRICS))
    with pytest.raises(ValueError, match="predeclared bounded-cost"):
        compare(config)


def test_no_renamed_duplicate_physical_cost():
    config = fixture()
    with pytest.raises(ValueError, match="actual cost source"):
        replace(config, acquisitions=(config.acquisitions[0], replace(config.acquisitions[1], source=config.acquisitions[0].source)))


def test_unmeasured_overhead_keeps_total_unknown():
    config = fixture()
    case = config.cases[0]
    case = replace(case, deliveries=(replace(case.deliveries[0], overhead=None), case.deliveries[1]))
    row = compare(replace(config, cases=(case,))).metrics[0]
    assert row.policy_costs[0] is None
    assert row.disposition == "UNPRICED"


def second_case(config, *, root="root.one", reuse_by_policy=None):
    reuse = reuse_by_policy or {p: ("acq.common",) for p in config.policy_ids}
    first = config.cases[0]
    return replace(first, case_id="case.second", independent_root_id=root,
                   use_index=2, selected_at_index=11,
                   deliveries=tuple(replace(d, reused_acquisition_ids=reuse[d.policy_id],
                       overhead=replace(d.overhead, source=ref("later-overhead." + d.policy_id)))
                       for d in first.deliveries))


def test_other_policy_private_acquisition_cannot_be_reused():
    config = fixture()
    later = second_case(config, reuse_by_policy={
        "policy.el": ("acq.extra",), "policy.reference": ("acq.extra",)})
    with pytest.raises(ValueError, match="same policy"):
        compare(replace(config, cases=(*config.cases, later)))


def test_actual_reuse_cannot_create_an_independent_root():
    config = fixture()
    later = second_case(config, root="root.false-independent")
    with pytest.raises(ValueError, match="original independent root"):
        compare(replace(config, cases=(*config.cases, later)))


def test_reuse_can_differ_between_policies_without_sharing_private_results():
    config = fixture()
    later = second_case(config, reuse_by_policy={
        "policy.el": ("acq.common",), "policy.reference": ("acq.extra",)})
    result = compare(replace(config, cases=(*config.cases, later)))
    assert result.repeated_use_observed
    row = next(v for v in result.metrics if v.metric == "BILLED_USD" and v.use_index == 2)
    assert row.policy_costs == (D(0), D(0))
    assert row.independent_roots == 1


@pytest.mark.numerical(oracle="Exact decimal cancellation of a common 64-digit e64 charge leaves a 1e-64 difference")
def test_tiny_saving_survives_a_wide_scale_shared_charge():
    config = fixture()
    huge, tiny = D("9" * 64 + "e64"), D("1e-64")
    acquisitions = tuple(replace(a, costs=tuple(MeasuredCost(m, v) for m in METRICS))
                         for a, v in zip(config.acquisitions, (huge, tiny), strict=True))
    result = compare(replace(config, acquisitions=acquisitions))
    row = next(v for v in result.metrics if v.metric == "BILLED_USD" and v.use_index == 0)
    assert row.mean_second_minus_first == tiny
    assert row.policy_costs[1].compare(row.policy_costs[0]) == D(1)
    assert row.percent_of_second > 0
    assert result.canonical_bytes()
