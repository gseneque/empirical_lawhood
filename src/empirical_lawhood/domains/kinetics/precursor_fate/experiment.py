# SPDX-License-Identifier: MPL-2.0
"""Issued finite fate/time predictions and an independently sampled continuation."""
import time
import numpy as np
from scipy.integrate import quad
from empirical_lawhood.methods.absorbing_jump import (
    AbsorbingModel, absorbing_reference, sample_absorption,
    waiting_posterior, entry_selected_prior,
)

CONDITIONS = ("aliased", "equal-law", "zero-change", "rare-dwell")
MATERIALS = (0.0, 0.35)
TARGETS = ("carbon-exit", "oxygen-exit", "unproductive-return", "restricted-return-time")
CANDIDATES = ("constant-present", "history-filter")


def validate(p):
    required = {"entry_cutoff", "continuation_horizon", "development_mixture", "evaluation_mixture",
        "proposal_mixture", "rare_release_rate", "maximum_events", "fate_margin", "time_margin", "alpha"}
    if set(p) != required:
        raise ValueError("precursor definition requires its exact finite receiver and allocation fields")
    for key in ("entry_cutoff", "continuation_horizon", "fate_margin", "time_margin"):
        if type(p[key]) not in (float, int) or not np.isfinite(p[key]) or p[key] <= 0:
            raise ValueError("finite positive receiver settings required: " + key)
    if not 0 < p["alpha"] < 1 or not np.isfinite(p["alpha"]):
        raise ValueError("alpha must lie strictly inside (0,1)")
    if not np.isfinite(p["rare_release_rate"]) or p["rare_release_rate"] < 0:
        raise ValueError("rare release rate must be finite and nonnegative")
    if type(p["maximum_events"]) is not int or p["maximum_events"] < 1:
        raise ValueError("positive computational event cap required")
    for key in ("development_mixture", "evaluation_mixture", "proposal_mixture"):
        v = np.asarray(p[key], float)
        if v.shape != (2,) or not np.isfinite(v).all() or (v <= 0).any() or not np.isclose(v.sum(), 1):
            raise ValueError("two positive, normalized mode weights required: " + key)


def generator(condition, material, arm, p):
    """Domain-owned generator: material affects both entry and continuation laws."""
    exits = np.array([[1.8, .25, .7], [.25, 1.1, .4]], float)
    exits[:, 0] *= 1 + material
    exits[:, 1] *= 1 - material / 2
    if condition == "equal-law":
        exits[:] = exits[0]
    if arm and condition != "zero-change":
        multipliers = np.array([1.65, .7])
        if condition == "equal-law":
            multipliers[:] = multipliers[0]
        exits[:, 0] *= multipliers
    q = np.array([[0, .12], [.12, 0]], float)
    if condition == "rare-dwell":
        expanded = np.zeros((3, 3))
        expanded[:2, :2] = q
        expanded[:2, 2] = [.015, .0005]
        expanded[2, :2] = p["rare_release_rate"] * np.array([.5, .5])
        q = expanded
        exits = np.vstack((exits, np.zeros(3)))
    np.fill_diagonal(q, -q.sum(axis=1) - exits.sum(axis=1))
    return AbsorbingModel(q, exits)


def entry_rates(material):
    return np.array([.45 * (1 + material), 2.0 * (1 - material / 3)])


def rng(root, purpose, condition, material, arm=0):
    return np.random.Generator(np.random.Philox(np.random.SeedSequence(
        [20261124, int(root), purpose, condition, material, arm])))


def references(p):
    result = {}
    for c, condition in enumerate(CONDITIONS):
        for m, material in enumerate(MATERIALS):
            result[c, m] = tuple(absorbing_reference(generator(condition, material, arm, p),
                p["continuation_horizon"]) for arm in (0, 1))
    return result


def prefix(p, first, count, development):
    roots = np.arange(first, first + count, dtype="<i8")
    shape = (count, len(CONDITIONS), len(MATERIALS))
    modes, waits = np.zeros(shape, dtype="<i8"), np.zeros(shape)
    entered, weights = np.zeros(shape, dtype="<i8"), np.zeros(shape)
    target = np.array(p["development_mixture" if development else "evaluation_mixture"])
    proposal = np.array(p["proposal_mixture"])
    for i, root in enumerate(roots):
        for c in range(len(CONDITIONS)):
            for m, material in enumerate(MATERIALS):
                stream = rng(root, 1, c, m)
                mode = int(stream.choice(2, p=proposal))
                wait = float(stream.exponential(1 / entry_rates(material)[mode]))
                modes[i, c, m] = mode
                entered[i, c, m] = wait <= p["entry_cutoff"]
                waits[i, c, m] = min(wait, p["entry_cutoff"])
                weights[i, c, m] = target[mode] / proposal[mode]
    return {"root": roots, "mode": modes, "wait": waits, "entered": entered, "weight": weights,
        "issue_time": np.full(shape, p["entry_cutoff"]),
        "holding_time": np.where(entered, p["entry_cutoff"] - waits, 0.0)}


