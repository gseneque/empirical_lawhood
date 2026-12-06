# SPDX-License-Identifier: MPL-2.0
"""Descriptions of revealed substitution effects for a fixed upper-confidence-bound selector."""

from dataclasses import dataclass
import math
import re

import numpy as np
from scipy import sparse
from scipy.sparse.linalg import spsolve


@dataclass(frozen=True)
class Candidate:
    identity: str
    sequence: str
    positions: str
    site: str
    edit_count: int


def design(candidates, description):
    if description not in ("residue", "substitution"):
        raise ValueError("unknown search description")
    ids = [c.identity for c in candidates]
    if len(set(ids)) != len(ids):
        raise ValueError("duplicated candidate ID")
    lookup = {"intercept": 0}
    rows, cols, vals = [], [], []
    for i, candidate in enumerate(candidates):
        tokens = candidate.identity.partition("|")[2].split(",")
        features = {
            "intercept": 1.0,
            "mutation-count": candidate.edit_count,
            "squared-count": candidate.edit_count**2,
        }
        for edit in tokens:
            match = re.fullmatch(r"([A-Z])(\d+)([A-Z])", edit)
            if match is None:
                if candidate.edit_count == 0:
                    continue
                raise ValueError(f"unrecognized eligible substitution {edit}")
            wt, site, residue = match.groups()
            for key in ("from-" + wt, "to-" + residue, "pair-" + wt + residue):
                features[key] = features.get(key, 0) + 1
            if description == "substitution":
                features["site-" + site] = 1.0
                features["edit-" + edit] = 1.0
        for key, value in features.items():
            if value:
                rows.append(i)
                cols.append(lookup.setdefault(key, len(lookup)))
                vals.append(value)
    return sparse.csr_matrix((vals, (rows, cols)), shape=(len(ids), len(lookup)))


def ridge(x, y, alpha):
    """Fit only revealed rows, with a parent-sequence intercept and shared additive effects."""
    active = np.unique(x.indices)
    a = x[:, active]
    regularization = np.full(len(active), alpha)
    regularization[active == 0] = 0
    solution = spsolve((a.T @ a + sparse.diags(regularization)).tocsc(), a.T @ y)
    beta = np.zeros((x.shape[1], y.shape[1]))
    beta[active] = solution.reshape(len(active), -1)
    return beta


def choose_penalty(x, ids, labels, seed):
    v = np.random.default_rng(81000 + seed).permutation(len(ids))
    folds = np.array_split(v, 3)
    errors = {}
    for alpha in (0.1, 1.0, 10.0):
        losses = []
        for validation in folds:
            train = np.setdiff1d(v, validation)
            beta = ridge(x[ids[train]], labels[train], alpha)
            scale = np.maximum(1e-12, np.std(labels[train], axis=0))
            losses.append(
                np.mean(
                    np.abs((x[ids[validation]] @ beta - labels[validation]) / scale)
                )
            )
        errors[alpha] = float(np.mean(losses))
    return min(errors, key=lambda a: (errors[a], -a)), errors


def describe(x, revealed, labels, candidates, alpha, seed, round_id):
    labels = np.asarray(labels, dtype=float)
    if (
        labels.ndim != 2
        or labels.shape[0] != len(revealed)
        or not np.isfinite(labels).all()
        or len(set(revealed)) != len(revealed)
        or set(revealed) & set(candidates)
    ):
        raise ValueError("search training and issue cutoffs overlap")
    rng = np.random.default_rng(np.random.SeedSequence([328451, seed, round_id]))
    fits = [
        ridge(x[revealed[ix]], labels[ix], alpha)
        for ix in (rng.integers(len(revealed), size=len(revealed)) for _ in range(5))
    ]
    predictions = np.stack([x[candidates] @ fit for fit in fits])
    return predictions.mean(axis=0), predictions.std(axis=0)


def select(candidates, mean, sd, threshold):
    if (
        len(set(candidates)) != len(candidates)
        or mean.shape != sd.shape
        or mean.shape != (len(candidates), 1 if threshold is None else 2)
        or not np.isfinite(mean).all()
        or not np.isfinite(sd).all()
        or (sd < 0).any()
    ):
        raise ValueError("incompatible selector description or candidate IDs")
    if len(candidates) == 0:
        return np.array([], dtype=int)
    local = np.arange(len(candidates))
    if threshold is not None:
        local = np.flatnonzero(mean[:, 1] >= threshold)
        if len(local) < 48:
            local = np.argsort(mean[:, 1])[-min(len(candidates), 144) :]
    score = mean[local, 0] + sd[local, 0]
    count = min(48, len(local))
    top = np.argpartition(score, -count)[-count:]
    return candidates[local[top[np.argsort(score[top])[::-1]]]]


def truth_sets(y, n2, threshold):
    feasible = np.arange(len(y)) if n2 is None else np.flatnonzero(n2 >= threshold)
    ranked = feasible[np.argsort(y[feasible])]
    return [
        set(ranked[-max(1, math.ceil(len(ranked) * fraction)) :].tolist())
        for fraction in (0.01, 0.05)
    ]


def recovery(revealed, values, truth, sites, threshold):
    ix = np.asarray(revealed)
    observed = values[ix]
    good = (
        observed[:, 0]
        if threshold is None
        else observed[observed[:, 1] >= threshold, 0]
    )
    hits = [len(t.intersection(ix)) for t in truth]
    return {
        "n_assayed": len(ix),
        "hits_1": hits[0],
        "hits_5": hits[1],
        "recovery_top_1pct": hits[0] / len(truth[0]),
        "recovery_top_5pct": hits[1] / len(truth[1]),
        "best_so_far": None if not len(good) else float(max(good)),
        "dms_pos_coverage": None
        if sites is None
        else len(set(sites[ix])) / len(set(sites)),
    }
