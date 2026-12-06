# SPDX-License-Identifier: MPL-2.0
"""Derive assessment observations from authenticated original native operands."""
from decimal import Decimal, localcontext
from fractions import Fraction
from hashlib import sha256
import gzip
import io
import json
import math
from pathlib import Path

from empirical_lawhood.science.identity.provenance import ObjectIdentity
from empirical_lawhood.science.records.decoding import decode_canonical_bytes
from empirical_lawhood.science.records.serialization import canonical_json_bytes
from empirical_lawhood.domains.rubisco.rubisco_foundations.native_projection import SurfaceExtractionSelection
from empirical_lawhood.domains.rubisco.rubisco_foundations.records import SurfaceObservation
from .native_work import MAX_BYTES, _record


def prepare_surface_extraction(*, inputs_path, output_directory):
    """Freeze selected atom directions and metadata without accessing outcomes."""
    from empirical_lawhood.domains.rubisco.rubisco_foundations.native_projection import ForceDirection
    from empirical_lawhood.domains.rubisco.rubisco_response.molecular_atoms import MolecularRepresentation
    from empirical_lawhood.storage.bounded_io import read_bounded_bytes
    from .native_work import _selected_file
    path = Path(inputs_path).absolute()
    raw = read_bounded_bytes(path, maximum_bytes=2**20)
    values = json.loads(raw)
    expected = {"representation", "assessor_source", "observation_id", "independent_parent_id", "geometry_id",
        "role", "initialization_id", "kcx_components", "his302_components", "derivative_audit", "gradient_check_error_hartree_per_bohr"}
    if type(values) is not dict or set(values) != expected:
        raise ValueError("surface projection requires exact source files, directions and assigned metadata")
    representation = _record(path.parent, values["representation"], MolecularRepresentation)
    _record(path.parent, values["assessor_source"], ObjectIdentity)
    token = sha256(raw).hexdigest()
    directions = []
    for field, label in (("kcx_components", "KCX"), ("his302_components", "HIS302")):
        components = values[field]
        if type(components) is not list or any(type(row) is not list or len(row) != 4 for row in components):
            raise ValueError("each selected direction needs atom identity and three decimal components")
        typed = tuple(sorted((row[0], *(Decimal(value) for value in row[1:])) for row in components))
        if any(not value.is_finite() for row in typed for value in row[1:]):
            raise ValueError("selected force direction contains a nonfinite component")
        if any(value != 0 and (not -324 <= value.adjusted() <= 308 or not math.isfinite(float(value)))
                for row in typed for value in row[1:]):
            raise ValueError("selected force direction exceeds its native binary64 geometry exponent range")
        magnitude = max((abs(value) for row in typed for value in row[1:]), default=Decimal(0))
        if magnitude == 0:
            raise ValueError("selected force direction is all zero")
        # Freeze a 60-digit normalization of the selected sparse direction.
        # Positive scaling preserves its orientation and never reads a future.
        with localcontext() as context:
            context.prec = 60
            scaled = tuple((row[0], *(value/magnitude for value in row[1:])) for row in typed)
            norm = sum(value*value for row in scaled for value in row[1:]).sqrt()
            typed = tuple((row[0], *(value/norm for value in row[1:])) for row in scaled)
        direction_token = sha256(canonical_json_bytes({"representation": representation.identity,
            "label": label, "components": typed})).hexdigest()
        direction = ForceDirection("direction."+label.lower()+"."+direction_token, representation.identity, label, typed)
        directions.append(direction)
    selection = SurfaceExtractionSelection("selection.surface-extraction."+token, values["observation_id"],
        values["independent_parent_id"], values["geometry_id"], values["role"], values["initialization_id"], *directions,
        None if values["derivative_audit"] is None else _record(path.parent, values["derivative_audit"], ObjectIdentity),
        None if values["gradient_check_error_hartree_per_bohr"] is None else Decimal(values["gradient_check_error_hartree_per_bohr"]))
    destination = Path(output_directory).absolute()
    destination.mkdir(parents=True, exist_ok=False)
    (destination/"selection.json").write_bytes(selection.canonical_bytes())
    inputs = {"representation": str(_selected_file(path.parent, values["representation"]).absolute()),
        "assessor_source": str(_selected_file(path.parent, values["assessor_source"]).absolute()), "selection": "selection.json"}
    (destination/"inputs.json").write_text(json.dumps(inputs, sort_keys=True, indent=2)+"\n")
    return {"inputs": str(destination/"inputs.json"), "selection": selection.identity.to_document(), "new_native_calls": 0}


