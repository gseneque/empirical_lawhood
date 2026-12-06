# SPDX-License-Identifier: MPL-2.0
"""Rescore the issued predictions and optionally compare outcomes with the source MAT."""

import argparse
import csv
import hashlib
import io
import json
from pathlib import Path

import numpy as np


HERE = Path(__file__).resolve().parent
RECORDS = HERE / "records"


def read(name):
    return json.loads((RECORDS / f"{name}.json").read_bytes())


def by_cell(rows):
    indexed = {row["cell_id"]: row for row in rows}
    assert len(indexed) == len(rows), "Duplicate physical cell"
    return indexed


def matched_cells():
    split = by_cell([r for r in read("split-freeze")["cells"] if r["partition"] == "EVALUATION"])
    issued = read("evaluation-predictions")
    revealed = read("revealed-outcomes")
    predictions = by_cell(issued["prediction_rows"])
    outcomes = by_cell(revealed["outcome_rows"])
    assert split.keys() == predictions.keys() == outcomes.keys()
    assert issued["evaluation_outcomes_accessed"] is False
    assert issued["charge_grid_ah"] == revealed["charge_grid_ah"]
    assert issued["voltage_selected_model"] == issued["capacity_selected_model"] == "electrical_history"
    grid = issued["charge_grid_ah"]
    assert len(split) == 44 and len(grid) == 8
    rv = issued["voltage_conformal_unit_rmse_radius_v"]
    rc = issued["capacity_conformal_radius_ah"]
    cells = []
    for cell_id, design in sorted(split.items()):
        pred, obs = predictions[cell_id], outcomes[cell_id]
        assert design["policy_readable"] == pred["policy"] == obs["policy"]
        assert pred["policy_support"]["eligible"] and obs["capacity_200_validity"] == "VALID"
        segment, = design["segments"]
        assert segment["batch_date"] == "2018-04-12"
        curve = np.asarray(obs["voltage_cycle_100_v"])
        assert curve.shape == (len(grid),)
        row = dict(cell_id=cell_id, source_row=segment["source_row_one_based"], policy=obs["policy"])
        row["capacity_observed_ah"] = obs["capacity_200_discharge_ah"]
        for model in ("action_only", "electrical_history"):
            voltage = np.asarray(pred["voltage_predictions_v"][model])
            assert voltage.shape == curve.shape
            row[f"voltage_{model}_rmse_v"] = float(np.sqrt(np.mean((voltage - curve) ** 2)))
            capacity = pred["capacity_200_predictions_ah"][model]
            row[f"capacity_{model}_prediction_ah"] = capacity
            row[f"capacity_{model}_error_ah"] = abs(capacity - row["capacity_observed_ah"])
        row["voltage_radius_v"] = rv
        row["voltage_covered"] = int(row["voltage_electrical_history_rmse_v"] <= rv)
        row["capacity_radius_ah"] = rc
        row["capacity_covered"] = int(row["capacity_electrical_history_error_ah"] <= rc)
        cells.append(row)
    return cells, grid, outcomes


def bootstrap(values, seed, rules):
    rng = np.random.default_rng(seed)
    samples = rng.choice(values, size=(rules["bootstrap_draws"], len(values)))
    tail = (1 - rules["confidence"]) / 2
    lower, upper = np.quantile(samples.mean(axis=1), [tail, 1 - tail])
    return [lower, np.mean(values), upper]


def check_scores(cells):
    analysis = read("evaluation-analysis")
    development = read("development-analysis")
    rules = read("model-freeze")["evaluation_rules"]
    policies = np.array([r["policy"] for r in cells])
    labels = np.unique(policies)
    assert len(labels) == analysis["policy_cluster_count"] == 8
    for target, suffix, offset in (("voltage", "rmse_v", 10), ("capacity", "error_ah", 20)):
        metrics = analysis[f"{target}_metrics"]
        errors = {}
        for model in ("action_only", "electrical_history"):
            values = np.array([r[f"{target}_{model}_{suffix}"] for r in cells])
            np.testing.assert_allclose(np.sqrt(np.mean(values**2)), metrics[model]["global_rmse"], rtol=1e-12)
            errors[model] = values
        radius = development[f"{target}_model_metrics"]["electrical_history"]["conformal_unit_rmse_radius"]
        assert metrics["electrical_history"]["frozen_unit_rmse_radius"] == radius
        reported = metrics["electrical_history"]["unit_rmse_coverage"]
        hits = np.array([r[f"{target}_covered"] for r in cells])
        np.testing.assert_array_equal(hits, errors["electrical_history"] <= radius)
        assert np.mean(hits) == reported
        gains = errors["action_only"] - errors["electrical_history"]
        group_means = np.array([np.mean(gains[policies == p]) for p in labels])
        paired = analysis[f"{target}_history"]
        for weights, values, seed in (("cell", gains, offset), ("policy_cluster", group_means, offset + 1)):
            interval = paired[f"{weights}_bootstrap"]
            expected = [interval[k] for k in ("lower", "mean", "upper")]
            np.testing.assert_allclose(bootstrap(values, rules["bootstrap_seed"] + seed, rules), expected, rtol=1e-12)
        leave_out = [np.mean(gains[policies != p]) for p in labels]
        stored = read("readout")[f"{target}_history_leave_one_policy_out"]
        np.testing.assert_allclose([min(leave_out), max(leave_out)], [stored["minimum"], stored["maximum"]])
        baseline_radius = development[f"{target}_model_metrics"]["action_only"]["conformal_unit_rmse_radius"]
        baseline_hits = int(np.sum(errors["action_only"] <= baseline_radius))
        print(f"{target}: history {hits.sum()}/{len(cells)}, baseline at its own radius {baseline_hits}/{len(cells)}")
    print("Policy, assigned cells, voltage covered, capacity covered")
    for p in labels:
        group = [r for r in cells if r["policy"] == p]
        print(p, len(group), sum(r["voltage_covered"] for r in group), sum(r["capacity_covered"] for r in group))


