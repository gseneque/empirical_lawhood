# SPDX-License-Identifier: MPL-2.0
"""Read planning assumptions, a masked nuisance report or a disjoint pilot roster."""

import argparse
import json
from pathlib import Path

from empirical_lawhood.api.quake_series import precision, contrasts


def estimate(study, report, *, cap):
    if report["study"] != study or set(report) != {"study", "n", "complete", "sd"}:
        raise ValueError("expected a masked pilot summary")
    if cap is None or cap <= 0:
        raise ValueError("positive precommitted cap required")
    return precision.reassess(report, cap=cap)


def conceal(study, roster):
    """Run in the evaluator context on development data only."""
    units = []
    for row in roster:
        if (
            set(row) != {"id", "stratum", "bounds"}
            or not isinstance(row["id"], str)
            or not row["id"].strip()
        ):
            raise ValueError("each pilot unit needs a distinct ID, stratum and bounds")
        values = {k: contrasts.Bounds(*v) for k, v in row["bounds"].items()}
        units.append((row["id"], row["stratum"], values))
    return precision.masked(study, units)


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
    a = parser.parse_args()
    spec = precision.protocol(a.study)
    if a.pilot:
        out = conceal(a.study, json.loads(a.pilot.read_bytes()))
    elif a.estimate:
        out = estimate(a.study, json.loads(a.estimate.read_bytes()), cap=a.cap)
    elif a.scenario is not None:
        sd = {
            k: a.scenario * obj["difference"] / 0.20 for k, obj in spec["goals"].items()
        }
        out = precision.size(a.study, sd, a.retention)
    else:
        out = spec
    print(json.dumps(out, sort_keys=True, allow_nan=False))


if __name__ == "__main__":
    main()
