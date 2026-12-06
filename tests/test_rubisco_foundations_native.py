"""Disclosed literal native outputs exercise original custody, never chemistry."""
from dataclasses import replace
from decimal import Decimal as D
import json
from fractions import Fraction

import numpy as np
import pytest

from tests.test_rubisco_periodic_probe_operation import fixture, custody  # noqa: F401
from tests.rubisco_exposed_geometry_fixture import install_exposed_geometry, retain_exposed_source_coordinates
from empirical_lawhood.domains.rubisco.rubisco_response import periodic_probe_operation as owner
from empirical_lawhood.domains.rubisco.rubisco_response import periodic_probe_native as native
from empirical_lawhood.science.records.decoding import decode_canonical_bytes
from empirical_lawhood.domains.rubisco.rubisco_foundations.native_projection import ForceDirection, SurfaceExtractionSelection
from empirical_lawhood.api.domain_composition.rubisco_foundations.native_extraction import extract_surface_observation
from empirical_lawhood.domains.rubisco.rubisco_foundations.examples import example
from empirical_lawhood.domains.rubisco.rubisco_foundations.science import assess


@pytest.mark.parametrize("failed", (False, True))
def test_authenticated_native_projection_keeps_original_sign_units_and_failure(fixture, monkeypatch, failed):  # noqa: F811
    install_exposed_geometry(monkeypatch)
    current = custody(fixture)
    calls = []
    monkeypatch.setattr(owner, "authenticate_periodic_engine", lambda *args, **kwargs: ())

    def invoke(**kwargs):
        calls.append("DISCLOSED_LITERAL_ENGINE")
        retain_exposed_source_coordinates(kwargs)
        if failed:
            raise RuntimeError("disclosed failed source")
        return dict(energy_hartree=-1.25, gradient_hartree_per_bohr=np.arange(249, dtype=np.float64).reshape(83, 3))

    monkeypatch.setattr(native, "execute_periodic_probe", invoke)
    returned = owner.PeriodicProbeRunner().execute_with_native_subwork(current.context, current.store)
    original = decode_canonical_bytes(returned.outputs[0].payload, owner.PeriodicProbeResult, maximum_bytes=owner.MAX_RETURN)
    monkeypatch.setattr(native, "execute_periodic_probe", lambda **kwargs: pytest.fail("extraction replayed a native call"))
    model = fixture.model
    kcx = ForceDirection("direction.literal.kcx", model.identity, "KCX", ((model.atoms[0].atom_id, D(1), D(0), D(0)),))
    his = ForceDirection("direction.literal.his", model.identity, "HIS302", ((model.atoms[1].atom_id, D(0), D(1), D(0)),))
    selection = SurfaceExtractionSelection("selection.literal.extraction", "observation.literal.extraction", "parent.literal",
        "geometry.literal", "reference", "start.literal", kcx, his, model.material.sources[0], D("0.000001"))
    observation, readout = extract_surface_observation(config=fixture.config, representation=model, original_result=original,
        native_subwork=current.store, selection=selection, assessor_source=model.material.sources[0])
    assert calls == ["DISCLOSED_LITERAL_ENGINE"]
    assert observation.converged is not failed
    assert observation.gradient_unit == "Eh/PySCF-Bohr-0.52917721092-A"
    assert readout.original_result == original
    assert observation.source.object_fingerprint == original.fingerprint()
    if failed:
        assert observation.energy_hartree is None and observation.force_his302_hartree_per_bohr is None
    else:
        assert observation.energy_hartree == D("-1.25")
        assert observation.force_kcx_hartree_per_bohr == 0
        assert observation.force_his302_hartree_per_bohr == -4


def test_mixed_reference_bases_do_not_compare_arbitrary_total_energy_offsets():
    config = example("surface")
    settings = replace(config.source_records[1], object_id="settings.refined", object_fingerprint="e"*64)
    source = replace(config.source_records[0], object_id="source.refined", object_fingerprint="f"*64)
    extra = tuple(replace(row, observation_id=row.observation_id+".basis", settings=settings,
        initialization_id=row.initialization_id+".basis", source=source, energy_hartree=row.energy_hartree+D(1000))
        for row in config.surfaces if row.role == "reference")
    rows = tuple(sorted((*config.surfaces, *extra), key=lambda row: row.observation_id))
    config = replace(config, surfaces=rows, expected_assignment_ids=tuple(row.observation_id for row in rows),
        source_records=tuple(sorted((*config.source_records, settings, source), key=lambda row: row.object_id)))
    assert assess(config).disposition == "SUPPORTED"


def test_relative_energy_requires_one_environment_and_missing_derivative_stays_open():
    config = example("surface")
    rows = tuple(replace(row, environment_sha256="d"*64) if row.geometry_id == "outer" else row for row in config.surfaces)
    assert assess(replace(config, surfaces=rows)).disposition == "UNRESOLVED"
    rows = tuple(replace(row, gradient_check_error_hartree_per_bohr=None, derivative_audit=None) for row in config.surfaces)
    assert assess(replace(config, surfaces=rows)).disposition == "UNRESOLVED"


