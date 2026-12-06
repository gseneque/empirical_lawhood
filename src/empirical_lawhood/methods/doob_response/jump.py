# SPDX-License-Identifier: MPL-2.0
"""Marked CTMC with piecewise constant rates, residence, event and terminal rewards."""

from dataclasses import dataclass

import numpy as np
from .enclosures import frobenius_bound, marked_enclosure
from scipy.linalg import expm

from .operands import Clock, RewardPanel, array, axis, probability


@dataclass(frozen=True)
class Edge:
    identity: str
    source: str
    target: str
    mark: str


@dataclass(frozen=True)
class JumpReference:
    clock: Clock
    states: tuple[str, ...]
    edges: tuple[Edge, ...]
    rewards: RewardPanel
    rates: np.ndarray  # interval, edge
    residence: np.ndarray  # interval, state, reward
    increments: np.ndarray  # interval, edge, reward
    terminal: np.ndarray  # state, reward
    preparation: np.ndarray

    def __post_init__(self):
        states, edges = axis(self.states), tuple(self.edges)
        axis(e.identity for e in edges)
        for e in edges:
            if (
                e.source not in states
                or e.target not in states
                or not isinstance(e.mark, str)
                or not e.mark.strip()
            ):
                raise ValueError("unknown state or missing mark on an edge")
        n, k, m, s = (
            len(states),
            len(edges),
            len(self.rewards.names),
            len(self.clock.boundaries) - 1,
        )
        object.__setattr__(self, "states", states)
        object.__setattr__(self, "edges", edges)
        for name, shape in (
            ("rates", (s, k)),
            ("increments", (s, k, m)),
            ("residence", (s, n, m)),
            ("terminal", (n, m)),
        ):
            object.__setattr__(self, name, array(getattr(self, name), shape))
        if np.any(self.rates < 0):
            raise ValueError("negative marked intensity")
        object.__setattr__(self, "preparation", probability(self.preparation, n))

    @property
    def endpoints(self):
        return tuple(
            np.array([self.states.index(getattr(e, end)) for e in self.edges])
            for end in ("source", "target")
        )

    def generator(self, segment):
        source, target = self.endpoints
        q = np.zeros((len(self.states), len(self.states)))
        changed = source != target
        np.add.at(q, (source[changed], target[changed]), self.rates[segment, changed])
        np.fill_diagonal(q, -q.sum(axis=1))
        return q

    def backward_block(self, segment):
        n, m = self.terminal.shape
        block = np.zeros((n + m, n + m))
        block[:n, :n] = self.generator(segment)
        flux = self.residence[segment].copy()
        np.add.at(
            flux,
            self.endpoints[0],
            self.rates[segment, :, None] * self.increments[segment],
        )
        block[:n, n:] = flux
        return block


@dataclass(frozen=True)
class OccupancyReference:
    law: JumpReference
    probabilities: np.ndarray
    mass_residual: float

    def at(self, time):
        s = self.law.clock.segment(time)
        if time == self.law.clock.boundaries[-1]:
            return self.probabilities[-1]
        dt = time - self.law.clock.boundaries[s]
        return self.probabilities[s] @ expm(self.law.generator(s) * dt)


def propagate_jump_reference(law):
    rows = [law.preparation]
    for s, (left, right) in enumerate(
        zip(law.clock.boundaries, law.clock.boundaries[1:])
    ):
        rows.append(rows[-1] @ expm((right - left) * law.generator(s)))
    p = np.stack(rows)
    residual = float(np.max(np.abs(p.sum(axis=1) - 1)))
    if residual > 1e-10 or np.min(p) < -1e-12:
        raise ArithmeticError("forward propagation lost probability mass or positivity")
    return OccupancyReference(law, p, residual)


@dataclass(frozen=True)
class JumpBackwardSolution:
    law: JumpReference
    values: np.ndarray
    mean: np.ndarray
    preparation_covariance: np.ndarray

    centered_values: np.ndarray

    def centered_at(self, time):
        s = self.law.clock.segment(time)
        if time == self.law.clock.boundaries[-1]:
            return self.centered_values[-1]
        dt = self.law.clock.boundaries[s + 1] - time
        return _advance(self.law.backward_block(s), dt, self.centered_values[s + 1])

    def at(self, time):
        if time == self.law.clock.boundaries[-1]:
            return self.law.terminal
        return self.centered_at(time) + self.law.terminal[0]

    def consequences(self, segment, time):
        left, right = self.law.clock.boundaries[segment : segment + 2]
        if not left <= time <= right:
            raise ValueError("time outside selected interval")
        source, target = self.law.endpoints
        g = self.centered_at(time)
        return self.law.increments[segment] + (g[target] - g[source])


