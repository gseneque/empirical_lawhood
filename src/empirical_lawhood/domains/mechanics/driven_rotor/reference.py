# SPDX-License-Identifier: MPL-2.0
"""Independent backward and forward-mean adjudications of the fixed rotor functional."""

import numpy as np
from scipy.integrate import quad

from .physics import a, sigma

VIEWS = ("full", "sign", "noisy", "absent")
UNRESOLVED_PREPARATION = (0.0, 1 - 2 / np.pi, 0.5, 1.0)


def forward_mean(t, gamma, force=1.0):
    def velocity(s):
        return force * -np.expm1(-gamma * s) / gamma

    return quad(
        lambda s: (2 * np.exp(-s) - 1) * velocity(s) + a(s) ** 2, 0.0, t, epsabs=1e-14
    )[0] - a(t) * velocity(t)


def physical_response(t, force=1.0):
    # Differentiate velocity via its independent impulse integral at unit friction.
    def derivative(s):
        return -force * quad(lambda u: u * np.exp(-u), 0.0, s, epsabs=1e-14)[0]

    return quad(lambda s: (2 * np.exp(-s) - 1) * derivative(s), 0.0, t, epsabs=1e-14)[
        0
    ] - a(t) * derivative(t)


def exact(t):
    entropy, prep = sigma(t), a(t) ** 2
    response = physical_response(t)
    if abs(response - entropy) > 1e-11 * max(1.0, entropy):
        raise ArithmeticError(
            "independent physical perturbation and additive-class overlap disagree"
        )
    variances = [2 * entropy + prep * q for q in UNRESOLVED_PREPARATION]
    return {
        "mean": -prep / 2,
        "sigma": entropy,
        "C0": prep,
        "Cd": 2 * entropy,
        "R": response,
        "I": entropy / 2,
        "q": list(UNRESOLVED_PREPARATION),
        "V": variances,
        "eta": [
            2 * response**2 / (v * entropy) if entropy else None for v in variances
        ],
    }
