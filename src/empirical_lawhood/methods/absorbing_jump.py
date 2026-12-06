# SPDX-License-Identifier: MPL-2.0
"""Absorbing CTMC references, independent event sampling and waiting-time inference."""

from dataclasses import dataclass
import numpy as np
from scipy.linalg import expm
from scipy.special import logsumexp


@dataclass(frozen=True)
class AbsorbingModel:
    """Transient row generator and nonnegative exit-rate columns, in one clock."""
    generator: np.ndarray
    exits: np.ndarray

    def __post_init__(self):
        q, r = np.array(self.generator, dtype=float, copy=True), np.array(self.exits, dtype=float, copy=True)
        if q.ndim != 2 or q.shape[0] != q.shape[1] or not len(q):
            raise ValueError("transient generator must be a nonempty square matrix")
        if r.ndim != 2 or r.shape[0] != len(q) or not r.shape[1]:
            raise ValueError("exit columns must match the transient state census")
        if not np.isfinite(q).all() or not np.isfinite(r).all():
            raise ValueError("all rates must be finite")
        off = q.copy()
        np.fill_diagonal(off, 0)
        if (off < 0).any() or (r < 0).any() or (np.diag(q) > 0).any():
            raise ValueError("off-diagonal and exit rates must be nonnegative")
        if not np.allclose(q.sum(axis=1) + r.sum(axis=1), 0, atol=1e-12, rtol=1e-12):
            raise ValueError("generator and exits must conserve probability")
        q.setflags(write=False)
        r.setflags(write=False)
        object.__setattr__(self, "generator", q)
        object.__setattr__(self, "exits", r)


def absorbing_reference(model, horizon):
    """Finite-horizon backward solution, censor mass and untruncated mean if finite.

    Matrix exponentials integrate the backward equations, including singular
    generators. No inverse is used for finite-horizon probabilities or clocks.
    """
    if not np.isfinite(horizon) or horizon < 0:
        raise ValueError("horizon must be finite and nonnegative")
    q, r = model.generator, model.exits
    n, m = r.shape
    augmented = np.zeros((n + m + 1, n + m + 1))
    augmented[:n, :n] = q
    augmented[:n, n:n + m] = r
    augmented[:n, -1] = 1
    solved = expm(augmented * horizon)
    fate = solved[:n, n:n + m]
    survival = solved[:n, :n].sum(axis=1)
    clock = solved[:n, -1]
    if not np.allclose(fate.sum(axis=1) + survival, 1, atol=2e-10):
        raise ArithmeticError("finite backward solution lost probability mass")
    mean = None
    try:
        eventual = np.linalg.solve(-q, r)
        candidate = np.linalg.solve(-q, np.ones(n))
        if np.allclose(eventual.sum(axis=1), 1, atol=1e-9) and np.all(candidate >= 0):
            mean = candidate
    except np.linalg.LinAlgError:
        pass
    return {"fate": fate, "unresolved": survival, "restricted_mean_time": clock,
            "mean_time": mean}


def sample_absorption(model, initial_state, rng, horizon, *, maximum_events=100000):
    """Gillespie sampler independent of the backward matrix implementation.

    Outcome -1 is genuine censoring; -2 is the declared computational event cap.
    A capped path cannot become a successful fate or a physical censoring event.
    """
    if not np.isfinite(horizon) or horizon < 0 or type(initial_state) not in (int, np.int64, np.int32):
        raise ValueError("invalid horizon or initial state")
    if not 0 <= initial_state < len(model.generator) or maximum_events < 1:
        raise ValueError("invalid state or event limit")
    state, elapsed = int(initial_state), 0.0
    for event in range(maximum_events):
        rates = np.concatenate((model.generator[state].copy(), model.exits[state]))
        rates[state] = 0
        total = float(rates.sum())
        if total == 0:
            return -1, float(horizon), event
        wait = float(rng.exponential(1 / total))
        if elapsed + wait > horizon:
            return -1, float(horizon), event
        elapsed += wait
        destination = int(rng.choice(len(rates), p=rates / total))
        if destination >= len(model.generator):
            return destination - len(model.generator), elapsed, event + 1
        state = destination
    return -2, elapsed, maximum_events


def waiting_posterior(prior, rates, elapsed, *, entered=True):
    """Posterior for aliased exponential preparation modes from an observed wait."""
    prior, rates = np.asarray(prior, dtype=float), np.asarray(rates, dtype=float)
    if (prior.ndim != 1 or rates.shape != prior.shape or not np.isfinite(prior).all()
            or not np.isfinite(rates).all() or (prior < 0).any() or (rates <= 0).any()
            or not np.isclose(prior.sum(), 1) or not np.isfinite(elapsed) or elapsed < 0):
        raise ValueError("invalid preparation probability, rate or elapsed time")
    with np.errstate(divide="ignore"):
        weights = np.log(prior) - rates * elapsed
    if entered:
        weights += np.log(rates)
    normalizer = logsumexp(weights)
    if not np.isfinite(normalizer):
        raise ValueError("observed history has no probability under the supplied preparation")
    return np.exp(weights - normalizer)


def entry_selected_prior(prior, rates, cutoff):
    """Present-only mixture among entries by a fixed cutoff, without their wait."""
    waiting_posterior(prior, rates, cutoff, entered=False)
    weights = np.asarray(prior, float) * (-np.expm1(-np.asarray(rates, float) * cutoff))
    if weights.sum() <= 0:
        raise ValueError("entry population is empty")
    return weights / weights.sum()
