# SPDX-License-Identifier: MPL-2.0
"""Intention-to-measure contrasts. An unobserved use is never a failed use."""

import math
from collections import Counter
from itertools import product

import numpy as np

from empirical_lawhood.adapters.quake import relay_design
from empirical_lawhood.api.quake_series import contrasts as c

from .design import CELLS, LABEL, indices, require


def assigned(unit):
    """Rows exist even if a parent failed and no physical assignment file was opened."""

    def job(tag, slots, side):
        return slots

    def slot(k, a, b, z, x, load, later, arm):
        return dict(
            arm=arm,
            first=x,
            second=load,
            context=k % 8 // 4,
            repeat=k,
            a=a,
            b=b,
            z=z,
            later=later if arm in relay_design.REDRAW else x,
            coupled=arm not in relay_design.REDRAW,
            prefix_block=unit["block"],
        )

    return [
        dict(r, tag="test" + str(i), slot=j)
        for i, world in enumerate(
            relay_design.crossed(
                unit["relay"], unit["block"], unit["side"], False, [], job, slot
            )[1:]
        )
        for j, r in enumerate(world, 1)
    ]


def complete(unit, rows, reason):
    expected = assigned(unit)
    seen = {(x["arm"], x["repeat"]): x for x in rows}
    require(len(seen) == len(rows), "repeated arm assignment")
    ties = {}
    for x in rows:
        require(
            ties.setdefault(x["context"], x["decision"]["tie"]) == x["decision"]["tie"],
            "tie changed inside context",
        )
    result = []
    for meta in expected:
        key = (meta["arm"], meta["repeat"])
        if key in seen:
            x = seen.pop(key)
            require(all(x[k] == v for k, v in meta.items()), "assignment changed")
            result.append(x)
        else:
            require(reason, "silent omission")
            result.append(
                dict(
                    meta,
                    missing=reason,
                    Y1=None,
                    D1=None,
                    Y2=None,
                    D2=None,
                    gain1=None,
                    gain2=None,
                    decision={"tie": ties.get(meta["context"])},
                )
            )
    require(not seen, "unknown assignment")
    return result


def loss(r):
    if "missing" in r:
        return r["missing"]
    for field, value in [
        ("lift", r["lift"]),
        ("rider", r["rider"]),
        ("probe", r["Y1"]),
        ("issue", "commit" in r["drive"]),
        ("delivery", r["drive"]["delivered"]),
        ("drive_coverage", r["drive"]["covered"]),
        ("dock", r["docked"]),
        ("load", r["Y2"]),
        ("identification", r["D2"]),
    ]:
        if not value:
            return ("unknown_" if value is None else "no_") + field
    return "identified"


def arm_table(rows):
    counts = dict(
        n=len(rows),
        unknown=sum(x["Y2"] is None for x in rows),
        first_failure=dict(Counter(map(loss, rows))),
    )
    observed = [x for x in rows if "missing" not in x]
    counts.update(
        observed=len(observed),
        calculated=sum("record" in x["choice"] for x in observed),
        fixed=sum("record" not in x["choice"] for x in observed),
        issued=sum("commit" in x["drive"] for x in observed),
        delivered=sum(x["drive"]["delivered"] for x in observed),
        covered=sum(x["drive"]["covered"] is True for x in observed),
        high=sum(x["choice"]["drive"] == 4 for x in observed),
        linked_identifications=sum(bool(x["joined"] and x["D2"]) for x in observed),
    )
    for field in ("lift", "Y1", "D1", "docked", "Y2", "D2", "joined"):
        counts[field] = sum(x.get(field) == 1 for x in rows)
        counts[field + "_unknown"] = sum(x.get(field) is None for x in rows)
    for k in (1, 2):
        v = c.average(c.read(x, "gain" + str(k)) for x in rows)
        counts["gain" + str(k)] = [v.low, v.high]
    return counts


