# SPDX-License-Identifier: MPL-2.0
"""E19 assignments. No participant receives these schedules or donor identities."""

from itertools import product
import random
from empirical_lawhood.methods.present_igus import ORGANIZATIONS

PARAMS = dict(
    lineages=25,
    review=8,
    cadence=0.32,
    read_generous=0.036,
    read_scarce=0.125,
    founder_epoch=16.0,
    descendant_epoch=12.0,
    stock_seconds=80.0,
    reserve=256 * 2**20,
    world_bytes=96 * 2**20,
    series_bytes=12 * 2**30,
    minimum_lineages=8,
    meaningful_advantage=0.15,
    fresh_scene_ms=100,
    motor_slack_ms=65,
    level_minimum=4,
    source_minimum=2,
)


def schedules(seed, mode):
    rng = random.Random(seed)
    configs = list(product(ORGANIZATIONS, repeat=2))
    rng.shuffle(configs)
    if mode != "production":
        configs = [("split", "adaptive")]
    out = []
    for i, pair in enumerate(configs, 1):
        group = f"H{i:03}"
        ties = [rng.getrandbits(96) for _ in range(4)]
        allocation = rng.getrandbits(96)
        crosses = list(product((0, 1), repeat=3))
        rng.shuffle(crosses)
        initial = rng.randrange(4)
        stock = ("coop", "ffa", "tdm")[(i - 1) % 3]
        founder = group + "-founders"

        def add(suffix, gen, arm, epochs, parent=None, worldmode="gallery"):
            organizations = pair
            if mode == "rehearsal":
                organizations = {
                    1: ("reference", "behind"),
                    2: ("no-schema", "split"),
                }.get(gen, pair)
            out.append(
                dict(
                    tag=group + "-" + suffix,
                    group=group,
                    kind="present19",
                    generation=gen,
                    arm=arm,
                    epoch_list=epochs,
                    parent=parent,
                    map="elinherit"
                    if worldmode == "gallery"
                    else ("e1m1" if worldmode == "coop" else "dm6"),
                    mode=worldmode,
                    side=i % 2,
                    tie=ties[gen],
                    allocation=allocation + gen,
                    organizations=list(organizations),
                    initial=initial,
                    fixture=mode == "calibration" and worldmode == "gallery",
                )
            )

        add(
            "founders",
            0,
            "founders",
            crosses if mode == "production" else [[1, 0, 1], [0, 1, 0]],
        )
        for gen in (1, 2):
            arms = ["intact", "shuffled"]
            rng.shuffle(arms)
            for arm in arms:
                add(
                    f"g{gen}-{arm}",
                    gen,
                    arm,
                    crosses[:4] if mode == "production" else crosses[:1],
                    founder if gen == 1 else f"{group}-g1-{arm}",
                )
        order = ["retained", "fresh"]
        rng.shuffle(order)
        for arm in order:
            add(f"{stock}-{arm}", 3, arm, [[0, 0, 0]], founder, stock)
        if mode == "calibration":
            # Each stock roster is commissioned against its actual native binary.
            for s in ("ffa", "tdm"):
                add(s + "-fresh", 3, "fresh", [[0, 0, 0]], founder, s)
    return out
