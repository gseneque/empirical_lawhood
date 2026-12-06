# SPDX-License-Identifier: MPL-2.0
"""Native ordinary path callbacks for the marked control and conditional kinetic network."""

import numpy as np

from empirical_lawhood.methods.path_likelihood.scores import mean_interval
from .network import fit_network


REFERENCE_ALLOWANCE = 1e-8


def _integrate_history(network, times, marks, belief, fits, step, order):
    """Check all integrated receiver quantities on this same observed history."""
    inputs = {"belief": belief, "estimates": fits, "epsilon": step}
    previous = network.observable_path(times, marks, quadrature=order, **inputs)
    checks = []
    for refined_order in (2 * order, 4 * order):
        current = network.observable_path(
            times, marks, quadrature=refined_order, **inputs
        )
        errors = {
            key: float(np.max(np.abs(current[key] - previous[key]), initial=0.0))
            for key in (
                "features",
                "response",
                "info",
                "energy",
                "score",
                "residual",
                "signed",
            )
        }
        # The likelihood-ratio contrast is also divided by the perturbation step downstream.
        count = current["counts"][network.marks.index(network.target)]
        difference = np.diff(current["weights"] - previous["weights"], axis=1)
        errors["observed_tilt_response"] = float(
            np.max(np.abs(count * difference / (2 * step)))
        )
        if not np.isfinite(tuple(errors.values())).all():
            raise ArithmeticError(
                "nonfinite comparison between marked integration orders"
            )
        worst = max(errors, key=errors.get)
        checks.append(
            {"order": refined_order, "error": errors[worst], "quantity": worst}
        )
        if errors[worst] <= REFERENCE_ALLOWANCE:
            break
        previous = current
    return current, checks


def validate_network_design(options):
    fields = {
        "control",
        "horizon",
        "clock",
        "event_cap",
        "quadrature",
        "ridge",
        "minimum_exposure",
        "family_alpha",
        "kernel_margin",
        "epsilon",
        "preparation",
    }
    if set(options) != fields or options["control"] not in (
        "persistent",
        "matched",
        "preparation",
        "target-adequate",
    ):
        raise ValueError("invalid marked network design")
    if (
        options["preparation"] not in ("prepared", "stationary")
        or type(options["event_cap"]) is not int
        or not 8 <= options["event_cap"] <= 256
        or type(options["quadrature"]) is not int
        or not 4 <= options["quadrature"] <= 16
    ):
        raise ValueError("invalid preparation, event cap or integration rule")
    fields = (
        "horizon",
        "ridge",
        "minimum_exposure",
        "family_alpha",
        "kernel_margin",
        "epsilon",
    )
    if any(not isinstance(options[k], str) for k in fields):
        raise ValueError("numerical design requires explicit decimal strings")
    t, ridge, exposure, alpha, margin, h = map(float, (options[k] for k in fields))
    if (
        not np.isfinite([t, ridge, exposure, alpha, margin, h]).all()
        or not 0 < t <= 5
        or ridge < 0
        or exposure <= 0
        or not 0 < alpha < 1
        or margin <= 0
        or not 0 < h <= 0.1
    ):
        raise ValueError("invalid marked design precision or support")


def acquire_records(network, options, first, count, frozen):
    cap = options["event_cap"]
    roots = np.arange(first, first + count, dtype="<i8")
    initial = np.zeros(count, dtype="<i8")
    times = np.zeros((count, cap))
    marks = np.full((count, cap), -1, dtype="<i8")
    length = np.zeros(count, dtype="<i8")
    complete = np.zeros(count, dtype=bool)
    transitions = 0
    failures = []
    for j, root in enumerate(roots):
        initial[j], ts, ms, events, complete[j] = network.simulate(root, cap)
        transitions += events
        times[j, : len(ts)], marks[j, : len(ms)], length[j] = ts, ms, len(ts)
        if not complete[j]:
            failures.append({"root": int(root), "reason": "PRESPECIFIED_EVENT_LIMIT"})
    return {
        "clock": options["clock"],
        "native_intervals": transitions + int(complete.sum()),
        "root_failures": failures,
        "stream": f"Philox/SeedSequence({network.namespace},root)",
    }, {
        "root": roots,
        "initial": initial,
        "times": times,
        "marks": marks,
        "length": length,
        "complete": complete,
    }


