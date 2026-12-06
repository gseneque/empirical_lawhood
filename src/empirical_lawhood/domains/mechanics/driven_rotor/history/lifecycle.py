# SPDX-License-Identifier: MPL-2.0
"""Prefix, instrument views, issued predictions, independent suffix and paired assessment."""

from time import process_time

import numpy as np

from empirical_lawhood.methods.path_likelihood.scores import mean_interval
from ..extension import design_parameters
from ..physics import draws, outcome, propagate
from .receivers import VIEWS, dense, destination, recursive


def _predict(observed, times, variances, horizon, step):
    y, state = observed["observations"], observed["physical_state"]
    cut = times[-1]
    curves = np.empty((len(y), len(variances), len(VIEWS), 3))
    costs = {}
    for k, variance in enumerate(variances):
        for j, view in enumerate(VIEWS):
            before = process_time()
            if view == "physical":
                estimated = state
            elif view == "recursive":
                estimated, _ = recursive(y[:, k], times, cut, variance)
            else:
                depth = {
                    "latest": 1,
                    "last-2": 2,
                    "last-4": 4,
                    "last-8": 8,
                    "full-history": len(times),
                }[view]
                estimated = dense(y[:, k, -depth:], times[-depth:], cut, variance)
            for arm, gamma in enumerate((1.0, 1 - step, 1 + step)):
                curves[:, k, j, arm] = destination(estimated, cut, horizon, gamma)
            costs[view] = costs.get(view, 0.0) + process_time() - before
    return curves, costs


def acquire(phase, options, first, count, parents, frozen):
    p = design_parameters(options)
    cut, horizon, step = (float(p[k]) for k in ("issue", "horizon", "friction_step"))
    times = np.linspace(0.0, cut, p["nodes"])
    variances = list(map(float, p["sensor_variances"]))
    roots = np.arange(first, first + count, dtype="<i8")
    if phase in ("predict", "prefix") and (
        frozen is None or frozen["model"]["parameters"] != p
    ):
        raise ValueError("issued rotor requires its original freeze")
    for arrays in parents.values():
        if not np.array_equal(arrays["root"], roots) or not np.array_equal(
            arrays["evaluable_root"], roots
        ):
            raise ValueError("wrong prefix or prediction root census")
    expected = {
        "develop": set(),
        "prefix": set(),
        "observe": {"prefix"},
        "predict": {"observe"},
        "evaluate": {"prefix", "predict"},
    }
    if phase not in expected or set(parents) != expected[phase]:
        raise ValueError("unexpected issued phase inputs")
    intervals, costs = 0, {}
    if phase in ("develop", "prefix"):
        initial = draws(first, count, 1, 1024)[:, 0]
        state = np.column_stack((initial, np.zeros(count), initial))
        velocity = [initial]
        for j, (left, right) in enumerate(zip(times, times[1:])):
            state = propagate(
                state, left, right, 1.0, 1.0, draws(first, count, 2, 1088 + j)
            )
            velocity.append(state[:, 0].copy())
        intervals = count * (len(times) - 1)
        row = {"prefix_velocity": np.column_stack(velocity), "issue_state": state}
    elif phase == "observe":
        row = parents["prefix"]
    if phase in ("develop", "observe"):
        noise = draws(first, count, len(times), 1152)
        observed = np.stack(
            [row["prefix_velocity"] + np.sqrt(var) * noise for var in variances], axis=1
        )
        row = {"observations": observed, "physical_state": row["issue_state"]}
    elif phase == "predict":
        row = parents["observe"]
    if phase in ("develop", "predict"):
        issued, costs = _predict(row, times, variances, horizon, step)
        row = {"forecasts": issued}
    if phase == "evaluate":
        issued, state = (
            parents["predict"]["forecasts"],
            parents["prefix"]["issue_state"],
        )
    if phase in ("develop", "evaluate"):
        normal = draws(first, count, 2, 1216)
        truth = np.column_stack(
            [
                outcome(propagate(state, cut, horizon, gamma, 1.0, normal), horizon)
                for gamma in (1.0, 1 - step, 1 + step)
            ]
        )
        intervals += 3 * count
        row = {"forecasts": issued, "suffix": truth}
    if any(not np.isfinite(v).all() for v in row.values()):
        raise ArithmeticError("nonfinite issued rotor measurement")
    return {
        "clock": p["clock"],
        "issue_time": cut,
        "native_intervals": intervals,
        "root_failures": [],
        "observation_times": times.tolist(),
        "component_cpu_seconds": costs,
    }, {"root": roots, "evaluable_root": roots.copy(), **row}


