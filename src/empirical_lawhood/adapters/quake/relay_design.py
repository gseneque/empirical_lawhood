# SPDX-License-Identifier: MPL-2.0
"""One dependent lineage with local instrument calibration and balanced contrasts."""

from itertools import product
import random
from .exchange_controls import inherited

ARMS = ("O", "S", "M", "F", "R", "X", "N", "B0", "B1", "L", "H", "S′", "M′")


REDRAW = ("S′", "M′")


def signs(block, context):
    """One agreement and one disagreement. All eight sign triples over four blocks."""
    if (
        type(block) is not int
        or block not in range(4)
        or type(context) is not int
        or context not in (0, 1)
    ):
        raise ValueError("invalid prefix block or context")
    b = block // 2
    return b ^ context, b, b ^ int(context == block % 2)


def exchange_inputs(row):
    """The exchange tie must not index the hidden pair or the order of trials."""
    return dict(
        {k: row[k] for k in ("phase", "a", "b", "z", "channel", "cut")},
        repeat=row.get("context", row["repeat"]),
    )


def crossed(seed, block, side, calibration, practice, job, slot):
    order = random.Random(f"crossed/order/{seed}")
    mechanics = random.Random(f"crossed/pair/{seed}")
    redraw = random.Random(f"crossed/redraw/{seed}")
    schedule = [[] for _ in range(5)]
    guards = []
    for d in (0, 1):
        prefix = signs(block, d)
        pairs = list(product(range(2), repeat=2))
        mechanics.shuffle(pairs)
        checks = []
        for i, (first, second) in enumerate(pairs):
            k = 4 * d + i
            later = redraw.randrange(2)

            def assigned(arm, complement=0):
                return dict(
                    slot(
                        k + 8 * complement,
                        *prefix,
                        first,
                        second,
                        later ^ complement,
                        arm,
                    ),
                    prefix_block=block,
                    context=d,
                )

            if calibration:
                checks.append(assigned("S"))
                continue
            cells = [assigned(a) for a in ARMS] + [assigned(a, 1) for a in REDRAW]
            order.shuffle(cells)
            # Each world receives three cases of every context × first × second.
            for j, batch in enumerate(schedule):
                batch.extend(cells[3 * j : 3 * j + 3])
        if calibration:
            order.shuffle(checks)
            guards.append(job(f"guard{d}", checks, d))
    if calibration:
        return [
            job(f"check{h}", [r for r in practice if r["a"] == h], h) for h in (0, 1)
        ] + guards
    for batch in schedule:
        order.shuffle(batch)
    return [job("practice", practice, side)] + [
        job(f"test{i}", batch, side) for i, batch in enumerate(schedule)
    ]


def design(
    seed,
    parent,
    seals,
    side,
    *,
    calibration=False,
    practice_access="learned",
    prefix_block=None,
):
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
    if prefix_block is not None:
        if practice_access != "scheduled":
            raise ValueError("crossed mechanics require scheduled practice")
        for row in practice:
            row.update(prefix_block=prefix_block, context=row["a"])
        return crossed(seed, prefix_block, side, calibration, practice, job, slot)
    # Keep the original design reproducible for sealed historical lineages.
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
