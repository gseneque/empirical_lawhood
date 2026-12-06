# SPDX-License-Identifier: MPL-2.0
"""Join retained native paths inside their original read lifetimes."""
import json
from pathlib import Path

from empirical_lawhood.science.identity.provenance import ObjectIdentity
from empirical_lawhood.science.records.decoding import decode_canonical_bytes
from empirical_lawhood.storage.bounded_io import read_bounded_bytes
from .native_work import _record, _selected_file, MAX_BYTES


def read_native_collection(*, inputs_path, artifact_writer, output_directory):
    """Read complete equilibrium or first-passage assignments without replay."""
    from empirical_lawhood.api.recursive_execution import _read_recursive_wave_with_retained_roots
    from empirical_lawhood.domains.rubisco.rubisco_response import periodic_equilibrium_operation as equilibrium
    from empirical_lawhood.domains.rubisco.rubisco_response import periodic_trajectory_operation as trajectory
    from empirical_lawhood.domains.rubisco.rubisco_response.molecular_atoms import MolecularRepresentation
    from empirical_lawhood.domains.rubisco.rubisco_response.equilibrium_reweighting_records import EquilibriumReweightingSelection
    from empirical_lawhood.domains.rubisco.rubisco_response.equilibrium_reweighting_read import RetainedEquilibriumTrace, read_equilibrium_reweighting
    from empirical_lawhood.domains.rubisco.rubisco_response.physical_first_passage_records import FirstPassageSelection
    from empirical_lawhood.domains.rubisco.rubisco_response.physical_first_passage_read import RetainedFirstPassagePath, read_first_passages
    from empirical_lawhood.science.evidence.evidence import OutcomeAccess, VisibilityCeiling
    from empirical_lawhood.storage.native_effect_custody import ExternalNativeEffectContactStore
    from empirical_lawhood.storage.native_subwork import ExternalNativeSubworkStore
    path = Path(inputs_path).absolute()
    selected = json.loads(read_bounded_bytes(path, maximum_bytes=2**20))
    if type(selected) is not dict or set(selected) != {"kind", "selection", "assessor_source", "sources"}:
        raise ValueError("native collection requires its exact selected sources and scientific selection")
    if selected["kind"] not in ("equilibrium", "first-passages"):
        raise ValueError("unknown retained molecular collection")
    if type(selected["sources"]) is not list or not 0 < len(selected["sources"]) <= 128:
        raise ValueError("native collection requires a complete selected census within its reader allocation")
    for row in selected["sources"]:
        if type(row) is not dict or set(row) != {"id", "directory", "representation", "phase_bytes"}:
            raise ValueError("each selected native carrier needs its original directory, representation and phase")
    is_equilibrium = selected["kind"] == "equilibrium"
    selection = _record(path.parent, selected["selection"], EquilibriumReweightingSelection if is_equilibrium else FirstPassageSelection)
    assessor = _record(path.parent, selected["assessor_source"], ObjectIdentity)
    identifiers = tuple(row.trace_id for row in selection.traces) if is_equilibrium else tuple(row.path_id for row in selection.paths)
    if tuple(row["id"] for row in selected["sources"]) != identifiers:
        raise ValueError("native collection omits or reorders an assigned original source")
    configurations = {kind.SCHEMA: kind for kind in (equilibrium.ReferenceEquilibriumConfig,
        equilibrium.AcceleratedReferenceEquilibriumConfig, equilibrium.ObservedElectronicEquilibriumConfig,
        trajectory.ReferenceTrajectoryConfig, trajectory.AcceleratedReferenceTrajectoryConfig)}
    output = {}

    def visit(index, sources):
        if index == len(selected["sources"]):
            report, arrays = (read_equilibrium_reweighting if is_equilibrium else read_first_passages)(
                selection=selection, sources=tuple(sources), assessor_source=assessor)
            output.update(report=report, arrays=arrays)
            return
        row = selected["sources"][index]
        representation = _record(path.parent, row["representation"], MolecularRepresentation)
        phase = read_bounded_bytes(_selected_file(path.parent, row["phase_bytes"]), maximum_bytes=MAX_BYTES)
        directory = Path(row["directory"])
        directory = directory if directory.is_absolute() else path.parent/directory

        def consume(*, artifact_writer, products, draft, plan, **kwargs):
            if len(draft.operations) != 1:
                raise ValueError("one native source must select exactly one original path acquisition")
            raw = draft.operations[0].config_payload.encode()
            kind = configurations.get(json.loads(raw).get("schema"))
            if kind is None:
                raise ValueError("native collection changes its trajectory/equilibrium source type")
            config = decode_canonical_bytes(raw, kind, maximum_bytes=32*2**20)
            wanted = equilibrium.ReferenceEquilibriumResult if isinstance(config, equilibrium.ReferenceEquilibriumConfig) else trajectory.ReferenceTrajectoryResult
            originals = [value for values in products["records"].values() for value in values.values() if type(value) is wanted]
            if len(originals) > 1:
                raise ValueError("native carrier has more than one original result")
            contacts = ExternalNativeEffectContactStore(plane=artifact_writer,
                execution_plan=ObjectIdentity.from_record(plan.execution_plan_id, plan),
                visibility_ceiling=VisibilityCeiling.DEVELOPMENT_ONLY, outcome_access=OutcomeAccess.DEVELOPMENT_VISIBLE)
            store = ExternalNativeSubworkStore(plane=artifact_writer, parent_contacts=contacts, completed_only=True)
            carrier = (RetainedEquilibriumTrace if is_equilibrium else RetainedFirstPassagePath)(row["id"], config,
                representation, phase, originals[0] if originals else None, store)
            visit(index+1, (*sources, carrier))
            return {"new_native_calls": 0, "collection_member": row["id"]}

        _read_recursive_wave_with_retained_roots(directory=directory, artifact_writer=artifact_writer,
            terminal_product_format="references", allow_partial=True, allow_unexecuted=True, _scientific_consumer=consume)

    visit(0, ())
    destination = Path(output_directory).absolute()
    destination.mkdir(parents=True, exist_ok=False)
    report_bytes = (json.dumps(output["report"], sort_keys=True, separators=(",", ":"), allow_nan=False)+"\n").encode()
    (destination/"report.json").write_bytes(report_bytes)
    import numpy as np
    np.savez(destination/"projections.npz", **output["arrays"])
    from hashlib import sha256
    return {"report": str(destination/"report.json"), "sha256": sha256(report_bytes).hexdigest(),
        "arrays": str(destination/"projections.npz"), "new_native_calls": 0}
