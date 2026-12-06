# SPDX-License-Identifier: MPL-2.0
"""Independent finite-pulse, conditioning, cutoff and exact-custody controls."""

import json
from pathlib import Path

import numpy as np
import pytest
from scipy.stats import chi2

from empirical_lawhood.domains.circuits.thermal_rc.response import experiment as model
from empirical_lawhood.domains.circuits.thermal_rc.response.assessment import evaluate
from empirical_lawhood.domains.circuits.thermal_rc.response.extension import Specification
from empirical_lawhood.domains.circuits.thermal_rc.response.lifecycle import acquire
from empirical_lawhood.methods.linear_gaussian_response import (
    gaussian_rms_interval, stationary_sum_filter,
)
from empirical_lawhood.methods.path_likelihood.records import PathDesign, numerical_json, operations, required_parents


@pytest.fixture
def options():
    root = Path(__file__).resolve().parents[1]
    return json.loads((root / "programmes/foundations/measurement-and-response/workflows/thermal-rc/response-smoke.json").read_text())["parameters"]


@pytest.mark.numerical(oracle="Closed-form two-observation Gaussian Schur complement and scalar conditional variance")
def test_exact_loss_and_dense_filter_against_scalar_conditioning(options):
    assert model.analytic_history_loss(options) == pytest.approx(0.030547203203003193, abs=1e-16)
    for i in range(4):
        rates = model.condition(i, options)[0]
        for history in ([0.4, -1.2], [2.0, 0.5], [0.0, 0.0]):
            dense, covariance = model.posterior(np.array(history), rates, 0.25)
            filtered, p = stationary_sum_filter(history, rates, [0.25])
            scalar, variance = model.independent_posterior(history, rates, 0.25)
            np.testing.assert_allclose(dense, scalar, atol=1e-14)
            np.testing.assert_allclose(filtered, scalar, atol=1e-14)
            np.testing.assert_allclose(covariance, variance * np.array([[1, -1], [-1, 1]]), atol=1e-14)
            np.testing.assert_allclose(p, covariance, atol=1e-14)
    assert [model.analytic_history_loss(options, i) for i in (1, 2, 3)] == [0.0, 0.0, 0.0]


@pytest.mark.numerical(oracle="Piecewise constant OU integrating factor before and after the conductance pulse")
def test_finite_pulse_and_later_horizon_have_correct_decay(options):
    changed = dict(options, horizon="0.75")
    assert model.analytic_history_loss(changed) == pytest.approx(
        np.exp(-0.5) * model.analytic_history_loss(options))
    _, _, treated, _ = model.condition(0, options)
    assert treated[0] == pytest.approx(np.exp(-0.5))
    # This finite response differs from the derivative approximation at a unit pulse.
    assert treated[0] - np.exp(-0.25) != pytest.approx(-0.25 * np.exp(-0.25))


def test_posterior_future_audit_does_not_hold_the_original_hidden_state(options):
    private = model.prefix(471, options)
    modified = {"path": private["path"].copy()}
    modified["path"][:, -1, 1] += 0.75
    modified["path"][:, -1, 2] -= 0.75
    original = model.reference(471, private, options)
    other = model.reference(471, modified, options)
    for key in ("conditional_reference", "present_reference", "audit_standardized_sums", "conditional_arm_parameters"):
        np.testing.assert_allclose(original[key], other[key], rtol=0, atol=2e-14)
    assert original["oracle_diagnostic"][0] != other["oracle_diagnostic"][0]


def test_observable_path_excludes_latent_allocations_and_future_arrays(options):
    private = model.prefix(83, options)
    observed = model.observe(private, options)
    assert set(observed) == {"history", "driven"}
    assert observed["history"].shape == (4, 2)
    assert observed["driven"].shape == (4, 17)
    predicted = model.predict(observed, options)
    assert set(predicted) == {"forecasts", "filter_mean", "filter_covariance"}
    assert predicted["forecasts"].shape == (4, 4)
    ratios = model.reversal(private, options)
    np.testing.assert_allclose(ratios[:, 0], ratios[:, 1], rtol=0, atol=1e-12)
    np.testing.assert_allclose(ratios[:, 0], ratios[:, 2], rtol=0, atol=1e-12)
    assert np.max(np.abs(ratios[:, 3])) < 1e-12


