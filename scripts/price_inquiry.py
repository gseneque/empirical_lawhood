# SPDX-License-Identifier: MPL-2.0
"""Read planning assumptions, a masked nuisance report or a disjoint pilot roster."""

import argparse
from collections import Counter
from itertools import product
import json
from pathlib import Path

from empirical_lawhood.api.quake_series import precision, contrasts
from empirical_lawhood.api.quake_series.feasibility import retention, schedule


CROSSED = "relay.crossed.v2"


def in_batches(estimate):
    """Recompute assurance for one whole set of four blocks on both sides."""
    p, required = estimate["p"], estimate["complete_required"]
    n = schedule(p, required, step=8, assurance=0.90)
    return dict(estimate, design=CROSSED, n=n, assurance=retention(n, p, required))


def estimate(study, report, *, cap, crossed=False):
    if crossed:
        report = dict(report)
        if (
            study != "relay"
            or report.pop("design", None) != CROSSED
            or not cap
            or cap % 8
        ):
            raise ValueError("expected a crossed relay pilot and a whole batch cap")
    if report["study"] != study or set(report) != {"study", "n", "complete", "sd"}:
        raise ValueError("expected a masked pilot summary")
    if cap is None or cap <= 0:
        raise ValueError("positive precommitted cap required")
    result = precision.reassess(report, cap=cap)
    if crossed:
        result["estimate"] = in_batches(result["estimate"])
        if result["allocated"]:
            result["allocated"] = result["estimate"]["n"]
    return result


def conceal(study, roster, *, crossed=False):
    """Run in the evaluator context on development data only."""
    if crossed:
        if study != "relay" or any(
            type(r.get("prefix_block")) is not int or type(r.get("stratum")) is not int
            for r in roster
        ):
            raise ValueError("expected relay side and signal block")
        counts = Counter((r["stratum"], r["prefix_block"]) for r in roster)
        if counts != Counter({cell: 2 for cell in product(range(2), range(4))}):
            raise ValueError("two pilot founders required per side and block")
    units = []
    for row in roster:
        if crossed:
            row = {k: v for k, v in row.items() if k != "prefix_block"}
        if (
            set(row) != {"id", "stratum", "bounds"}
            or not isinstance(row["id"], str)
            or not row["id"].strip()
        ):
            raise ValueError("each pilot unit needs a distinct ID, stratum and bounds")
        values = {k: contrasts.Bounds(*v) for k, v in row["bounds"].items()}
        units.append((row["id"], row["stratum"], values))
    report = precision.masked(study, units)
    return dict(report, design=CROSSED) if crossed else report


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("study", choices=tuple(precision.FAMILIES))
    group = parser.add_mutually_exclusive_group()
    group.add_argument(
        "--pilot", type=Path, help="private pilot JSON, emit masked dispersion only"
    )
    group.add_argument("--estimate", type=Path, help="masked file, requires --cap")
    group.add_argument(
        "--scenario", type=float, help="assumed dispersion on a 0.20 contrast scale"
    )
    parser.add_argument("--retention", type=float, default=0.95)
    parser.add_argument("--cap", type=int)
    parser.add_argument(
        "--crossed",
        action="store_true",
        help="E19d with four prefix blocks per gallery side",
    )
    a = parser.parse_args()
    if a.crossed and a.study != "relay":
        parser.error("--crossed is specific to relay")
    spec = precision.protocol(a.study)
    if a.crossed:
        spec.update(step=8, design=CROSSED)
    if a.pilot:
        out = conceal(a.study, json.loads(a.pilot.read_bytes()), crossed=a.crossed)
    elif a.estimate:
        out = estimate(
            a.study, json.loads(a.estimate.read_bytes()), cap=a.cap, crossed=a.crossed
        )
    elif a.scenario is not None:
        sd = {
            k: a.scenario * obj["difference"] / 0.20 for k, obj in spec["goals"].items()
        }
        out = precision.size(a.study, sd, a.retention)
        if a.crossed:
            out = in_batches(out)
    else:
        out = spec
    print(json.dumps(out, sort_keys=True, allow_nan=False))


if __name__ == "__main__":
    main()
