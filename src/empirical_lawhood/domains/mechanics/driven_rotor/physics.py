# SPDX-License-Identifier: MPL-2.0
"""Forward acquisition of velocity and the accumulated weighted velocity integral."""

from functools import lru_cache

import numpy as np
from scipy.integrate import quad, quad_vec


def a(t):
    return -np.expm1(-t)


def sigma(t):
    if t < 0 or not np.isfinite(t):
        raise ValueError("invalid rotor horizon")
    if t < 0.01:
        return quad(lambda s: a(s) ** 2, 0.0, t, epsabs=1e-30)[0]
    return t - 2 * a(t) + a(2 * t) / 2


def integrated_decay(rate, dt):
    return -np.expm1(-rate * dt) / rate


@lru_cache(maxsize=2048)
def transition(left, right, gamma):
    """Exact affine map and stochastic covariance of (v, A, v0) over one interval."""
    if (
        not 0 <= left < right
        or not np.isfinite([left, right, gamma]).all()
        or gamma <= 0
    ):
        raise ValueError("invalid interval or friction")
    dt = right - left
    decay = np.exp(-gamma * dt)

    def integral_weight(s):
        lag = right - s
        return -integrated_decay(gamma, lag) + 2 * np.exp(-s) * integrated_decay(
            1 + gamma, lag
        )

    h = integral_weight(left)
    f = np.array([[decay, 0.0, 0.0], [h, 1.0, 0.0], [0.0, 0.0, 1.0]])
    offset = np.array(
        [
            integrated_decay(gamma, dt),
            (-dt + 2 * np.exp(-left) * a(dt) - h) / gamma,
            0.0,
        ]
    )

    def integrand(s):
        kernel = np.array([np.exp(-gamma * (right - s)), integral_weight(s)])
        return 2 * gamma * np.outer(kernel, kernel)

    q = np.zeros((3, 3))
    q[:2, :2] = quad_vec(integrand, left, right, epsabs=1e-14, epsrel=1e-13)[0]
    for value in (f, offset, q):
        value.setflags(write=False)
    return f, offset, q


def draws(first, count, columns, purpose):
    """Independent Philox key per purpose and one fixed counter range per root."""
    if first < 0 or count < 1 or not 1 <= columns <= 1024 or not 0 <= purpose < 65536:
        raise ValueError("invalid root range or stream")
    stride = 256  # 1024 uint64 per root, independent of requested prefix length
    bitgen = np.random.Philox(
        key=0xD00B202611290000 + purpose, counter=int(first) * stride
    )
    bits = bitgen.random_raw(count * stride * 4).reshape(count, stride * 4)
    width = columns + columns % 2
    uniform = ((bits[:, :width] >> np.uint64(12)).astype(float) + 0.5) * 2.0**-52
    radii = np.sqrt(-2 * np.log(uniform[:, 0::2]))
    phases = 2 * np.pi * uniform[:, 1::2]
    z = np.empty_like(uniform)
    z[:, 0::2], z[:, 1::2] = radii * np.cos(phases), radii * np.sin(phases)
    return z[:, :columns]


def propagate(state, left, right, gamma, force, normals):
    f, offset, q = transition(left, right, gamma)
    # Fixed coordinate order couples the same standardized innovations across arms.
    z = np.asarray(state) @ f.T + force * offset
    z[:, :2] += normals @ np.linalg.cholesky(q[:2, :2]).T
    return z


def outcome(state, t):
    v, integral, initial = state.T
    return integral + sigma(t) - a(t) * (v - initial)


def acquire(options, first, count, frozen):
    from .extension import design_parameters

    settings = design_parameters(options)
    if frozen is not None and frozen["model"]["parameters"] != settings:
        raise ValueError("changed frozen rotor")
    times = tuple(map(float, settings["horizons"]))
    steps = tuple(map(float, settings["friction_steps"]))
    gamma = (1.0, *(1 + sign * h for h in steps for sign in (-1, 1)))
    v0 = draws(first, count, 1, 0)[:, 0]
    # An independent uniform angle is part of preparation and has no feedback on v.
    from scipy.special import ndtr

    angle = 2 * np.pi * ndtr(draws(first, count, 1, 1)[:, 0])
    init = np.column_stack((v0, np.zeros(count), v0))
    base = np.repeat(init[None, ...], len(gamma), axis=0)
    eq = base.copy()
    ordinary, martingale, equilibrium, endpoints = [], [], [], []
    previous = 0.0
    for i, t in enumerate(times):
        if t > previous:
            normal = draws(first, count, 2, 32 + i)
            for j, rate in enumerate(gamma):
                base[j] = propagate(base[j], previous, t, rate, 1.0, normal)
                eq[j] = propagate(eq[j], previous, t, rate, 0.0, normal)
        ordinary.append(np.column_stack([outcome(z, t) for z in base]))
        martingale.append(
            np.column_stack([z[:, 1] - a(t) * z[:, 0] + t - a(t) for z in base])
        )
        equilibrium.append(np.column_stack([outcome(z, t) for z in eq]))
        endpoints.append(base[0, :, :2].copy())
        previous = t
    all_j = np.stack(ordinary, axis=1)
    return {
        "clock": settings["clock"],
        "root_failures": [],
        "native_intervals": count * sum(t > 0 for t in times) * 2 * len(gamma),
        "arms": list(gamma),
        "coupling": "shared v0 and standardized joint velocity-integral innovations",
        "streams": {
            "generator": "Philox/Box-Muller",
            "initial": 0,
            "angle": 1,
            "sensor": 2,
            "interval_purposes": [32 + i for i, t in enumerate(times) if t > 0],
        },
    }, {
        "root": np.arange(first, first + count, dtype="<i8"),
        "v0": v0,
        "sign_v0": np.sign(v0),
        "initial_angle": angle,
        "noisy_v0": v0 + draws(first, count, 1, 2)[:, 0],
        "j_by_horizon": all_j[:, :, 0],
        "perturbed": all_j[:, :, 1:],
        "martingale": np.stack(martingale, axis=1),
        "equilibrium": np.stack(equilibrium, axis=1),
        "oracle_velocity_integral": np.stack(endpoints, axis=1),
    }