def _exact_decimal(value):
    """Preserve a finite decimal/binary rational without a rounding context."""
    value = Fraction(value)
    denominator, twos, fives = value.denominator, 0, 0
    while denominator % 2 == 0:
        denominator //= 2
        twos += 1
    while denominator % 5 == 0:
        denominator //= 5
        fives += 1
    if denominator != 1:
        raise ValueError("native projection requires finite decimal or binary values")
    scale = max(twos, fives)
    coefficient = value.numerator * 2**(scale-twos) * 5**(scale-fives)
    return Decimal((int(coefficient < 0), tuple(int(x) for x in str(abs(coefficient))), -scale))


def _original_array(native_subwork, result, capture):
    import numpy as np
    if capture.uncompressed_bytes > MAX_BYTES:
        raise ValueError("selected native operand exceeds extraction allocation")
    stored = b"".join(native_subwork.iter_completed_output(result.definition, "raw."+capture.operand,
        maximum_chunk_bytes=2**20))
    materialization = capture.artifact_manifest.materialization
    if len(stored) != materialization.size_bytes or sha256(stored).hexdigest() != materialization.physical_sha256:
        raise PermissionError("native extraction changes original compressed array custody")
    with gzip.GzipFile(fileobj=io.BytesIO(stored)) as stream:
        raw = stream.read(capture.uncompressed_bytes+1)
    if len(raw) != capture.uncompressed_bytes or sha256(raw).hexdigest() != capture.uncompressed_sha256:
        raise PermissionError("native extraction changes complete original numerical bytes")
    array = np.load(io.BytesIO(raw), allow_pickle=False)
    if array.dtype.kind != "f" or array.dtype.itemsize > 8 or tuple(array.shape) != capture.shape or not np.isfinite(array).all():
        raise ValueError("native extraction requires the original complete finite numerical array")
    return array


def extract_surface_observation(*, config, representation, original_result, native_subwork, selection, assessor_source):
    """Reauthenticate original return and project its complete signed force."""
    from empirical_lawhood.api.domain_composition.rubisco_response.periodic_probe import read_periodic_force_probe
    if type(selection) is not SurfaceExtractionSelection:
        raise TypeError("surface extraction requires its exact prospective selection")
    for direction in (selection.kcx, selection.his302):
        if direction.representation != representation.identity:
            raise ValueError("force direction substitutes its original molecular representation")
    atom_order = {atom.atom_id: i for i, atom in enumerate(representation.atoms)}
    if any(atom not in atom_order for direction in (selection.kcx, selection.his302) for atom, *_ in direction.components):
        raise ValueError("force direction names an atom absent from the complete physical representation")
    report = read_periodic_force_probe(config=config, representation=representation, original_result=original_result,
        native_subwork=native_subwork, assessor_source=assessor_source, readout_id=selection.selection_id+".native-read")
    integral = report.numerical_integrity
    converged = original_result.returned.error is None and integral is not None and integral.disposition == "SATISFIED"
    energy, forces = None, [None, None]
    if converged:
        raw = original_result.returned.returned
        energy = Decimal.from_float(float(_original_array(native_subwork, original_result, raw.energy)))
        gradient = _original_array(native_subwork, original_result, raw.gradient)
        for index, direction in enumerate((selection.kcx, selection.his302)):
            projected = sum(-Fraction(float(gradient[atom_order[atom], axis])) * Fraction(component)
                for atom, *components in direction.components for axis, component in enumerate(components))
            forces[index] = _exact_decimal(projected)
    chosen = config.selection
    environment = canonical_json_bytes({"cell_lengths_angstrom": chosen.cell.lengths_angstrom,
        "cell_angles_degrees": chosen.cell.angles_degrees, "topology": chosen.cell.raw_topology,
        "molecular": chosen.molecular,
        "qm_atom_indices": chosen.path.qm_atom_indices, "parameter_model": representation.parameter_model})
    composition = canonical_json_bytes(tuple(sorted(atom.atomic_number for atom in representation.atoms)))
    observation = SurfaceObservation(selection.observation_id, representation.material.material_id,
        selection.independent_parent_id, selection.geometry_id, chosen.coordinates.members[0].sha256,
        sha256(environment).hexdigest(), representation.chemistry.fingerprint(), "composition."+sha256(composition).hexdigest(),
        chosen.path.qm_formal_charge, chosen.path.spin_multiplicity-1, selection.role, chosen.electronic.identity,
        selection.initialization_id, ObjectIdentity.from_record(original_result.result_id, original_result), converged,
        energy, *forces, selection.gradient_check_error_hartree_per_bohr,
        selection.kcx.identity, selection.his302.identity, derivative_audit=selection.derivative_audit,
        gradient_unit=original_result.request.gradient_unit)
    # Recheck original completion after reading the operands; no replay occurs.
    closed = native_subwork.recover(original_result.definition)
    if closed is None or (closed.completion, closed.receipt) != (original_result.completion, original_result.receipt):
        raise PermissionError("native extraction lost its original closing completion")
    return observation, report


