# SPDX-License-Identifier: MPL-2.0
"""Cross-fitted direct-history regression on the original four-site observations."""

import numpy as np

from .estimation import CausalDesign, TrainingOutcome, fit_history_consequences
from empirical_lawhood.methods.path_likelihood.scores import mean_interval


def _cell(t, last, previous):
    return min(3, int(4 * (t - 1))) * 10 + 2 * (last + 1) + int(t - previous >= 0.25)


def risk_record(times, marks, *, complete_detection=True, resolution=0.0):
    t = np.asarray(times, dtype=float)
    marks = np.asarray(marks)
    if (
        complete_detection is not True
        or not np.isfinite(resolution)
        or resolution < 0
        or np.any(np.diff(t) < resolution)
    ):
        raise ValueError(
            "missed or unresolved coincident marks need their own observation model"
        )
    if (
        t.shape != marks.shape
        or t.ndim != 1
        or np.any(np.diff(t) <= 0)
        or np.any((t < 0) | (t > 2))
        or not np.isfinite(t).all()
        or np.any((marks < 0) | (marks > 3))
    ):
        raise ValueError("expected a chronological four-site prefix through time two")
    counts = np.zeros((40, 4))
    exposure = np.zeros(40)
    prior = np.flatnonzero(t < 1)
    last, previous = (int(marks[prior[-1]]), t[prior[-1]]) if len(prior) else (-1, 0.0)
    start = 1.0
    for end, mark in (*zip(t[t >= 1], marks[t >= 1], strict=True), (2.0, None)):
        cuts = sorted(
            {
                start,
                end,
                *[x for x in (1.25, 1.5, 1.75, previous + 0.25) if start < x < end],
            }
        )
        for lo, hi in zip(cuts, cuts[1:]):
            exposure[_cell((lo + hi) / 2, last, previous)] += hi - lo
        if mark is not None:
            counts[_cell(end, last, previous), mark] += 1
            last, previous = int(mark), end
        start = end
    return counts, exposure


def _rates(counts, time):
    total = time.sum(axis=0)
    pooled = counts.sum(axis=(0, 1)) / total.sum()
    # Fixed two units of marginal-rate exposure per bin; report its independently tested calibration.
    return (counts.sum(axis=0) + 2 * pooled) / (total[:, None] + 2)


def _basis():
    cells = np.arange(40)
    return np.column_stack(
        (
            np.ones(40),
            (cells // 10 + 0.5) / 4,
            np.eye(5)[cells % 10 // 2, 1:],
            cells % 2,
        )
    )


def direct_history(development, evaluation):
    rows = []
    for batch in development:
        for i in np.flatnonzero(batch["split"] == 1):
            n = int(batch["count"][i])
            c, t = risk_record(batch["times"][i, :n], batch["marks"][i, :n])
            rows.append(
                (int(batch["evaluable_root"][i]), c, t, float(batch["late_count"][i]))
            )
    roots = tuple(r[0] for r in rows)
    if len(set(roots)) != len(roots) or len(roots) < 8:
        raise ValueError("insufficient independent original TRAIN assignments")
    counts, time, y = map(np.stack, zip(*(r[1:] for r in rows), strict=True))
    fold = np.arange(len(roots)) % 2
    innovations = np.empty_like(counts)
    for k in (0, 1):
        held = fold == k
        innovations[held] = counts[held] - time[held, :, None] * _rates(
            counts[~held], time[~held]
        )
    basis = _basis()
    x = np.einsum("rce,cf->ref", innovations, basis).reshape(len(roots), -1)
    names = tuple(
        f"mark{j}.{f}"
        for j in range(4)
        for f in ("constant", "clock", "last0", "last1", "last2", "last3", "dwell")
    )
    design = CausalDesign(
        roots,
        names,
        x,
        (2.0,) * len(names),
        2.0,
        ("receiver-observation",) * len(names),
    )
    outcome = TrainingOutcome(roots, (y - y.mean())[:, None], "development", "nominal")
    fit = fit_history_consequences(design, outcome, roots, names, ridge=0.01)
    beta = fit.coefficients.reshape(4, -1)
    rates = _rates(counts, time)
    training_risk = time.sum(axis=0)
    signed, loss, calibration, null, sparse, energy, ids = [], [], [], [], [], [], []
    withheld = np.zeros((40, 4))
    for batch in evaluation:
        for i, root in enumerate(batch["evaluable_root"]):
            if int(root) in roots or batch["split"][i] != 4:
                raise ValueError(
                    "native evaluation shares training roots or selected an incorrect split"
                )
            ids.append(int(root))
            n = int(batch["count"][i])
            t, marks = batch["times"][i, :n], batch["marks"][i, :n]
            c, ex = risk_record(t, marks)
            calibration.append(c.sum(axis=0) - ex @ rates)
            reference, w = batch["consequence"][i], batch["intensity"][i]
            grid = 1 + (np.arange(len(w)) + 0.5) / len(w)
            cells = []
            for when in grid:
                j = np.searchsorted(t, when, side="left") - 1
                cells.append(
                    _cell(
                        when,
                        int(marks[j]) if j >= 0 else -1,
                        float(t[j]) if j >= 0 else 0.0,
                    )
                )
            error = reference - basis[cells] @ beta.T
            loss.append((w * error**2).sum(axis=1).mean())
            signed.append((w * error).sum(axis=1).mean())
            energy.append(w.sum(axis=1).mean())
            np.add.at(withheld, cells, w * error / len(w))
            sparse.append(w[training_risk[cells] < 1].sum() / len(w))
            null.append(float(batch["all_sites_error"][i]))
    if len(set(ids)) != len(ids) or len(ids) < 2:
        raise ValueError("invalid or insufficient native evaluation census")
    return {
        "development_split": "TRAIN only; alternating independent root nuisance folds",
        "train_root_ids": roots,
        "evaluation_root_ids": ids,
        "frozen_coefficients": beta.tolist(),
        "feature_names": names,
        "ridge": 0.01,
        "clock_interval": [1.0, 2.0],
        "risk_time_by_bin": training_risk.tolist(),
        "frozen_intensities": rates.tolist(),
        "heldout_count_calibration": [
            mean_interval(v, 0.05 / 8) for v in np.asarray(calibration).T
        ],
        "weighted_squared_error": mean_interval(loss, 0.05 / 8),
        "signed_error_common_direction": mean_interval(signed, 0.05 / 8),
        "withheld_clock_last_dwell_mark_signed_overlap": (withheld / len(ids)).tolist(),
        "sparse_activity_fraction": float(np.mean(sparse) / np.mean(energy))
        if np.mean(energy) > 0
        else None,
        "all_sites_null_max": max(null),
        "evidence": "exposed original TRAIN and evaluation; no new native futures",
    }
