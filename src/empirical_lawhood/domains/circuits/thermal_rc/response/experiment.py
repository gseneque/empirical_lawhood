# SPDX-License-Identifier: MPL-2.0
"""Thermal intervention, permitted observation and independently sampled futures."""

from time import process_time
import numpy as np
from scipy.linalg import toeplitz

from empirical_lawhood.methods.linear_gaussian_response import (
    dense_conditional, stationary_sum_filter,
)
from empirical_lawhood.methods.path_likelihood.scores import gaussian_joint_log_density
from ..physics import normals, stationary_path, means
from ..assessment import path_ratio

CONDITIONS = ("conductance", "equal_rates", "no_change", "additive")
CANDIDATES = ("unconditional", "present", "dense_history", "recursive_filter")
AUDITS = ("control", "treated", "paired_contrast")
CLOCK = np.linspace(0, 1, 17)


def settings(options):
    from .extension import FIELDS

    return {k: options[k] for k in (*FIELDS, "future_draws")}


def condition(index, options):
    rates = np.array([1.0, 1.0 if index == 1 else float(options["hidden_rate"])])
    pulse = float(options["pulse_rate"]) if index < 2 else 1.0
    horizon, duration = float(options["horizon"]), float(options["pulse_duration"])
    control = np.exp(-rates * horizon)
    treated = control.copy()
    treated[0] = np.exp(-pulse * duration - (horizon - duration))
    offset = (float(options["additive_force"]) * -np.expm1(-duration)
              * np.exp(-(horizon - duration))) if index == 3 else 0.0
    return rates, control, treated, offset


def prefix(root, options):
    noise = normals(root, 1, 16, 20)
    paths = []
    for i in range(len(CONDITIONS)):
        rates = condition(i, options)[0]
        value = stationary_path(noise, np.r_[1.0, rates], 1 / 16)[0]
        value[:, 0] += means(-1.0, CLOCK, reverse=False, driven=True)
        paths.append(value)
    return {"path": np.asarray(paths)}


def observe(private, options):
    """Both observers retain the entire driven prefix and only two grounded samples."""
    p = private["path"]
    return {"history": p[:, [-5, -1], 1:].sum(axis=2), "driven": p[:, :, 0].copy()}


def posterior(history, rates, lag):
    decay = np.exp(-rates * lag)
    c = np.array([[2.0, decay.sum()], [decay.sum(), 2.0]])
    cross = np.column_stack((decay, np.ones(2)))
    return dense_conditional(history, c, cross, np.eye(2))


def predict(observed, options, component_cpu=None):
    forecasts, filter_means, filter_covariances = [], [], []
    lag = float(options["history_lag"])
    for i, history in enumerate(observed["history"]):
        rates, control, treated, offset = condition(i, options)
        delta = treated - control
        start = process_time()
        mean, _ = posterior(history, rates, lag)
        if component_cpu is not None:
            component_cpu["dense_conditioning"] = component_cpu.get("dense_conditioning", 0.0) + process_time() - start
        start = process_time()
        filtered, filter_covariance = stationary_sum_filter(history, rates, [lag])
        if component_cpu is not None:
            component_cpu["recursive_filter"] = component_cpu.get("recursive_filter", 0.0) + process_time() - start
        filter_means.append(filtered)
        filter_covariances.append(filter_covariance)
        forecasts.append([offset, float(delta.sum() * history[-1] / 2 + offset),
                          float(delta @ mean + offset), float(delta @ filtered + offset)])
    return {"forecasts": np.asarray(forecasts), "filter_mean": np.asarray(filter_means),
            "filter_covariance": np.asarray(filter_covariances)}


def independent_posterior(history, rates, lag):
    """Scalar conditioning derivation, independent of the dense and filter solvers."""
    a, b = np.exp(-rates * lag)
    d = 4 - (a + b)**2
    c0, c1 = (a - b) / d, (2 - a * (a + b)) / d
    first = c0 * history[0] + c1 * history[1]
    variance = 1 - (2 * a*a - 2 * a * (a + b) + 2) / d
    if variance < -1e-12:
        raise FloatingPointError("negative conditional variance")
    return np.array([first, history[1] - first]), max(0.0, float(variance))


