# SPDX-License-Identifier: MPL-2.0
"""Compare the driven-voltage and full path ratios on the acquired thermal RC roots."""

import argparse
from hashlib import sha256
from io import BytesIO
import json
from pathlib import Path

import numpy as np
from scipy.linalg import toeplitz

from empirical_lawhood.domains.circuits.thermal_rc import assessment, physics
from empirical_lawhood.methods.path_likelihood.scores import gaussian_joint_log_density


def load(path):
    return json.loads(path.read_bytes())


def batch_arrays(batch, output_dir):
    raw = (output_dir / batch["operation"] / "arrays.bin").read_bytes()
    identity = batch["array"]["value"]
    if len(raw) != identity["size_bytes"] or sha256(raw).hexdigest() != identity["sha256"]:
        raise ValueError(f"Array container does not match receipt for {batch['operation']}")
    with np.load(BytesIO(raw), allow_pickle=False) as archive:
        return {k: archive[k] for k in ("root", "forward_nodes", "reverse_nodes")}


def cohort_projection(record, parameters, output_dir):
    census = record["evaluation"]["measurement"]
    if census["assigned"] != census["evaluable"]:
        raise ValueError("The assigned and evaluable held populations differ")
    maxima = {}
    seen = set()
    count = 0
    rates = np.array([1.0, 1.0, float(parameters["hidden_rate"])])
    for batch in record["batches"]:
        if batch["phase"] != "evaluate":
            continue
        arrays = batch_arrays(batch, output_dir)
        roots = arrays["root"].tolist()
        first = batch["first_root"]
        if roots != list(range(first, first + batch["count"])) or seen.intersection(roots):
            raise ValueError(f"Repeated or missing held roots starting at {first}")
        seen.update(roots)
        count += 1
        for index, (phase, angle) in enumerate(zip(physics.SETTINGS, physics.PHASES, strict=True)):
            for grid in (4, 8, 16):
                clock = np.arange(0, 17, 16 // grid) / 16
                covariance = toeplitz(np.exp(-clock))
                forward, reverse = (
                    physics.means(angle, clock, reverse=rev, driven=index != 2)
                    for rev in (False, True)
                )
                for bank, mean in (("forward", forward), ("reverse", reverse)):
                    path = arrays[bank + "_nodes"][:, ::16 // grid].copy()
                    path[:, :, 0] += mean
                    if bank == "reverse":
                        path = path[:, ::-1]
                    full = assessment.path_ratio(path, forward, reverse, rates, 1 / grid).sum(axis=1)
                    x = path[:, :, 0]
                    marginal = (
                        gaussian_joint_log_density(x, forward, covariance)
                        - gaussian_joint_log_density(x[:, ::-1], reverse, covariance)
                    )
                    errors = np.abs(marginal - full)
                    if not np.isfinite(errors).all():
                        raise ValueError("A path likelihood is unevaluable")
                    cell = (phase, grid, bank)
                    maxima[cell] = max(maxima.get(cell, 0.0), float(errors.max()))
    low, high = census["root_range"]
    if len(seen) != census["assigned"] or seen != set(range(low, high + 1)):
        raise ValueError("Held root census does not match the publication")
    return {
        "held_roots": len(seen),
        "array_containers_checked_against_original_receipts": count,
        "maximum_full_vs_x_alone": max(maxima.values()),
        "max_by_phase_grid_direction": [
            {"phase": phase, "intervals": grid, "bank": bank, "max_abs_error": value}
            for (phase, grid, bank), value in sorted(maxima.items())
        ],
    }


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--workspace", type=Path, required=True)
    parser.add_argument("--readout", type=Path, required=True, help="Portable read of this workspace")
    parser.add_argument("--definition", type=Path, required=True, help="Selected full-path definition")
    args = parser.parse_args()
    record = load(args.readout)
    definition = load(args.definition)
    outputs = args.workspace / "artifacts" / "runs" / record["run_id"] / "outputs"
    print(json.dumps(cohort_projection(record, definition["parameters"], outputs), indent=2))


if __name__ == "__main__":
    main()
