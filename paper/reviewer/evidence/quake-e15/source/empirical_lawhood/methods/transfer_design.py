# SPDX-License-Identifier: MPL-2.0
"""Definitions and fixed decision rules for first-use transfer in one world."""

from fractions import Fraction
from math import floor

from empirical_lawhood.methods import peer_forecasts
from empirical_lawhood.methods.online_procedures import identity

MARKS = ("x", "q")
OPERATIONS = (*MARKS, "quiet")
CELLS = tuple((a, b) for a in MARKS for b in MARKS) + (("quiet", "quiet"),)
LIMITS = {
    "registers": 24,
    "attempts": 24,
    "watches": 4,
    "spacing": 8,
    "entry_horizon": 3,
    "landmark": 1,
    "entry_lease": "0.75",
    "reviews": [64, 128, 256],
    "boundary_lengths": [24, 32, 40],
    "source_offers": 50,
    "source_turns": 128,
    "healthy_seconds": 10800,
    "minimum_cell_coverage": 4,
    "material_margin": "0.25",
    "chance_threshold": 20,
}


def consumer_key(leaf):
    return identity(
        "consumer",
        [
            leaf[k]
            for k in ("scope", "gate", "step", "dose_range", "receiver", "horizon")
        ],
    )


def start_bin(term, value):
    if term["test"] in ("member-enters", "member-leaves"):
        return ["member", term["member"], term["member"] in value]
    if term["kind"] in ("bitset", "categorical"):
        return ["discrete", value]
    return ["numeric", floor(float(value) / 8)]


def supplier_key(scope, gate, starting_bin):
    return identity("supplier", [scope, gate, starting_bin, LIMITS["entry_horizon"]])


def forecast(supplier, *, direct_only=False):
    rows = supplier["attempts"]
    key = supplier.get("w_key")
    # W-only exposures can update the mark-to-W leg without entering the
    # estimate of either direct G or the later G given W.
    joint = [r for r in rows if r["confirmed"] and r["g"] is not None]
    w_values = {
        r["events"][key]
        for r in joint
        if r["events"].get(key) is not None and (r["g"] is False or r["late"] is True)
    }
    supported_w = key if w_values == {False, True} and not direct_only else None
    scored = [
        {**r, "late": None}
        if (not r["confirmed"] or (r["g"] is True and not r["late"]))
        else r
        for r in rows
    ]
    stats = peer_forecasts.forecast(scored, supported_w)
    op = stats["choice"]
    if (
        stats["route"] == "direct"
        and op
        and not any(r["operation"] == op and r["g"] is True for r in joint)
    ):
        stats["choice"] = None
    return stats


def source_contrast(assignments, predicted):
    """All assigned source probes, including censored windows, in draw order."""
    if predicted not in MARKS:
        raise ValueError(
            "freeze the predicted effective presentation before assignment"
        )
    counts = {cell: [0, 0, 0] for cell in CELLS}
    wealth = Fraction(1)
    for ordinal, row in enumerate(assignments):
        if row["index"] != ordinal:
            raise ValueError("missing, repeated or unordered source assignment")
        cell = (row["original"], row["presented"])
        n = counts[cell]
        g = row["g"]
        if g is not None and type(g) is not bool:
            raise ValueError("a source outcome must be binary or unknown")
        n[0] += 1
        n[1] += g is True
        n[2] += g is None
        if cell[0] != "quiet":
            sign = 1 if cell[1] == predicted else -1
            wealth *= (
                Fraction(1, 2) if g is None else 1 + Fraction(sign * (2 * g - 1), 2)
            )
    intervals = {
        c: (Fraction(h, n), Fraction(h + u, n)) if n else None
        for c, (n, h, u) in counts.items()
    }
    rival = next(m for m in MARKS if m != predicted)

    def contrast(a, b):
        if any(intervals[k] is None for k in (*a, *b)):
            return None
        return [
            sum(intervals[k][i] for k in a) / len(a)
            - sum(intervals[k][1 - i] for k in b) / len(b)
            for i in range(2)
        ]

    presentation = contrast(
        [(m, predicted) for m in MARKS], [(m, rival) for m in MARKS]
    )
    quiet = contrast([(predicted, predicted)], [("quiet", "quiet")])
    enough = all(
        n - u >= LIMITS["minimum_cell_coverage"] for n, _, u in counts.values()
    )
    margin = Fraction(LIMITS["material_margin"])
    decision = "insufficient-opportunity"
    if enough:
        if (
            min(presentation[0], quiet[0]) >= margin
            and wealth >= LIMITS["chance_threshold"]
        ):
            decision = "material-assigned-contrast"
        elif min(presentation[1], quiet[1]) < margin:
            decision = "missed-material-margin"
        else:
            decision = "mixed"
    return {
        "cells": [
            {
                "original": c[0],
                "presented": c[1],
                "assigned": n,
                "hits": h,
                "absent": n - h - u,
                "unknown": u,
            }
            for c, (n, h, u) in counts.items()
        ],
        "presentation_difference": list(map(str, presentation))
        if presentation
        else None,
        "identity_minus_quiet": list(map(str, quiet)) if quiet else None,
        "chance_product": str(wealth),
        "decision": decision,
    }
