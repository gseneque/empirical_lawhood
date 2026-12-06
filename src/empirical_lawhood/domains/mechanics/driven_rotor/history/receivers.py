# SPDX-License-Identifier: MPL-2.0
"""Gaussian conditioning using the receiver's supplied observation columns only."""

from functools import lru_cache

import numpy as np
from scipy.integrate import quad

from ..physics import a, sigma, transition

VIEWS = (
    "physical",
    "latest",
    "last-2",
    "last-4",
    "last-8",
    "recursive",
    "full-history",
)
INITIAL = np.array([[1.0, 0.0, 1.0], [0.0, 0.0, 0.0], [1.0, 0.0, 1.0]])


def destination(state, issue, horizon, gamma):
    f, offset, _ = transition(issue, horizon, gamma)
    terminal = state @ f.T + offset
    return terminal @ np.array([-a(horizon), 1.0, a(horizon)]) + sigma(horizon)


def observation_update(mean, p, y, variance):
    if not np.isfinite(variance) or variance < 0:
        raise ValueError("invalid sensor variance")
    innovation = y - mean[:, 0]
    v = p[0, 0] + variance
    if v == 0.0:
        if np.max(np.abs(innovation)) > 1e-12:
            raise ValueError("observation outside deterministic support")
        return mean, p
    if v < 0:
        raise ValueError("negative innovation variance")
    gain = p[:, 0] / v
    adjustment = np.eye(3)
    adjustment[:, 0] -= gain
    post = adjustment @ p @ adjustment.T + variance * np.outer(gain, gain)
    if np.linalg.eigvalsh(post)[0] < -1e-11 * max(1.0, np.linalg.norm(p, 2)):
        raise ArithmeticError("update lost covariance positivity")
    return mean + innovation[:, None] * gain, (post + post.T) / 2


def recursive(y, times, issue, variance, *, present=None):
    """All roots share the supplied clock and observation-availability policy."""
    y = np.asarray(y, dtype=float)
    times = np.asarray(times, dtype=float)
    if (
        y.ndim != 2
        or times.shape != (y.shape[1],)
        or np.any(np.diff(times) <= 0)
        or not np.isfinite(times).all()
        or np.any((times < 0) | (times > issue))
    ):
        raise ValueError("invalid or future observation clock")
    mask = np.ones(len(times), dtype=bool) if present is None else np.asarray(present)
    if (
        mask.shape != times.shape
        or mask.dtype != bool
        or not np.isfinite(y[:, mask]).all()
    ):
        raise ValueError("invalid observation availability")
    mean, p, previous = np.zeros((len(y), 3)), INITIAL.copy(), 0.0
    for j, t in enumerate(times):
        if t > previous:
            f, offset, q = transition(previous, t, 1.0)
            mean, p = mean @ f.T + offset, f @ p @ f.T + q
        if mask[j]:
            mean, p = observation_update(mean, p, y[:, j], variance)
        previous = t
    if previous < issue:
        f, offset, q = transition(previous, issue, 1.0)
        mean, p = mean @ f.T + offset, f @ p @ f.T + q
    return mean, p


@lru_cache(maxsize=256)
def _dense_operands(times, issue, variance):
    """Stationary velocity covariance and direct integration of the accrued functional."""
    t = np.array(times)
    c = np.exp(-np.abs(t[:, None] - t)) + np.eye(len(t)) * variance
    cov_area = [
        quad(
            lambda u: (2 * np.exp(-u) - 1) * np.exp(-abs(u - s)),
            0.0,
            issue,
            points=[s],
            epsabs=1e-14,
        )[0]
        for s in t
    ]
    cross = np.array([np.exp(t - issue), cov_area, np.exp(-t)])
    mean = np.array(
        [a(issue), quad(lambda u: (2 * np.exp(-u) - 1) * a(u), 0.0, issue)[0], 0.0]
    )
    return mean, np.linalg.solve(c, cross.T)


def dense(y, times, issue, variance):
    if (
        len(times) != y.shape[1]
        or not len(times)
        or not np.all(np.isfinite(y))
        or np.any(np.diff(times) <= 0)
        or np.any(np.asarray(times) > issue)
        or min(times) < 0
        or not np.isfinite(variance)
        or variance < 0
    ):
        raise ValueError("dense receiver requires its allowed causal observations")
    mean, weights = _dense_operands(tuple(times), issue, variance)
    return mean + (y - a(np.asarray(times))) @ weights
