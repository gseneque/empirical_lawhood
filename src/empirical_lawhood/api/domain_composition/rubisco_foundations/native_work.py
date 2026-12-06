# SPDX-License-Identifier: MPL-2.0
"""File-selected molecular acquisitions through existing native owners.

This module adds input plumbing, not a native solver or execution service.
Every selected record is decoded by its original domain type. Authoring keeps
the stock geometry, environment, numerical provenance and custody checks.
"""
from pathlib import Path
import json

from empirical_lawhood.science.records.decoding import decode_canonical_bytes
from empirical_lawhood.storage.bounded_io import read_bounded_bytes
from empirical_lawhood.domains.rubisco.rubisco_response.molecular_atoms import MolecularRepresentation
from empirical_lawhood.domains.rubisco.rubisco_response.periodic_probe_selection import PeriodicProbeSelection
from empirical_lawhood.domains.rubisco.rubisco_response.periodic_trajectory_selection import ReferenceTrajectorySelection
from empirical_lawhood.domains.rubisco.rubisco_response.periodic_equilibrium_selection import ReferenceEquilibriumSelection

MAX_BYTES = 512 * 2**20


def _selected_file(root, value):
    if type(value) is not str or not value:
        raise ValueError("native molecular input requires an explicit file path")
    path = Path(value)
    path = path if path.is_absolute() else root / path
    if not path.is_file() or path.is_symlink():
        raise ValueError("native molecular input must be a regular selected file")
    return path


def _record(root, value, kind):
    return decode_canonical_bytes(read_bounded_bytes(_selected_file(root, value), maximum_bytes=MAX_BYTES),
        kind, maximum_bytes=MAX_BYTES)


def author_native_job(*, job_path, project_root, work_directory, artifact_writer, output_dir):
    """Author a selected force, physical trajectory or equilibrium acquisition.

    Required job keys: operation, representation, selection, topology,
    coordinates. Dynamics additionally requires prototype and phase_bytes.
    The complete domain selection determines all physical and numerical choices.
    A failure never switches to another engine or initial condition.
    """
    path = Path(job_path).absolute()
    job = json.loads(read_bounded_bytes(path, maximum_bytes=2**20))
    if type(job) is not dict:
        raise ValueError("native job requires a named file selection")
    required = {"operation", "representation", "selection", "topology", "coordinates"}
    operation = job.get("operation")
    if operation in ("trajectory", "equilibrium"):
        required |= {"prototype", "phase_bytes"}
    if operation == "force-restart":
        required |= {"density_seed", "density_bytes"}
    if set(job) != required or operation not in ("force", "force-restart", "trajectory", "equilibrium"):
        raise ValueError("native job has missing or unselected operands")
    root = path.parent
    representation = _record(root, job["representation"], MolecularRepresentation)
    raw_topology = read_bounded_bytes(_selected_file(root, job["topology"]), maximum_bytes=MAX_BYTES)
    raw_coordinates = read_bounded_bytes(_selected_file(root, job["coordinates"]), maximum_bytes=MAX_BYTES)
    options = dict(representation=representation, raw_topology=raw_topology, raw_coordinates=raw_coordinates,
        project_root=Path(project_root), work_directory=Path(work_directory), artifact_writer=artifact_writer,
        output_dir=Path(output_dir))
    if operation == "force":
        from empirical_lawhood.api.domain_composition.rubisco_response.periodic_probe import author_periodic_force_probe
        return author_periodic_force_probe(selection=_record(root, job["selection"], PeriodicProbeSelection), **options)
    if operation == "force-restart":
        from empirical_lawhood.api.domain_composition.rubisco_response.periodic_probe import author_periodic_force_restart
        from empirical_lawhood.domains.rubisco.rubisco_response.periodic_density_seed import PeriodicDensitySeed
        return author_periodic_force_restart(prototype=_record(root, job["selection"], PeriodicProbeSelection),
            seed=_record(root, job["density_seed"], PeriodicDensitySeed),
            density_bytes=read_bounded_bytes(_selected_file(root, job["density_bytes"]), maximum_bytes=MAX_BYTES), **options)
    options.update(prototype=_record(root, job["prototype"], PeriodicProbeSelection),
        phase_bytes=read_bounded_bytes(_selected_file(root, job["phase_bytes"]), maximum_bytes=MAX_BYTES))
    if operation == "trajectory":
        from empirical_lawhood.api.domain_composition.rubisco_response.periodic_trajectory import author_reference_trajectory
        return author_reference_trajectory(selection=_record(root, job["selection"], ReferenceTrajectorySelection), **options)
    from empirical_lawhood.api.domain_composition.rubisco_response.periodic_equilibrium import author_reference_equilibrium
    return author_reference_equilibrium(selection=_record(root, job["selection"], ReferenceEquilibriumSelection), **options)


