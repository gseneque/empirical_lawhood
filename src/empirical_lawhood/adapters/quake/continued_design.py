# SPDX-License-Identifier: MPL-2.0
"""One randomized complete matched block. Calibration has its own allocation."""

import random
from .timing_design import PARAMS, program

ARMS = ("retained", "withheld", "sham", "optimised", "blinded", "reassigned")


def block(seed, calibration=False):
    r = random.Random(seed)
    pairs = [(i, j) for i in (0, 1) for j in (0, 1)] * 3
    values = [0, 1] * 6
    r.shuffle(pairs)
    r.shuffle(values)
    a, c, late, v, route = [r.randrange(2) for _ in range(5)]
    phases = [(rule, arm) for rule in ("current", "joint") for arm in ARMS]
    r.shuffle(phases)
    rows = [
        (4500, 200, 150, 0, x, y, z, 0) for (x, y), z in zip(pairs, values, strict=True)
    ]
    rows.append((4500, 200, 150, 0, a, c, v, 1))
    output = []
    if calibration:
        # Exercise early acquisition and a covered raised return after the blinded latency check.
        phases = [("current", "retained")]
        late = 0
    for j, (rule, arm) in enumerate(phases):
        pol = late ^ (c if rule == "current" else int(a == c))
        s = program(rows, dict(PARAMS, follow=0), rule, pol).splitlines()
        s.insert(1, str(route))
        output.append(
            dict(
                tag=f"w{j:02}",
                arm=arm,
                rule=rule,
                tie=seed,
                side=0,
                instrument="\n".join(s) + "\n",
                kind="continued20",
                schedule=rows,
                polarity=pol,
                route_key=route,
            )
        )
    return output
