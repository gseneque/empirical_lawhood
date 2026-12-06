# SPDX-License-Identifier: MPL-2.0
"""Prospective predictions at ordinary receipt times in one participant's scope."""

from collections import Counter, defaultdict
from fractions import Fraction

from empirical_lawhood.methods import transfer_design as design
from empirical_lawhood.methods.peer_forecasts import estimate


def pattern(term):
    parts = term["source"].rsplit(".", 3)
    if len(parts) != 4 or term["test"] not in ("increases", "decreases"):
        return None
    return (parts[0], int(parts[-1]), term["test"])


def weighed_points(rows):
    for row in rows:
        if row["body"] is None or not row["points"]:
            continue
        weight = Fraction(1, len(row["points"]))
        for point in row["points"]:
            yield row, point, weight


def probability(samples):
    hits = total = Fraction()
    for outcome, weight in samples:
        hits += int(outcome) * weight
        total += weight
    return (1 + hits) / (2 + total)


def predict(rows, operation, elapsed, present):
    band = min(5, int(elapsed * 2))
    points = [(r, p, w) for r, p, w in weighed_points(rows) if p["band"] == band]

    def rate(predicate):
        return str(probability((r["body"], w) for r, p, w in points if predicate(r, p)))

    return {
        "band": band,
        "present": present,
        "elapsed": repr(elapsed),
        "remaining": repr(3 - elapsed),
        "time": rate(lambda r, p: True),
        "direct": rate(lambda r, p: r["operation"] == operation),
        "scene": rate(lambda r, p: p["present"] == present),
    }


def review(rows):
    losses = dict.fromkeys(("time", "direct", "scene"), Fraction())
    windows, tenures, values, operations = set(), set(), set(), set()
    by_band = defaultdict(set)
    for _, p, _ in weighed_points(rows):
        by_band[p["band"]].add(p["present"])
    shared = {b for b, v in by_band.items() if len(v) == 2}
    rival_or_quiet = False
    for r, p, weight in weighed_points(rows):
        windows.add(r["issue"])
        operations.add(r["operation"])
        values.add(p["present"])
        rival_or_quiet |= r["operation"] == "quiet" or p.get("state") == "rival"
        if p["present"] and p.get("track"):
            tenures.add(p["track"])
        if p["band"] in shared:
            for name in losses:
                losses[name] += weight * (Fraction(p[name]) - int(r["body"])) ** 2
    ready = (
        len(windows) >= 8
        and len(operations) >= 2
        and len(tenures) >= 2
        and bool(shared)
        and rival_or_quiet
    )
    return {
        "windows": len(windows),
        "operations": sorted(operations),
        "tenures": sorted(tenures),
        "cue_states": sorted(values),
        "matched_bands": sorted(shared),
        "rival_or_quiet": rival_or_quiet,
        "loss": {k: str(v) for k, v in losses.items()},
        "reviewable": ready,
        "advantage": ready and losses["scene"] < min(losses["time"], losses["direct"]),
    }


def choice(rows, stats, key):
    # The actor can establish which operation it actually issued. The intervention
    # ledger independently scores every assignment, including refusals and unknowns.
    rows = [r for r in rows if r["confirmed"] and r["mode"] == "diagnostic"]
    report = review(rows)
    stats = {**stats, "receipt": report}
    if not report["advantage"] or min(stats["support"].values()) < 2:
        return stats
    grouped = defaultdict(list)
    for row, point, weight in weighed_points(rows):
        grouped[point["band"], point["present"]].append((row["body"], weight))
    bands = [b for b in range(6) if grouped[b, True] and grouped[b, False]]
    exposures = {
        op: [
            r["source"]
            for r in rows
            if r["operation"] == op and r["source"] is not None
        ][-2:]
        for op in design.OPERATIONS
    }
    if not bands or any(len(values) < 2 for values in exposures.values()):
        return stats
    effect = {
        v: sum(probability(grouped[b, v]) for b in bands) / len(bands)
        for v in (False, True)
    }
    scores = {}
    for op, values in exposures.items():
        q = estimate(values)
        scores[op] = q * effect[True] + (1 - q) * effect[False]
    best = [
        op
        for op in design.MARKS
        if all(scores[op] > v for m, v in scores.items() if m != op)
    ]
    return {
        **stats,
        "route": "composed",
        "qualified": True,
        "w": key,
        "choice": best[0] if best else None,
        "composed": {k: str(v) for k, v in scores.items()},
        "w_support": {k: len(v) for k, v in exposures.items()},
        "conditional": [str(effect[v]) for v in (False, True)],
    }


def select_cue(supplier):
    counts, originals = Counter(), {}
    for example in supplier["examples"]:
        seen = set()
        for item in example["cues"]:
            key = pattern(item["term"])
            if key and key not in seen:
                seen.add(key)
                counts[key] += 1
                originals.setdefault(key, item["term"])
    if not counts:
        return 0, None
    best = max(counts, key=counts.get)
    return counts[best], originals[best]