def check_source(path, cells, grid, outcomes):
    import h5py

    member, = [r for r in read("source-manifest")["stanford_batch_members"] if r["batch_date"] == "2018-04-12"]
    with path.open("rb") as stream:
        assert hashlib.file_digest(stream, "sha256").hexdigest() == member["sha256"]
    with h5py.File(path) as source:
        batch = source["batch"]
        for row in cells:
            idx = row["source_row"] - 1
            policy = source[batch["policy_readable"][idx, 0]][:].ravel()
            assert "".join(chr(c) for c in policy) == row["policy"]
            summary = source[batch["summary"][idx, 0]]
            clock = summary["cycle"][:].ravel()
            i100, = np.flatnonzero(clock == 100)
            i200, = np.flatnonzero(clock == 200)
            assert summary["QDischarge"][0, i200] == row["capacity_observed_ah"]
            cycles = source[batch["cycles"][idx, 0]]
            t, current, q, v, temp = [source[cycles[k][i100, 0]][:].ravel() for k in ("t", "I", "Qc", "V", "T")]
            valid = ((t >= 0) & (t <= 240) & (current > 0.05) & (current <= 20) &
                     (q >= -0.1) & (q <= 2) & (v >= 1.5) & (v <= 4.5) & (temp >= -20) & (temp <= 100))
            # Reverse before finding the first occurrence to retain the last sample at each charge.
            charges, indices = np.unique(q[valid][::-1], return_index=True)
            assert len(q[valid]) >= 8 and charges[0] <= grid[0] < grid[-1] <= charges[-1]
            curve = np.interp(grid, charges, v[valid][::-1][indices])
            np.testing.assert_array_equal(curve, outcomes[row["cell_id"]]["voltage_cycle_100_v"])
    print(f"Source agrees at all {len(cells) * len(grid)} voltage coordinates, {len(cells)} capacities and policy labels.")


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--source-mat", type=Path, help="Corrected 12 April 2018 Stanford MAT file")
    parser.add_argument("--write-table", action="store_true", help="Regenerate cells.csv from the sealed records")
    args = parser.parse_args()
    for line in (RECORDS / "SHA256SUMS").read_text().splitlines():
        digest, name = line.split()
        assert hashlib.sha256((RECORDS / name).read_bytes()).hexdigest() == digest, name
    reveal = read("reveal-manifest")
    assert reveal["no_refit_after_reveal"] and reveal["no_reselection_after_reveal"]
    assert reveal["evaluation_outcomes_previously_accessed"] is False
    for key in ("evaluation_predictions", "model_freeze", "development_analysis"):
        path = RECORDS / (key.replace("_", "-") + ".json")
        assert hashlib.sha256(path.read_bytes()).hexdigest() == reveal["frozen_inputs"][key]["sha256"]
    for later, key in (("revealed-outcomes", "reveal_manifest"), ("evaluation-analysis", "revealed_outcomes")):
        path = RECORDS / (key.replace("_", "-") + ".json")
        assert hashlib.sha256(path.read_bytes()).hexdigest() == read(later)[key]["artifact"]["sha256"]
    rows, charge_grid, observed = matched_cells()
    check_scores(rows)
    if args.source_mat:
        check_source(args.source_mat, rows, charge_grid, observed)
    buffer = io.StringIO()
    writer = csv.DictWriter(buffer, list(rows[0]), lineterminator="\n")
    writer.writeheader()
    writer.writerows(rows)
    table = HERE / "cells.csv"
    if args.write_table:
        table.write_bytes(buffer.getvalue().encode())
    else:
        assert table.read_bytes() == buffer.getvalue().encode(), "Cell table differs from frozen rows"
