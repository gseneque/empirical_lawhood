# SPDX-License-Identifier: MPL-2.0
"""Scientific numerical and operational boundaries of the two installed Val1 routes."""

import hashlib
import json

import numpy as np
import pytest

from empirical_lawhood.api.domain_composition.rubisco_response import val1_acquisition as acq
from empirical_lawhood.cli.study_commands.rubisco_forecast import prepare
from empirical_lawhood.domains.rubisco.electronic.field_contrast import STATE_SIGNS
from empirical_lawhood.domains.rubisco.electronic.val1_pilot import (
    HOSTS, RECOVERY_CELL, assigned_units, recovery_condition,
)


def digest(path):
    return hashlib.sha256(path.read_bytes()).hexdigest()


def emit(path, value):
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(value))


def seal(root):
    manifest = root / "SHA256SUMS"
    manifest.write_text("".join(
        f"{digest(path)}  ./{path.relative_to(root)}\n"
        for path in sorted(root.rglob("*")) if path.is_file() and path != manifest))
    return digest(manifest)


@pytest.mark.native("pyscf")
@pytest.mark.numerical(oracle="Independent restricted H2 and triplet oxygen SCF energies, electron counts and spin")
def test_native_cpu_control_through_registered_command(tmp_path, capsys, monkeypatch):
    pyscf = pytest.importorskip("pyscf")
    from pyscf import dft, gto, qmmm
    from threadpoolctl import threadpool_limits

    prepared = tmp_path / "prepared-02"
    prepared.mkdir()
    xyz, q = np.array([[3., 2., -1.]]), np.array([0.1])
    numerical = {}
    # Independent SCF solutions in two spin sectors give native control operands.
    with threadpool_limits(1), pyscf.lib.with_omp_threads(1):
        for closed, atoms, coord in [(True, ["H", "H"], [[0., 0., 0.], [0., 0., .74]]),
                                     (False, ["O"], [[0., 0., 0.]])]:
            mol = gto.M(atom=list(zip(atoms, coord)), spin=0 if closed else 2,
                        basis="def2-svp", unit="Angstrom", verbose=0)
            mf = qmmm.mm_charge((dft.RKS(mol) if closed else dft.UKS(mol)).density_fit(), xyz, q, unit="Angstrom")
            mf.xc = "pbe0"
            mf.grids.level = 3
            energy = float(mf.kernel())
            assert mf.converged
            numerical[closed] = atoms, coord, mol, energy, np.asarray(mf.make_rdm1())
    cards = []
    for host in HOSTS:
        field = prepared / (host + "-dry-environment.npz")
        np.savez(field, xyz_A=xyz, charge_e=q)
        for state in STATE_SIGNS:
            closed = state.startswith("C-")
            kind = "closed" if closed else "triplet"
            atoms, coord, mol, energy, dm = numerical[closed]
            name = f"{host}-dry-{state}"
            run_id = f"{name}-pbe0-{kind}"
            card = dict(name=name, case=host, state=state, hydration="dry", charge=0, elements=atoms,
                        xyz_A=coord, gas_indices=list(range(len(atoms))), environment=field.name,
                        environment_sha256=digest(field))
            cards.append(card)
            base = tmp_path / "results-01" / name
            base.mkdir(parents=True)
            density = base / (run_id + ".npz")
            np.savez(density, density=dm)
            emit(base / (run_id + ".json"), dict(id=run_id, case=host, state=state, hydration="dry",
                 kind=kind, xc="pbe0", basis="def2-svp", grid_level=3, density_file=density.name,
                 density_sha256=digest(density), converged=True, verified=True, E_Eh=energy, nao=mol.nao,
                 electron_count=mol.nelectron, S2=0.0 if closed else 2.0, gas_Mulliken_spin_e=0 if closed else 2))
    from empirical_lawhood.api.domain_composition.rubisco_response import val1_densities as checker

    emit(prepared / "states.json", {"states": cards})
    spec, pin = checker.pilot_specification()
    prepared_digest = digest(prepared / "states.json")
    worker = spec["electronic_members"]["run_gp_gas_gpu.py"]
    spec["electronic_members"][checker.PREPARED] = prepared_digest
    monkeypatch.setattr(checker, "pilot_specification", lambda: (spec, pin))
    emit(tmp_path / "results-01/schedule.json", {"states": [c["name"] for c in cards],
                                                 "input_sha256": prepared_digest, "worker_sha256": worker})
    for card in cards:
        emit(tmp_path / "results-01" / card["name"] / "entered.json",
             {"state": card["name"], "worker_sha256": worker, "states_sha256": prepared_digest})
    def check():
        prepare(["check-val1-densities", "--native-root", str(tmp_path), "--manifest-sha256", seal(tmp_path)])
        return json.loads(capsys.readouterr().out)
    result = check()
    assert result["status"] == "MEASURED" and result["assigned"] == result["measured"] == 8
    for name, row in result["states"].items():
        assert abs(row["difference_Eh"]) < 1e-7
        assert row["electrons_from_overlap"] == pytest.approx(row["expected_electrons"])
        assert row["gas_spin_from_density_e"] == pytest.approx(row["gas_spin_GPU_e"], abs=1e-6)
        assert row["S2_from_density"] == pytest.approx(row["S2_GPU"], abs=0.05)
    assert result["mutant_minus_wt_four_state_contrast_kcal_mol"]["energy_CPU_Eh"] == pytest.approx(0)
    cell = cards[-1]["name"]
    receipt = next((tmp_path / "results-01" / cell).glob("*-pbe0-*.json"))
    receipt.unlink()
    emit(receipt.parent / "failure.json", {"state": cell, "reason": "electronic solve failed"})
    partial = check()
    assert partial["status"] == "UNEVALUABLE" and partial["measured"] == 7
    assert partial["states"][cell]["status"] == "FAILED" and not partial["mutant_minus_wt_four_state_contrast_kcal_mol"]
    different = next((tmp_path / "results-01" / cards[0]["name"]).glob("*-pbe0-*.json"))
    altered = json.loads(different.read_text())
    altered["kind"] = "triplet"
    emit(different, altered)
    with pytest.raises(ValueError, match="assigned PBE0"):
        check()
    entry = different.parent / "entered.json"
    wrong = json.loads(entry.read_text())
    wrong["states_sha256"] = "0" * 64
    emit(entry, wrong)
    with pytest.raises(ValueError, match="preparation and worker"):
        check()


