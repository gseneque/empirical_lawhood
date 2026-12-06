# SPDX-License-Identifier: MPL-2.0
"""MF-ENS binary batch continuation and its prerequisite/cost adaptation."""

from itertools import product
import math


def binary_batch(prior, positive_low, posterior, terminal, auxiliary):
    # Nguyen et al. eqs. 3–4, conditionally independent candidates and one low fidelity.
    top = sorted(range(len(prior)), key=lambda i: -prior[i])[:terminal]
    if not top:
        return 0.0
    floor = prior[top[-1]]
    other = [i for i in range(len(prior)) if i not in top]

    def gain(i):
        return sum(
            p * max(v - floor, 0)
            for p, v in zip((1 - positive_low[i], positive_low[i]), posterior[i])
        )

    probes = sorted(other, key=lambda i: -gain(i))[:auxiliary]
    total = 0.0
    for bits in product((0, 1), repeat=len(probes)):
        prob = 1.0
        rates = list(prior)
        for i, b in zip(probes, bits):
            prob *= positive_low[i] if b else 1 - positive_low[i]
            rates[i] = posterior[i][b]
        total += prob * sum(sorted(rates, reverse=True)[:terminal])
    return total


def binary_control():
    # Two ambiguous challengers and one terminal slot. Enumerate both binary returns independently.
    val = binary_batch(
        [0.6, 0.5, 0.4], [0.5, 0.5, 0.25], [(0.6, 0.6), (0.2, 0.8), (0.3, 0.7)], 1, 2
    )
    exact = 0.5 * 0.75 * 0.6 + 0.5 * 0.25 * 0.7 + 0.5 * 0.75 * 0.8 + 0.5 * 0.25 * 0.8
    if not math.isclose(val, exact, abs_tol=1e-14):
        raise ValueError("Binary two-stage batch expectation differs")
    return {"computed": val, "exhaustive": exact}
