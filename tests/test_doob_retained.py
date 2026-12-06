# SPDX-License-Identifier: MPL-2.0
"""Independent analytic controls for source boundaries, finite effects and equal service."""

from dataclasses import replace
from decimal import Decimal
from hashlib import sha256
import json
from pathlib import Path

import numpy as np
import pytest

from empirical_lawhood.adapters.physical.rubisco_kinetics.retained_assays import (
    potato_service,
)
from empirical_lawhood.adapters.physical.rubisco_kinetics.retained_selection import (
    RetainedSelection,
)
from empirical_lawhood.adapters.physical.rubisco_kinetics.retained_structures import (
    _phosphate_fragments,
)
from empirical_lawhood.adapters.physical.rubisco_kinetics.workload_costs import _val1
from empirical_lawhood.api.doob_studies import (
    _encoded,
    _parents,
    cold_read,
    SELECTION_SHA256,
)
from empirical_lawhood.domains.rubisco.rubisco_prediction.kinetic_join.transient_response.extension import (
    TRANSIENT,
    TransientSelection,
    synthetic_supply,
)
from empirical_lawhood.domains.rubisco.rubisco_response.retained_views import (
    AvailableField,
    formation_coordinate,
    paired_endpoint,
    projected_force,
    retained_view,
    static_force_block,
    timed_marks,
)
from empirical_lawhood.methods.doob_response.allocation import (
    finite_frame,
    tape_components,
)
from empirical_lawhood.methods.doob_response.assessment import (
    contrast_decision,
    fit_control_variate,
    least_cost_policy,
    preparation_loss,
    response_components,
    signed_error_chain,
)
from empirical_lawhood.methods.doob_response.native_marked import (
    direct_history,
    risk_record,
)
from empirical_lawhood.methods.doob_response.geometry import assess_retained_description


def test_historical_billing_uses_provider_totals_and_preserves_scalar_amounts():
    receipt = {
        "provider_pod_USD": {"totalAmount": "3.75", "gpuAmount": "3.50"},
        "provider_existing_volume_USD": {"totalAmount": "0.25", "standardAmount": "0.25"},
        "gross_period_USD": "4.00",
        "pod_incremental_USD": "3.75",
        "exclusive_GPU_stage_wall_s": dict.fromkeys((
            "direct_cold_primary_target", "original_keto_water_preparation_and_dynamics",
            "reciprocal_water_preparation_and_dynamics", "distant_charge_direct_audit",
        ), 0),
        "matched_receiver_comparisons": dict.fromkeys((
            "fixed_host_signed_field_blocks", "completed_field_audit_s",
            "additional_CPU_screen_wall_s", "prospectively_omitted_references",
        ), 0),
    }
    def amounts():
        return {k: v for k, field, v in _val1(json.dumps(receipt)) if field == "billed_amount"}

    expected = dict(provider_pod_USD=3.75, provider_existing_volume_USD=0.25,
                    gross_period_USD=4.0, pod_incremental_USD=3.75)
    assert amounts() == expected
    receipt.update(provider_pod_USD="3.75", provider_existing_volume_USD=0.25)
    assert amounts() == expected
    receipt["provider_pod_USD"] = {"gpuAmount": 3.5}
    with pytest.raises(KeyError, match="totalAmount"):
        amounts()


@pytest.mark.numerical(
    oracle="closed quadratic energy/force derivatives and independent finite-law error telescope"
)
def test_force_projection_and_changed_law():
    A = np.array([[3.0, 1.0, 0.0], [1.0, 4.0, -2.0], [0.0, -2.0, 5.0]])
    b = np.array([1.0, -2.0, 3.0])
    for h in (0.125, 0.0625):
        slope, curvature, force = static_force_block(
            lambda x: b @ x + x @ A @ x / 2, lambda x: b + A @ x, np.zeros(3), h
        )
        np.testing.assert_array_equal(slope, b)
        np.testing.assert_array_equal(curvature, A)
        np.testing.assert_array_equal(force, -A)
    error = assess_retained_description(
        [[1.0], [1.0]], [[1.0], [0.0]], [[1.0], [0.0]], [1.0, 1.0], ("J",), ("a",)
    )
    assert (
        error.projected_covariance.item() == 0 and error.residual_covariance.item() == 1
    )
    # Independent physical reference, same-law projection, changed-law reduction.
    np.testing.assert_array_equal(
        signed_error_chain([2.0, 1.0, 1.0, -0.5], logarithmic=False), [1.0, 0.0, 1.5]
    )
    assert np.isclose(
        signed_error_chain([3.0, 2.1, 2.0, 1.0], logarithmic=True).sum(), np.log(3.0)
    )
    x = np.array([[2.0, 0.0, 0.0], [0.0, 0.0, 0.0], [0.0, 1.0, 0.0]])
    phi, u = formation_coordinate(x, 0, 1, 2)
    assert phi == 1 and projected_force(2 * u, u) == pytest.approx(-2)
    groups = preparation_loss(
        [[0.0], [2.0]], [0.5, 0.5], ["one", "one"], {"one": [0.5]}
    )
    assert (
        groups["projection_loss"].item() == 1
        and groups["estimator_loss"].item() == 0.25
    )
    assert (
        groups["second_moment"].item() == 1.25
        and groups["centered_covariance"].item() == 1
    )
    *parts, total = response_components(
        [[0.0], [2.0]], [[-1.0], [1.0]], [0.5, 0.5], [[3.0]], [[4.0]]
    )
    assert total.item() == 8 and [p.item() for p in parts] == [1.0, 3.0, 4.0]


