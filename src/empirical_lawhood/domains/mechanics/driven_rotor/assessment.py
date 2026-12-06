# SPDX-License-Identifier: MPL-2.0
"""Frozen initial corrections, paired empirical contrasts and independent physical references."""

from itertools import combinations

import numpy as np

from empirical_lawhood.methods.doob_response.estimation import (
    CausalDesign,
    TrainingOutcome,
    estimate_preparation_projection,
)
from empirical_lawhood.methods.path_likelihood.scores import mean_interval
from .extension import design_parameters
from .physics import a
from .reference import VIEWS, exact, forward_mean

_COLUMNS = {"full": "v0", "sign": "sign_v0", "noisy": "noisy_v0", "absent": None}


def initial_view(view, columns, roots):
    key = _COLUMNS[view]
    names = () if key is None else (key,)
    if set(columns) != set(names):
        raise ValueError(
            "receiver attempted access outside its declared initial observation"
        )
    x = (
        np.asarray(columns[key])[:, None]
        if key is not None
        else np.empty((len(roots), 0))
    )
    return CausalDesign(
        tuple(map(int, roots)),
        names,
        x,
        (0.0,) * len(names),
        0.0,
        ("receiver-observation",) * len(names),
    )


def _ratio(response, variance, sigma):
    if sigma <= 0 or variance["mean"] <= 0:
        return {
            "B": None,
            "eta": None,
            "interval": [None, None],
            "reason": "zero dissipation or residual variance",
        }
    r = response["mean"]
    lo, hi = response["lower"], response["upper"]
    low_sq = min(lo * lo, hi * hi) if lo * hi > 0 else 0.0
    upper = (
        2 * max(lo * lo, hi * hi) / variance["lower"] / sigma
        if variance["lower"] > 0
        else None
    )
    return {
        "B": 2 * r * r / variance["mean"],
        "eta": 2 * r * r / variance["mean"] / sigma,
        "interval": [2 * low_sq / variance["upper"] / sigma, upper],
    }


def _inside(interval, expected, margin):
    lo, hi = interval
    if expected is None or lo is None or hi is None:
        return "UNDEFINED"
    if expected - margin <= lo <= hi <= expected + margin:
        return "WITHIN_MARGIN"
    if lo > expected + margin or hi < expected - margin:
        return "OUTSIDE_MARGIN"
    return "UNRESOLVED_PRECISION"


