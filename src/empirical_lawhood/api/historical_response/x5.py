# SPDX-License-Identifier: MPL-2.0
"""X5 paired pulse-order diagnostic at the registered 10-second horizon."""

from dataclasses import asdict
from itertools import combinations
import json

import numpy as np
import pyarrow as pa
import pyarrow.parquet as pq

from empirical_lawhood.adapters.simulators.torax_x5.contracts import (
    EnsembleConfig,
    GymToraxProgrammeConfig,
    Parameter,
)
from empirical_lawhood.adapters.simulators.torax_x5.ensemble import (
    generate_parameter_cells,
)
from empirical_lawhood.adapters.simulators.torax_x5.environment import (
    ParameterCell,
    run_frozen_schedule,
)
from empirical_lawhood.adapters.simulators.torax_x5.paired_probes import (
    comparator_branches,
    composition_branches,
    interior_branches,
)
from empirical_lawhood.adapters.simulators.torax_x5.response_gauge import (
    build_gauge_vector,
)
from empirical_lawhood.adapters.simulators.torax_x5.schedules import (
    build_pulse_schedule,
    build_window_schedule,
    interior_reference_factory,
    stock_reference_values,
)
from empirical_lawhood.science.evidence.evidence import OutcomeAccess
from .preparations import PLASMA_COORDINATES, PLASMA_DOMAIN, check_disjoint
from .operands import operand_bytes

CONFIG = GymToraxProgrammeConfig()
ROOT = "runs/gym_torax_mesoscopic_response_v1r4/"
SOURCES = {
    "development": (
        "development/medium_cells.parquet",
        "9ee569adc99db053a44e022162d969c75487efe2ebc71aa18442e3af18bf258f",
    ),
    "evaluation": (
        "freeze/evaluation_cells.parquet",
        "27147d965242e61993722dac256be9370d44536d2c3be3bd83bbefeda7533f02",
    ),
}
MEDIUM = (
    "development/selected_interior_medium.json",
    "b9b6b9f8b824f85907f2f85b2e5bbd08ff43f7fc5cd3e8da8d2ae3c78757d464",
)


def design(seed, mode):
    cells, old = {}, []
    for phase, (path, digest) in SOURCES.items():
        archive = pq.read_table(
            pa.BufferReader(operand_bytes(ROOT + path, digest))
        ).to_pylist()
        old.extend(tuple(r[k] for k in PLASMA_COORDINATES) for r in archive)
        if mode == "historical":
            cells[phase] = archive
        else:
            parameters = tuple(
                Parameter(k, a, b)
                for k, (a, b) in zip(PLASMA_COORDINATES, PLASMA_DOMAIN, strict=True)
            )
            ensemble = EnsembleConfig(
                f"x5-development-{seed}", f"x5-evaluation-{seed}", parameters
            )
            cells[phase] = [
                asdict(c) for c in generate_parameter_cells(ensemble, partition=phase)
            ]
    vectors = [
        tuple(r[k] for k in PLASMA_COORDINATES)
        for group in cells.values()
        for r in group
    ]
    check_disjoint(vectors, old if mode == "disjoint" else ())
    selected = json.loads(operand_bytes(ROOT + MEDIUM[0], MEDIUM[1]))
    return {
        "cells": cells,
        "physical_vectors": vectors,
        "interior_fraction": selected["selected_fraction"],
        "source_bindings": SOURCES,
        "selected_medium": MEDIUM,
        "protocol_revision": "26b65d9d",
        "donor_revision": "ae022bfa6bd9be6c93d1ce037c0177bffe925758",
    }


def _rollout(cell, schedule, dt):
    result = run_frozen_schedule(
        cell=cell, schedule=schedule, zero_reward=True, internal_dt_s=dt
    )
    times = []
    for snap in result.snapshots:
        coords = snap.coordinates
        profiles = {
            k: (coords["rho_face_norm" if k == "q" else "rho_norm"], snap.profiles[k])
            for k in ("T_e", "T_i", "n_e", "q")
        }
        gauge = build_gauge_vector(
            profiles=profiles,
            volume_derivative_coordinates=coords["rho_norm"],
            volume_derivative=snap.profiles["vpr"],
            config=CONFIG.gauge,
        )
        times.append(
            {
                "time_s": snap.time_s,
                "gauge": gauge.values.tolist(),
                "clipped": snap.action_clipped,
                "sim_error": snap.numerics["sim_error"],
                "sim_status": snap.numerics["sim_status"],
                "requested": {k: v.tolist() for k, v in snap.requested_actions.items()},
                "applied": {k: v.tolist() for k, v in snap.applied_actions.items()},
                "scalars": snap.scalars,
                "profiles": {k: v.tolist() for k, v in snap.profiles.items()},
            }
        )
    return {
        "schedule_sha256": result.schedule_fingerprint,
        "terminated_early": result.terminated_early,
        "coordinates": {
            k: v.tolist() for k, v in result.snapshots[0].coordinates.items()
        },
        "samples": times,
    }


