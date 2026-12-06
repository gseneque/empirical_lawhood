# SPDX-License-Identifier: MPL-2.0
"""Concealed schedules for independent pairs and blocked Hartle quartets."""

import random

from empirical_lawhood.methods.temporal_igus import CADENCE, LAG, ORGANIZATIONS

PARAMS = dict(
    early=540,
    late=1040,
    middle=790,
    jitter=10,
    width=100,
    pulse=90,
    deadline=400,
    cutoff=510,
    match=32,
    follow=1500,
    lag=LAG,
    cadence=CADENCE,
)


def program(rows, p, rule=None, polarity=0):
    header = (
        len(rows),
        p["deadline"],
        p["cutoff"],
        p["width"],
        p["pulse"],
        p["follow"],
        {None: 0, "current": 1, "joint": 2}[rule],
        polarity,
        p["early"],
        p["late"],
    )
    return "\n".join(" ".join(map(str, row)) for row in [header, *rows]) + "\n"


def slots(rng, count):
    return [
        (rng.randrange(2380, 2621), rng.randrange(120, 321), CADENCE * LAG)
        for _ in range(count)
    ]


def world(group, station, actor, seed, rows, **details):
    return dict(
        tag=f"{group}-{station}",
        group=group,
        station=station,
        kind="timing",
        map="dm6",
        side=0,
        actor=actor,
        tie=seed,
        instrument=program(
            rows, PARAMS, details.get("rule"), details.get("polarity", 0)
        ),
        **details,
    )


def schedules(seed, mode="production"):
    rng = random.Random(seed)
    if mode == "calibration":
        result = []
        for delay in ("early", "late"):
            for hit in (True, False):
                group = f"C{len(result) + 1:02}"
                rows = [
                    (*s, PARAMS[delay], 1, 0, rng.randrange(2), 1)
                    for s in slots(rng, 1)
                ]
                offset = (
                    PARAMS[delay]
                    if hit
                    else PARAMS["late" if delay == "early" else "early"]
                )
                result.append(
                    world(
                        group,
                        1,
                        "AB",
                        rng.getrandbits(64),
                        rows,
                        fixture_offset=offset,
                        expected_hit=hit,
                        delay=delay,
                    )
                )
        return result
    if mode not in ("production", "rehearsal"):
        raise ValueError(mode)
    result = []
    for block in range(4):
        delays = ["early", "late"] * 4
        rng.shuffle(delays)
        for i, delay in enumerate(delays):
            group = f"P{8 * block + i + 1:03}"
            times = slots(rng, 13)
            bits = [
                (rng.randrange(2), rng.randrange(2), rng.randrange(2)) for _ in times
            ]
            jitter = [
                rng.randint(-PARAMS["jitter"], PARAMS["jitter"]) for _ in range(11)
            ]
            tie = rng.getrandbits(64)
            histories = ["early", "late"]
            rng.shuffle(histories)
            for station, history in enumerate(histories, 1):
                ms = [PARAMS[history] + j for j in jitter] + [
                    PARAMS["middle"],
                    PARAMS[delay],
                ]
                rows = [
                    (*t, d, *b, int(k == 12))
                    for k, (t, d, b) in enumerate(zip(times, ms, bits))
                ]
                result.append(
                    world(
                        group,
                        station,
                        "reference",
                        tie,
                        rows,
                        history=history,
                        delay=delay,
                    )
                )
    # Within each consecutive pair of quartets exactly one gets each rule.
    # Each rule receives every held mark pair twice, once at each test delay.
    cells = [(a, c, late) for a in range(2) for c in range(2) for late in range(2)]
    rng.shuffle(cells)
    for block, (a, c, late) in enumerate(cells):
        rules = ["current", "joint"]
        rng.shuffle(rules)
        for i, rule in enumerate(rules):
            group = f"Q{2 * block + i + 1:03}"
            marks = [(x, y) for x in range(2) for y in range(2)] * 3
            rng.shuffle(marks)
            marks.append((a, c))
            polarity = late ^ (c if rule == "current" else int(a == c))
            times = slots(rng, 13)
            rows = []
            for j, ((x, y), t) in enumerate(zip(marks, times)):
                rows.append((*t, 0, x, y, rng.randrange(2), int(j == 12)))
            actors = list(ORGANIZATIONS)
            rng.shuffle(actors)
            tie = rng.getrandbits(64)
            for station, actor in enumerate(actors, 1):
                result.append(
                    world(
                        group,
                        station,
                        actor,
                        tie,
                        rows,
                        rule=rule,
                        block=block,
                        delay="late" if late else "early",
                        polarity=polarity,
                    )
                )
    if mode == "rehearsal":
        return [v for v in result if v["group"] in ("P001", "Q001", "Q002")]
    return result