def evaluate(options, batches, frozen):
    params = design_parameters(options)
    times = list(map(float, params["horizons"]))
    steps = list(map(float, params["friction_steps"]))
    data = {k: np.concatenate([row[k] for _, row in batches]) for k in batches[0][1]}
    roots = data["root"]
    if len(roots) < 2 or not np.array_equal(
        roots, np.arange(roots[0], roots[0] + len(roots))
    ):
        raise ValueError("missing, repeated or permuted assigned rotor root")
    population = {
        "assigned": len(roots),
        "evaluable": len(roots),
        "independent_unit": "initial-rotor-and-its-paired-paths",
        "root_range": [int(roots[0]), int(roots[-1])],
        "root_failures": [],
        "native_intervals": sum(meta["native_intervals"] for meta, _ in batches),
    }
    arms = np.concatenate((data["j_by_horizon"][:, :, None], data["perturbed"]), axis=2)
    panels = {
        "rotor": arms,
        "martingale": data["martingale"],
        "equilibrium": data["equilibrium"],
    }
    design = {
        view: initial_view(view, {} if key is None else {key: data[key]}, roots)
        for view, key in _COLUMNS.items()
    }
    if frozen is None:
        fits = {}
        for label, curves in panels.items():
            fits[label] = {}
            for view, x in design.items():
                target = TrainingOutcome(
                    x.roots, curves[:, :, 0], "development", "nominal"
                )
                fit = estimate_preparation_projection(x, target, x.roots, x.names)
                if fit.rank < len(x.names) + 1:
                    raise ValueError(
                        "development lacks a requested preparation contrast"
                    )
                fits[label][view] = {
                    "features": list(x.names),
                    "rank": fit.rank,
                    "coefficients": fit.coefficients.tolist(),
                }
        return {
            **population,
            "model": {
                "parameters": params,
                "fits": fits,
                "development": population["root_range"],
                "estimator": "ordinary-least-squares-with-intercept",
            },
        }
    model = frozen["model"]
    if model["parameters"] != params or roots[0] <= model["development"][1]:
        raise ValueError("changed freeze or overlapping evaluation")
    # Student intervals on independent root contributions. The covariance and
    # paired fraction contrasts use first-order influence values, conditional on the freeze.
    # Upper bound on the number of primitive and paired intervals per panel/clock.
    alpha = float(params["family_alpha"]) / (len(times) * len(panels) * 64)
    variance_floor = 1e-12
    conditional_velocity = {
        "full": data["v0"],
        "sign": np.sqrt(2 / np.pi) * data["sign_v0"],
        "noisy": 0.5 * data["noisy_v0"],
        "absent": np.zeros(len(roots)),
    }
    results = {}
    for label, curves in panels.items():
        predictions = {}
        for view, x in design.items():
            fit = model["fits"][label][view]
            if tuple(fit["features"]) != x.names:
                raise ValueError("initial feature substitution")
            predictions[view] = np.column_stack(
                (np.ones(len(roots)), x.values)
            ) @ np.asarray(fit["coefficients"])
        cells = []
        for i, t in enumerate(times):
            oracle = exact(t)
            y = curves[:, i, 0]
            common = 0.0 if label == "equilibrium" else oracle["R"]
            dissipation = 0.0 if label == "equilibrium" else oracle["sigma"]
            physical = []
            for j, h in enumerate(steps):
                directional = (curves[:, i, 2 + 2 * j] - curves[:, i, 1 + 2 * j]) / (
                    2 * h
                )
                record = mean_interval(directional, alpha)
                force = float(label != "equilibrium")
                numerical = (
                    forward_mean(t, 1 + h, force) - forward_mean(t, 1 - h, force)
                ) / (2 * h)
                physical.append(
                    {
                        **record,
                        "step": h,
                        "forward_difference": numerical,
                        "truncation_bias": numerical - common,
                    }
                )
            known = {"mean": common, "lower": common, "upper": common}
            views, influences = {}, {}
            initial = (
                np.zeros(len(roots)) if label == "martingale" else a(t) * data["v0"]
            )
            for j, view in enumerate(VIEWS):
                residual = y - predictions[view][:, i]
                second = residual**2
                centered = (
                    (residual - residual.mean()) ** 2 * len(roots) / (len(roots) - 1)
                )
                var = mean_interval(centered, alpha)
                assisted = _ratio(known, var, dissipation)
                v_ref = oracle["Cd"] if label == "martingale" else oracle["V"][j]
                eta_ref = (
                    2 * common**2 / (v_ref * dissipation)
                    if v_ref * dissipation
                    else None
                )
                expected_mean = {
                    "rotor": oracle["mean"],
                    "martingale": 0.0,
                    "equilibrium": oracle["sigma"],
                }[label]
                exact_conditional = (
                    expected_mean
                    + (0.0 if label == "martingale" else a(t))
                    * conditional_velocity[view]
                )
                views[view] = {
                    "unresolved_initial_velocity_variance": mean_interval(
                        (data["v0"] - conditional_velocity[view]) ** 2, alpha
                    ),
                    "reference_q": oracle["q"][j],
                    "conditional_fit_squared_error": mean_interval(
                        (predictions[view][:, i] - exact_conditional) ** 2, alpha
                    ),
                    "centered_variance": var,
                    "second_moment": float(second.mean()),
                    "bias": float(residual.mean()),
                    "known_response": assisted,
                    "empirical_response": _ratio(physical[-1], var, dissipation),
                    "reference_variance": v_ref,
                    "reference_eta": eta_ref,
                    "fraction_decision": _inside(
                        assisted["interval"], eta_ref, float(params["fraction_margin"])
                    ),
                    "variance_decision": _inside(
                        (var["lower"], var["upper"]),
                        v_ref,
                        max(variance_floor, v_ref * float(params["variance_margin"])),
                    ),
                }
                if assisted["eta"] is not None:
                    influences[view] = assisted["eta"] * (2 - centered / var["mean"])
            differences = {
                f"{first}-{second}": mean_interval(
                    influences[first] - influences[second], alpha
                )
                for first, second in combinations(influences, 2)
            }
            innov = y - initial
            cells.append(
                {
                    "horizon": t,
                    "reference": oracle
                    if label == "rotor"
                    else {"R": common, "sigma": dissipation},
                    "mean": mean_interval(y, alpha),
                    "raw_variance": float(y.var(ddof=1)),
                    "preparation_variance": float(initial.var(ddof=1)),
                    "innovation_variance": float(innov.var(ddof=1)),
                    "preparation_innovation_covariance": float(
                        np.cov(initial, innov)[0, 1]
                    ),
                    "forward_common_response": common,
                    "paired_empirical_response": physical,
                    "views": views,
                    "paired_fraction_differences": differences,
                }
            )
        results[label] = cells
    return {
        **population,
        "panels": results,
        "family_alpha": float(params["family_alpha"]),
        "interval_alpha": alpha,
        "absolute_variance_margin_floor": variance_floor,
        "coverage_method": "Bonferroni whole-root Student and asymptotic influence intervals conditional on the fit",
        "evidence_limit": "fixed additive functional on the supplied rotor",
        "disposition": "NUMERICAL_DEVELOPMENT_WITH_PER_CELL_EQUIVALENCE_DECISIONS",
    }