def prepare_force_inputs(*, inputs_path, output_path):
    """Derive a new exact fixed-nuclei probe selection from six canonical records."""
    from empirical_lawhood.api.domain_composition.rubisco_response.periodic_probe import prepare_periodic_force_probe
    from empirical_lawhood.domains.rubisco.rubisco_response.catalytic_path_selection import CatalyticPathSelection
    from empirical_lawhood.domains.rubisco.rubisco_response.periodic_force_contracts import (
        AmberPeriodicCell, PeriodicForceSettings, ConstrainedPeriodicForceSettings, PeriodicMMSettings,
    )
    from empirical_lawhood.domains.rubisco.rubisco_response.periodic_probe_selection import (
        PeriodicNumericEngine, AcceleratedPeriodicNumericEngine, GpuReferencePeriodicNumericEngine,
    )
    path = Path(inputs_path).absolute()
    values = json.loads(read_bounded_bytes(path, maximum_bytes=2**20))
    expected = {"representation", "path", "cell", "electronic", "molecular", "engine"}
    if type(values) is not dict or set(values) != expected:
        raise ValueError("force preparation requires exactly its six domain-owned input files")
    root = path.parent
    engines = {c.SCHEMA: c for c in (PeriodicNumericEngine, AcceleratedPeriodicNumericEngine, GpuReferencePeriodicNumericEngine)}
    engine_bytes = read_bounded_bytes(_selected_file(root, values["engine"]), maximum_bytes=MAX_BYTES)
    engine_type = engines.get(json.loads(engine_bytes).get("schema"))
    if engine_type is None:
        raise ValueError("unknown selected CPU/GPU numerical engine")
    electronic_bytes = read_bounded_bytes(_selected_file(root, values["electronic"]), maximum_bytes=MAX_BYTES)
    electronic_types = {c.SCHEMA: c for c in (PeriodicForceSettings, ConstrainedPeriodicForceSettings)}
    electronic_type = electronic_types.get(json.loads(electronic_bytes).get("schema"))
    if electronic_type is None:
        raise ValueError("unknown selected electronic surface settings")
    kinds = {"representation": MolecularRepresentation, "path": CatalyticPathSelection,
        "cell": AmberPeriodicCell, "molecular": PeriodicMMSettings}
    selected = {name: _record(root, values[name], kind) for name, kind in kinds.items()}
    selected["electronic"] = decode_canonical_bytes(electronic_bytes, electronic_type, maximum_bytes=MAX_BYTES)
    selected["engine"] = decode_canonical_bytes(engine_bytes, engine_type, maximum_bytes=MAX_BYTES)
    result = prepare_periodic_force_probe(**selected)
    destination = Path(output_path)
    with destination.open("xb") as stream:
        stream.write(result.canonical_bytes())
    return {"selection": str(destination.absolute()), "identity": result.identity.to_document(), "native_calls": 0}


