# SPDX-License-Identifier: MPL-2.0
"""Finite ordinary-history comparisons and one-choice interventions for E11."""

from copy import deepcopy
from fractions import Fraction

OPERATIONS = ("q", "x", "quiet")


def estimate(values):
    values = [v for v in values if v is not None]
    return Fraction(1 + sum(values), 2 + len(values))


def _best(scores):
    best = [
        m
        for m in ("q", "x")
        if scores[m] > scores["quiet"] and scores[m] > scores["x" if m == "q" else "q"]
    ]
    return best[0] if best else None


def forecast(attempts, w=None, outgoing=None):
    rows = attempts[-24:]
    by_op = {
        op: [r for r in rows if r["operation"] == op and r["confirmed"]]
        for op in OPERATIONS
    }
    direct, recent, late, composition = {}, {}, {}, {}
    support, wsupport = {}, {}
    common = [
        r
        for r in rows
        if r.get("late") is not None and r.get("events", {}).get(w) is not None
    ]
    conditional = {
        v: estimate([r["late"] for r in common if r["events"][w] is v])
        for v in (True, False)
    }
    for op, group in by_op.items():
        history = (
            group
            if outgoing is None
            else [r for r in outgoing[-24:] if r["operation"] == op and r["confirmed"]]
        )
        outcomes = [r["g"] for r in history if r["g"] is not None]
        arrivals = [
            r["events"][w] for r in history if r.get("events", {}).get(w) is not None
        ][-2:]
        direct[op], recent[op] = estimate(outcomes), estimate(outcomes[-2:])
        late[op] = estimate([r["late"] for r in history])
        p = estimate(arrivals)
        composition[op] = p * conditional[True] + (1 - p) * conditional[False]
        support[op] = min(len(outcomes), sum(r["g"] is not None for r in group))
        wsupport[op] = min(
            len(arrivals), sum(r.get("events", {}).get(w) is not None for r in group)
        )
    scored = [
        r
        for r in common
        if r.get("landmark", {}).get("w") == w
        and r["landmark"].get("conditional") is not None
        and not (r["g"] is True and not r["late"])
        and (not r["late"] or r["landmark"].get("cutoff", 0) < r["g_seq"])
    ]

    def loss(key):
        return sum((Fraction(r["landmark"][key]) - int(r["late"])) ** 2 for r in scored)

    direct_ok = min(support.values()) >= 2
    qualified = bool(w and len(scored) >= 4 and loss("conditional") < loss("pooled"))
    composed_ok = qualified and direct_ok and min(wsupport.values()) >= 2
    chosen = _best(composition) if composed_ok else _best(direct) if direct_ok else None
    return {
        "choice": chosen,
        "route": "composed" if composed_ok else "direct",
        "direct_choice": _best(direct) if direct_ok else None,
        "recent_choice": _best(recent) if direct_ok else None,
        "direct": {k: str(v) for k, v in direct.items()},
        "late": {k: str(v) for k, v in late.items()},
        "composed": {k: str(v) for k, v in composition.items()},
        "support": support,
        "w_support": wsupport,
        "w": w,
        "qualified": qualified,
        "scored": len(scored),
        "conditional": list(map(str, (conditional[False], conditional[True]))),
        "pooled": str(estimate([r["late"] for r in common])),
    }


def candidate(rows, ordered):
    for key in ordered:
        common = [
            r
            for r in rows
            if r["late"] is not None and r["events"].get(key) is not None
        ]
        yes = [r for r in common if r["events"][key]]
        no = [r for r in common if not r["events"][key]]
        if (
            sum(r["late"] and r["event_seq"][key] < r["g_seq"] for r in yes) >= 2
            and len(no) >= 2
            and estimate([r["late"] for r in yes]) > estimate([r["late"] for r in no])
        ):
            return key
    return None


def exchange_rows(rows, w, issues):
    """Change just the four operation/W pairings and their affected prospective statistics."""
    result = deepcopy(rows)
    selected = {r["issue"]: i for i, r in enumerate(result)}
    if len(issues) != 4 or any(i not in selected for i in issues):
        return None
    groups = [
        [selected[i] for i in issues if result[selected[i]]["operation"] == op]
        for op in ("q", "x")
    ]
    if any(len(g) != 2 for g in groups):
        return None
    for a, b in zip(*groups):
        left, right = result[a], result[b]
        if left["events"].get(w) is None or right["events"].get(w) is None:
            return None
        left["events"][w], right["events"][w] = right["events"][w], left["events"][w]
    for i in range(min(map(min, groups)), len(result)):
        r = result[i]
        if (
            r.get("landmark", {}).get("w") == w
            and r.get("events", {}).get(w) is not None
        ):
            stats = forecast(result[:i], w)
            r["landmark"] = {
                **r["landmark"],
                "conditional": stats["conditional"][int(r["events"][w])],
                "pooled": stats["pooled"],
            }
    return result


def exchanged(rows, w, issues):
    swapped = exchange_rows(rows, w, issues)
    return forecast(swapped, w) if swapped is not None else None