def test_root_purpose_streams_and_all_scientific_arrays_are_shard_invariant(options):
    full = acquire("develop", options, 100, 5, {}, None)[1]
    parts = [acquire("develop", options, start, n, {}, None)[1] for start, n in ((100, 2), (102, 3))]
    for key, values in full.items():
        np.testing.assert_array_equal(values, np.concatenate([p[key] for p in parts]))
    changed = acquire("develop", options, 101, 5, {}, None)[1]
    assert not np.array_equal(full["forecasts"], changed["forecasts"])


def test_original_issue_graph_requires_prediction_before_futures(options):
    spec = Specification(PathDesign(Specification.FAMILY, 11, 8, 16, 8, numerical_json(options)))
    configs = operations(spec)
    for config in configs:
        parents = required_parents(config, configs)
        if config.phase == "predict":
            assert {p.phase for p in parents} == {"freeze", "observe"}
        if config.phase == "evaluate":
            assert {p.phase for p in parents} == {"prefix", "predict"}
    assert not Specification.FITTED_FORECAST
    assert "splits" not in spec.design.parameters


def test_reduction_common_target_exact_interval_and_complete_denominator(options):
    block = acquire("develop", options, 100, 8, {}, None)
    result = evaluate(options, [block], None)
    assert result["assigned"] == result["evaluable"] == 8
    assert result["numerical_checks"]["pass"]
    assert result["conditions"]["conductance"]["candidate_rms_against_common_history_target"]["present"] > 0
    assert result["conditions"]["conductance"]["present_calibration_to_own_target_max"] == 0
    assert result["history_loss"]["degrees_of_freedom"] == 8
    json.loads(numerical_json(result))
    with pytest.raises(ValueError, match="repeats"):
        evaluate(options, [block, block], None)


def test_loss_interval_uses_known_zero_mean_not_fitted_mean():
    errors = np.array([1., 2., 3., 4.])
    result = gaussian_rms_interval(errors, alpha=0.025)
    assert result["lower"] == pytest.approx(np.sqrt(30 / chi2.ppf(0.9875, 4)))
    assert result["upper"] == pytest.approx(np.sqrt(30 / chi2.ppf(0.0125, 4)))
    assert gaussian_rms_interval(np.zeros(4), alpha=0.025)["upper"] == 0.0


@pytest.mark.parametrize("field,value", [
    ("hidden_rate", "1"), ("pulse_rate", "0"), ("pulse_rate", "NaN"),
    ("horizon", "0.1"), ("history_lag", "0"), ("history_lag", "0.5"),
    ("loss_alpha", "0.05"), ("future_draws", True), ("future_draws", 1),
])
def test_invalid_design_refuses_before_acquisition(options, field, value):
    with pytest.raises(ValueError):
        Specification.validate_parameters(dict(options, **{field: value}))


def test_causal_issue_uses_frozen_definition_and_original_parents(options):
    dev = acquire("develop", options, 1, 8, {}, None)
    freeze = evaluate(options, [dev], None)
    prefix = acquire("prefix", options, 9, 2, {}, freeze)[1]
    observed = acquire("observe", options, 9, 2, {"prefix": prefix}, None)[1]
    predicted = acquire("predict", options, 9, 2, {"observe": observed}, freeze)[1]
    future = acquire("evaluate", options, 9, 2, {"prefix": prefix, "predict": predicted}, None)
    result = evaluate(options, [future], freeze)
    assert result["numerical_checks"]["pass"]
    with pytest.raises(ValueError, match="frozen"):
        acquire("predict", dict(options, pulse_rate="3"), 9, 2, {"observe": observed}, freeze)


@pytest.mark.numerical(oracle="Independent quadrature of the driven OU integrating factor")
def test_physical_reverse_uses_the_new_prefix_endpoint_law():
    from empirical_lawhood.domains.circuits.thermal_rc.physics import means, independent_mean

    for reverse in (False, True):
        for time in np.linspace(0, 1, 17):
            assert means(-1.0, time, reverse=reverse, driven=True) == pytest.approx(
                independent_mean(-1.0, time, reverse=reverse, driven=True), abs=2e-15)