def test_acquisition_executes_pinned_instrument_and_preserves_partial_return(tmp_path, monkeypatch):
    source = tmp_path / "source"
    source.mkdir()
    worker = source / "control.py"
    worker.write_text("from pathlib import Path\nimport json\n"
                      "p=Path('primary')/'V1-WT-dry-C-P'\np.mkdir(parents=True)\n"
                      "(p/'completed.json').write_text('{}')\n")
    expected = digest(worker)
    spec = {"protocol": "test", "source_revision": "fixture", "runtime_packages": {}, "zero_field_control": {}}
    stage = {"name": "primary", "worker": "control.py", "arguments": [], "requires": [],
             "assignments": "target", "native_output": "primary"}
    monkeypatch.setattr(acq, "_protocol", lambda panel: (spec, expected, {"control.py": expected}, [stage]))
    result = acq.acquire_val1(source, manifest_sha256=seal(source), panel="electronic",
                              output=tmp_path / "run", timeout_seconds=30)
    returned = result["stages"]["primary"]
    assert result["status"] == returned["status"] == "PARTIAL"
    assert returned["returncode"] == 0 and returned["units"]["V1-WT-dry-C-P"] == "RETURNED"
    assert list(returned["units"].values()).count("NOT_RETURNED") == 15
    assert result["manifest_sha256"] == digest(tmp_path / "run/SHA256SUMS")
    with pytest.raises(FileExistsError):
        acq.acquire_val1(source, manifest_sha256=seal(source), panel="electronic",
                         output=tmp_path / "run", timeout_seconds=30)
    with pytest.raises(ValueError, match="separate"):
        acq.prepare_val1_acquisition(source, manifest_sha256=seal(source), panel="full", output=source / "out")
    (source / "control.py").write_text("raise AssertionError('must never be executed')")
    with pytest.raises(ValueError, match="disagree"):
        acq.acquire_val1(source, manifest_sha256=seal(source), panel="electronic",
                         output=tmp_path / "altered", timeout_seconds=30)
    assert json.loads((tmp_path / "altered/execution.json").read_text())["status"] == "INTERRUPTED"