@pytest.mark.numerical(
    oracle="enumerated four-tape conditional contrast and known-mean paired linear control"
)
def test_tape_components_references_and_costs():
    c = fit_control_variate(
        (1, 2, 3),
        [5.0, 7.0, 9.0],
        [0.0, 1.0, 2.0],
        reference_mean=1.0,
        reference_variance_of_mean=0.04,
        setup_cost=2.0,
    )
    result = c.evaluate((4, 5, 6), [5.0, 7.0, 9.0], [0.0, 1.0, 2.0])
    assert result["variance_of_mean"] == pytest.approx(0.16) and result[
        "direct_variance_of_mean"
    ] == pytest.approx(4 / 3)
    assert result["setup_cost"] == 2 and result["estimate"] == 7
    t = tape_components([[0, 1, 2, 3], [2, 3, 4, 5], [4, 5, 6, 7]])
    assert t["within"] == pytest.approx(5 / 3) and t["between"] == pytest.approx(
        4 - 5 / 12
    )
    assert not tape_components([[1, -1], [1, -1]])["population_allocation_identified"]
    frame = finite_frame([1, 2, 3, 4], [1, 2, 3, 4], 2)
    assert frame["design_variance"] == pytest.approx([5 / 12, 0])
    assert contrast_decision({"a": (-0.1, 0.1), "b": None}, {"a": 0.05, "b": 0}) == {
        "a": "UNRESOLVED",
        "b": "UNEVALUABLE",
    }
    costs = dict.fromkeys(
        (
            "setup",
            "acquisition",
            "fit",
            "validation",
            "online",
            "audit",
            "storage",
            "recovery",
            "fallback",
        ),
        1.0,
    )
    paid = {
        "costs": costs,
        "assigned_ids": [1, 2],
        "price_unit": "cpu_seconds",
        "intervals": {"gain": (-0.01, 0.01)},
        "matched_service": True,
        "independently_delivered_uses": 2,
    }
    policies = {
        "direct": paid,
        "fewer": dict(paid, costs=dict(costs, online=0.0)),
        "unverified": dict(paid, independently_delivered_uses=1),
    }
    choice = least_cost_policy(
        policies, {"gain": 0.01}, assigned_ids=[1, 2], price_unit="cpu_seconds", uses=2
    )
    assert (
        choice["cheapest"] == ["fewer"]
        and choice["policies"]["unverified"]["cost"] is None
    )