def _capture(products, name, cell, schedule, dt, access):
    if products.exists(name + ".json"):
        return products.read(name)
    try:
        result = _rollout(cell, schedule, dt)
    except (ValueError, RuntimeError, FloatingPointError) as error:
        result = {
            "samples": [],
            "error": str(error),
            "terminated_early": True,
            "schedule_sha256": schedule.fingerprint,
        }
    products.publish(name, result, access=access)
    return result


def _samples(record):
    return {r["time_s"]: r for r in record["samples"]}


def _valid(row):
    return (
        not row["clipped"]
        and row["sim_error"] == 0
        and row["sim_status"] == "completed"
    )


def numerical_floor(products):
    effects, census = {}, []
    cell = ParameterCell("g7-numerical-floor")
    for dt in (1.0, 0.5, 0.25):
        histories = []
        for port, delta in ((None, 0.0), ("NBI", 3.3e6)):
            schedule = build_pulse_schedule(
                schedule_id="g7_numerical_" + ("nbi_ph" if port else "comparator"),
                actions=CONFIG.actions,
                probe=CONFIG.probe,
                anchor_s=0.0,
                comparator_at=stock_reference_values,
                perturbed_action=port,
                delta=delta,
                final_time_s=11.0,
            )
            record = _capture(
                products,
                f"numerics/dt-{dt}/{schedule.schedule_id}",
                cell,
                schedule,
                dt,
                OutcomeAccess.DEVELOPMENT_VISIBLE,
            )
            samples = _samples(record)
            valid = (
                not record["terminated_early"]
                and all(t in samples for t in (1, 2, 4, 11))
                and all(_valid(s) for s in samples.values())
            )
            census.append(
                {
                    "internal_dt_s": dt,
                    "schedule": schedule.schedule_id,
                    "status": "COMPLETE" if valid else "UNEVALUABLE",
                }
            )
            if valid:
                histories.append(samples)
        if len(histories) != 2:
            continue
        zero, action = histories
        effects[str(dt)] = {
            str(h): (
                np.array(action[1 + h]["gauge"])
                - action[1]["gauge"]
                - zero[1 + h]["gauge"]
                + zero[1]["gauge"]
            ).tolist()
            for h in (1, 3, 10)
        }
    if len(effects) != 3:
        return {"census": census, "qualified": False, "paired_effects": effects}
    floors = {
        str(h): np.max(
            [
                np.abs(np.array(effects[str(dt)][str(h)]) - effects["1.0"][str(h)])
                for dt in (0.5, 0.25)
            ],
            axis=0,
        ).tolist()
        for h in (1, 3, 10)
    }
    return {
        "census": census,
        "qualified": True,
        "component_floors": floors,
        "paired_effects": effects,
    }


def _pair(branch, observed, comparator):
    samples, zero = _samples(observed), _samples(comparator)
    start, end = branch.anchor_s + 1, branch.anchor_s + 11
    row = {
        "port": branch.port,
        "label": branch.dose_label,
        "branch": branch.branch_id,
        "valid": False,
    }
    if (
        observed["terminated_early"]
        or comparator["terminated_early"]
        or any(
            t not in data
            for data in (samples, zero)
            for t in range(int(start), int(end) + 1)
        )
    ):
        return {**row, "reason": "INCOMPLETE_TRAJECTORY"}
    equal = np.array_equal(samples[start]["gauge"], zero[start]["gauge"])
    vector = (np.array(samples[end]["gauge"]) - samples[start]["gauge"]) - (
        np.array(zero[end]["gauge"]) - zero[start]["gauge"]
    )
    delivered = {}
    clocks = np.arange(start, max(w.end_s for w in branch.windows) + 3.0)
    for action in CONFIG.actions:
        differences = [
            samples[t]["applied"][action.action_id][0]
            - zero[t]["applied"][action.action_id][0]
            for t in clocks
        ]
        delivered[action.action_id] = float(np.trapezoid(differences, clocks))
    return {
        **row,
        "valid": equal
        and all(
            _valid(data[t])
            for data in (samples, zero)
            for t in range(int(start), int(end) + 1)
        ),
        "prefix_equal": equal,
        "integrated_applied_dose": delivered,
        "response": vector.tolist(),
    }


