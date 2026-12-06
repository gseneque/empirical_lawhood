# SPDX-License-Identifier: MPL-2.0
"""Affine diffusions with piecewise constant coefficients and a shared noise axis."""

from dataclasses import dataclass

import numpy as np
from .affine_covariance import dynamic_covariance
from scipy.linalg import expm

from .operands import Clock, RewardPanel, array, axis, covariance


@dataclass(frozen=True)
class LinearReference:
    clock: Clock
    states: tuple[str, ...]
    noise: tuple[str, ...]
    rewards: RewardPanel
    drift: np.ndarray
    offset: np.ndarray
    diffusion: np.ndarray  # B, such that B B.T = 2 D
    reward_linear: np.ndarray  # state by reward
    reward_offset: np.ndarray
    reward_noise: np.ndarray  # Brownian coordinate by reward
    terminal_linear: np.ndarray
    terminal_offset: np.ndarray
    initial_mean: np.ndarray
    initial_covariance: np.ndarray

    def __post_init__(self):
        z, w = axis(self.states), axis(self.noise)
        object.__setattr__(self, "states", z)
        object.__setattr__(self, "noise", w)
        s, n, k, m = (
            len(self.clock.boundaries) - 1,
            len(z),
            len(w),
            len(self.rewards.names),
        )
        for name, shape in (
            ("drift", (s, n, n)),
            ("offset", (s, n)),
            ("diffusion", (s, n, k)),
            ("reward_linear", (s, n, m)),
            ("reward_offset", (s, m)),
            ("reward_noise", (s, k, m)),
            ("terminal_linear", (n, m)),
            ("terminal_offset", (m,)),
            ("initial_mean", (n,)),
        ):
            object.__setattr__(self, name, array(getattr(self, name), shape))
        object.__setattr__(
            self, "initial_covariance", covariance(self.initial_covariance, n)
        )

    def block(self, s):
        n, m = self.terminal_linear.shape
        block = np.zeros((n + 1 + m, n + 1 + m))
        block[:n, :n] = self.drift[s].T
        block[n, :n] = self.offset[s]
        block[:n, n + 1 :] = self.reward_linear[s]
        block[n, n + 1 :] = self.reward_offset[s]
        return block


@dataclass(frozen=True)
class LinearBackwardSolution:
    law: LinearReference
    values: np.ndarray  # time, state + affine intercept, reward
    mean: np.ndarray
    preparation_covariance: np.ndarray
    dynamical_covariance: np.ndarray
    quadrature_error: float

    def at(self, time):
        s = self.law.clock.segment(time)
        if time == self.law.clock.boundaries[-1]:
            return self.values[-1]
        return _propagate(
            self.law.block(s),
            self.law.clock.boundaries[s + 1] - time,
            self.values[s + 1],
        )


def _propagate(block, dt, terminal):
    n, m = terminal.shape
    return expm(block * dt)[:n] @ np.vstack((terminal, np.eye(m)))


def solve_linear_backward(law, *, tolerance=1e-11):
    if not 0 < tolerance < 1:
        raise ValueError("invalid quadrature tolerance")
    clock = law.clock.boundaries
    values = [np.vstack((law.terminal_linear, law.terminal_offset))]
    cd, uncertainty = dynamic_covariance(law, tolerance)
    for s in reversed(range(len(clock) - 1)):
        dt = clock[s + 1] - clock[s]
        block, end = law.block(s), values[-1]
        values.append(_propagate(block, dt, end))
    values = np.stack(values[::-1])
    h, c = values[0, :-1], values[0, -1]
    return LinearBackwardSolution(
        law,
        values,
        law.initial_mean @ h + c,
        h.T @ law.initial_covariance @ h,
        cd,
        float(uncertainty),
    )


def forward_linear_moments(law):
    """Propagate the joint state and accumulated reward directly by a Van Loan block."""
    n, m = law.terminal_linear.shape
    size = n + m
    mean = np.r_[law.initial_mean, np.zeros(m)]
    p = np.zeros((size, size))
    p[:n, :n] = law.initial_covariance
    for s, dt in enumerate(np.diff(law.clock.boundaries)):
        a = np.zeros_like(p)
        a[:n, :n], a[n:, :n] = law.drift[s], law.reward_linear[s].T
        b = np.r_[law.offset[s], law.reward_offset[s]]
        noise = np.vstack((law.diffusion[s], law.reward_noise[s].T))
        affine = np.zeros((size + 1, size + 1))
        affine[:size, :size], affine[:size, -1] = a, b
        mean = expm(dt * affine)[:size] @ np.r_[mean, 1.0]
        van_loan = np.block([[a, noise @ noise.T], [np.zeros_like(a), -a.T]])
        # Compose small forward covariance transitions to avoid the unstable inverse at full time.
        steps = max(0, int(np.ceil(np.log2(max(1.0, dt * np.linalg.norm(a, 1))))))
        transition = expm(np.ldexp(dt, -steps) * van_loan)
        f = transition[:size, :size]
        noise_cov = transition[:size, size:] @ f.T
        for _ in range(steps):
            noise_cov += f @ noise_cov @ f.T
            f = f @ f
        p = f @ p @ f.T + noise_cov
        p = (p + p.T) / 2
    destination = np.column_stack((law.terminal_linear.T, np.eye(m)))
    return destination @ mean + law.terminal_offset, destination @ p @ destination.T


def assess_memory_embedding(
    law,
    amplitudes,
    decays,
    times,
    reference_kernel,
    reference_response,
    *,
    noise_assumption,
):
    """Check a supplied velocity/auxiliary closure and its independent kernel and mean data."""
    a, b, t = map(lambda v: np.asarray(v, dtype=float), (amplitudes, decays, times))
    if (
        a.ndim != 1
        or not len(a)
        or b.shape != a.shape
        or np.any(b <= 0)
        or t.ndim != 1
        or not len(t)
        or np.any(t < 0)
        or not all(np.isfinite(v).all() for v in (a, b, t))
        or len(law.states) < len(a) + 1
        or not isinstance(noise_assumption, str)
        or not noise_assumption.strip()
    ):
        raise ValueError(
            "supply the memory modes, initial prehistory, forcing model and reference times"
        )
    auxiliary = slice(1, 1 + len(a))
    expected = np.zeros((len(a), len(law.states)))
    expected[:, 0] = 1.0
    expected[:, auxiliary] = -np.diag(b)
    if (
        not np.allclose(law.drift[:, auxiliary], expected)
        or not np.allclose(law.drift[:, 0, auxiliary], -a)
        or np.any(law.diffusion[:, auxiliary])
        or np.any(law.offset[:, auxiliary])
    ):
        raise ValueError(
            "auxiliary coordinates must integrate velocity with the supplied exponential decay"
        )
    mean, total = forward_linear_moments(law)
    kernel = np.exp(-np.outer(t, b)) @ a
    return {
        "kernel_error": kernel - array(reference_kernel, t.shape),
        "mean_response_error": mean - array(reference_response, mean.shape),
        "total_covariance": total,
        "noise_assumption": noise_assumption,
        "joint_initial_covariance": law.initial_covariance,
    }


def state_increment_reward(drift, offset, diffusion, weight):
    """Constant state covectors have identical Itô and Stratonovich functionals."""
    a, b, big_b, w = (
        np.asarray(v, dtype=float) for v in (drift, offset, diffusion, weight)
    )
    if w.ndim != 2 or any(not np.isfinite(v).all() for v in (a, b, big_b, w)):
        raise ValueError("this closure requires a finite constant state covector")
    return a.T @ w, b @ w, big_b.T @ w