def pair(x, y):
    cell = "".join("?" if v is None else str(int(v)) for v in (x["Y2"], y["Y2"]))
    record = dict(
        cell=cell,
        left=x["arm"],
        right=y["arm"],
        repeat=x["repeat"],
        linked=False,
        identified=False,
        ids=[x.get("ids"), y.get("ids")],
        possible=x["Y2"] != 0 and y["Y2"] != 1,
    )
    if "missing" in x or "missing" in y:
        record["possible"] &= (
            x["D1"] != 0 and y["Y1"] != 0 and not y.get("docked", False)
        )
        return record
    upstream = all(
        x[k] == y[k]
        for k in (
            "first",
            "second",
            "context",
            "later",
            "a",
            "b",
            "z",
            "prior",
            "reply",
            "power",
            "procedure",
            "selected",
            "lift",
            "powered",
            "rider",
        )
    )
    dose = (
        abs(x["original"]["dose"] - y["original"]["dose"])
        if x["original"] and y["original"]
        else None
    )
    gap = (
        abs((x["report_ns"] - x["opened"]) - (y["report_ns"] - y["opened"]))
        if all(z.get("report_ns") and z.get("opened") for z in (x, y))
        else None
    )
    chosen = x["choice"]["drive"] != y["choice"]["drive"]
    delivered = all(
        r["drive"]["delivered"]
        and r["drive"].get("linked")
        and abs(r["choice"]["drive"] - r["drive"]["amount"]) < 0.001
        for r in (x, y)
    )
    eligible = bool(
        upstream
        and x["lift"]
        and x["powered"]
        and x["rider"]
        and x["decision"]["tie"] == y["decision"]["tie"]
        and dose is not None
        and dose <= 16
        and gap is not None
        and gap <= 40000000
        and x["Y1"]
        and y["Y1"]
        and x["D1"]
        and x["class1"] is not None
        and x["class1"] == y["class1"]
        and x["choice"].get("record") == x["probe"]["value"]
        and x["probe"]["value"] is not None
        and y["choice"].get("record", "absent") is None
        and chosen
        and delivered
        and x["docked"]
        and y["docked"] is False
    )
    linked = eligible and cell == "10"
    record.update(
        integration=[r["drive"].get("amount") for r in (x, y)],
        d2=[x["D2"], y["D2"]],
        failures=[loss(x), loss(y)],
        upstream=upstream,
        delta_dose_ms=dose,
        delta_report_ns=gap,
        changed=chosen,
        both_delivered=bool(delivered),
        linked=linked,
        identified=bool(linked and x["D2"]),
        possible=bool(
            record["possible"]
            and (
                eligible
                or (
                    "?" in cell
                    and upstream
                    and chosen
                    and x["D1"] != 0
                    and y["Y1"] != 0
                    and not y["docked"]
                )
            )
        ),
    )
    return record


def change(x, y):
    if "missing" in x or "missing" in y:
        return None
    return {
        k: x.get(k) != y.get(k)
        for k in [
            "prior",
            "reply",
            "procedure",
            "power",
            "selected",
            "lift",
            "class1",
            "docked",
            "Y2",
            "D2",
        ]
    } | dict(
        chosen=x["choice"]["drive"] != y["choice"]["drive"],
        delivered=x["drive"]["delivered"] != y["drive"]["delivered"],
        amounts=[z["drive"].get("amount") for z in (x, y)],
        coverage=[z["drive"]["covered"] for z in (x, y)],
    )


def ceiling(grid):
    groups = []
    for d, l in product((0, 1), repeat=2):
        ks = [
            k
            for k in range(8)
            if (grid["S", k]["context"], grid["S", k]["second"]) == (d, l)
        ]
        require(len(ks) == 2, "unbalanced common drive")
        groups.append(
            {a: c.average(c.read(grid[a, k], "Y2") for k in ks) for a in ("L", "H")}
        )
    maps = {
        "".join(rule): c.average(cell[a] for cell, a in zip(groups, rule, strict=True))
        for rule in product("LH", repeat=4)
    }

    def top(values):
        return c.Bounds(max(z.low for z in values), max(z.high for z in values))

    bound = top(maps.values())
    require(bound == c.average(top(g.values()) for g in groups), "ceiling enumeration")
    return bound, {k: [8 * v.low, 8 * v.high] for k, v in maps.items()}


