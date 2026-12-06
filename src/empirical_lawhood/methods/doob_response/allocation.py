# SPDX-License-Identifier: MPL-2.0
"""Finite effects and balanced allocation for an explicitly identified contrast."""

from dataclasses import dataclass
from math import isfinite, sqrt

import numpy as np

from .operands import array, probability


def finite_mutation_split(p_w, p_m, g_w, g_m, *, correspondence):
    if not correspondence:
        raise ValueError("an independently justified common correspondence is required")
    w = probability(p_w, len(p_w))
    m = probability(p_m, len(w))
    gw, gm = (array(x, (len(w),)) for x in (g_w, g_m))
    if np.any((w > 0) != (m > 0)):
        raise ValueError("unsupported counterfactual across preparation supports")
    dp, dg = m - w, gm - gw
    return {
        "total": float(m @ gm - w @ gw),
        "preparation_first": [float(dp @ gw), float(m @ dg)],
        "conditional_first": [float(w @ dg), float(dp @ gm)],
        "interaction": float(dp @ dg),
    }


@dataclass(frozen=True)
class AllocationProposal:
    preparations: int
    continuations: int
    variance: float
    cost: float
    interior_continuations: float | None


def paired_effect_error(wild_type, mutant, *, paired_errors=None):
    """Triangle enclosure for two arm errors, or the actually paired contrast errors."""
    if not np.isfinite([wild_type, mutant]).all() or min(wild_type, mutant) < 0:
        raise ValueError(
            "separately justified nonnegative arm error bounds are required"
        )
    result = {"triangle_bound": float(wild_type + mutant), "paired_signed_errors": None}
    if paired_errors is not None:
        e = np.asarray(paired_errors, dtype=float)
        if e.ndim != 2 or e.shape[1] != 2 or len(e) < 2 or not np.isfinite(e).all():
            raise ValueError(
                "preserve both aligned errors on each independent matched pair"
            )
        result["paired_signed_errors"] = (e[:, 1] - e[:, 0]).tolist()
    return result


def propose_sampling_allocation(
    vp, vd, cp, cd, budget, *, minimum_preparations=2, fixed_cost=0.0
):
    if (
        not all(map(isfinite, (vp, vd, cp, cd, budget, fixed_cost)))
        or min(vp, vd, fixed_cost) < 0
        or min(cp, cd) <= 0
        or type(minimum_preparations) is not int
        or minimum_preparations < 1
    ):
        raise ValueError(
            "invalid balanced replication costs, variances or independence constraint"
        )
    available = budget - fixed_cost
    maximum = int(np.floor((available / minimum_preparations - cp) / cd))
    if maximum < 1:
        raise ValueError("insufficient budget for the minimum independent preparations")
    interior = sqrt(vd * cp / (vp * cd)) if vp > 0 and vd > 0 else None
    best = None
    for m in range(1, maximum + 1):
        n = int(np.floor(available / (cp + m * cd)))
        cost = fixed_cost + n * (cp + m * cd)
        if n < minimum_preparations or cost > budget:
            continue
        variance = (vp + vd / m) / n
        key = (variance, -m if vp == 0 and vd > 0 else m, cost)
        if best is None or key < best[0]:
            best = key, AllocationProposal(n, m, variance, cost, interior)
    if best is None:
        raise ValueError("no integer allocation within budget")
    return best[1]


def tape_components(values):
    """Variance components for a *paired contrast* on balanced independent future tapes."""
    y = np.asarray(values, dtype=float)
    if y.ndim != 2 or min(y.shape) < 2 or not np.isfinite(y).all():
        raise ValueError(
            "at least two independent preparations and two conditional tapes are required"
        )
    n, m = y.shape
    vd = y.var(axis=1, ddof=1).mean()
    vp = y.mean(axis=1).var(ddof=1) - vd / m
    return {
        "preparations": n,
        "tapes": m,
        "within": float(vd),
        "between": float(vp),
        "population_allocation_identified": bool(vp >= 0),
        "predicted_variance_by_tapes": {
            str(j): float((vp + vd / j) / n) for j in (1, 2, 4) if j <= m
        },
        "empirical_shared_subset_variance": {
            str(j): float(y[:, :j].mean(axis=1).var(ddof=1) / n)
            for j in (1, 2, 4)
            if j <= m
        },
    }


def finite_frame(y, x, n, *, half_width=0.00025):
    """Plan the original finite frame under equal-probability sampling without replacement."""
    y, x = np.asarray(y, dtype=float), np.asarray(x, dtype=float)
    N = len(y)
    if (
        y.ndim != 1
        or x.shape != y.shape
        or not np.isfinite([y, x]).all()
        or not 1 <= n <= N
        or N < 2
        or half_width <= 0
    ):
        raise ValueError("invalid finite-frame benchmark")
    variances = [float(z.var(ddof=1)) for z in (y, y - x)]

    def design(v, j):
        return (1 - j / N) * v / j

    return {
        "assigned": N,
        "draws": n,
        "frame_mean": float(y.mean()),
        "auxiliary_mean": float(x.mean()),
        "design_variance": [design(v, n) for v in variances],
        "variance_ratio": variances[1] / variances[0] if variances[0] else None,
        "minimum_roots_at_risk_005": [
            next(j for j in range(1, N + 1) if design(v, j) <= 0.05 * half_width**2)
            for v in variances
        ],
        "half_width": half_width,
        "interval_basis": "original Chebyshev risk 0.05 conditional on the fully revealed frame",
    }
