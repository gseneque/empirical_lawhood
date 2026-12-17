# SPDX-License-Identifier: MPL-2.0
"""One row per independent unit, including compatible limits for missing links."""

from dataclasses import dataclass
from itertools import product
from math import isfinite
from statistics import mean


@dataclass(frozen=True)
class Bounds:
    low: float
    high: float

    def __post_init__(self):
        if not (isfinite(self.low) and isfinite(self.high) and self.low <= self.high):
            raise ValueError("invalid logical limits")

    def __sub__(self, other):
        return Bounds(self.low - other.high, self.high - other.low)

    def __add__(self, other):
        return Bounds(self.low + other.low, self.high + other.high)

    def scale(self, k):
        ends = (self.low * k, self.high * k)
        return Bounds(min(ends), max(ends))


def average(values):
    values = list(values)
    if not values:
        raise ValueError("empty stratum")
    return Bounds(mean(x.low for x in values), mean(x.high for x in values))


def roster(rows, keys, key):
    table = {key(x): x for x in rows}
    if len(table) != len(rows) or set(table) != set(keys):
        raise ValueError("missing, extra or repeated matched assignment")
    return table


def read(row, field):
    if field == "check":
        v = row["choice"]["check"] if row.get("choice") else None
    else:
        v = row[field]
    # Binary Brier improvement over the issued one-half prior.
    a, b = (-0.75, 0.25) if field.startswith("gain") else (0, 1)
    if v is None:
        return Bounds(a, b)
    if not a <= v <= b or (a == 0 and v not in (0, 1)):
        raise ValueError("incompatible observed endpoint")
    return Bounds(v, v)


def continued(rows):
    from empirical_lawhood.adapters.quake.continued_design import ARMS

    grid = roster(
        rows,
        product(("joint", "current"), (*ARMS, "pooled")),
        lambda r: (r["rule"], r["arm"]),
    )

    def compare(rule, a, b):
        return read(grid[rule, a], "y") - read(grid[rule, b], "y")

    j, k = (compare(rule, "retained", "withheld") for rule in ("joint", "current"))
    return dict(
        J=j,
        D=j - k,
        K=k,
        sham_joint=compare("joint", "sham", "retained"),
        sham_current=compare("current", "sham", "retained"),
    )


