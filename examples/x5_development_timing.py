# SPDX-License-Identifier: MPL-2.0
"""Check X5 development pulse timing against the matched interior comparator."""

import argparse
from hashlib import sha256
import json
from pathlib import Path

import numpy as np

from empirical_lawhood.api.historical_response import x5
from empirical_lawhood.api.historical_response.storage import StudyProducts


def measure_window(active, baseline, window):
    """Compare the persisted ledger values at the end of each simulator interval."""
    port = window.action_id
    changes = {}
    # The first component is the commanded current or power in each native action vector.
    for ledger in ("requested", "applied"):
        changes[ledger] = [
            t
            for t, row in active.items()
            if t in baseline
            and not np.isclose(
                row[ledger][port][0],
                baseline[t][ledger][port][0],
            )
        ]
    first_requested = min(changes["requested"], default=None)
    first_applied = min(changes["applied"], default=None)
    returned = max(changes["applied"]) + 1 if changes["applied"] else None
    return_observed = returned in active and returned in baseline
    expected_first = window.start_s + 2
    expected_return = window.end_s + 2
    return {
        "port": port,
        "expected_first": expected_first,
        "expected_return": expected_return,
        "first_requested": first_requested,
        "first_applied": first_applied,
        "return_applied": returned,
        "return_observed": return_observed,
        "passed": first_requested == first_applied == expected_first
        and returned == expected_return
        and return_observed,
    }


def check(workspace):
    products = StudyProducts.open(workspace, "x5", for_write=False)
    issue = products.read("issue")
    freeze = products.read("freeze")
    if freeze["issue_sha256"] != sha256(products.bytes("issue.json")).hexdigest():
        raise ValueError("The X5 freeze belongs to another issue")
    if not freeze["qualified"]:
        raise ValueError("The X5 numerical floor did not qualify")
    rows = []
    for entry in issue["design"]["cells"]["development"]:
        cell = x5.ParameterCell(**entry)
        prefix = f"development/{cell.parameter_cell_id}/"
        comparator = next(
            b for b in x5.comparator_branches((cell,)) if b.medium == "interior"
        )
        reference = products.read(prefix + comparator.branch_id)
        baseline = {s["time_s"]: s for s in reference["samples"]}
        scaling = [
            b for b in x5.interior_branches(x5.CONFIG, (cell,)) if b.anchor_s == 115.0
        ]
        for branch in [*scaling, *x5.composition_branches(x5.CONFIG, (cell,))]:
            record = products.read(prefix + branch.branch_id)
            active = {s["time_s"]: s for s in record["samples"]}
            ports = [w.action_id for w in branch.windows]
            if len(ports) != len(set(ports)):
                raise ValueError(
                    f"Cannot attribute two windows to one port in {branch.branch_id}"
                )
            for window in branch.windows:
                row = measure_window(active, baseline, window)
                if record["terminated_early"] or reference["terminated_early"]:
                    row["passed"] = False
                rows.append(
                    {
                        "cell": cell.parameter_cell_id,
                        "branch": branch.branch_id,
                        "experiment": branch.experiment,
                        **row,
                    }
                )
    scaling_rows = [r for r in rows if r["experiment"] == "x3_interior_chart"]
    composition_rows = [r for r in rows if r["experiment"] == "x5_composition"]
    return {
        "freeze_sha256": sha256(products.bytes("freeze.json")).hexdigest(),
        "development_cells": len(issue["design"]["cells"]["development"]),
        "interior_scaling_checked": len(scaling_rows),
        "interior_scaling_passed": sum(r["passed"] for r in scaling_rows),
        "composition_windows_checked": len(composition_rows),
        "composition_windows_passed": sum(r["passed"] for r in composition_rows),
        "all_match": bool(
            scaling_rows and composition_rows and all(r["passed"] for r in rows)
        ),
        "rows": rows,
    }


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument(
        "workspace", type=Path, help="X5 workspace with a completed development freeze"
    )
    report = check(parser.parse_args().workspace)
    print(json.dumps(report, indent=2))
    raise SystemExit(0 if report["all_match"] else 1)
