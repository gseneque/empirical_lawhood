# SPDX-License-Identifier: MPL-2.0
"""Independent original-root reduction and simultaneous response assessment."""

import numpy as np

from empirical_lawhood.methods.linear_gaussian_response import (
    gaussian_rms_interval, standard_normal_moment_checks,
)
from empirical_lawhood.methods.path_likelihood.forecast import joined
from .experiment import CONDITIONS, CANDIDATES, AUDITS, analytic_history_loss, condition, settings


def evaluate(options, batches, frozen):
    assigned_roots = np.concatenate([a["root"] for _, a in batches])
    if len(assigned_roots) != len(np.unique(assigned_roots)):
        raise ValueError("response reduction repeats an assigned independent root")
    data = joined(batches)
    count = len(data.get("evaluable_root", ()))
    assigned = len(assigned_roots)
    failures = [v for m, _ in batches for v in m.get("root_failures", ())]
    if not count:
        if frozen is None:
            raise ValueError("no evaluable development roots can freeze this response study")
        return {"assigned": assigned, "evaluable": 0, "disposition": "UNEVALUABLE",
                "root_failures": failures}
    if frozen is not None and frozen["model"]["parameters"] != settings(options):
        raise ValueError("response assessment changes its frozen design")
    allowance = float(options["numerical_tolerance"])
    margin = float(options["response_margin"])
    family_alpha, loss_alpha = float(options["family_alpha"]), float(options["loss_alpha"])
    alpha_each = (family_alpha - loss_alpha) / (len(CONDITIONS) * len(AUDITS) * 2)
    truth = data["conditional_reference"]
    forecasts = data["forecasts"]
    errors = forecasts - truth[:, :, None]
    present_errors = errors[:, 0, 1]
    loss = gaussian_rms_interval(present_errors, alpha=loss_alpha)
    full = data["prefix_log_ratios"][:, :, 0]
    prefix_error = float(np.max(np.abs(data["prefix_log_ratios"][:, :, 1:3] - full[:, :, None])))
    hidden_error = float(np.max(np.abs(data["prefix_log_ratios"][:, :, 3])))
    dense_error = float(np.max(np.abs(errors[:, :, 2])))
    filter_error = float(np.max(np.abs(errors[:, :, 3])))
    conditions = {}
    sampler_pass = True
    for i, name in enumerate(CONDITIONS):
        audit = {}
        for j, label in enumerate(AUDITS):
            total, squared = data["audit_standardized_sums"][:, i, j].sum(axis=0)
            row = standard_normal_moment_checks(float(total), float(squared),
                                                count * options["future_draws"], alpha_each=alpha_each)
            audit[label] = row
            sampler_pass = sampler_pass and row["mean_pass"] and row["variance_pass"]
        conditions[name] = {
            "analytic_history_rms": analytic_history_loss(options, i),
            "conditional_mean": float(truth[:, i].mean()),
            "analytic_population_response": float(condition(i, options)[3]),
            "candidate_population_means": {
                candidate: float(forecasts[:, i, c].mean())
                for c, candidate in enumerate(CANDIDATES)
            },
            "candidate_rms_against_common_history_target": {
                candidate: float(np.sqrt(np.mean(errors[:, i, c]**2)))
                for c, candidate in enumerate(CANDIDATES)
            },
            "present_calibration_to_own_target_max": float(np.max(np.abs(
                forecasts[:, i, 1] - data["present_reference"][:, i]))),
            "sampler_checks": audit,
        }
    null_error = float(np.max(np.abs(errors[:, 1:, 1])))
    numerical_pass = max(prefix_error, hidden_error, dense_error, filter_error, null_error) <= allowance
    complete = assigned == count and not failures
    if not numerical_pass or not sampler_pass:
        disposition = "IMPLEMENTATION_CHECK_FAILED"
    elif not complete:
        disposition = "INCOMPLETE_ASSIGNED_POPULATION"
    elif loss["lower"] > margin:
        disposition = "HISTORY_RELEVANT_COMPACT_FILTER_ADEQUATE"
    elif loss["upper"] <= margin:
        disposition = "PRESENT_SUFFICIENT_AT_SELECTED_MARGIN"
    else:
        disposition = "UNRESOLVED_ATTAINED_PRECISION"
    result = {
        "assigned": assigned,
        "evaluable": count,
        "independent_unit": "voltage-triplet-root-with-nested-conditions-and-futures",
        "root_range": [int(assigned_roots.min()), int(assigned_roots.max())],
        "root_failures": failures,
        "disposition": disposition,
        "history_loss": loss,
        "response_margin": margin,
        "numerical_allowance": allowance,
        "numerical_checks": {
            "prefix_full_present_history_log_ratio_max_error": prefix_error,
            "grounded_prefix_log_ratio_max": hidden_error,
            "dense_reference_max_error": dense_error,
            "filter_reference_max_error": filter_error,
            "control_present_reference_max_error": null_error,
            "pass": numerical_pass,
        },
        "simultaneous_sampler_checks_pass": bool(sampler_pass),
        "family_alpha": family_alpha,
        "conditions": conditions,
        "receiver": "conditional finite signed mean difference in grounded voltage at selected horizon",
        "reference_information": ["s(-0.25)", "s(0)", "complete independent driven prefix", "declared intervention"],
        "evidence_limit": "PREFIX_TIME_DIRECTION_AND_SELECTED_POST_CUTOFF_RESPONSE_ONLY",
        "oracle_role": "DIAGNOSTIC_DIFFERENT_CONDITIONAL_TARGET",
        "costs": {
            "native_intervals": sum(m.get("native_intervals", 0) for m, _ in batches),
            "component_cpu_seconds": {
                name: sum(m.get("component_cpu_seconds", {}).get(name, 0.0) for m, _ in batches)
                for name in ("native_prefix", "observe", "issue_prediction", "dense_conditioning", "recursive_filter", "native_reference")
            },
            "scope": "THIS_REDUCTION_PARENTS_ONLY; COMPLETE_PHASE_COSTS_ARE_IN_PUBLIC_BATCH_CENSUS",
        },
    }
    if frozen is None:
        result["model"] = {
            "parameters": settings(options),
            "fitting": "NONE_EXACT_PREDECLARED_CONDITIONAL_MODELS",
            "candidate_order": list(CANDIDATES),
            "filter_state_dimension": 2,
            "initial_distribution": "independent N(0,1) grounded voltages",
            "observation_times": [-0.25, 0.0],
            "uncertainty": "exact Gaussian scale interval plus Bonferroni moment audits",
        }
    return result
