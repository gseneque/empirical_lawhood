# SPDX-License-Identifier: MPL-2.0
"""History, isolated dictionary and post-issue power interventions."""

from copy import deepcopy
from itertools import product
from pathlib import Path
import random

from .practice_custody import read, digest
from .inquiry_readout import verify, native
from .exchange_design import CELLS
from .exchange_live import history
from .exchange_readout import read_world, label_replays, tally


def inherited(path):
    root = Path(path)
    return {
        tag: digest(verify(root, tag) / "manifest.json")
        for h in (0, 1)
        for tag in (f"h{h}learn", f"h{h}con", f"h{h}ver")
    }


def control_jobs(seed, parent, seals, side, *, coordinated=False):
    if inherited(parent) != seals or side not in (0, 1):
        raise ValueError("foreign inheritance or gallery side")
    rows = []
    for (a, b), repeat in product(CELLS, range(2)):
        for arm in (
            ("sham", "absent", "default0", "default1")
            if coordinated
            else (
                "00",
                "01",
                "10",
                "11",
                "sham",
                "cross",
                "absent",
                "restore",
                "B0",
                "B1",
                "masked",
                "late",
                "fast",
                "reversed",
                "donor",
            )
        ):
            i, j = map(int, arm if arm in ("00", "01", "10", "11") else "00")
            touch = arm if arm in ("sham", "cross", "absent", "restore") else "original"
            if arm in ("default0", "default1"):
                touch = arm
            channel = (
                arm
                if arm in ("masked", "late", "fast", "reversed", "donor")
                else "intact"
            )
            rows.append(
                dict(
                    phase="held",
                    i=i,
                    j=j,
                    a=a,
                    b=b,
                    z=b ^ repeat,
                    repeat=repeat,
                    arm=arm,
                    dictionary=touch,
                    channel=channel,
                    cut={"B0": 1, "B1": 2}.get(arm, 0),
                )
            )
    random.Random(f"controls/{seed}").shuffle(rows)
    width = 16 if coordinated else 30
    return [
        dict(
            tag=f"held{k // width}",
            kind="exchange21",
            side=side,
            tie=seed,
            slots=rows[k : k + width],
        )
        for k in range(0, len(rows), width)
    ]


def restore(frozen, cfg):
    people = {
        k: deepcopy(frozen[h][k])
        for k, h in zip("AB", (cfg["i"], cfg["j"]), strict=True)
    }
    key = cfg.get("dictionary", "original")
    if key == "original":
        return people
    b = people["B"]
    own = deepcopy(b["dictionary"])
    if key in ("cross", "restore"):
        b["dictionary"] = deepcopy(frozen[1 - cfg["j"]]["B"]["dictionary"])
    elif key in ("absent", "default0", "default1"):
        if key != "absent":
            b["default_comparison"] = int(key[-1])
        # Preserve the exposure counts and remove the sign association.
        b["dictionary"] = {
            letter: [sum(v) // 2, sum(v) - sum(v) // 2] for letter, v in own.items()
        }
    elif key != "sham":
        raise ValueError("invalid dictionary intervention")
    if key in ("sham", "restore"):
        b["dictionary"] = own
    return people


def assess(root):
    config = read(root / "allocation.json")
    q = config["qualification"]
    if control_jobs(config["seed"], **q) != config["jobs"]:
        raise ValueError("control allocation changed")
    states = [history(Path(q["parent"]), f"h{h}con")["people"] for h in (0, 1)]
    rows = []
    for job in config["jobs"]:
        clock = native(verify(root, job["tag"]))
        for r in read_world(root, job):
            label_replays(r, restore(states, r))
            signals = [x["event"] for x in clock if int(x["epoch"]) == r["slot"]]
            r["interrupted"] = "interrupted" in signals
            r["restored"] = "restored" in signals
            if r["interrupted"] and (r["lift"] or "power" in signals or r["cut"] != 1):
                raise ValueError("invalid power interruption")
            if r["restored"] and r["cut"] != 2:
                raise ValueError("foreign restoration")
            rows.append(r)
    return dict(
        scope="EXPOSED_INHERITED",
        production=False,
        total=tally(rows),
        by_arm={
            arm: tally([r for r in rows if r["arm"] == arm])
            for arm in sorted({r["arm"] for r in rows})
        },
        rows=rows,
    )


def acquisition(root):
    """Verify the complete E21 learning prefix before handing it to another series."""
    from .exchange_readout import check_history, fit_external
    from .exchange_design import lineage

    config = read(root / "allocation.json")
    jobs = [j for j in lineage(config["seed"]) if not j["tag"].startswith("held")]
    if jobs != config["jobs"]:
        raise ValueError("incomplete personal histories")
    rows = [r for job in jobs for r in read_world(root, job)]
    fits = []
    for h in (0, 1):
        prior = [r for r in rows if r["i"] == h]
        check_history(root, h, prior)
        fits.append(fit_external([r for r in prior if r["phase"] == "verification"]))
    return dict(
        scope="EXPOSED_ACQUISITION",
        production=False,
        total=tally(rows),
        seals=inherited(root),
        fits=fits,
        rows=rows,
    )
