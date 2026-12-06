# SPDX-License-Identifier: MPL-2.0
"""Transfer finite observed histories between two initial populations of the R1b parent."""

from dataclasses import replace

import numpy as np
from scipy.stats import t as student

from empirical_lawhood.methods.doob_response.history import filter_marked_history
from empirical_lawhood.methods.doob_response.jump import (
    Edge, JumpReference, jump_bracket, solve_jump_backward, supported_log_scores,
)
from empirical_lawhood.methods.doob_response.operands import Clock, RewardPanel
from empirical_lawhood.methods.marked_process.consequences import apply_projection, projection


TRANSITIONS = ((0, 1, "activate"), (1, 0, "relax"), (1, 2, "bind-C"), (2, 1, "release-C"),
               (2, 0, "C"), (1, 3, "bind-O"), (3, 1, "release-O"), (3, 0, "O"))


def parent(spec):
    states = tuple(spec["states"])
    rates = np.tile(spec["rates_at_10_uM_CO2_200_uM_O2_per_s"], (2, 1))
    edges = tuple(Edge(mark, states[i], states[j], mark) for i, j, mark in TRANSITIONS)
    increments = np.zeros((2, 8, 1))
    increments[1, 7, 0] = 1  # Only oxygen after closing the observed prefix is the target.
    law = JumpReference(Clock(tuple(spec["clock_s"]), "s"), states, edges,
                        RewardPanel(("later-O",), ("counts/site",)), rates, np.zeros((2, 4, 1)),
                        increments, np.zeros((4, 1)), np.array([1., 0., 0., 0.]))
    system = law.generator(0).T.copy()
    system[-1] = 1
    return replace(law, preparation=np.linalg.solve(system, [0, 0, 0, 1]))


def derivative(law, spec):
    solution = solve_jump_backward(law)
    dk = np.zeros((*law.rates.shape, 1))
    dk[:, 7, 0] = law.rates[:, 7]
    gram, _, radius = jump_bracket(solution, supported_log_scores(law.rates, dk),
                                   tolerance=spec["derivative_absolute_tolerance"] / 10)
    diff = []
    step = spec["log_rate_step"]
    for h in (-step, step):
        rates = law.rates.copy()
        rates[:, 7] *= np.exp(h)
        diff.append(solve_jump_backward(replace(law, rates=rates)).mean.item())
    finite = (diff[1] - diff[0]) / (2 * step)
    if abs(gram[0, 1] - finite) + radius > spec["derivative_absolute_tolerance"]:
        raise ArithmeticError("independent perturbation check failed")
    return {"bracket": float(gram[0, 1]), "radius": float(radius), "finite_difference": float(finite)}


def sample(law, n, seed, split):
    rng = np.random.Generator(np.random.PCG64(seed))
    cutoff, horizon = law.clock.boundaries[1:]
    solved = solve_jump_backward(law)
    pooled = solve_jump_backward(replace(law, edges=tuple(
        replace(e, mark="P") if e.mark in ("C", "O") else e for e in law.edges)))
    silent = filter_marked_history(solved, ("C", "O"), (), cutoff)
    pooled_silent = filter_marked_history(pooled, ("P",), (), cutoff)
    exits = [[(j, m, law.rates[0, e]) for e, (source, j, m) in enumerate(TRANSITIONS) if source == s]
             for s in range(len(law.states))]
    roots, marks = [], []
    for site in range(n):
        state = int(rng.choice(len(exits), p=law.preparation))
        time, later, events = 0., 0, []
        while True:
            options = exits[state]
            total = sum(rate for _, _, rate in options)
            time += rng.exponential(1 / total)
            if time >= horizon:
                break
            draw = rng.uniform(0, total)
            for state, mark, rate in options:
                draw -= rate
                if draw < 0:
                    break
            if time < cutoff and mark in ("C", "O"):
                events.append((time, mark))
            if time >= cutoff and mark == "O":
                later += 1
        resolved, common = silent, pooled_silent
        prefix_cell, labelled_cell = 0, 0
        if events:
            resolved = filter_marked_history(solved, ("C", "O"), events, cutoff)
            common = filter_marked_history(pooled, ("P",), [(t, "P") for t, _ in events], cutoff)
            for (t, mark), delta in zip(events, resolved.event_consequences[:, 0], strict=True):
                bin_id = int(t >= split)
                marks.append((site, bin_id, 2 * bin_id + int(mark == "O"), float(delta)))
            last, mark = events[-1]
            prefix_cell = 1 + int(last >= split)
            labelled_cell = 1 + 2 * (prefix_cell - 1) + int(mark == "O")
        roots.append((site, prefix_cell, labelled_cell, later, float(resolved.conditional_outcome[0]),
                      float(common.conditional_outcome[0]), list(events)))
    return roots, marks


