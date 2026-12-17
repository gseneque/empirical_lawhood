# SPDX-License-Identifier: MPL-2.0
"""Conditional design sensitivities for a single exposed rehearsal of each kind.

These are planning calculations. No rehearsal outcomes estimate a population SD
or a probability of whole-unit retention here.
"""

import argparse
from math import ceil, sqrt
import json
from pathlib import Path
from statistics import NormalDist

from scipy.stats import binom, beta


def upper(n, discordances=0):
    if not 0 <= discordances <= n or n <= 0:
        raise ValueError("require a positive independent sample")
    if discordances == n:
        return 1.0
    if discordances == 0:
        return 1 - 0.025 ** (1 / n)
    return float(beta.ppf(0.975, discordances + 1, n - discordances))


def minimum(d=0):
    n = d + 1
    while upper(n, d) >= 0.1:
        n += 1
    return n


def retention(n, p, required):
    return float(binom.sf(required - 1, n, p))


def schedule(p, need, assurance=0.9, step=2):
    if not 0 < p <= 1 or not 0 < assurance < 1 or need < 1 or step < 1:
        raise ValueError("invalid planning scenario")
    n = step * ceil(need / step)
    while retention(n, p, need) < assurance:
        n += step
    return n


def result(seconds17, seconds19, size17, size19):
    if min(seconds17, seconds19) <= 0 or min(size17, size19) < 0:
        raise ValueError("require complete measured unit times and nonnegative sizes")
    z = NormalDist().inv_cdf(0.975)
    adj = NormalDist().inv_cdf(0.9875)
    ps = (1, 0.95, 0.9, 0.8, 0.7, 0.6, 0.5)

    def row(n, dt, storage, step):
        # Distinguish time for one run from separate cold checks and copies.
        return dict(
            units=n,
            acquisition_hours=n * dt / 3600,
            single_copy_GiB=n * storage / 2**30,
            upper_zero=upper(n),
            upper_one=upper(n, 1),
            normal_95_halfwidth_by_sd={
                str(sd): z * sd / sqrt(n) for sd in (0.2, 0.3, 0.5, 0.75, 1, 2)
            },
            simultaneous_975_halfwidth_by_sd={
                str(sd): adj * sd / sqrt(n) for sd in (0.2, 0.3, 0.5, 0.75, 1)
            },
            p_at_least_8={str(p): retention(n, p, 8) for p in ps},
            p_at_least_36={str(p): retention(n, p, 36) for p in ps},
            p_at_least_36_both_halves_18={
                str(p): retention(n // 2, p, 18) ** 2 for p in ps
            }
            if step == 2
            else None,
        )

    thresholds = {str(d): minimum(d) for d in range(4)}
    return dict(
        scope="design sensitivity only, one independent rehearsal per study",
        unit_seconds=dict(e17c=seconds17, e19c=seconds19),
        unit_bytes=dict(e17c=size17, e19c=size19),
        exact_upper_below_point_one_minimum_by_discordances=thresholds,
        two_sided_95_completion_interval_one_of_one=[0.025, 1.0],
        e17c=[row(n, seconds17, size17, 32) for n in (32, 64, 96, 128, 192)],
        e19c=[
            row(n, seconds19, size19, 2)
            for n in (8, 20, 36, 40, 44, 48, 52, 56, 60, 64, 72, 80)
        ],
        e19c_minimum_even_scheduled={
            str(p): {str(need): schedule(p, need) for need in (8, 36, thresholds["1"])}
            for p in ps
        },
        notes=[
            "A unit is a whole matched block or founder lineage. Slot repetitions share one history.",
            "SD values are assumptions for paired unit differences, without an estimated design effect.",
            "Illustrative normal widths assume complete data. Actual inference requires the specified clustered resampling.",
            "The common independent whole-unit retention model presumes both sides equivalent. It covers availability only.",
            "The upper discordance bound assumes an independent common rate and addresses a robustness diagnostic only.",
            "It cannot compensate for unknown assignments or show a population gain.",
            "Acquire no replacements and never extend a sample to a number of successes.",
        ],
    )


def measured(stage, clock):
    jobs = json.loads((stage / "allocation.json").read_text())["jobs"]
    sizes = []
    for spec in jobs:
        base = stage / "originals" / spec["tag"]
        files = json.loads((base / "manifest.json").read_text())
        sizes.append(sum((base / key).stat().st_size for key in files))
    wall = next(
        row for row in clock.read_text().splitlines() if "Elapsed (wall clock)" in row
    )
    pieces = wall.split()[-1].split(":")
    seconds = sum(60**i * float(part) for i, part in enumerate(reversed(pieces)))
    return seconds, sum(sizes), max(sizes)


def main(base):
    a = measured(base / "quake/e17-block", base / "ledger/e17-rehearsal-time")
    b = measured(base / "quake/e19-lineage", base / "ledger/e19-rehearsal-time")
    r = result(a[0], b[0], a[1], b[1])
    r["max_world_bytes"] = dict(e17c=a[2], e19c=b[2])
    print(json.dumps(r, allow_nan=False, indent=2))


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("run_root", type=Path)
    main(parser.parse_args().run_root)