def extract_surface_from_wave(*, directory, artifact_writer, inputs_path, output_directory):
    """Read one selected retained native wave through its original custody owner."""
    from empirical_lawhood.api.recursive_execution import _read_recursive_wave_with_retained_roots
    from empirical_lawhood.domains.rubisco.rubisco_response.molecular_atoms import MolecularRepresentation
    from empirical_lawhood.domains.rubisco.rubisco_response import periodic_probe_operation as owner
    from empirical_lawhood.science.evidence.evidence import OutcomeAccess, VisibilityCeiling
    from empirical_lawhood.storage.native_effect_custody import ExternalNativeEffectContactStore
    from empirical_lawhood.storage.native_subwork import ExternalNativeSubworkStore
    from empirical_lawhood.storage.bounded_io import read_bounded_bytes
    path = Path(inputs_path).absolute()
    selected = json.loads(read_bounded_bytes(path, maximum_bytes=2**20))
    if type(selected) is not dict or set(selected) != {"representation", "selection", "assessor_source"}:
        raise ValueError("surface extraction requires exact representation, projection selection and assessor source files")
    representation = _record(path.parent, selected["representation"], MolecularRepresentation)
    selection = _record(path.parent, selected["selection"], SurfaceExtractionSelection)
    assessor = _record(path.parent, selected["assessor_source"], ObjectIdentity)
    captured = {}

    def consume(*, artifact_writer, products, draft, plan, **kwargs):
        configurations = {kind.SCHEMA: kind for kind in (owner.PeriodicProbeConfig, owner.PeriodicRestartConfig,
            owner.AcceleratedPeriodicProbeConfig, owner.AcceleratedPeriodicRestartConfig)}
        if len(draft.operations) != 1:
            raise ValueError("surface extraction selects exactly one original force acquisition")
        config_raw = draft.operations[0].config_payload.encode()
        kind = configurations.get(json.loads(config_raw).get("schema"))
        if kind is None:
            raise ValueError("selected wave is not an original periodic force acquisition")
        config = decode_canonical_bytes(config_raw, kind, maximum_bytes=owner.MAX_CONFIG)
        original = [value for values in products["records"].values() for value in values.values()
            if type(value) is owner.PeriodicProbeResult]
        if len(original) != 1:
            raise ValueError("surface extraction needs its one actual retained completed attempt")
        contacts = ExternalNativeEffectContactStore(plane=artifact_writer,
            execution_plan=ObjectIdentity.from_record(plan.execution_plan_id, plan),
            visibility_ceiling=VisibilityCeiling.DEVELOPMENT_ONLY, outcome_access=OutcomeAccess.DEVELOPMENT_VISIBLE)
        store = ExternalNativeSubworkStore(plane=artifact_writer, parent_contacts=contacts, completed_only=True)
        observation, readout = extract_surface_observation(config=config, representation=representation,
            original_result=original[0], native_subwork=store, selection=selection, assessor_source=assessor)
        captured.update(observation=observation, readout=readout)
        return {"new_native_calls": 0, "observation": observation.to_document()}

    _read_recursive_wave_with_retained_roots(directory=directory, artifact_writer=artifact_writer,
        terminal_product_format="references", _scientific_consumer=consume)
    output = Path(output_directory).absolute()
    output.mkdir(parents=True, exist_ok=False)
    for name, record in {**captured, "extraction-selection": selection}.items():
        (output/(name+".json")).write_bytes(record.canonical_bytes())
    return {"observation": str(output/"observation.json"), "original_readout": str(output/"readout.json"),
        "new_native_calls": 0, "physical_qualification": "NOT_ESTABLISHED_BY_EXTRACTION"}