def test_compose_stage_keeps_extracted_values_and_complete_assignment(tmp_path):
    from empirical_lawhood.api.domain_composition.rubisco_foundations.compose import compose_stage
    from empirical_lawhood.domains.rubisco.rubisco_foundations.records import MolecularStageConfig
    config = example("surface")
    files = []
    for index, row in enumerate(config.surfaces):
        path = tmp_path/(str(index)+".json")
        path.write_bytes(row.canonical_bytes())
        files.append(path.name)
    selection = dict(record_id="selection.composed", stage="surface", independent_parent_ids=list(config.independent_parent_ids),
        expected_assignment_ids=list(config.expected_assignment_ids), observations=files, parameters={})
    path = tmp_path/"inputs.json"
    path.write_text(json.dumps(selection))
    output = tmp_path/"evidence.json"
    compose_stage(inputs_path=path, output_path=output)
    observed = decode_canonical_bytes(output.read_bytes(), MolecularStageConfig, maximum_bytes=2**20)
    assert observed.surfaces == config.surfaces
    selection["observations"] = files[:-1]
    path.write_text(json.dumps(selection))
    with pytest.raises(ValueError, match="omits assigned"):
        compose_stage(inputs_path=path, output_path=tmp_path/"incomplete.json")


def test_file_selected_force_preparation_and_direction_identity(fixture, tmp_path):  # noqa: F811
    from empirical_lawhood.api.domain_composition.rubisco_foundations.native_work import prepare_force_inputs
    from empirical_lawhood.api.domain_composition.rubisco_foundations.native_extraction import prepare_surface_extraction
    from empirical_lawhood.domains.rubisco.rubisco_response.periodic_probe_selection import PeriodicProbeSelection
    values = dict(representation=fixture.model, path=fixture.selection.path, cell=fixture.selection.cell,
        electronic=fixture.selection.electronic, molecular=fixture.selection.molecular, engine=fixture.selection.engine)
    paths = {}
    for key, record in values.items():
        target = tmp_path/(key+".json")
        target.write_bytes(record.canonical_bytes())
        paths[key] = target.name
    inputs = tmp_path/"force-inputs.json"
    inputs.write_text(json.dumps(paths))
    output = tmp_path/"force-selection.json"
    prepare_force_inputs(inputs_path=inputs, output_path=output)
    selected = decode_canonical_bytes(output.read_bytes(), PeriodicProbeSelection, maximum_bytes=2**20)
    assert selected == fixture.selection
    source = tmp_path/"assessor.json"
    source.write_bytes(fixture.model.material.sources[0].canonical_bytes())
    extraction = dict(representation=paths["representation"], assessor_source=source.name, observation_id="observation.projection",
        independent_parent_id="parent.projection", geometry_id="geometry.projection", role="candidate", initialization_id="start.first",
        kcx_components=[[fixture.model.atoms[0].atom_id, "0.5773502691896258", "-0.5773502691896258", "0.5773502691896258"]],
        his302_components=[[fixture.model.atoms[1].atom_id, "0", "1", "0"]],
        derivative_audit=None, gradient_check_error_hartree_per_bohr=None)
    inputs.write_text(json.dumps(extraction))
    prepare_surface_extraction(inputs_path=inputs, output_directory=tmp_path/"candidate")
    extraction.update(role="reference", initialization_id="start.second")
    inputs.write_text(json.dumps(extraction))
    prepare_surface_extraction(inputs_path=inputs, output_directory=tmp_path/"reference")
    left = decode_canonical_bytes((tmp_path/"candidate/selection.json").read_bytes(), SurfaceExtractionSelection, maximum_bytes=2**20)
    right = decode_canonical_bytes((tmp_path/"reference/selection.json").read_bytes(), SurfaceExtractionSelection, maximum_bytes=2**20)
    assert left.kcx.identity == right.kcx.identity and left.his302.identity == right.his302.identity
    vector = left.kcx.components[0][1:]
    assert vector[0] > 0 and vector[1] < 0 and vector[2] > 0
    assert abs(sum(Fraction(value)**2 for value in vector)-1) < Fraction(1,10**24)
    assert all(len(value.as_tuple().digits) <= 60 for value in vector)
    for index, bad in enumerate(("0", "NaN", "Infinity", "1e999999", "1e-999999")):
        extraction["kcx_components"] = [[fixture.model.atoms[0].atom_id, bad, "0", "0"]]
        inputs.write_text(json.dumps(extraction))
        with pytest.raises(ValueError, match="nonfinite|all zero|exponent"):
            prepare_surface_extraction(inputs_path=inputs, output_directory=tmp_path/("invalid-"+str(index)))


def test_file_selected_phase_preparation_preserves_original_phase_and_criteria(fixture, tmp_path):  # noqa: F811
    from tests.test_rubisco_periodic_trajectory import trajectory
    from empirical_lawhood.domains.rubisco.rubisco_response.periodic_trajectory_selection import read_phase_space, ReferenceTrajectorySelection
    from empirical_lawhood.api.domain_composition.rubisco_foundations.native_work import prepare_phase_inputs
    config, phase = trajectory(fixture)
    xyz, velocity, _ = read_phase_space(config.selection, fixture.model, phase)
    inputs = dict(operation="trajectory", coordinates_npy="coordinates.npy", velocities_npy="velocities.npy")
    np.save(tmp_path/inputs["coordinates_npy"], xyz, allow_pickle=False)
    np.save(tmp_path/inputs["velocities_npy"], velocity, allow_pickle=False)
    for key, record in dict(prototype=fixture.selection, representation=fixture.model,
            settings=config.selection.settings, phase_source=config.selection.phase_source, criteria=config.selection.criteria).items():
        filename = key+".json"
        (tmp_path/filename).write_bytes(record.canonical_bytes())
        inputs[key] = filename
    path = tmp_path/"phase-inputs.json"
    path.write_text(json.dumps(inputs))
    prepare_phase_inputs(inputs_path=path, output_directory=tmp_path/"derived")
    observed = decode_canonical_bytes((tmp_path/"derived/selection.json").read_bytes(), ReferenceTrajectorySelection, maximum_bytes=2**20)
    assert observed == config.selection
    assert (tmp_path/"derived/phase.bin").read_bytes() == phase