def _advance(block, dt, end):
    n, m = end.shape
    return expm(dt * block)[:n] @ np.vstack((end, np.eye(m)))


def solve_jump_backward(law):
    times = law.clock.boundaries
    offset = law.terminal[0]
    values = [law.terminal - offset]
    for s in reversed(range(len(times) - 1)):
        values.append(
            _advance(law.backward_block(s), times[s + 1] - times[s], values[-1])
        )
    values = np.stack(values[::-1])
    mean = law.preparation @ values[0]
    centered = values[0] - mean
    return JumpBackwardSolution(
        law, values + offset, mean + offset, centered.T @ (law.preparation[:, None] * centered), values
    )


def supported_log_scores(rates, derivatives):
    k = np.asarray(rates, dtype=float)
    dk = np.asarray(derivatives, dtype=float)
    if (
        dk.shape[:-1] != k.shape
        or dk.ndim != k.ndim + 1
        or not dk.shape[-1]
        or np.any(k < 0)
        or not np.isfinite(k).all()
        or not np.isfinite(dk).all()
    ):
        raise ValueError("invalid rate derivative axes or support")
    if np.any(dk[k == 0] != 0):
        raise ValueError("a support-changing intervention has no log-rate score")
    with np.errstate(over="raise", invalid="raise"):
        return np.divide(dk, k[..., None], out=np.zeros_like(dk), where=k[..., None] > 0)


def jump_bracket(solution, scores, *, tolerance=1e-10):
    """Return conditional joint covariance, edge exposures and their combined error bound."""
    result = marked_enclosure(solution.law, scores, tolerance)
    return result.gram, result.exposure, frobenius_bound(np.r_[result.gram_error.ravel(), result.exposure_error])


def forward_reward_moments(law):
    """Transport state-resolved zeroth, first and second reward moments independently."""
    from scipy.integrate import solve_ivp

    n, m = law.terminal.shape
    width = 1 + m + m * m
    state = np.zeros((n, width))
    state[:, 0] = law.preparation
    source, target = law.endpoints
    for seg, (left, right) in enumerate(
        zip(law.clock.boundaries, law.clock.boundaries[1:])
    ):
        q = law.generator(seg)
        rate, drift, inc = law.rates[seg], law.residence[seg], law.increments[seg]

        def derivative(t, packed):
            v = packed.reshape(n, width)
            out = q.T @ v
            p, first = v[:, 0], v[:, 1 : 1 + m]
            first_out = out[:, 1 : 1 + m]
            second_out = out[:, 1 + m :].reshape(n, m, m)
            first_out += p[:, None] * drift
            cross = first[:, :, None] * drift[:, None, :]
            second_out += cross + cross.transpose(0, 2, 1)
            incoming = first[source, :, None] * inc[:, None, :]
            change = (
                incoming
                + incoming.transpose(0, 2, 1)
                + p[source, None, None] * inc[:, :, None] * inc[:, None, :]
            )
            np.add.at(first_out, target, rate[:, None] * p[source, None] * inc)
            np.add.at(second_out, target, rate[:, None, None] * change)
            return out.ravel()

        solved = solve_ivp(
            derivative,
            (left, right),
            state.ravel(),
            method="DOP853",
            atol=2e-13,
            rtol=2e-12,
        )
        if not solved.success:
            raise ArithmeticError(solved.message)
        state = solved.y[:, -1].reshape(n, width)
    p, first = state[:, 0], state[:, 1 : 1 + m]
    g = law.terminal - law.terminal[0]
    mean = (first + p[:, None] * g).sum(axis=0)
    cross = first.T @ g
    second = (
        state[:, 1 + m :].sum(axis=0).reshape(m, m)
        + cross
        + cross.T
        + g.T @ (p[:, None] * g)
    )
    return mean + law.terminal[0], second - np.outer(mean, mean)


def tilted_mgf(law, theta):
    """Independent forward transform, including self marks and endpoint reward."""
    theta = np.asarray(theta)
    if theta.shape != (law.terminal.shape[1],) or not np.isfinite(theta).all():
        raise ValueError("invalid reward tilt")
    p = law.preparation
    source, target = law.endpoints
    for i, (left, right) in enumerate(
        zip(law.clock.boundaries, law.clock.boundaries[1:])
    ):
        q = law.generator(i).astype(np.result_type(theta.dtype, float))
        np.add.at(
            q, (source, target), law.rates[i] * np.expm1(law.increments[i] @ theta)
        )
        q[np.diag_indices_from(q)] += law.residence[i] @ theta
        p = p @ expm((right - left) * q)
    return p @ np.exp(law.terminal @ theta)
