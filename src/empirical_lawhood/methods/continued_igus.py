# SPDX-License-Identifier: MPL-2.0
"""Only participant observations and assigned ties enter the two decisions."""

from statistics import median
from .temporal_igus import wait_for


def mask(kind, bit, arm, held):
    if held and (
        (kind == "advance" and arm in ("withheld", "optimised"))
        or (kind == "value" and arm == "blinded")
    ):
        return None
    return bit


def timing(rows, older, cue, age, arm, latencies, tie):
    pool = [d for a, c, d in rows]
    current = [d for a, c, d in rows if c == cue]
    joint = [d for a, c, d in rows if older is not None and a == older and c == cue]
    target = median(pool) if pool else 700
    for group in (current, joint):
        if len(group) >= 2:
            center = median(group)
            if sum(abs(v - center) for v in group) < sum(
                abs(v - target) for v in group
            ):
                target = center
    if arm == "optimised":
        delays = current if len(current) >= 2 else pool

        def score(w):
            return sum(
                d - 100 < age + w + lag < d + 90 for d in delays for lag in latencies
            )

        grid = range(0, 1401, 20)
        best = max(map(score, grid))
        winners = [w for w in grid if score(w) == best]
        return winners[tie % len(winners)]
    return wait_for(target, age, 0)


def table(rows, swap=False):
    out = {}
    for label in (0, 1, None):
        hits = []
        for route in (0, 1):
            values = [
                int(lifted)
                for bit, j, lifted in rows
                if j == route
                and (label is None or bit is not None and bit ^ int(swap) == label)
            ]
            hits.append([sum(values), len(values)])
        out[str(label)] = hits
    return out


def select(rows, bit, arm, tie):
    if arm == "pooled":
        bit = None
    pairs = table(rows, arm == "reassigned")[str(bit)]
    rates = [(a + 1) / (b + 2) for a, b in pairs]
    return int(tie % 2 if rates[0] == rates[1] else rates[1] > rates[0])