def exchange(rows, defaults=None):
    arms = (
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
    cells = tuple(product(("00", "01", "10", "11"), range(2)))
    grid = roster(
        rows, product(arms, cells), lambda r: (r["arm"], (r["cell"], r["repeat"]))
    )
    for r in rows:
        if r["z"] != (r["b"] ^ r["repeat"]) or r["cell"] != f"{r['a']}{r['b']}":
            raise ValueError("unbalanced redraw")

    def score(a):
        return average(read(grid[a, k], "y") for k in cells)

    result = dict(
        history=((score("00") - score("01")) + (score("11") - score("10"))).scale(0.5),
        dictionary=score("sham") - score("cross"),
        provision=score("B1") - score("B0"),
        reply=score("00") - score("masked"),
        sham=score("00") - score("sham"),
        restore=score("00") - score("restore"),
    )

    if defaults is not None:
        comparisons = ("sham", "absent", "default0", "default1")
        extra = roster(
            defaults,
            product(comparisons, cells),
            lambda r: (r["arm"], (r["cell"], r["repeat"])),
        )
        for k in cells:
            reference = grid["sham", k]
            if extra["sham", k]["prior"] != reference["prior"]:
                raise ValueError("unmatched personal history")
            for arm in comparisons:
                row = extra[arm, k]
                if (
                    any(row[c] != reference[c] for c in ("a", "b", "z", "repeat"))
                    or row["decision"]["tie"] != reference["decision"]["tie"]
                ):
                    raise ValueError("unmatched sign, tie or redraw")
        for arm in comparisons[2:]:
            result[arm] = average(
                read(extra["sham", k], "y") - read(extra[arm, k], "y") for k in cells
            )
    return result


def expiry(rows):
    from empirical_lawhood.adapters.quake.expiry_design import ARMS

    grid = roster(rows, product(ARMS, range(16)), lambda r: (r["arm"], r["pair"]))
    cols = ("delay", "old", "a", "z", "brief", "matched")
    for k in range(16):
        if len({tuple(grid[arm, k][key] for key in cols) for arm in ARMS}) != 1:
            raise ValueError("unmatched timing or sign")
    if {tuple(grid["sham", k][key] for key in cols[:4]) for k in range(16)} != set(
        product(range(2), repeat=4)
    ):
        raise ValueError("unbalanced timing")

    def score(a, t=1, old=None, endpoint="y"):
        return average(
            read(r, endpoint)
            for r in rows
            if r["arm"] == a and r["delay"] == t and (old is None or r["old"] == old)
        )

    def selective(a):
        return score(a, 1, 1, "check") - score(a, 1, 0, "check")

    long = score("sham") - score("mask")
    short = score("sham", 0) - score("mask", 0)
    return dict(
        long=long,
        interaction=long - short,
        selectivity=selective("sham") - selective("mask"),
        recovered=score("restore") - score("mask"),
        rate=score("sham") - score("rate"),
        swapped=score("sham") - score("swapped"),
        sham=score("original") - score("sham"),
        restore=score("sham") - score("restore"),
    )


def crossed_grid(grid):
    from empirical_lawhood.adapters.quake.relay_design import REDRAW, signs

    block = grid["S", 0]["prefix_block"]
    ties = {}
    for (a, k), r in grid.items():
        d = k % 8 // 4
        if (
            r.get("prefix_block") != block
            or r.get("context") != d
            or tuple(r[x] for x in ("a", "b", "z")) != signs(block, d)
            or r["coupled"] != (a not in REDRAW)
        ):
            raise ValueError("changed prefix or coupling")
        tie = r["decision"]["tie"]
        if ties.setdefault(d, tie) != tie:
            raise ValueError("policy tie identifies a subset")
        if k >= 8:
            original = grid[a, k - 8]
            if (r["first"], r["second"], r["later"]) != (
                original["first"],
                original["second"],
                1 - original["later"],
            ):
                raise ValueError("unmatched complementary redraw")
    for d in (0, 1):
        if {
            (grid["S", k]["first"], grid["S", k]["second"])
            for k in range(4 * d, 4 * d + 4)
        } != set(product(range(2), repeat=2)):
            raise ValueError("missing within-prefix setting")


def relay(rows):
    from empirical_lawhood.adapters.quake.relay_design import ARMS, REDRAW

    crossed = any("prefix_block" in r for r in rows)

    def repeats(arm):
        return range(16 if crossed and arm in REDRAW else 8)

    grid = roster(
        rows,
        ((a, k) for a in ARMS for k in repeats(a)),
        lambda r: (r["arm"], r["repeat"]),
    )
    if crossed:
        crossed_grid(grid)
    for k in range(8):
        if (
            len(
                {
                    tuple(grid[a, k][col] for col in ("a", "b", "z", "first", "second"))
                    for a in ARMS
                }
            )
            != 1
        ):
            raise ValueError("different physical starting conditions")
        for a in ARMS:
            r = grid[a, k]
            if r["later"] != (
                grid["S′", k]["later"] if a in ("S′", "M′") else r["first"]
            ):
                raise ValueError("unmatched redraw")
    if {(x["first"], x["second"], x["later"]) for x in rows if x["arm"] == "S′"} != set(
        product(range(2), repeat=3)
    ):
        raise ValueError("missing physical stratum")

    def score(a, field="Y2"):
        return average(read(grid[a, k], field) for k in repeats(a))

    def difference(a, b, field="Y2"):
        return score(a, field) - score(b, field)

    result = {}
    for field in ("Y1", "Y2"):
        for a, b in (("S", "X"), ("S", "N"), ("B1", "B0")):
            result[f"{field}_{a}_{b}"] = difference(a, b, field)
    result.update(
        first_gain=score("S", "gain1"),
        discrimination=average(
            Bounds(-0.5, 0.5)
            if (x["D1"] is None or x["Y1"] is None)
            else read(x, "D1") - read(x, "Y1").scale(0.5)
            for x in rows
            if x["arm"] == "S"
        ),
        retained=difference("S", "M"),
        recovered=difference("R", "M"),
        low=difference("S", "L"),
        high=difference("S", "H"),
        interaction=difference("S", "M") - difference("S′", "M′"),
        discovery=difference("S", "M", "D2"),
        second_gain=difference("S", "M", "gain2"),
        sham=difference("O", "S"),
        restore=difference("S", "R"),
        decoupled=difference("S′", "M′"),
    )
    return result


def any_difference(pairs):
    pairs = list(pairs)
    if not pairs or any(a is None or b is None for a, b in pairs):
        return None
    return any(a != b for a, b in pairs)


def mismatch(study, rows):
    """Count cancellations too. The guard uses one event per complete unit."""
    if study == "continued":
        continued(rows)
        g = {(r["rule"], r["arm"]): r["y"] for r in rows}
        return {
            "sham_" + rule: any_difference([(g[rule, "sham"], g[rule, "retained"])])
            for rule in ("current", "joint")
        }
    if study == "exchange":
        exchange(rows)
        col, base, sham, restore, pair = (
            "y",
            "00",
            "sham",
            "restore",
            lambda r: (r["cell"], r["repeat"]),
        )
    elif study == "expiry":
        expiry(rows)
        rows = [r for r in rows if r["delay"] == 1]
        col, base, sham, restore, pair = (
            "y",
            "original",
            "sham",
            "restore",
            lambda r: r["pair"],
        )
    elif study == "relay":
        relay(rows)
        col, base, sham, restore, pair = "Y2", "O", "S", "R", lambda r: r["repeat"]
    else:
        raise ValueError("unknown series")
    ix = {(r["arm"], pair(r)): r[col] for r in rows}
    keys = {pair(r) for r in rows if study != "relay" or r["arm"] == base}
    return dict(
        sham=any_difference((ix[base, k], ix[sham, k]) for k in keys),
        restore=any_difference(
            (ix[base if study == "exchange" else sham, k], ix[restore, k]) for k in keys
        ),
    )