def evaluate(options, batches, frozen):
    p = design_parameters(options)
    roots = np.concatenate([a["root"] for _, a in batches])
    if len(roots) < 2 or not np.array_equal(
        roots, np.arange(roots[0], roots[0] + len(roots))
    ):
        raise ValueError("invalid independent root roster")
    base = {
        "assigned": len(roots),
        "evaluable": len(roots),
        "root_failures": [],
        "root_range": [int(roots[0]), int(roots[-1])],
        "independent_unit": "one rotor prefix and its paired suffix",
    }
    if frozen is None:
        return {
            **base,
            "model": {
                "parameters": p,
                "development": base["root_range"],
                "views": list(VIEWS),
                "estimator": "fixed exact Gaussian with shared unconditional preparation",
            },
        }
    if (
        frozen["model"]["parameters"] != p
        or roots[0] <= frozen["model"]["development"][1]
    ):
        raise ValueError("assessment changes the freeze or evaluates training roots")
    forecasts = np.concatenate([a["forecasts"] for _, a in batches])
    truth = np.concatenate([a["suffix"] for _, a in batches])
    step = float(p["friction_step"])
    alpha = float(p["family_alpha"]) / (6 * len(p["sensor_variances"]) * len(VIEWS))
    allowance = float(p["numerical_allowance"])
    discrepancy = float(np.max(np.abs(forecasts[:, :, -2] - forecasts[:, :, -1])))
    cells = []
    for k, variance in enumerate(p["sensor_variances"]):
        full, observed = forecasts[:, k, 0, 0], forecasts[:, k, -1, 0]
        for j, view in enumerate(VIEWS):
            forecast = forecasts[:, k, j]
            error = forecast[:, 0] - truth[:, 0]
            excess = forecast[:, 0] - observed
            response = (forecast[:, 2] - forecast[:, 1]) / (2 * step)
            actual = (truth[:, 2] - truth[:, 1]) / (2 * step)
            loss = mean_interval(excess**2, alpha)
            cells.append(
                {
                    "view": view,
                    "sensor_variance": variance,
                    "prediction_mse": mean_interval(error**2, alpha),
                    "irreducible_observation_loss": mean_interval(
                        (full - observed) ** 2, alpha
                    ),
                    "excess_observation_loss": loss if j else None,
                    "orthogonality_cross_term": mean_interval(
                        2 * (observed - full) * excess, alpha
                    )
                    if j
                    else None,
                    "signed_response": mean_interval(response, alpha),
                    "response_minus_paired_suffix": mean_interval(
                        response - actual, alpha
                    ),
                    "equivalence": (
                        "REFERENCE_FAILURE"
                        if discrepancy > allowance
                        else "PHYSICAL_REFERENCE"
                        if j == 0
                        else "WITHIN_MARGIN"
                        if loss["upper"] <= float(p["loss_margin"])
                        else "OUTSIDE_MARGIN"
                        if loss["lower"] > float(p["loss_margin"])
                        else "UNRESOLVED_PRECISION"
                    ),
                }
            )
    return {
        **base,
        "cells": cells,
        "maximum_dense_filter_discrepancy": discrepancy,
        "disposition": "NUMERICAL_REFERENCE_PASSED"
        if discrepancy <= allowance
        else "REFERENCE_FAILURE",
        "response_scope": "finite conditional physical suffix intervention given the nominal observed prefix",
        "observed_path_score": None,
        "missing_score_reason": "no observed-filtration friction score supplied",
        "online_state": {
            "recursive": "3 means and 6 distinct covariance entries",
            "full-history": p["nodes"],
        },
        "interval_alpha": alpha,
    }