def unit_result(unit, rows, reason=None):
    data = complete(unit, rows, reason)
    table = c.relay(data)
    grid = {(x["arm"], x["repeat"]): x for x in data}
    groups = {"stable": [], "preserved": [], "switched": []}
    consistency = []
    for a, b, n in [("S", "M", 8), ("S′", "M′", 16)]:
        for k in range(n):
            x, y = grid[a, k], grid[b, k]
            g = (
                "stable"
                if n == 8
                else "preserved"
                if x["first"] == x["later"]
                else "switched"
            )
            groups[g].append(pair(x, y))
            if g == "preserved":
                consistency.append(
                    dict(
                        k=k,
                        **{
                            a: change(grid[a, k % 8], grid[a + "′", k])
                            for a in ("S", "M")
                        },
                    )
                )

    def effect(g):
        require(len(groups[g]) == 8, "incomplete stratum")
        return c.average(
            c.read(grid[p["left"], p["repeat"]], "Y2")
            - c.read(grid[p["right"], p["repeat"]], "Y2")
            for p in groups[g]
        )

    g, p, w = map(effect, groups)
    require(
        g == table["retained"]
        and (p + w).scale(0.5) == table["decoupled"]
        and g - (p + w).scale(0.5) == table["interaction"],
        "redraw identity",
    )
    bound, maps = ceiling(grid)
    s = c.average(c.read(grid["S", k], "Y2") for k in range(8))
    for arm in relay_design.ARMS:
        subset = [x for x in data if x["arm"] == arm]
        for endpoint in ("Y1", "D1", "Y2", "D2", "gain1", "gain2"):
            table[arm + "/" + endpoint] = c.average(c.read(x, endpoint) for x in subset)
    table.update(
        preserved=p,
        switched=w,
        stable_minus_preserved=g - p,
        preserved_minus_switched=p - w,
        ceiling=bound,
        over_ceiling=s - bound,
    )
    subsets = {}
    for key, pairs in groups.items():
        subsets[key] = {
            side: arm_table([grid[x[side], x["repeat"]] for x in pairs])
            for side in ("left", "right")
        }
    linked = any(x["linked"] for x in groups["stable"])
    possible = any(x["possible"] for x in groups["stable"])
    i = table["interaction"]
    return dict(
        label=LABEL,
        unit=unit["index"],
        batch=unit["batch"],
        side=unit["side"],
        block=unit["block"],
        founder=unit["founder"],
        intervals={key: [float(z.low), float(z.high)] for key, z in table.items()},
        arms={
            a: arm_table([x for x in data if x["arm"] == a]) for a in relay_design.ARMS
        },
        cells={
            name: dict(Counter(x["cell"] for x in pairs))
            for name, pairs in groups.items()
        },
        paired=groups,
        by_stratum=subsets,
        stable_checks=consistency,
        complements={
            a: [change(grid[a, k], grid[a, k + 8]) for k in range(8)]
            for a in relay_design.REDRAW
        },
        fixed_checks=[
            {a: change(grid["S", k], grid[a, k]) for a in ("H", "L")} for k in range(8)
        ],
        fixed_maps=maps,
        demonstrated=bool(g.low > 0 and i.low > 0 and linked),
        possible=bool(g.high > 0 and i.high > 0 and possible),
    )


def lower(k):
    return max(0.0, k / 16 - math.sqrt(math.log(20) / 32))


def aggregate(rows, seed):
    require(len({x["founder"] for x in rows}) == len(rows) == 16, "incomplete roster")
    ordered = sorted(rows, key=lambda x: (x["batch"], x["side"], x["block"]))
    require(
        [(r["batch"], r["side"], r["block"]) for r in ordered]
        == [(b, *cell) for b in (1, 2) for cell in CELLS],
        "wrong cell",
    )
    idx = indices(seed)
    stats = {}
    for key in sorted(ordered[0]["intervals"]):
        vals = np.array([x["intervals"][key] for x in ordered])
        draws = vals[idx].mean(1)
        full = vals[vals[:, 0] == vals[:, 1], 0]
        stats[key] = dict(
            bounds=vals.mean(0).tolist(),
            supported=len(full),
            observed_only=float(full.mean()) if len(full) else None,
            distance_to_point20=(vals.mean(0) - 0.2).tolist()
            if key in ("retained", "interaction")
            else None,
            loo=((vals.sum(0) - vals) / 15).tolist(),
            collapsed=(np.ptp(draws, axis=0) == 0).tolist(),
            percentiles=np.quantile(
                draws, [0.025, 0.975], axis=0, method="linear"
            ).tolist(),
            strata={
                f"{by}/{a}": vals[[r[by] == a for r in ordered]].mean(0).tolist()
                for by in ["side", "block", "batch"]
                for a in sorted({r[by] for r in ordered})
            },
        )
    k = sum(z["demonstrated"] for z in ordered)
    return dict(
        label=LABEL,
        order=[r["founder"] for r in ordered],
        statistics=stats,
        k=k,
        possible=sum(z["possible"] for z in ordered),
        conditional_lower=lower(k),
        directions=all(stats[n]["bounds"][0] > 0 for n in ("retained", "interaction")),
        signed_reversal=stats["preserved"]["bounds"][0] > 0
        and stats["switched"]["bounds"][1] < 0,
    )


def simulate(seed, simulations=10000):
    """Validate the threshold using dependent trials and independent heterogeneous units."""
    rng = np.random.default_rng(seed)
    runs = {}
    for name in ("null", "stable", "reversal", "same"):
        # A shared propensity per founder and a mixture of eight baseline difficulties.
        propensity = (
            rng.beta(3, 3, (simulations, 16, 1)) * 0.6
            + np.tile(np.linspace(0.05, 0.35, 8), 2)[None, :, None]
        )
        active = rng.random((simulations, 16, 8)) < propensity
        stable = active if name != "null" else active & False
        preserved = active if name in ("reversal", "same") else active & False
        switched = (
            -active.astype(float) if name == "reversal" else preserved.astype(float)
        )
        g = stable.mean(2)
        i = g - (preserved.mean(2) + switched.mean(2)) / 2
        k = ((g > 0) & (i > 0) & stable.any(2)).sum(1)
        flag = (k >= 13) & (g.mean(1) > 0) & (i.mean(1) > 0)
        runs[name] = dict(
            k=np.bincount(k, minlength=17).tolist(),
            passes=int(flag.sum()),
            n=simulations,
        )
    return runs
