# SPDX-License-Identifier: MPL-2.0
"""Recreate the Wave 1 R25 development inputs from the candidate checkout."""

import argparse
from hashlib import sha256
import json
from pathlib import Path

from empirical_lawhood.api.finite_operands import original_f_operand_export
from empirical_lawhood.api.preparation_inputs import prepare_preparation_allocation
from empirical_lawhood.api.preparation_reuse_operands import open_released_operands
from empirical_lawhood.api.waveform_preparation import create_inputs
from empirical_lawhood.domains.matrix.finite_response_law.authoring.exposure import (
    native_seed_collisions,
)
from empirical_lawhood.domains.matrix.finite_response_law.authoring.rerun_input import (
    FiniteResponseLawCurrentExposure,
)
from empirical_lawhood.domains.matrix.input_contracts import MatrixAllocation
from empirical_lawhood.domains.matrix.preparation_applicability.exposure import (
    effective_seed_ids,
    public_historical_exposure,
)
from empirical_lawhood.domains.matrix.preparation_applicability.waveform_population import (
    allocate_waveform,
)
from empirical_lawhood.domains.matrix.waveform_preparation.experiment import population_seeds
from empirical_lawhood.science.records.decoding import decode_canonical_bytes, decode_canonical_record


def member(directory, study, key):
    with open_released_operands(directory, study) as operands:
        return operands.raw(key)


def inputs(project, output):
    directory = project / "programmes/foundations/emergent-structure/workflows/preparation-and-reuse/operands"
    historical = member(directory, "r25", "recursive/exposure.json")
    prior = decode_canonical_bytes(historical, FiniteResponseLawCurrentExposure, maximum_bytes=len(historical))
    ids, seeds = (set(values) for values in public_historical_exposure())
    ids.update(prior.excluded_unit_ids)
    seeds.update(prior.excluded_seed_ids)
    spec = json.loads(member(directory, "r25", "recursive/specification.json"))["value"]
    historical_draws = [allocate_waveform(master_seed=spec["master_seed"], role="development", index=i) for i in range(32)]
    ids.update(draw.unit_id for draw in historical_draws)
    seeds.update(population_seeds(historical_draws))
    seeds.add(f"seed.pcg64.{spec['bootstrap_seed']:032x}")
    for phase in ("Q", "E"):
        stage = json.loads(member(directory, "r23", f"{phase}/stage"))["value"]
        allocation = decode_canonical_record(stage["allocation"], MatrixAllocation)
        ids.update(root.root_id for root in allocation.roots)
        seeds.update(effective_seed_ids(allocation))
        ids.update(stage["exposure"]["value"]["excluded_unit_ids"])
        seeds.update(stage["exposure"]["value"]["excluded_seed_ids"])

    prior_units, prior_seeds = len(ids), len(seeds)
    # The original Wave 1 freeze reserved both proposed R23 allocations before issuing R25.
    for phase, seed in (("Q", 1495723861), ("E", 1349708621)):
        label = f"paper.wave01.r23.{phase.lower()}"
        allocation = prepare_preparation_allocation(
            allocation_id=label + ".allocation", cohort_namespace=label, phase=phase,
            master_seed=seed, constructed=True, proposed_unrun=True,
        )
        incoming = set(effective_seed_ids(allocation))
        new_ids = {root.root_id for root in allocation.roots}
        if incoming & seeds or new_ids & ids or native_seed_collisions(incoming, seeds):
            raise ValueError(f"Overlapping R23 {phase} reservation")
        ids.update(new_ids)
        seeds.update(incoming)

    exposure = FiniteResponseLawCurrentExposure("paper.wave01.r25.prior", tuple(sorted(ids)), tuple(sorted(seeds)))
    master_seed, bootstrap_seed = 1786243949, 1896324717
    draws = [allocate_waveform(master_seed=master_seed, role="development", index=i) for i in range(32)]
    incoming = {*population_seeds(draws), f"seed.pcg64.{bootstrap_seed:032x}"}
    new_ids = {draw.unit_id for draw in draws}
    if len(new_ids) != 32 or ids & new_ids or incoming & seeds or native_seed_collisions(incoming, seeds):
        raise ValueError("Overlapping R25 development allocation")
    if exposure.fingerprint() != "93bd70b958bc127e628c86e004b2c20f4e93456d2b81c509a3a35752cd6e51af":
        raise ValueError("Rebuilt exposure differs from the original Wave 1 freeze")
    output.mkdir(parents=True, exist_ok=False)
    law = output / "original-f"
    law.mkdir()
    original_f_operand_export(law, payload_id="r23.original-f")
    if (law / "original-f.canonical.json").read_bytes() != member(directory, "r25", "recursive/lower.json"):
        raise ValueError("Exported lower law differs from the public R25 operand")
    prior_path = output / "wave-exposure.json"
    prior_path.write_bytes(exposure.canonical_bytes())
    destination = output / "inputs"
    result = create_inputs(
        project_root=project, output_directory=destination, original_f_directory=law,
        exposure_path=prior_path, role="development", master_seed=master_seed, bootstrap_seed=bootstrap_seed,
    )
    return {
        "assigned_waveforms": result["assigned_waveforms"], "prior_units": prior_units, "prior_seeds": prior_seeds,
        "disjoint_effective_draws": len(incoming), "master_seed": master_seed, "bootstrap_seed": bootstrap_seed,
        "member_sha256": {path.name: sha256(path.read_bytes()).hexdigest() for path in sorted(destination.iterdir())},
        "specification": json.loads((destination / "specification.json").read_bytes())["value"],
    }


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--project-root", type=Path, default=Path.cwd())
    parser.add_argument("--output-directory", type=Path, required=True, help="new directory for this input set")
    args = parser.parse_args()
    print(json.dumps(inputs(args.project_root.resolve(), args.output_directory.resolve()), indent=2))
