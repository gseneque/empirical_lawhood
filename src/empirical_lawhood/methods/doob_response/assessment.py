# SPDX-License-Identifier: MPL-2.0
"""Loss, control variates and destination decisions on supplied independent units."""

from dataclasses import dataclass

import numpy as np

from .operands import array, probability


def preparation_loss(conditional, weights, groups, frozen):
    """Exact finite preparation projection; each row is one conditional mean."""
    m = np.asarray(conditional, dtype=float)
    if m.ndim != 2 or not np.isfinite(m).all():
        raise ValueError("finite conditional means with a reward axis required")
    p = probability(weights, len(m))
    labels = tuple(groups)
    if len(labels) != len(m):
        raise ValueError("missing preparation group")
    projected = np.empty_like(m)
    guess = np.empty_like(m)
    for label in dict.fromkeys(labels):
        selected = np.array([value == label for value in labels])
        mass = p[selected].sum()
        if mass == 0:
            raise ValueError("unprobed preparation group")
        projected[selected] = p[selected] @ m[selected] / mass
        guess[selected] = array(frozen[label], (m.shape[1],))
    discarded, fit_error, residual = m - projected, projected - guess, m - guess
    bias = p @ residual
    moment = residual.T @ (p[:, None] * residual)
    return {
        "projection_loss": discarded.T @ (p[:, None] * discarded),
        "estimator_loss": fit_error.T @ (p[:, None] * fit_error),
        "bias": bias,
        "second_moment": moment,
        "centered_covariance": moment - np.outer(bias, bias),
    }


def response_components(means, preparation_score, weights, dynamic, explicit):
    """Separate the derivative of preparation, of its law at fixed preparation, and of the functional."""
    m, q = map(lambda x: np.asarray(x, dtype=float), (means, preparation_score))
    if (
        m.ndim != 2
        or q.ndim != 2
        or len(q) != len(m)
        or not np.isfinite(m).all()
        or not np.isfinite(q).all()
    ):
        raise ValueError("invalid initial score or observable dimensions")
    p = probability(weights, len(m))
    if np.max(np.abs(p @ q)) > 1e-11:
        raise ValueError("initial score does not preserve normalized mass")
    prep = m.T @ (p[:, None] * q)
    d, e = array(dynamic, prep.shape), array(explicit, prep.shape)
    return prep, d, e, prep + d + e


def signed_error_chain(values, *, logarithmic):
    values = np.asarray(values, dtype=float)
    if (
        values.ndim < 1
        or len(values) < 2
        or not np.isfinite(values).all()
        or (logarithmic and np.any(values <= 0))
    ):
        raise ValueError("the selected signed difference scale lacks support")
    x = np.log(values) if logarithmic else values
    return x[:-1] - x[1:]


@dataclass(frozen=True)
class ControlVariate:
    coefficient: float
    reference_mean: float
    reference_variance_of_mean: float
    calibration_roots: tuple[int, ...]
    setup_cost: float

    def evaluate(self, roots, outcome, control):
        if (
            len(roots) < 2
            or len(set(roots)) != len(roots)
            or not set(roots).isdisjoint(self.calibration_roots)
        ):
            raise ValueError(
                "control variate requires disjoint independent evaluation roots"
            )
        y, x = array(outcome, (len(roots),)), array(control, (len(roots),))
        adjusted = y - self.coefficient * (x - self.reference_mean)
        return {
            "estimate": float(adjusted.mean()),
            "paired_root_variance": float(adjusted.var(ddof=1)),
            "variance_of_mean": float(
                adjusted.var(ddof=1) / len(roots)
                + self.coefficient**2 * self.reference_variance_of_mean
            ),
            "direct_estimate": float(y.mean()),
            "direct_variance_of_mean": float(y.var(ddof=1) / len(roots)),
            "setup_cost": self.setup_cost,
        }


def fit_control_variate(
    roots, outcome, control, *, reference_mean, reference_variance_of_mean, setup_cost
):
    if (
        len(roots) < 2
        or len(set(roots)) != len(roots)
        or not np.isfinite(
            [reference_mean, reference_variance_of_mean, setup_cost]
        ).all()
        or min(reference_variance_of_mean, setup_cost) < 0
    ):
        raise ValueError("calibration and independent control reference are required")
    y, x = array(outcome, (len(roots),)), array(control, (len(roots),))
    xc = x - x.mean()
    b = (xc @ (y - y.mean())) / (xc @ xc) if xc @ xc else 0.0
    return ControlVariate(
        float(b), reference_mean, reference_variance_of_mean, tuple(roots), setup_cost
    )


def contrast_decision(intervals, margins):
    if not margins or set(intervals) != set(margins):
        raise ValueError(
            "every signed destination contrast needs its own interval and margin"
        )
    cells = {}
    for key, allowance in margins.items():
        if not np.isfinite(allowance) or allowance < 0:
            raise ValueError("invalid contrast tolerance")
        interval = intervals[key]
        if interval is None:
            cells[key] = "UNEVALUABLE"
            continue
        lo, hi = interval
        if not np.isfinite([lo, hi]).all() or hi < lo:
            raise ValueError("invalid contrast interval")
        cells[key] = (
            "SATISFIED"
            if -allowance <= lo <= hi <= allowance
            else "FALSIFIED"
            if lo > allowance or hi < -allowance
            else "UNRESOLVED"
        )
    return cells


def least_cost_policy(candidates, margins, *, assigned_ids, price_unit, uses):
    """Compare a single known price unit after full equal-service coverage and contrast tests."""
    stages = (
        "setup",
        "acquisition",
        "fit",
        "validation",
        "online",
        "audit",
        "storage",
        "recovery",
        "fallback",
    )
    if (
        not assigned_ids
        or len(set(assigned_ids)) != len(assigned_ids)
        or not price_unit
        or type(uses) is not int
        or uses < 1
    ):
        raise ValueError(
            "freeze the original assignments, cost unit and number of selected uses"
        )
    decisions = {}
    for name, p in candidates.items():
        if (
            set(p["costs"]) != set(stages)
            or tuple(p["assigned_ids"]) != tuple(assigned_ids)
            or p["price_unit"] != price_unit
        ):
            raise ValueError("cost scope or original service denominator changed")
        checks = contrast_decision(p["intervals"], margins)
        costs = p["costs"]
        if any(v is not None and (not np.isfinite(v) or v < 0) for v in costs.values()):
            raise ValueError("invalid stage cost")
        verified_uses = p["independently_delivered_uses"]
        eligible = (
            all(s == "SATISFIED" for s in checks.values())
            and all(c is not None for c in costs.values())
            and p["matched_service"]
            and verified_uses >= uses
        )
        total = (
            (
                sum(
                    costs[k] for k in stages if k not in ("online", "audit", "fallback")
                )
                + uses * sum(costs[k] for k in ("online", "audit", "fallback"))
            )
            if eligible
            else None
        )
        decisions[name] = {
            "eligible": bool(eligible),
            "contrasts": checks,
            "cost": total,
            "price_unit": price_unit,
        }
    available = [v["cost"] for v in decisions.values() if v["eligible"]]
    return {
        "policies": decisions,
        "cheapest": [
            k for k, v in decisions.items() if available and v["cost"] == min(available)
        ],
        "disposition": "MATCHED_SERVICE" if available else "UNRESOLVED",
    }