def prepare_phase_inputs(*, inputs_path, output_directory):
    """Derive trajectory/equilibrium selections from complete sourced phase arrays."""
    from empirical_lawhood.science.identity.provenance import ObjectIdentity
    from empirical_lawhood.domains.rubisco.rubisco_response.periodic_dynamics import ReferenceDynamicsSettings
    from empirical_lawhood.domains.rubisco.rubisco_response.periodic_equilibrium import ReferenceEquilibriumSettings
    from empirical_lawhood.api.domain_composition.rubisco_response.periodic_trajectory import prepare_reference_trajectory
    from empirical_lawhood.api.domain_composition.rubisco_response.periodic_equilibrium import prepare_reference_equilibrium
    import numpy as np
    path = Path(inputs_path).absolute()
    values = json.loads(read_bounded_bytes(path, maximum_bytes=2**20))
    expected = {"operation", "prototype", "representation", "settings", "phase_source", "coordinates_npy", "velocities_npy"}
    optional = {"criteria", "density_guess_policy", "window", "convention"}
    if type(values) is not dict or not expected.issubset(values) or set(values)-expected-optional or values["operation"] not in ("trajectory", "equilibrium"):
        raise ValueError("physical phase selection requires exact original coordinates, velocities and source")
    root = path.parent
    phase_source = _record(root, values["phase_source"], ObjectIdentity)
    arrays = []
    for name in ("coordinates_npy", "velocities_npy"):
        file = _selected_file(root, values[name])
        if file.stat().st_size > MAX_BYTES:
            raise ValueError("physical phase input exceeds its selected byte allocation")
        with file.open("rb") as stream:
            version = np.lib.format.read_magic(stream)
            if version == (1, 0):
                shape, order, dtype = np.lib.format.read_array_header_1_0(stream)
            elif version == (2, 0):
                shape, order, dtype = np.lib.format.read_array_header_2_0(stream)
            else:
                raise ValueError("physical phase requires a bounded NPY-1/NPY-2 array")
            if dtype != np.dtype("float64") or len(shape) != 2 or shape[1] != 3 or order:
                raise ValueError("physical phase requires a C-order float64 N-by-3 array")
            size = shape[0] * 3 * dtype.itemsize
            if size > MAX_BYTES or file.stat().st_size - stream.tell() != size:
                raise ValueError("physical phase shape and complete original byte count disagree")
            array = np.frombuffer(stream.read(size), dtype=dtype).reshape(shape)
        if not isinstance(array, np.ndarray) or array.dtype != np.dtype("float64"):
            raise ValueError("physical phase arrays require original float64 values")
        arrays.append(array)
    options = dict(prototype=_record(root, values["prototype"], PeriodicProbeSelection),
        representation=_record(root, values["representation"], MolecularRepresentation), phase_source=phase_source,
        initial_angstrom=arrays[0], initial_velocity_nm_per_ps=arrays[1])
    if "density_guess_policy" in values:
        options["density_guess_policy"] = values["density_guess_policy"]
    if values["operation"] == "trajectory":
        if "window" in values or "convention" in values:
            raise ValueError("an unbiased reference trajectory cannot acquire an umbrella bias")
        if "criteria" in values:
            from empirical_lawhood.domains.rubisco.rubisco_response.periodic_dynamics_assessment import ReferenceTrajectoryCriteria
            options["criteria"] = _record(root, values["criteria"], ReferenceTrajectoryCriteria)
        result = prepare_reference_trajectory(settings=_record(root, values["settings"], ReferenceDynamicsSettings), **options)
    else:
        if ("window" in values) != ("convention" in values):
            raise ValueError("biased equilibrium requires its paired original window and convention")
        if "window" in values:
            from empirical_lawhood.domains.rubisco.rubisco_insilico_free_energy.contracts import UmbrellaWindow
            from empirical_lawhood.domains.rubisco.rubisco_response.periodic_bias import ReferenceBiasConvention
            options.update(window=_record(root, values["window"], UmbrellaWindow),
                convention=_record(root, values["convention"], ReferenceBiasConvention))
        if "criteria" in values:
            from empirical_lawhood.domains.rubisco.rubisco_response.periodic_equilibrium_assessment import ReferenceEquilibriumCriteria
            options["criteria"] = _record(root, values["criteria"], ReferenceEquilibriumCriteria)
        result = prepare_reference_equilibrium(settings=_record(root, values["settings"], ReferenceEquilibriumSettings), **options)
    selection, phase_bytes = result
    destination = Path(output_directory)
    destination.mkdir(parents=True, exist_ok=False)
    (destination / "selection.json").write_bytes(selection.canonical_bytes())
    (destination / "phase.bin").write_bytes(phase_bytes)
    return {"selection": str((destination / "selection.json").absolute()),
        "phase_bytes": str((destination / "phase.bin").absolute()), "identity": selection.identity.to_document(), "native_calls": 0}