def test_frozen_stages_and_conditional_recovery(tmp_path):
    spec, _, members, full = acq._protocol("full")
    _, _, _, electronics = acq._protocol("electronic")
    releases = [s["name"] for s in full]
    assert len(electronics) == 14 and len(full) == 16
    assert set(spec["electronic_members"]) < set(members)
    for i, s in enumerate(full):
        assert set(s["requires"]) <= set(releases[:i])
        assert s["worker"] in members
    assert releases.index("field-prediction") < min(releases.index("field-audit"), releases.index("cold-direct"))
    assert len(assigned_units("primary", tmp_path)) == 21
    assert len(assigned_units("protons", tmp_path)) == 24
    assert len(assigned_units("water", tmp_path)) == 12
    assert len(assigned_units("reciprocal-water", tmp_path)) == 6
    cell = tmp_path / "crossed-results-01" / RECOVERY_CELL
    assert recovery_condition(tmp_path) == "MISSING_PREDECESSOR"
    emit(cell / "missing.json", {})
    scan = tmp_path / "crossing-results-01/V1-I95M-wet/completed.json"
    emit(scan, {"bracket_fraction": None})
    assert recovery_condition(tmp_path) == "ENTER"
    emit(scan, {"bracket_fraction": [0.4, 0.5]})
    assert recovery_condition(tmp_path) == "NOT_REQUIRED"
    emit(cell / "audit.json", {"state": RECOVERY_CELL})
    assert recovery_condition(tmp_path) == "NOT_REQUIRED"


@pytest.mark.numerical(oracle="Single nonzero C-TS shift of one millihartree in the signed four-state contrast")
def test_field_control_retains_the_assigned_denominator_and_separate_recovery(tmp_path):
    from empirical_lawhood.domains.rubisco.electronic.val1_pilot import score_field_control

    primary, recovery = tmp_path / "primary", tmp_path / "recovery"
    rows = {}
    for cell in assigned_units("target", tmp_path):
        shift = 0.001 if cell.endswith("C-TS") else 0.0
        rows[cell] = dict(original_reference_converged=cell != RECOVERY_CELL, frozen_density_shift_Eh=shift)
        emit((recovery if cell == RECOVERY_CELL else primary) / cell / "audit.json",
             dict(state=cell, converged=True, shift_Eh=shift, prediction_Eh=shift))
    emit(primary / "prospective-predictions.json", {"rows": rows})
    rows[RECOVERY_CELL]["original_reference_converged"] = True
    emit(recovery / "prospective-predictions.json", {"rows": rows})
    selection = {"fixed_host_shift_kcal_mol": 0.0, "absolute_tolerance_kcal_mol": 0.04028}
    original = score_field_control(primary, selection)
    assert original["assigned_blocks"] == 4 and original["evaluable_blocks"] == 3
    assert original["blocks"]["V1-I95M-wet"]["missing"] == [RECOVERY_CELL]
    assert original["blocks"]["V1-WT-dry"]["observed_kcal_mol"] == pytest.approx(0.627509474)
    assert original["correct_blocks"] == {"zero": 0, "frozen_density": 3}
    corrected = score_field_control(primary, selection, recovery)
    assert corrected["evaluable_blocks"] == 4 and corrected["correct_blocks"] == {"zero": 0, "frozen_density": 4}