def observation(source):
    return {k: source[k].copy() for k in ("root", "wait", "entered", "issue_time")}


def predict(p, observed, development):
    # This function intentionally has no mode, hidden state, future, or audit weight input.
    if set(observed) != {"root", "wait", "entered", "issue_time"}:
        raise ValueError("prediction accepts only the issued observable prefix")
    if not np.all(observed["issue_time"] == p["entry_cutoff"]):
        raise ValueError("both observers require the declared common issue clock")
    prior = np.array(p["development_mixture" if development else "evaluation_mixture"])
    ref = references(p)
    shape = observed["wait"].shape + (len(CANDIDATES), len(TARGETS))
    predictions = np.zeros(shape)
    truth = np.zeros(observed["wait"].shape + (len(TARGETS),))
    for c in range(len(CONDITIONS)):
        for m, material in enumerate(MATERIALS):
            rates = entry_rates(material)
            present = entry_selected_prior(prior, rates, p["entry_cutoff"])
            base, intervention = ref[c, m]
            contrast = np.column_stack((intervention["fate"][:2] - base["fate"][:2],
                intervention["restricted_mean_time"][:2] - base["restricted_mean_time"][:2]))
            for i in range(len(observed["root"])):
                if not observed["entered"][i, c, m]:
                    continue
                posterior = waiting_posterior(prior, rates, observed["wait"][i, c, m])
                # Separate direct likelihood multiplication is the two-mode reference.
                unscaled = prior * rates * np.exp(-rates * observed["wait"][i, c, m])
                reference_posterior = unscaled / unscaled.sum()
                predictions[i, c, m, 0] = present @ contrast
                predictions[i, c, m, 1] = posterior @ contrast
                truth[i, c, m] = reference_posterior @ contrast
    return {"root": observed["root"].copy(), "predictions": predictions, "conditional_reference": truth}


def future(p, original, issued):
    if not np.array_equal(original["root"], issued["root"]):
        raise ValueError("continuation changes the issued independent roots")
    shape = original["wait"].shape + (2,)
    outcomes, elapsed, events = np.full(shape, -3, dtype="<i8"), np.zeros(shape), np.zeros(shape, dtype="<i8")
    for i, root in enumerate(original["root"]):
        for c, condition in enumerate(CONDITIONS):
            for m, material in enumerate(MATERIALS):
                if not original["entered"][i, c, m]:
                    continue
                for arm in (0, 1):
                    result = sample_absorption(generator(condition, material, arm, p),
                        int(original["mode"][i, c, m]), rng(root, 2, c, m, arm),
                        p["continuation_horizon"], maximum_events=p["maximum_events"])
                    outcomes[i, c, m, arm], elapsed[i, c, m, arm], events[i, c, m, arm] = result
    return {**original, **issued, "outcome": outcomes, "continuation_time": elapsed,
        "cycle_time": original["issue_time"][..., None] + elapsed, "events": events}


def acquire(phase, settings, first, count, inputs, frozen):
    started = time.process_time()
    p = {k: v for k, v in settings.items() if k not in {"retained_root", "first_root"}}
    validate(p)
    if phase == "develop":
        source = prefix(p, first, count, True)
        result = future(p, source, predict(p, observation(source), True))
    elif phase == "prefix":
        result = prefix(p, first, count, False)
    elif phase == "observe":
        result = observation(inputs["prefix"])
    elif phase == "predict":
        result = predict(p, inputs["observe"], False)
    elif phase == "evaluate":
        result = future(p, inputs["prefix"], inputs["predict"])
    else:
        raise ValueError("unsupported precursor acquisition phase")
    failed = []
    if "outcome" in result:
        failed = [int(result["root"][i]) for i in range(count) if (result["outcome"][i] == -2).any()]
    return {"phase": phase, "clock": "model-time", "root_failures": failed,
        "native_intervals": int(result.get("events", np.array([0])).sum()),
        "component_cpu_seconds": {phase: time.process_time() - started},
        "future_noise_coupling": "shared initial mode; independent arm innovations"}, result


def bounded_interval(values, maximum, alpha):
    n = len(values)
    radius = maximum * np.sqrt(np.log(2 / alpha) / (2 * n))
    point = float(np.mean(values))
    return {"estimate": point, "lower": max(0.0, point - radius), "upper": min(float(maximum), point + radius)}