def comparisons(rows, floor):
    weights = np.full(24, 1 / 24)

    def norm(vector):
        return float(np.sqrt(np.sum(weights * vector**2)))

    floor_norm = norm(np.array(floor))
    values = {
        (r["port"].lower(), r["label"]): np.array(r["response"])
        for r in rows
        if r["valid"]
    }
    outcomes = []
    for a, b in combinations([x.action_id.lower() for x in CONFIG.actions], 2):
        pair = f"{a}-{b}"
        single_keys = [(p, s) for p in (a, b) for s in ("early", "late")]
        singles = {
            f"{p}-{s}": norm(values[p, f"single-{s}"])
            for p, s in single_keys
            if (p, f"single-{s}") in values
        }
        row = {
            "pair": pair,
            "status": "UNEVALUABLE",
            "interaction_status": "UNEVALUABLE",
            "single_pulse_norms": singles,
            "singles_above_floor": {k: v > floor_norm for k, v in singles.items()},
        }
        factorial = [(pair, "sim-" + s) for s in ("mm", "mp", "pm", "pp")]
        if all(key in values for key in factorial):
            mm, mp, pm, pp = (values[key] for key in factorial)
            interaction = norm((pp - pm - mp + mm) / 4)
            row.update(
                interaction_status="EVALUATED",
                interaction_norm=interaction,
                interaction_above_floor=interaction > floor_norm,
            )
        orders = [(pair, f"order-{a}-{b}"), (pair, f"order-{b}-{a}")]
        if all(key in values for key in orders):
            ab, ba = (values[key] for key in orders)
            difference = norm(ab - ba)
            row.update(
                order_difference_norm=difference,
                order_above_floor=difference > floor_norm,
            )
            if len(singles) == len(single_keys):
                ae, al, be, bl = (values[p, f"single-{s}"] for p, s in single_keys)
                residual = np.concatenate((ab - (ae + bl), ba - (be + al)))
                row.update(
                    status="EVALUATED",
                    convolution_residual_norm=float(
                        np.sqrt(np.sum(np.tile(weights, 2) * residual**2))
                    ),
                )
        outcomes.append(row)
    return outcomes


def _phase(products, design, phase, floor):
    access = (
        OutcomeAccess.DEVELOPMENT_VISIBLE
        if phase == "development"
        else OutcomeAccess.EVALUATION_SEALED
    )
    result = []
    for cell_row in design["cells"][phase]:
        cell = ParameterCell(**cell_row)
        comparator = next(
            b for b in comparator_branches((cell,)) if b.medium == "interior"
        )
        # Matched positive and negative h and 2h controls at the registered order anchor.
        scaling = [b for b in interior_branches(CONFIG, (cell,)) if b.anchor_s == 115.0]
        rows = []
        for branch in (comparator, *composition_branches(CONFIG, (cell,)), *scaling):
            schedule = build_window_schedule(
                schedule_id=branch.branch_id,
                actions=CONFIG.actions,
                comparator_at=interior_reference_factory(design["interior_fraction"]),
                windows=branch.windows,
                final_time_s=branch.final_time_s,
            )
            raw = _capture(
                products,
                f"{phase}/{cell.parameter_cell_id}/{branch.branch_id}",
                cell,
                schedule,
                1.0,
                access,
            )
            if branch == comparator:
                zero = raw
            else:
                rows.append(_pair(branch, raw, zero))
        vectors = {
            (r["port"], r["label"]): np.asarray(r["response"])
            for r in rows
            if r["valid"]
        }
        weights = np.full(24, 1 / 24)
        scaling_rows = []
        for port in CONFIG.actions:
            labels = ("ph", "mh", "p2h", "m2h")
            if any((port.action_id, label) not in vectors for label in labels):
                scaling_rows.append({"port": port.action_id, "status": "UNEVALUABLE"})
                continue
            ph, mh, p2h, m2h = (vectors[port.action_id, label] for label in labels)
            numerator = np.sqrt(
                np.sum(weights * (p2h - 2 * ph) ** 2)
                + np.sum(weights * (m2h - 2 * mh) ** 2)
            )
            denominator = max(
                np.sqrt(np.sum(weights * p2h**2) + np.sum(weights * m2h**2)),
                np.sqrt(np.sum(weights * np.asarray(floor) ** 2)),
            )
            scaling_rows.append(
                {
                    "port": port.action_id,
                    "central_direction": ((ph - mh) / 2).tolist(),
                    "chart_relative_error_at_2h": float(numerator / denominator)
                    if denominator
                    else None,
                }
            )
        result.append(
            {
                "cell": cell.parameter_cell_id,
                "dose_scaling": scaling_rows,
                "comparator": comparator.branch_id,
                "comparator_terminated": zero["terminated_early"],
                "branches": rows,
                "pairs": comparisons(rows, floor),
            }
        )
    return result


def develop(products, design):
    num = numerical_floor(products)
    if not num["qualified"]:
        return {"qualified": False, "numerics": num, "claim": "X5_ORDER_DIAGNOSTIC"}
    floor = num["component_floors"]["10"]
    return {
        "qualified": True,
        "numerics": num,
        "floor_norm": float(
            np.sqrt(np.sum(np.full(24, 1 / 24) * np.array(floor) ** 2))
        ),
        "development": _phase(products, design, "development", floor),
        "claim": "X5_ORDER_DIAGNOSTIC",
    }


def evaluate(products, design, freeze):
    rows = _phase(
        products, design, "evaluation", freeze["numerics"]["component_floors"]["10"]
    )
    pairs = [p for c in rows for p in c["pairs"]]
    return {
        "held": rows,
        "assigned_cells": len(rows),
        "assigned_pairs": len(pairs),
        "evaluated_pairs": sum(p["status"] == "EVALUATED" for p in pairs),
        "above_floor": sum(
            p["status"] == "EVALUATED" and p["order_above_floor"] for p in pairs
        ),
        "floor_norm": freeze["floor_norm"],
        "claim": "X5_ORDER_DIAGNOSTIC",
        "c8": "UNEVALUATED_PREREQUISITES",
    }
