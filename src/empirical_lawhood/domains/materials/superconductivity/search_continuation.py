# SPDX-License-Identifier: MPL-2.0
"""Costed continuation over superconductivity screening conditions."""
import numpy as np

def select_action(evidence, rates, aux, terminal):
    from empirical_lawhood.domains.materials.superconductivity.search_conditions import ACTIONS, passes

    jobs = []
    for u, obs in sorted(evidence.items()):
        if any(not passes(k, v) for k, v in obs.items()):
            continue
        pending = tuple(j for j, k in enumerate(ACTIONS) if k not in obs)
        if not pending:
            continue
        a = sum(j != 2 for j in pending)
        t = int(2 in pending)
        if a > aux or t > terminal:
            continue
        prob = float(np.prod([rates[u][j] for j in pending]))
        jobs.append((u, pending, a, t, prob))
    if not jobs:
        return None

    def batch(items, a, t):
        # A simultaneous remainder pays every prerequisite. Prioritize fraction of remaining resources.
        result = 0.0
        for u, na, nt, p in sorted(
            items,
            key=lambda r: (
                -r[3] / max(1e-12, r[1] / max(1, a) + r[2] / max(1, t)),
                r[0],
            ),
        ):
            if na <= a and nt <= t:
                a -= na
                t -= nt
                result += p
        return result

    best = None
    for u, pending, a, t, p in jobs:
        others = [(v, n, m, q) for v, _, n, m, q in jobs if v != u]
        for j in pending:
            ca = int(j != 2)
            ct = int(j == 2)
            prob = float(rates[u][j])
            failure = batch(others, aux - ca, terminal - ct)
            success = (
                1 + failure
                if len(pending) == 1
                else batch(
                    [*others, (u, a - ca, t - ct, p / prob)], aux - ca, terminal - ct
                )
            )
            val = prob * success + (1 - prob) * failure
            key = (-round(val, 12), -len(evidence[u]), u, j)
            if best is None or key < best[0]:
                best = (key, u, ACTIONS[j])
    return best[1:]
