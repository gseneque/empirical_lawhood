# SPDX-License-Identifier: MPL-2.0
"""Recreate the published Wave 2 R26 definitions and bind the local development parent."""
import argparse
from hashlib import sha256
import json
from pathlib import Path

from empirical_lawhood.api.model_free_matrix import parent_readout_sha256
from empirical_lawhood.api.preparation_reuse_operands import open_released_operands


def write_definition(path, definition):
    data = (json.dumps(definition, sort_keys=True, indent=2, allow_nan=False) + "\n").encode()
    if path.exists():
        if path.read_bytes() != data:
            raise ValueError(f"A different definition already exists at {path}")
        return
    with path.open("xb") as stream:
        stream.write(data)


def wave_seeds(role, count):
    seeds = []
    for index in range(count):
        label = f"empirical-lawhood/paper-1.0.0/wave-02/r26/{role}/{index}"
        seed = int.from_bytes(sha256(label.encode("ascii")).digest()[:8], "big") % 2**63
        seeds.append(seed)
    return sorted(seeds)


def freeze(directory):
    workflows = Path("programmes/foundations/emergent-structure/workflows")
    pilot = json.loads((workflows / "model-free/handoff-entry-pilot.json").read_bytes())
    with open_released_operands(workflows / "preparation-and-reuse/operands", "r26") as operands:
        confirmation = operands.document("definition")
    definitions = (("development", pilot, 1), ("confirmation", confirmation, 128))
    exposed = {row["seed"] for _, definition, _ in definitions for row in definition["roots"]}
    directory.mkdir(parents=True, exist_ok=True)
    for role, definition, count in definitions:
        seeds = wave_seeds(role, count)
        if len(set(seeds)) != count or exposed.intersection(seeds):
            raise ValueError("The published R26 allocations overlap")
        exposed.update(seeds)
        for row, seed in zip(definition["roots"], seeds, strict=True):
            row["seed"] = seed
        name = "development" if role == "development" else "confirmation-before-parent"
        write_definition(directory / f"{name}.json", definition)


def bind_parent(directory, workspace):
    result = json.loads((workspace / "scratch/result.json").read_bytes())["scientific_result"]
    pilot = json.loads((directory / "development.json").read_bytes())
    if (result["scientific_completion"] != "COMPLETED"
            or [row["seed"] for row in result["roots"]] != [row["seed"] for row in pilot["roots"]]):
        raise ValueError("Select the completed development run for this allocation")
    definition = json.loads((directory / "confirmation-before-parent.json").read_bytes())
    definition["settings"]["confirmation"]["parent_readout_sha256"] = parent_readout_sha256(result)
    write_definition(directory / "confirmation.json", definition)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("operation", choices=("freeze", "bind-parent"))
    parser.add_argument("--directory", type=Path, required=True)
    parser.add_argument("--parent-workspace", type=Path)
    args = parser.parse_args()
    if args.operation == "freeze" and args.parent_workspace is None:
        freeze(args.directory)
    elif args.operation == "bind-parent" and args.parent_workspace is not None:
        bind_parent(args.directory, args.parent_workspace)
    else:
        parser.error("Supply --parent-workspace only for bind-parent")
