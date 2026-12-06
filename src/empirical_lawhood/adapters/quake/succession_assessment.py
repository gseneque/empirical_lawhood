# SPDX-License-Identifier: MPL-2.0
"""Aggregate the registered E16 trial across all assigned populations."""

import json
import math
import random
from collections import Counter, defaultdict

from empirical_lawhood.adapters.quake.succession_design import seed


def score_interval(cells, weights=None):
    """Wilson score limits combined using Newcombe's independent-difference MOVER."""
    z = 1.959963984540054

    def wilson(y, n):
        p = y / n
        middle = (p + z * z / (2 * n)) / (1 + z * z / n)
        radius = z * math.sqrt(p * (1 - p) / n + z * z / (4 * n * n)) / (1 + z * z / n)
        return p, max(0, middle - radius), min(1, middle + radius)

    total = sum(sum(n for _, n in pair) for pair in cells.values())
    if not total or any(n == 0 for pair in cells.values() for y, n in pair):
        return None
    effect = low = high = 0.0
    for sign, pair in cells.items():
        (a, al, au), (b, bl, bu) = [wilson(y, n) for y, n in pair]
        w = weights[sign] if weights is not None else sum(n for y, n in pair) / total
        effect += w * (a - b)
        low += w * w * ((a - al) ** 2 + (bu - b) ** 2)
        high += w * w * ((au - a) ** 2 + (b - bl) ** 2)
    return dict(
        difference=effect,
        interval=[max(-1, effect - math.sqrt(low)), min(1, effect + math.sqrt(high))],
    )


