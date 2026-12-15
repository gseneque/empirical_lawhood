# SPDX-License-Identifier: MPL-2.0
"""Physical slots independent of learning, issued choices or verification results."""

from itertools import product
import random

CELLS = tuple(product(range(2), repeat=2))
CHANNELS = ("intact", "sham", "donor")
CONTROLS = ("masked", "reversed", "late", "fast")


def settings(a, b, z, reverse=False):
    early = (a != b) ^ reverse
    return (z, z, z) if early else (b, b, z)


def lineage(seed, calibration=False):
    r = random.Random(f"exchange-v1/{seed}")
    jobs = []
    side = r.randrange(2)

    def add(tag, rows):
        jobs.append(dict(tag=tag, kind="exchange21", side=side, tie=seed, slots=rows))

    def slot(phase, i, j, a, b, z, repeat, channel="intact"):
        return dict(
            phase=phase, i=i, j=j, a=a, b=b, z=z, repeat=repeat, channel=channel
        )

    if calibration:
        add(
            "clock",
            [
                slot("clock", 0, 0, a, b, z, k, "sham" if k < 4 else "masked")
                for k, (a, b, z) in enumerate(product(range(2), repeat=3))
            ],
        )
        return jobs
    stable = [(level, choice) for level, choice in CELLS] * 2
    r.shuffle(stable)
    signs = [0, 1] * 8
    r.shuffle(signs)
    schedules = {}
    for name in ("consequence", "verification"):
        cells = list(CELLS) * 8
        r.shuffle(cells)
        schedules[name] = [(a, b, r.randrange(2)) for a, b in cells]
    for h in (0, 1):
        rows = [
            dict(slot("motor", h, h, a, a, a, k), explore=choice)
            for k, (a, choice) in enumerate(stable)
        ]
        rows.extend(
            slot("calibration", h, h, b ^ h, b ^ h, b ^ h, k)
            for k, b in enumerate(signs)
        )
        add(f"h{h}learn", rows)
        for phase, design in schedules.items():
            add(
                f"h{h}" + phase[:3],
                [slot(phase, h, h, a, b, z, k) for k, (a, b, z) in enumerate(design)],
            )
    held = []
    for (a, b), rep in product(CELLS, range(2)):
        z = r.randrange(2)
        for i, j in CELLS:
            for channel in CHANNELS:
                held.append(slot("held", i, j, a, b, z, rep, channel))
        held.extend(slot("held", 0, 0, a, b, z, rep, k) for k in CONTROLS)
    r.shuffle(held)
    for k in range(4):
        add(f"held{k}", held[32 * k : 32 * k + 32])
    return jobs