def evaluate(p, batches, frozen):
    validate(p)
    data = {k: np.concatenate([a[k] for _, a in batches]) for k in batches[0][1]}
    roots = data["root"]
    if len(np.unique(roots)) != len(roots):
        raise ValueError("independent precursor roots repeat")
    development = frozen is None
    prior = np.array(p["development_mixture" if development else "evaluation_mixture"])
    proposal = np.array(p["proposal_mixture"])
    ref = references(p)
    family = len(CONDITIONS) * len(MATERIALS) * len(CANDIDATES) * len(TARGETS)
    alpha = p["alpha"] / family
    result = {"assigned_roots": len(roots), "stage": "development" if development else "evaluation",
        "targets": TARGETS, "candidates": CANDIDATES, "clock": "model-time",
        "joint_alpha": p["alpha"], "interval_method": "bounded independent-root Hoeffding; known importance weights",
        "evidence_scope": "finite numerical model; no enzyme population or molecular rate supplied",
        "conditions": {}, "selected_parameters": p}
    for c, condition in enumerate(CONDITIONS):
        rows = []
        for m, material in enumerate(MATERIALS):
            mask = data["entered"][:, c, m].astype(bool)
            weights = data["weight"][:, c, m]
            rates = entry_rates(material)
            p_enter = float(np.dot(prior, -np.expm1(-rates * p["entry_cutoff"])))
            base, treated = ref[c, m]
            contrast = np.column_stack((treated["fate"][:2] - base["fate"][:2],
                treated["restricted_mean_time"][:2] - base["restricted_mean_time"][:2]))
            present = entry_selected_prior(prior, rates, p["entry_cutoff"])
            losses = {}
            for j, candidate in enumerate(CANDIDATES):
                scores = []
                for k, target in enumerate(TARGETS):
                    squared = (data["predictions"][:, c, m, j, k] - data["conditional_reference"][:, c, m, k]) ** 2
                    # No-entry roots stay in the assigned denominator; p_enter is known here.
                    weighted = weights * mask * squared / p_enter
                    scale = 1.0 if k < 3 else p["continuation_horizon"]
                    interval = bounded_interval(weighted, 4 * scale**2 * max(prior / proposal) / p_enter, alpha)
                    interval = {name: float(np.sqrt(value)) for name, value in interval.items()}
                    margin = p["fate_margin"] if k < 3 else p["time_margin"]
                    interval["disposition"] = "ADEQUATE" if interval["upper"] <= margin else "INADEQUATE" if interval["lower"] > margin else "UNRESOLVED"
                    def integrand(t):
                        probability = prior * rates * np.exp(-rates * t)
                        posterior = probability / probability.sum()
                        error = (present - posterior) @ contrast[:, k] if j == 0 else 0.0
                        return float(probability.sum() * error**2 / p_enter)
                    exact, quadrature_error = quad(integrand, 0, p["entry_cutoff"], epsabs=1e-12)
                    scores.append({"target": target, **interval, "quadrature_rms": float(np.sqrt(max(0, exact))),
                        "quadrature_squared_error_allowance": quadrature_error, "margin": margin})
                losses[candidate] = scores
            census = {str(code): int((data["outcome"][:, c, m] == code).sum()) for code in (-3, -2, -1, 0, 1, 2)}
            sampled = []
            for arm, reference in enumerate((base, treated)):
                predictions = np.column_stack((reference["fate"][:2], reference["unresolved"][:2], reference["restricted_mean_time"][:2]))
                expected = present @ predictions
                observed = np.column_stack(tuple((data["outcome"][:, c, m, arm] == code).astype(float) for code in (0, 1, 2, -1)) + (data["continuation_time"][:, c, m, arm],))
                estimate = np.mean(weights[:, None] * mask[:, None] * observed, axis=0) / p_enter
                sampled.append({"arm": arm, "reference_given_entry": expected.tolist(), "sampled_given_entry": None if np.any(data["outcome"][:, c, m, arm] == -2) else estimate.tolist(),
                    "computationally_incomplete": bool(np.any(data["outcome"][:, c, m, arm] == -2)),
                    "unrestricted_mean_continuation": None if reference["mean_time"] is None else float(present @ reference["mean_time"][:2]),
                    "mean_time_status": "UNRESOLVED_NONRETURN_TAIL" if reference["mean_time"] is None else "FINITE_MODEL_REFERENCE"})
            rows.append({"material_parameter": material, "assigned": len(roots), "entered": int(mask.sum()),
                "not_entered": int((~mask).sum()), "outcome_code_counts_across_paired_arms": census,
                "outcome_codes": {"-3": "no-entry", "-2": "computational-cap", "-1": "censored", "0": "carbon", "1": "oxygen", "2": "return"},
                "entry_probability": p_enter, "target_mixture": prior.tolist(), "proposal_mixture": proposal.tolist(),
                "incoming_weights_only": present.tolist(), "mode_conditional_contrasts": contrast.tolist(),
                "losses": losses, "sampler": sampled,
                "filter_reference_max_error": float(np.max(np.abs(data["predictions"][:, c, m, 1] - data["conditional_reference"][:, c, m]))),
                "clock_includes_recorded_preparation": True,
                "preparation_protocol": "entry wait plus stable holding to common issue cutoff",
                "present_information": "entry status, common issue time, material and declared incoming population"})
        result["conditions"][condition] = rows
    result["implementation_controls_pass"] = all(row["filter_reference_max_error"] < 1e-10 for rows in result["conditions"].values() for row in rows)
    result["root_failures"] = [int(roots[i]) for i in range(len(roots)) if (data["outcome"][i] == -2).any()]
    result["scientific_disposition"] = "UNRESOLVED" if result["root_failures"] else "ASSESSED_AT_REPORTED_PRECISION"
    return result
