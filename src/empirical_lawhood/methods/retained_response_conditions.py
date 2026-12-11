# SPDX-License-Identifier: MPL-2.0
"""Building delivery and three-horizon comparisons from icf-yolo 2c9c7faa."""

from collections import defaultdict

import numpy as np


def building_setpoints(observations):
    """Compare both requests to zero at identical receiver steps within each bundle."""
    bundles = defaultdict(lambda: defaultdict(dict))
    for row in observations:
        if row["phase"] != "receiver":
            continue
        steps = bundles[row["bundle_id"]][row["action_delta_k"]]
        if row["step_index"] in steps:
            raise ValueError("duplicate receiver step in a building branch")
        steps[row["step_index"]] = row
    rows = []
    for bundle, branches in sorted(bundles.items()):
        zero = branches[0]
        for action in (-1, 1):
            paired = branches[action]
            if paired.keys() != zero.keys() or not paired:
                raise ValueError(f"incomplete setpoint comparison for {bundle}")

            def difference(column):
                return np.array(
                    [row[column] - zero[step][column] for step, row in paired.items()]
                )

            requested = difference("requested_setpoint_k")
            measured = difference("realized_heating_setpoint_k")
            displacement = difference("comfort_distance_k")
            request_rms = np.sqrt(np.mean(requested**2))
            measured_rms = np.sqrt(np.mean(measured**2))
            ratio = measured_rms / max(request_rms, 1e-12)
            rows.append(
                {
                    "independent_unit_id": f"bop::{bundle}",
                    "nested_action_id": f"delta_{action:+d}K",
                    "substrate": "boptest",
                    "requested_action_rms_k": request_rms,
                    "measured_realization_rms_k": measured_rms,
                    "measured_to_requested_ratio": ratio,
                    "action_invariant_fraction": np.mean(
                        np.abs(measured) < 0.1 * np.maximum(np.abs(requested), 1e-12)
                    ),
                    "maximum_receiver_displacement_k": np.max(np.abs(displacement)),
                    "final_receiver_displacement_k": displacement[-1],
                    "effect_native": ratio,
                    "classification": (
                        "MEASURED_REALIZATION_CHANNEL_ACTION_INVARIANT"
                        if ratio < 0.1
                        else "MEASURED_REALIZATION_CHANNEL_ACTION_SENSITIVE"
                    ),
                }
            )
    displaced = [r for r in rows if r["maximum_receiver_displacement_k"] > 0.01]
    return {
        "rows": rows,
        "bundles": len(bundles),
        "nested_actions": len(rows),
        "actions_above_0p01_k": len(displaced),
        "bundles_above_0p01_k": len({r["independent_unit_id"] for r in displaced}),
    }


def _fit(left, right):
    x_mean, y_mean = left.mean(axis=0), right.mean(axis=0)
    x, y = left - x_mean, right - y_mean
    matrix = np.linalg.solve(x.T @ x + 0.001 * np.eye(x.shape[1]), x.T @ y).T
    return matrix, y_mean - matrix @ x_mean


def _propagators(substrate, rows, horizons, keys, coordinates):
    by_time = {h: {} for h in horizons}
    for row in rows:
        if row["horizon_s"] not in by_time:
            continue
        index = by_time[row["horizon_s"]]
        key = tuple(row[k] for k in keys)
        if key in index:
            raise ValueError(f"duplicate three-clock join key in {substrate}")
        index[key] = [row[c] for c in coordinates]
    low, middle, high = by_time.values()
    # The reversed-pair control depends on the original early-clock row order.
    common = [key for key in low if key in middle and key in high]
    first, second, last = (
        np.array([index[key] for key in common]) for index in by_time.values()
    )
    groups = np.array([key[0] for key in common])
    result = []
    for held in sorted(set(groups)):
        train, test = groups != held, groups == held
        m12, _ = _fit(first[train], second[train])
        m23, _ = _fit(second[train], last[train])
        direct, offset = _fit(first[train], last[train])
        wrong, wrong_offset = _fit(first[train], last[train][::-1])

        def error(prediction):
            return np.sqrt(np.mean((last[test] - prediction) ** 2))

        rmse = error(first[test] @ direct.T + offset)
        wrong_rmse = error(first[test] @ wrong.T + wrong_offset)
        persistence = error(first[test])
        scale = np.linalg.norm(direct, ord="fro")
        residual = np.linalg.norm(direct - m23 @ m12, ord="fro")
        result.append(
            {
                "independent_unit_id": str(held),
                "substrate": substrate,
                "propagator_rmse": rmse,
                "persistence_rmse": persistence,
                "wrong_horizon_rmse": wrong_rmse,
                "advantage": persistence - rmse,
                "wrong_horizon_specificity_advantage": wrong_rmse - rmse,
                "closure_residual": residual / scale if scale > 0 else residual,
                "effect_native": persistence - rmse,
            }
        )
    return result, {
        "horizons_s": horizons,
        "complete_triples": len(common),
        "eligible_units": len(result),
        "better_than_persistence": sum(bool(r["advantage"] > 0) for r in result),
    }


def local_propagators(gym, building):
    valid = [r for r in gym if r["valid"]]
    plasma, gp = _propagators(
        "gym_torax",
        valid,
        (1, 3, 10),
        ("parameter_cell_id", "experiment", "anchor_s", "port", "dose_label"),
        [f"response_g{i:02d}" for i in range(24)],
    )
    valid = [r for r in building if r["valid"] and r["prepared_cell_valid"]]
    times = sorted({r["horizon_s"] for r in valid})
    buildings, bp = _propagators(
        "boptest",
        valid,
        (times[0], times[len(times) // 2], times[-1]),
        ("bundle_id", "action_delta_k"),
        ("paired_temperature_displacement_k", "paired_comfort_distance_displacement_k"),
    )
    for inputs, result, key, census in (
        (gym, plasma, "parameter_cell_id", gp),
        (building, buildings, "bundle_id", bp),
    ):
        census["assigned_units"] = sorted({r[key] for r in inputs})
        census["without_complete_valid_triple"] = sorted(
            set(census["assigned_units"]) - {r["independent_unit_id"] for r in result}
        )
    return {"rows": plasma + buildings, "gym_torax": gp, "boptest": bp}