def trial(reg, panel, history):
    draws = [
        dict(r)
        for r in reg.rows("select * from draws where panel=? order by rowid", panel)
    ]
    table = defaultdict(lambda: defaultdict(Counter))
    blocks = defaultdict(list)
    opportunity = Counter()
    descriptive = []
    for a in draws:
        sc = history.get(a["root"], {}).get("science", {})
        outcome = sc.get("endpoint")
        info = json.loads(a["info"])
        sign = info["intended"]
        arm = a["arm"]
        table[sign][arm][str(outcome)] += 1
        if sc.get("eligible_tests") and sc.get("compatible"):
            opportunity[arm] += 1
        blocks[(a["stratum"], a["ord"] // 2)].append((sign, arm, outcome))
        descriptive.append(
            dict(
                root=a["root"],
                sign=sign,
                arm=arm,
                endpoint=outcome,
                verified=sc.get("receipt", {}).get("verified"),
                age=info["age"],
                source=info["source"],
                tests=sc.get("eligible_tests", []),
                compatible=sc.get("compatible"),
                losses=sc.get("losses", []),
                chains=sc.get("chains", []),
                first=sc.get("first_differences", []),
            )
        )

    def estimate(missing):
        cells = {}
        for sign, arms in table.items():
            pair = []
            for arm in ("intact", "substituted"):
                c = arms[arm]
                yes = c["1"] + (c["None"] if missing == arm else 0)
                n = c["1"] + c["0"] + (0 if missing == "observed" else c["None"])
                pair.append((yes, n))
            cells[sign] = pair
        weights = Counter(v["sign"] for v in descriptive)
        return score_interval(
            cells, {s: n / len(descriptive) for s, n in weights.items()}
        )

    point = estimate("observed")
    unknown = sum(a["endpoint"] is None for a in descriptive)
    p = None
    if not unknown and point:
        rng = random.Random(seed(reg.cfg["seed"], panel, "randomization-test"))
        # Hold the observed arm set fixed in incomplete blocks. Each full two-root
        # block can exchange assignments under the actual concealed allocation.
        B = 9999
        den = Counter((v["sign"], v["arm"]) for v in descriptive)
        weight = Counter(v["sign"] for v in descriptive)
        scale = {
            (s, a): (1 if a == "intact" else -1) * weight[s] / len(draws) / n
            for (s, a), n in den.items()
        }
        fixed = 0
        deltas = []
        for rows in blocks.values():
            actual = sum(scale[s, a] * v for s, a, v in rows)
            fixed += actual
            if len(rows) == 2:
                (s, a, v), (t, b, w) = rows
                deltas.append(scale[s, b] * v + scale[t, a] * w - actual)
        extreme = sum(
            abs(fixed + sum(d for d in deltas if rng.getrandbits(1)))
            >= abs(fixed) - 1e-12
            for _ in range(B)
        )
        p = (1 + extreme) / (B + 1)
    return dict(
        assigned=len(draws),
        literal_cells=table,
        observed=point,
        worst=estimate("substituted"),
        best=estimate("intact"),
        unknown=unknown,
        compatible_opportunities=dict(opportunity),
        blocked_randomization_p=p,
        roots=descriptive,
    )


def review(reg, final):
    jobs = [dict(r) for r in reg.rows("select * from jobs order by rowid")]
    parents = {
        r["root"]: json.loads(r["summary"] or "{}")
        for r in jobs
        if r["kind"] == "parent"
    }
    out = dict(
        roots=len(parents),
        worlds=dict(Counter(r["state"] for r in jobs)),
        panels=dict(Counter(r["kind"] for r in jobs)),
        assignments=dict(
            Counter(r["panel"] for r in reg.rows("select panel from draws"))
        ),
        compressed_bytes=sum(
            json.loads(r["summary"] or "{}").get("compressed", 0) for r in jobs
        ),
        interrupted=[r["tag"] for r in jobs if r["state"] == "interrupted"],
    )
    if not final:
        return out
    out.update(
        primary=trial(reg, "primary", parents),
        arbitrary=trial(reg, "arbitrary", parents),
    )
    secondary = defaultdict(list)
    faults = defaultdict(Counter)
    for r in jobs:
        spec = json.loads(r["spec"])
        summary = json.loads(r["summary"] or "{}")
        science = summary.get("science", {})
        if r["kind"] == "parent":
            diag = science.get("diagnosis") or {}
            if diag.get("imposed"):
                faults[diag["imposed"]][diag["verdict"]] += 1
        else:
            secondary[r["root"]].append(
                dict(
                    tag=r["tag"],
                    kind=r["kind"],
                    state=r["state"],
                    keep=spec.get("keep"),
                    shifted=spec.get("shifted"),
                    duplicate=spec.get("duplicate"),
                    version=spec.get("version"),
                    assessed=len(science.get("assessed", [])),
                    source=science.get("source"),
                    material=science.get("material"),
                    transfer=science.get("transfer"),
                )
            )
    pairs = defaultdict(list)
    for root, items in secondary.items():
        for kind in (
            "split",
            "benchmark",
            "static",
            "playback",
            "material",
            "stock",
            "exchange",
        ):
            group = [v for v in items if v["kind"] == kind]
            if len(group) > 1:
                pairs[kind].append(
                    dict(
                        root=root,
                        within_root=[
                            dict(
                                a=a["tag"],
                                b=b["tag"],
                                assessed_difference=a["assessed"] - b["assessed"]
                                if a["state"] == b["state"] == "sealed"
                                else None,
                            )
                            for i, a in enumerate(group)
                            for b in group[i + 1 :]
                        ],
                    )
                )
    source_cells = defaultdict(Counter)
    for a in reg.rows("select * from draws where panel='source'"):
        vals = [
            i["source"]
            for i in secondary[a["root"]]
            if i["kind"] == "source" and i.get("source")
        ]
        v = vals[0] if vals else {}
        c = source_cells[a["arm"]]
        c["assigned"] += 1
        c[v.get("status", "interrupted")] += 1
        for field in ("selected_current", "downstream", "complete", "solicitation"):
            c[field] += int(bool(v.get(field)))
        c["carried"] += int(bool((v.get("carriage") or {}).get("verified")))
    out.update(
        secondary_by_lineage=secondary,
        paired=pairs,
        diagnosis=faults,
        information_power=source_cells,
    )
    return out