def reversal(private, options):
    fmu, rmu = (means(-1.0, CLOCK, reverse=r, driven=True) for r in (False, True))
    cx = toeplitz(np.exp(-CLOCK))
    result = []
    for i, p in enumerate(private["path"]):
        rates = np.r_[1.0, condition(i, options)[0]]
        full = path_ratio(p[None], fmu, rmu, rates, 1 / 16)[0]
        driven = (gaussian_joint_log_density(p[None, :, 0], fmu, cx)
                  - gaussian_joint_log_density(p[None, ::-1, 0], rmu, cx))[0]
        # Both grounded marginal laws are equilibrium laws after physical reversal.
        # The present and two-time covariance factors cancel for the same observed values.
        history = p[[-5, -1], 1:].sum(axis=1)
        lag_covariance = float(np.exp(-rates[1:] * float(options["history_lag"])).sum())
        ch = np.array([[2.0, lag_covariance], [lag_covariance, 2.0]])
        history_log_p = gaussian_joint_log_density(history[None], np.zeros(2), ch)[0]
        history_log_q = gaussian_joint_log_density(history[None, ::-1], np.zeros(2), ch)[0]
        present_log_ratio = driven
        history_log_ratio = driven + history_log_p - history_log_q
        result.append([full.sum(), present_log_ratio, history_log_ratio,
                       np.max(np.abs(full[1:]))])
    return np.asarray(result)


def reference(root, private, options):
    """Redraw latent initial states conditional on H, then future innovations.

Every replicate shares its initial state between arms. Arm innovations are
independent. Different roots and purposes use separate Philox streams.
"""
    count = options["future_draws"]
    obs = observe(private, options)
    target, moments, arm_parameters, oracle, present = [], [], [], [], []
    for i, history in enumerate(obs["history"]):
        rates, control, treated, offset = condition(i, options)
        mean, variance = independent_posterior(history, rates, float(options["history_lag"]))
        rng = np.random.Generator(np.random.Philox(np.random.SeedSequence([root, 771013, i])))
        first = mean[0] + np.sqrt(variance) * rng.standard_normal(count)
        initial = np.column_stack((first, history[-1] - first))
        control_noise = rng.standard_normal((count, 2))
        treated_noise = rng.standard_normal((count, 2))
        yc = (initial * control + np.sqrt(1 - control**2) * control_noise).sum(axis=1)
        yt = (initial * treated + np.sqrt(1 - treated**2) * treated_noise).sum(axis=1) + offset
        delta = treated - control
        mu = np.array([control @ mean, treated @ mean + offset, delta @ mean + offset])
        covariance = variance * np.array([[1., -1.], [-1., 1.]])
        variances = np.array([
            control @ covariance @ control + np.sum(1 - control**2),
            treated @ covariance @ treated + np.sum(1 - treated**2),
            delta @ covariance @ delta + np.sum(2 - control**2 - treated**2),
        ])
        standardized = (np.column_stack((yc, yt, yt - yc)) - mu) / np.sqrt(variances)
        moments.append(np.column_stack((standardized.sum(axis=0),
                                        np.square(standardized).sum(axis=0))))
        target.append(mu[2])
        present.append(delta.sum() * history[-1] / 2 + offset)
        arm_parameters.append(np.column_stack((mu, variances)))
        oracle.append(delta @ private["path"][i, -1, 1:] + offset)
    return {
        "conditional_reference": np.asarray(target),
        "present_reference": np.asarray(present),
        "audit_standardized_sums": np.asarray(moments),
        "conditional_arm_parameters": np.asarray(arm_parameters),
        "oracle_diagnostic": np.asarray(oracle),
        "prefix_log_ratios": reversal(private, options),
    }


def measured(issued, reference_result):
    return dict(reference_result, **{k: v.copy() for k, v in issued.items()})


def analytic_history_loss(options, index=0):
    rates, control, treated, _ = condition(index, options)
    a, b = np.exp(-rates * float(options["history_lag"]))
    return float(abs(treated[0] - control[0]) * abs(a-b) / np.sqrt(2 * (4 - (a+b)**2)))
