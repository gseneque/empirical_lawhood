# SPDX-License-Identifier: MPL-2.0
from itertools import product
import random

ARMS = (
    "original",
    "sham",
    "mask",
    "restore",
    "check",
    "rely",
    "rate",
    "local",
    "swapped",
)


def design(seed, calibration=False):
    rng = random.Random(f"expiry/order/{seed}")
    cells = list(product(range(2), range(2), range(4)))

    def cases(seed_key):
        r = random.Random(f"expiry/{seed_key}/{seed}")
        out = []
        for t, old in product(range(2), repeat=2):
            bad = r.randrange(4)
            values = list(product(range(2), repeat=2))
            r.shuffle(values)
            for k, (a, z) in enumerate(values):
                out.append(
                    dict(
                        delay=t,
                        old=old,
                        a=a,
                        z=z,
                        brief=int(k == bad),
                        matched=int(t and k % 2),
                        pair=len(out),
                    )
                )
        return out

    def job(tag, rows, side):
        return dict(
            tag=tag, kind="exchange21", side=side, tie=rng.getrandbits(56), slots=rows
        )

    if calibration:
        sample = [
            dict(r, arm="check" if r["pair"] % 2 == 0 else "rely")
            for r in cases("cal")
            if r["pair"] % 4 < 2
        ]
        return [job("clock", sample, rng.randrange(2))]
    train = [
        dict(r, arm=arm) for r, arm in product(cases("experience"), ("check", "rely"))
    ]
    held = [dict(r, arm=arm) for r, arm in product(cases("test"), ARMS)]
    rng.shuffle(train)
    rng.shuffle(held)
    side = rng.randrange(2)
    assert len(cells) == 16
    return [job("experience", train, side)] + [
        job(f"test{k // 24}", held[k : k + 24], side) for k in range(0, len(held), 24)
    ]
