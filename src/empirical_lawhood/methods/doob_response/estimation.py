# SPDX-License-Identifier: MPL-2.0
"""Development-only least squares on explicitly supplied causal observation columns."""

from dataclasses import dataclass

import numpy as np

from .operands import array, axis


@dataclass(frozen=True)
class CausalDesign:
    roots: tuple[int, ...]
    names: tuple[str, ...]
    values: np.ndarray
    latest_times: tuple[float, ...]
    cutoff: float
    roles: tuple[str, ...]

    def __post_init__(self):
        roots, names = tuple(self.roots), axis(self.names, allow_empty=True)
        if (
            not roots
            or any(type(r) is not int or r < 0 for r in roots)
            or len(set(roots)) != len(roots)
            or not np.isfinite(self.cutoff)
            or len(self.latest_times) != len(names)
            or len(self.roles) != len(names)
            or any(not np.isfinite(t) or t > self.cutoff for t in self.latest_times)
            or any(r != "receiver-observation" for r in self.roles)
        ):
            raise ValueError("invalid root census, future frame or restricted feature")
        object.__setattr__(self, "roots", roots)
        object.__setattr__(self, "names", names)
        object.__setattr__(self, "values", array(self.values, (len(roots), len(names))))


@dataclass(frozen=True)
class TrainingOutcome:
    roots: tuple[int, ...]
    values: np.ndarray
    split: str
    arm: str


@dataclass(frozen=True)
class FrozenEstimator:
    names: tuple[str, ...]
    development: tuple[int, ...]
    coefficients: np.ndarray
    rank: int
    intercept: bool
    ridge: float

    def predict(self, data, *, disjoint=True):
        if data.names != self.names or (
            disjoint and not set(self.development).isdisjoint(data.roots)
        ):
            raise ValueError(
                "frozen feature identity or independent-root split changed"
            )
        x = (
            np.column_stack((np.ones(len(data.roots)), data.values))
            if self.intercept
            else data.values
        )
        return x @ self.coefficients


def _fit(data, outcome, development, names, *, intercept, ridge):
    if (
        type(outcome) is not TrainingOutcome
        or outcome.split != "development"
        or outcome.arm != "nominal"
        or outcome.roots != data.roots
    ):
        raise ValueError(
            "outcome must come from the original development roots and their nominal arm"
        )
    y = np.asarray(outcome.values, dtype=float)
    if (
        tuple(development) != data.roots
        or tuple(names) != data.names
        or y.ndim != 2
        or y.shape[0] != len(data.roots)
        or not np.isfinite(y).all()
        or not np.isfinite(ridge)
        or ridge < 0
    ):
        raise ValueError(
            "fit requires the original development census, receiver features and finite targets"
        )
    x = np.column_stack((np.ones(len(y)), data.values)) if intercept else data.values
    rank = int(np.linalg.matrix_rank(x))
    if ridge:
        penalty = np.eye(x.shape[1]) * np.sqrt(ridge)
        if intercept:
            penalty[0, 0] = 0.0
        x = np.vstack((x, penalty))
        y = np.vstack((y, np.zeros((x.shape[1], y.shape[1]))))
    coefficients = np.linalg.lstsq(x, y, rcond=None)[0]
    return FrozenEstimator(data.names, data.roots, coefficients, rank, intercept, ridge)


def estimate_preparation_projection(data, outcome, development, names):
    return _fit(data, outcome, development, names, intercept=True, ridge=0.0)


def fit_history_consequences(
    innovations, centered_outcome, development, names, *, ridge=0.0
):
    return _fit(
        innovations, centered_outcome, development, names, intercept=False, ridge=ridge
    )


def at_risk_intensities(counts, exposure, *, minimum_time=0.0):
    """Per-bin counts over all at-risk time, including censored zero-event spells."""
    n = np.asarray(counts)
    t = np.asarray(exposure, dtype=float)
    if (
        n.dtype.kind not in "iu"
        or n.shape != t.shape
        or np.any(n < 0)
        or np.any(t < 0)
        or not np.isfinite(t).all()
        or np.any((t == 0) & (n != 0))
        or not np.isfinite(minimum_time)
        or minimum_time < 0
    ):
        raise ValueError("counts and original at-risk exposure disagree")
    usable = (t > 0) & (t >= minimum_time)
    return np.divide(n, t, out=np.zeros_like(t), where=usable), usable


def compensated_features(basis_before, events, intensities, durations):
    """Piecewise-constant predictable basis and intensity, intervals including the right-censor tail."""
    psi, dn, k, dt = (
        np.asarray(v, dtype=float)
        for v in (basis_before, events, intensities, durations)
    )
    if (
        psi.ndim != 3
        or dn.shape != psi.shape[:2]
        or k.shape != dn.shape
        or dt.shape != (len(dn),)
        or any(not np.isfinite(x).all() for x in (psi, dn, k, dt))
        or np.any(k < 0)
        or np.any(dt <= 0)
        or np.any((dn != 0) & (dn != 1))
        or np.any(dn.sum(axis=1) > 1)
        or np.any((dn > 0) & (k == 0))
    ):
        raise ValueError("invalid exposure, support or unencoded simultaneous events")
    return np.einsum("tef,te->f", psi, dn - k * dt[:, None])