def fit(rows, column, minimum):
    codes = np.array([r[column] for r in rows])
    target = np.array([r[3] for r in rows], dtype=float)[:, None]
    cells, counts = np.unique(codes, return_counts=True)
    table = projection(codes, np.ones_like(target), target, 0)
    table["counts"] = dict(zip(cells.tolist(), counts.tolist(), strict=True))
    table["supported"] = cells[counts >= minimum].tolist()
    return table


def predict(rows, tables):
    results = []
    for column, table in enumerate(tables, 1):
        codes = np.array([r[column] for r in rows])
        prediction, known = apply_projection(codes, table)
        results.append((prediction[:, 0], known & np.isin(codes, table["supported"])))
    return results


def interval(values, confidence):
    mean = float(np.mean(values))
    radius = float(student.ppf((1 + confidence) / 2, len(values)-1) * np.std(values, ddof=1) / np.sqrt(len(values)))
    return [mean - radius, mean + radius]


def evaluate(roots, marks, forecasts, consequences, spec):
    (p, ps), (r, rs) = predict(roots, forecasts)
    supported = ps & rs
    target = np.array([row[3] for row in roots])
    oracle = np.array([[row[4], row[5]] for row in roots])
    error = float(np.max(np.abs(oracle[:, 0] - oracle[:, 1])))
    if error > spec["oracle_absolute_tolerance_counts"]:
        raise ArithmeticError("pooled and resolved timed-history oracle disagree for the common reset")
    gain = ((p-target)**2 - (r-target)**2)[supported]
    bounds = interval(gain, spec["confidence"]) if len(gain) >= 2 else None
    margin = spec["practical_mse_gain_counts_squared_per_site"]
    status = "insufficient common support"
    if bounds is not None and supported.mean() >= spec["minimum_paired_coverage"]:
        status = ("resolved improves" if bounds[0] > margin else "pooled improves" if bounds[1] < -margin
                  else "within margin" if bounds[0] >= -margin and bounds[1] <= margin else "inconclusive")
    (pm, pms), (rm, rms) = predict(marks, consequences)
    accepted = pms & rms
    deltas = np.array([row[3] for row in marks])
    # Events sample their own intensity; cluster multiple marks within their independent site.
    per_site = np.zeros(len(roots))
    ids = [row[0] for row, use in zip(marks, accepted, strict=True) if use]
    np.add.at(per_site, ids, ((pm-deltas)**2 - (rm-deltas)**2)[accepted])
    return dict(assigned_sites=len(roots), silent_sites=sum(row[1] == 0 for row in roots),
                later_oxygen_count=int(target.sum()), early_product_marks=len(marks),
                supported_marks=int(accepted.sum()), supported_sites=int(supported.sum()),
                pooled_forecast_mse=float(np.mean((p[supported]-target[supported])**2)) if supported.any() else None,
                resolved_forecast_mse=float(np.mean((r[supported]-target[supported])**2)) if supported.any() else None,
                paired_forecast_gain_interval=bounds, forecast_status=status,
                supported_mark_loss_gain_per_assigned_site_interval=interval(per_site, spec["confidence"]),
                oracle_max_abs_difference=error, oracle_mean=float(oracle[:, 0].mean()))


def run(spec, reference):
    law = parent(spec)
    baseline = next(row for row in reference["conditional_model"] if row["mechanism"] == "parent")
    cutoff, horizon = law.clock.boundaries[1:]
    flux = law.preparation[[2, 3]] * law.rates[0, [4, 7]]
    if not np.allclose(horizon * flux, baseline["mean_product_counts"], atol=spec["oracle_absolute_tolerance_counts"], rtol=0):
        raise ValueError("configured model disagrees with the archived carbon/oxygen control")
    changed = replace(law, preparation=np.array(spec["shifted_preparation"]))
    if len({spec["seed_train_A"], spec["seed_test_A"], spec["seed_test_B"]}) != 3:
        raise ValueError("training and held preparations require disjoint random streams")
    split = spec["prefix_bin_split_s"]
    if not 0 < split < cutoff < horizon or spec["train_sites"] < 1:
        raise ValueError("invalid exposure and training design")
    paths = {}
    paths["train_A"] = sample(law, spec["train_sites"], spec["seed_train_A"], split)
    train, events = paths["train_A"]
    forecasts = [fit(train, j, spec["minimum_train_sites_per_forecast_cell"]) for j in (1, 2)]
    consequences = [fit(events, j, spec["minimum_train_events_per_consequence_cell"]) for j in (1, 2)]
    result = {"scope": "four-state model, simulated independent sites", "forecast_tables": forecasts,
              "event_consequence_tables": consequences, "preparations": {}}
    for label, model in (("test_A", law), ("test_B", changed)):
        paths[label] = sample(model, spec["test_sites_per_preparation"], spec["seed_" + label], split)
        result["preparations"][label] = {**evaluate(*paths[label], forecasts, consequences, spec),
            "initial_population": model.preparation.tolist(), "later_oxygen_log_rate_derivative": derivative(model, spec)}
    return result, {key: {"roots": rows, "marks": marks} for key, (rows, marks) in paths.items()}