def test_retained_cold_join_clock_hysteresis_and_exposed_service():
    selection = RetainedSelection(Path(__file__).parents[1])
    key = "pdb.1aa1"
    row = selection.operands[key]
    fields = {
        k: AvailableField(1.0, t, row.identity)
        for k, t in (("phi", None), ("velocity", 2.0), ("dwell", 3.0))
    }
    view, missing = retained_view(
        4,
        fields,
        cutoff=2,
        admission=selection.ledger,
        purpose="source-structure",
        timed=True,
    )
    assert (
        view == {} and missing["phi"] == missing["velocity"] == "MISSING_PHYSICAL_CLOCK"
    )
    timed = selection.operands["native.ftr01"]
    fields = {k: replace(v, parent=timed.identity) for k, v in fields.items()}
    view, missing = retained_view(
        4,
        fields,
        cutoff=2,
        admission=selection.ledger,
        purpose="numerical-reference",
        timed=True,
    )
    assert view == {"velocity": 1.0} and missing["dwell"] == "UNAVAILABLE_AT_ISSUE"
    with pytest.raises(PermissionError):
        retained_view(
            5,
            fields,
            cutoff=2,
            admission=selection.ledger,
            purpose="source-structure",
            timed=True,
        )
    marks = timed_marks(
        [0, 1, 2, 3, 4, 5],
        [0, 2, 2, 0, None, 2],
        enter=1.5,
        exit=0.5,
        dwell=1,
        refractory=1,
        resolution=1,
    )
    assert (
        marks["confirmed"] == [{"crossing": 1.0, "available": 2.0}]
        and marks["right_censored_candidate"] == 5.0
    )
    # Independent test deposit with just one phosphate and a single C-O fragment.
    fragments = _phosphate_fragments(
        ["P", "O", "C"], np.array([[0.0, 0.0, 0.0], [1.6, 0.0, 0.0], [2.9, 0.0, 0.0]])
    )
    assert fragments[0]["carbon_count"] == 1
    values = {
        "wt_turnover": 1.0,
        "mutant_turnover": 1.1,
        "wt_specificity": 2.0,
        "mutant_specificity": 2.0,
    }
    data = {
        "unit": "construct",
        "context": "synthetic",
        "values": values,
        "missing": [],
        "compatible": True,
    }
    assert paired_endpoint(data)["joint"]
    assert paired_endpoint(dict(data, compatible=False))["joint"] is None
    assert (
        paired_endpoint(dict(data, values=dict(values, mutant_turnover=None)))[
            "signed_log"
        ]
        is None
    )
    packet = {
        "schema": "empirical-lawhood/doob-study-1",
        "selection_sha256": SELECTION_SHA256,
        "operation": "structures",
        "parents": _parents("structures", selection, "prepare"),
        "result": {},
        "payload_sha256": sha256(_encoded({})).hexdigest(),
    }
    raw = _encoded(packet)
    assert (
        cold_read(raw, sha256(raw).hexdigest(), selection)["operation"] == "structures"
    )
    packet["parents"]["fit"] = selection.operands["cost.val1"].identity.to_document()
    raw = _encoded(packet)
    with pytest.raises(PermissionError):
        cold_read(raw, sha256(raw).hexdigest(), selection)

    def pair(m):
        return {"mutant": m, "parent": "10", "mutant_SD": "0.1", "parent_SD": "0.1"}

    read = potato_service(
        {
            "one": {
                "study": "potato",
                "turnover": pair("11"),
                "specificity": pair("8"),
            },
            "two": {
                "study": "potato",
                "turnover": pair("12"),
                "specificity": pair("10"),
            },
        }
    )
    assert (
        read["specificity_first_reads"] == 3
        and read["quantitative_reads_both_policies"] == 4
    )


@pytest.mark.numerical(
    oracle="complete available/unknown typed scenario ledger and original exact steady fluxes"
)
def test_one_typed_kinetic_point_and_incompatible_inputs():
    supply = synthetic_supply()
    config = TransientSelection("mixed", (Decimal(".075"),), ("point",))
    result = json.loads(TRANSIENT(config, {"supply": supply})["result"].result_json)
    assert all(len(row["arms"]) == 2 for row in result["scenarios"])
    states = {arm["status"]: arm for r in result["scenarios"] for arm in r["arms"]}
    assert states["UNKNOWN"]["points"] == [] and states["AVAILABLE"]["points"]
    assert (
        states["AVAILABLE"]["stationary_limit"][0]["result"]["finite_time_checks"][-1][
            "clock_s"
        ]
        == 10000.0
    )
    with pytest.raises(PermissionError):
        TRANSIENT(config, {"supply": synthetic_supply("zero-carbon")})


@pytest.mark.numerical(
    oracle="right-censored marked intervals on a disjoint fabricated four-site process"
)
def test_native_direct_reads_only_training_labels_and_evaluation_oracle():
    with pytest.raises(ValueError, match="observation model"):
        risk_record([1.1, 1.11], [0, 2], resolution=0.02)
    with pytest.raises(ValueError, match="observation model"):
        risk_record([], [], complete_detection=False)
    c, t = risk_record([0.2, 1.125, 1.75], [1, 0, 2])
    assert c.sum() == 2 and t.sum() == 1

    def batch(start, split):
        return {
            "split": np.full(12, split),
            "evaluable_root": np.arange(start, start + 12),
            "count": np.ones(12, dtype=int),
            "times": np.full((12, 1), 1.25),
            "marks": np.arange(12)[:, None] % 4,
            "late_count": np.arange(12) % 2,
            "intensity": np.ones((12, 4, 4)),
            "consequence": np.ones((12, 4, 4)),
            "all_sites_error": np.zeros(12),
        }

    dev = batch(0, 1)
    for name in ("intensity", "consequence", "all_sites_error"):
        dev.pop(name)
    eval_ = batch(12, 4)
    out = direct_history([dev], [eval_])
    assert len(out["train_root_ids"]) == 12 and out["all_sites_null_max"] == 0
    with pytest.raises(ValueError, match="shares"):
        direct_history([dev], [dict(eval_, evaluable_root=dev["evaluable_root"])])