def evaluate(network, options, batches, frozen):
    q = options["quadrature"]
    h = float(options["epsilon"])
    marked = network.marks
    if frozen is not None and frozen["model"]["parameters"] != options:
        raise ValueError("changed frozen network definition")
    fits = (
        None
        if frozen is None
        else {
            k: np.array(v["coefficients"]) for k, v in frozen["model"]["fits"].items()
        }
    )
    rows, roots, targets, initial_loss = [], [], [], []
    refinement = []
    assigned = np.concatenate([a["root"] for _, a in batches])
    if not np.array_equal(
        assigned, np.arange(assigned[0], assigned[0] + len(assigned))
    ):
        raise ValueError("invalid assigned root census")
    if frozen is not None and assigned[0] <= frozen["model"]["development"][1]:
        raise ValueError("network fit and assessment share roots")
    values = network.remaining(0.0)
    for _, batch in batches:
        for j, root in enumerate(batch["root"]):
            if not batch["complete"][j]:
                continue
            initial = batch["initial"][j]
            visible = network.law.states[initial].split(".")[0]
            include = np.array([s.split(".")[0] == visible for s in network.law.states])
            b0 = network.law.preparation * include
            b0 /= b0.sum()
            initial_loss.append((values[initial] - b0 @ values) ** 2)
            if options["control"] == "preparation":
                # All future dynamics are supplied the actual state; compare only the initial projections.
                b0 = np.eye(len(b0))[initial]
            n = batch["length"][j]
            ts, ms = batch["times"][j, :n], batch["marks"][j, :n]
            result, checks = _integrate_history(network, ts, ms, b0, fits, h, q)
            refinement.append({"root": int(root), "checks": checks})
            result["actual"] = result["counts"][marked.index(network.target)]
            rows.append(result)
            roots.append(int(root))
            targets.append(result["actual"] - b0 @ values)
    failures = [one for meta, _ in batches for one in meta["root_failures"]]
    base = {
        "assigned": len(assigned),
        "evaluable": len(rows),
        "root_failures": failures,
        "root_range": [int(assigned[0]), int(assigned[-1])],
        "independent_unit": "one full initial draw and path",
    }
    if len(rows) < 2:
        if frozen is None:
            raise ValueError("insufficient development roots for a causal fit")
        return {**base, "disposition": "UNEVALUABLE"}
    counts = np.stack([r["counts"] for r in rows])
    exposure = np.stack([r["exposure"] for r in rows])
    risk = exposure.sum(axis=0)
    supported = risk >= float(options["minimum_exposure"])
    measured = [
        float(n / t) if ok else None
        for n, t, ok in zip(counts.sum(axis=0), risk, supported, strict=True)
    ]
    unresolved = [
        row for row in refinement if row["checks"][-1]["error"] > REFERENCE_ALLOWANCE
    ]
    worst = max(refinement, key=lambda row: row["checks"][-1]["error"])
    base.update(
        marks=list(marked),
        observed_counts=counts.sum(axis=0).tolist(),
        at_risk_time=risk.tolist(),
        observed_intensities=measured,
        exposure_supported=supported.tolist(),
        right_censored=len(rows),
        zero_event_roots=int((counts.sum(axis=1) == 0).sum()),
        structurally_active=network.structural_activity.tolist(),
        refinement_checked=len(refinement),
        refinement_allowance=REFERENCE_ALLOWANCE,
        refinement_initial_maximum=max(row["checks"][0]["error"] for row in refinement),
        refinement_maximum=worst["checks"][-1]["error"],
        refinement_worst=worst,
        refinement_extra_passes=sum(len(row["checks"]) > 1 for row in refinement),
        refinement_failures=unresolved,
    )
    if frozen is None:
        if unresolved:
            raise ArithmeticError(
                f"development reference unresolved before fitting: {worst}"
            )
        fit = fit_network(
            np.stack([r["features"] for r in rows]),
            np.array(targets),
            roots,
            marked,
            float(options["ridge"]),
            network.horizon,
        )
        return {
            **base,
            "model": {
                "development": base["root_range"],
                "parameters": options,
                "fits": fit,
                "compensator": "specified observed conditional intensities",
                "development_binned_intensities": measured,
                "development_root_failures": failures,
            },
        }
    alpha = float(options["family_alpha"]) / (12 * len(fits) + 12)
    score = np.stack([r["score"] for r in rows])
    oracle = np.stack([r["response"] for r in rows])
    info = np.stack([r["info"] for r in rows])
    weights = np.stack([r["weights"] for r in rows])
    actual = np.array([r["actual"] for r in rows])
    tilted = actual[:, None] * (weights[:, :, 1] - weights[:, :, 0]) / (2 * h)
    losses = np.stack([r["residual"] for r in rows])
    signed = np.stack([r["signed"] for r in rows])

    def intervals(v):
        return [mean_interval(column, alpha) for column in v.T]

    development_failures = frozen["model"].get("development_root_failures", [])
    cells = {}
    for i, view in enumerate(fits):
        interval = mean_interval(losses[:, i], alpha)
        cells[view] = {
            "activity_weighted_loss": interval,
            "signed_response_error": intervals(signed[:, i]),
            "bound": np.sqrt(losses[:, i].mean() * info.mean(axis=0)).tolist(),
            "disposition": "UNRESOLVED_SUPPORT"
            if failures
            or development_failures
            or not supported[network.structural_activity].all()
            else "WITHIN_MARGIN"
            if interval["upper"] <= float(options["kernel_margin"])
            else "OUTSIDE_MARGIN"
            if interval["lower"] > float(options["kernel_margin"])
            else "UNRESOLVED_PRECISION",
        }
    from .geometry import assess_retained_description
    from hashlib import sha256
    import json
    activity = np.mean([r["score_strata"] for r in rows],axis=0)
    strata = np.array([[1.,1.],[1.,-1.]])
    for i, view in enumerate(fits):
        moment = signed[:,i,:].mean(axis=0)
        conditional = np.divide(strata@moment,2*activity,out=np.zeros(2),where=activity>0)
        provenance = sha256(json.dumps(frozen["model"]["fits"][view],sort_keys=True).encode()).hexdigest()
        identity = f"{network.namespace}/{roots[0]}-{roots[-1]}/{network.horizon}/{network.target}"
        def project(scale):
            return assess_retained_description(conditional[:,None],np.zeros((2,1)),strata*scale,
                        activity,(network.target,),("shared","signed"),row_ids=("prior-target-or-start","prior-other"),
                        frozen_row_ids=("prior-target-or-start","prior-other"),measure_id=identity,
                        frozen_measure_id=identity,frozen_fit=provenance)
        primary = project(np.ones(2))
        cells[view]["projection"] = {"projected": primary.projected_covariance.item(),
            "rescaled": project([1.,1e-8]).projected_covariance.item(),
            "score_gram": primary.score_gram.tolist(),"stratum_weights": activity.tolist(),
            "signed": moment.tolist(),"measure": identity,"row_ids": list(primary.row_ids),"fit_sha256": provenance}
    calibrated = frozen["model"]["development_binned_intensities"]
    calibration = [
        mean_interval(counts[:, j] - exposure[:, j] * rate, alpha)
        if rate is not None and supported[j]
        else None
        for j, rate in enumerate(calibrated)
    ]
    physical = network.hidden_intervention(h, matched=options["control"] == "matched")
    coarse_difference, fine_difference = (
        row["central_difference"] for row in physical["physical_perturbations"]
    )
    extrapolated = (4 * fine_difference - coarse_difference) / 3
    physical_error = abs(extrapolated - physical["backward_overlap"])
    physical_allowance = 1e-10 + 1e-8 * abs(extrapolated)
    physical.update(
        extrapolated=extrapolated,
        reference_error=physical_error,
        reference_allowance=physical_allowance,
    )
    ref_ok = not unresolved and physical_error <= physical_allowance
    for v in cells.values():
        if not ref_ok:
            v["disposition"] = "REFERENCE_REFINEMENT_UNRESOLVED"
    return {
        **base,
        "development_root_failures": development_failures,
        "views": cells,
        "initial_projection_loss": mean_interval(initial_loss, alpha),
        "heldout_observed_minus_predicted_mark_counts_per_root": calibration,
        "detection": "All reported marks have their exact SSA time. Cap failures retain the assignment. Unknown detection needs a separate observation model.",
        "kernel_response": intervals(oracle),
        "compensated_score_response": intervals(np.array(targets)[:, None] * score),
        "observed_intensity_tilt_response": intervals(tilted),
        "directions": ["shared", "pre-event-last-target-signed"],
        "hidden_generator_intervention": physical,
        "integrated_activity_cost": intervals(info),
        "true_kernel_energy": mean_interval([r["energy"] for r in rows], alpha),
        "interval_alpha": alpha,
        "disposition": "INCOMPLETE_ASSIGNED_COHORT"
        if failures or development_failures
        else "NUMERICAL_REFERENCE_ONLY"
        if ref_ok
        else "REFERENCE_REFINEMENT_UNRESOLVED",
        "independent_biological_units": 0,
    }
