# SPDX-License-Identifier: MPL-2.0
"""Finite Gaussian observation and response calculations with explicit operands.

The dense conditioning and recursive filter have independent implementations.
Neither function infers the physical applicability of its supplied covariance.
"""

import numpy as np
from scipy.stats import chi2, norm


def dense_conditional(observed, observation_covariance, cross_covariance, covariance):
    """Condition a zero-mean joint Gaussian on an ordered observation vector."""
    y = np.asarray(observed, dtype=float)
    c = np.asarray(observation_covariance, dtype=float)
    k = np.asarray(cross_covariance, dtype=float)
    p = np.asarray(covariance, dtype=float)
    if (y.ndim != 1 or c.shape != (len(y), len(y)) or k.ndim != 2
            or k.shape[1] != len(y) or p.shape != (k.shape[0], k.shape[0])
            or any(not np.isfinite(v).all() for v in (y, c, k, p))):
        raise ValueError("finite Gaussian operands have incompatible dimensions")
    if not np.allclose(c, c.T, rtol=0, atol=1e-12) or not np.allclose(p, p.T, rtol=0, atol=1e-12):
        raise ValueError("Gaussian covariance operands must be symmetric")
    np.linalg.cholesky(c)
    mean = k @ np.linalg.solve(c, y)
    conditional = p - k @ np.linalg.solve(c, k.T)
    conditional = (conditional + conditional.T) / 2
    if np.linalg.eigvalsh(conditional).min() < -1e-12 * max(1.0, np.linalg.norm(p, ord=2)):
        raise ValueError("supplied cross covariance does not define a joint Gaussian law")
    return mean, conditional


def stationary_sum_filter(observed, rates, intervals):
    """Exact filter for independent unit-variance OU coordinates, observed in sum."""
    y, rates, intervals = (np.asarray(v, dtype=float) for v in (observed, rates, intervals))
    if (y.ndim != 1 or rates.ndim != 1 or intervals.shape != (len(y) - 1,)
            or not len(y) or not len(rates) or np.any(rates <= 0)
            or np.any(intervals <= 0)
            or any(not np.isfinite(v).all() for v in (y, rates, intervals))):
        raise ValueError("filter needs finite ordered observations and positive rates")
    mean, covariance = np.zeros(len(rates)), np.eye(len(rates))
    ones = np.ones(len(rates))
    for i, sample in enumerate(y):
        if i:
            decay = np.exp(-rates * intervals[i - 1])
            mean *= decay
            covariance = covariance * np.outer(decay, decay) + np.diag(1 - decay**2)
        gain = covariance @ ones / (ones @ covariance @ ones)
        mean += gain * (sample - ones @ mean)
        covariance -= np.outer(gain, ones @ covariance)
        covariance = (covariance + covariance.T) / 2
    return mean, covariance


def gaussian_rms_interval(errors, *, alpha):
    """Exact scale interval for independent, zero-mean Gaussian errors.

The known zero mean uses N degrees of freedom. A fitted or biased error is
outside this method's contract. Correlated nested outcomes are not roots.
"""
    x = np.asarray(errors, dtype=float)
    if x.ndim != 1 or not len(x) or not np.isfinite(x).all() or not 0 < alpha < 1:
        raise ValueError("Gaussian scale requires finite roots and a valid alpha")
    total = float(x @ x)
    n = len(x)
    return {
        "estimate": float(np.sqrt(total / n)),
        "lower": float(np.sqrt(total / chi2.ppf(1 - alpha / 2, n))),
        "upper": float(np.sqrt(total / chi2.ppf(alpha / 2, n))),
        "alpha": alpha,
        "independent_roots": n,
        "degrees_of_freedom": n,
        "mean_assumption": "KNOWN_ZERO_GAUSSIAN",
    }


def standard_normal_moment_checks(total, squared_total, count, *, alpha_each):
    """Independent-draw checks of mean zero and variance one from sufficient sums."""
    if (type(count) is not int or count < 2 or not 0 < alpha_each < 1
            or not np.isfinite([total, squared_total]).all()):
        raise ValueError("moment checks require finite sums and independent draws")
    mean = total / count
    centered = max(0.0, squared_total - total * total / count)
    mean_half = norm.ppf(1 - alpha_each / 2) / np.sqrt(count)
    variance_interval = [
        centered / chi2.ppf(1 - alpha_each / 2, count - 1),
        centered / chi2.ppf(alpha_each / 2, count - 1),
    ]
    return {
        "draws": count,
        "standardized_mean": float(mean),
        "mean_interval": [float(mean - mean_half), float(mean + mean_half)],
        "variance_interval": [float(v) for v in variance_interval],
        "mean_pass": bool(abs(mean) <= mean_half),
        "variance_pass": bool(variance_interval[0] <= 1 <= variance_interval[1]),
        "alpha_per_check": alpha_each,
    }
