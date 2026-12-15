# SPDX-License-Identifier: MPL-2.0
"""One dependent lineage with local instrument calibration and balanced contrasts."""

from itertools import product
import random
from .exchange_controls import inherited

ARMS = ("O", "S", "M", "F", "R", "X", "N", "B0", "B1", "L", "H", "S′", "M′")


def design(seed, parent, seals, side, *, calibration=False, practice_access="learned"):
    if inherited(parent) != seals or side not in (0, 1):
        raise ValueError("unbound learning histories")
    if practice_access not in ("learned", "scheduled"):
        raise ValueError("unregistered practice access")
    rng = random.Random(f"instrument-order/{seed}")
    tie = random.Random(f"agent/{seed}").getrandbits(60)

    def slot(k, a, b, z, first, second, redraw, arm, drive=None):
        return dict(
            phase="held",
            i=0,
            j=0,
            a=a,
            b=b,
            z=z,
            # Let the operator align the power window in practice only. The
            # test arms still inherit the full upstream behaviour and failures.
            channel="fast"
            if arm == "practice" and practice_access == "scheduled"
            else "intact",
            arm=arm,
            dictionary={"X": "cross", "N": "absent"}.get(arm, "sham"),
            cut={"B0": 1, "B1": 2}.get(arm, 0),
            repeat=k,
            first=first,
            second=second,
            coupled=arm not in ("S′", "M′"),
            later=redraw if arm in ("S′", "M′") else first,
            calibration_drive=drive,
        )

    def job(tag, slots, lane):
        return dict(tag=tag, kind="exchange21", side=lane, tie=tie, slots=slots)

    practice = [
        slot(k, h, h, h, g, w, g, "practice", v)
        for k, (h, g, w, v) in enumerate(product(range(2), range(2), range(2), (2, 4)))
    ]
    rng.shuffle(practice)
    if calibration:
        return [job("check0", practice[:8], 0), job("check1", practice[8:], 1)]
    cells = list(product(range(2), repeat=3))
    random.Random(f"mechanics/{seed}").shuffle(cells)
    signs = list(product(range(2), repeat=3))
    random.Random(f"visible/{seed}").shuffle(signs)
    cases = [
        slot(k, *s, *m, arm)
        for k, (s, m) in enumerate(zip(signs, cells, strict=True))
        for arm in ARMS
    ]
    rng.shuffle(cases)
    return [job("practice", practice, side)] + [
        job(f"test{i // 26}", cases[i : i + 26], side) for i in range(0, len(cases), 26)
    ]
