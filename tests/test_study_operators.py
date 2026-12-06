# SPDX-License-Identifier: MPL-2.0
"""Public study selection, relative operands, and authenticated read-only handover."""
import json
from pathlib import Path
from hashlib import sha256

import pytest
from typer.testing import CliRunner

from empirical_lawhood.cli.app import app
from empirical_lawhood.cli.studies import STUDIES


def request(path, inputs, workflow="joint-description.families"):
    path.write_text(json.dumps({"schema": "empirical-lawhood/study-request", "version": "1.0.0",
                                "workflow": workflow, "inputs": inputs}))


def test_all_registered_studies_describe_named_input_contracts():
    runner = CliRunner()
    listing = runner.invoke(app, ["study", "--list"])
    assert listing.exit_code == 0
    assert set(STUDIES) == {line.split()[0] for line in listing.stdout.splitlines()}
    for name in STUDIES:
        result = runner.invoke(app, ["study", "--describe", name])
        assert result.exit_code == 0, (name, result.output, result.exception)
        result = json.loads(result.stdout)
        assert result["workflow"] == name and result["inputs"]


def test_specification_creates_only_the_requested_recipe(tmp_path, monkeypatch):
    request_dir = tmp_path / "request"
    request_dir.mkdir()
    source = request_dir / "request.json"
    request(source, {"command": "new", "family": "R17", "recipe": "r17.json"})
    monkeypatch.chdir(tmp_path)
    runner = CliRunner()
    args = ["study", "--spec", str(source)]
    checked = runner.invoke(app, [*args, "--validate-spec"])
    assert checked.exit_code == 0 and json.loads(checked.stdout)["executed"] is False
    assert list(request_dir.iterdir()) == [source]
    result = runner.invoke(app, args)
    assert result.exit_code == 0, result.exception
    assert json.loads(result.stdout)["scientific_execution_performed"] is False
    assert (request_dir / "r17.json").is_file() and not (tmp_path / "r17.json").exists()
    assert runner.invoke(app, args).exit_code != 0


@pytest.mark.parametrize("change", [{"family": "R99"}, {"recipe": False}, {"extra": 7}, {"command": "missing"}])
def test_invalid_specifications_stop_before_output(tmp_path, change):
    source = tmp_path / "request.json"
    request(source, {"command": "new", "family": "R17", "recipe": "r17.json", **change})
    result = CliRunner().invoke(app, ["study", "--spec", str(source)])
    assert result.exit_code != 0 and list(tmp_path.iterdir()) == [source]


def test_read_handover_uses_original_issuer_and_has_no_writes(tmp_path):
    from cryptography.hazmat.primitives.asymmetric.ed25519 import Ed25519PrivateKey

    key = Ed25519PrivateKey.generate()
    public = key.public_key().public_bytes_raw()
    (tmp_path / "keys").mkdir()
    (tmp_path / "keys/issuer.pub").write_bytes(public)
    reports = tmp_path / "reports"
    reports.mkdir()

    def signed(name, payload):
        item = reports / name
        item.write_bytes(payload)
        item.with_suffix(item.suffix + ".sig").write_bytes(key.sign(payload))
        return f"{sha256(payload).hexdigest()}  reports/{name}\n"

    manifest = signed("scientific-readout.md", b"Exposed test record") + signed("cost-ledger.json", b"{}")
    manifest += signed("cold-science.json", b'{"test_record": true}')
    signed("SHA256SUMS", manifest.encode())
    root_files = {p: p.read_bytes() for p in tmp_path.rglob("*") if p.is_file()}
    args = ["study", "rubisco.mutants", "verify", "--workspace", str(tmp_path), "--issuer-sha256"]
    runner = CliRunner()
    result = runner.invoke(app, [*args, sha256(public).hexdigest()])
    assert result.exit_code == 0 and json.loads(result.stdout)["result"]["test_record"]
    assert runner.invoke(app, [*args, "0" * 64]).exit_code != 0
    assert all(path.read_bytes() == raw for path, raw in root_files.items())
    assert {path for path in tmp_path.rglob("*") if path.is_file()} == root_files.keys()
    (reports / "cold-science.json").write_bytes(b'{}')
    assert runner.invoke(app, [*args, sha256(public).hexdigest()]).exit_code != 0


def test_named_repeated_path_pairs_share_the_direct_argument_contract(tmp_path):
    import argparse
    from pathlib import Path
    from empirical_lawhood.api.study_requests import parse_study_selection, StudyRequest

    parser = argparse.ArgumentParser()
    item = parser.add_argument("--restraint", nargs=2, action="append")
    item.operand_types = (Path, str)
    pairs = [["first.cif", "a" * 64], ["second.cif", "b" * 64]]
    spec = StudyRequest("rubisco.geometry", {"restraint": pairs}, tmp_path)
    result = parse_study_selection(parser, spec)
    expected = [[str(tmp_path / name), digest] for name, digest in pairs]
    assert result.restraint == expected
    assert result == parser.parse_args([word for pair in expected for word in ("--restraint", *pair)])
    with pytest.raises(ValueError):
        parse_study_selection(parser, StudyRequest("rubisco.geometry", {"restraint": [["first.cif"]]}, tmp_path))


def test_producer_replay_refuses_other_source_before_launch(tmp_path):
    import subprocess
    import sys
    from types import SimpleNamespace
    from empirical_lawhood.api.rubisco_comparisons.selection import check_checkout
    from empirical_lawhood.cli.study_commands.matrix_reproduction import producer_operation

    checkout = tmp_path / "producer"
    checkout.mkdir()
    subprocess.run(["git", "init", "-q", str(checkout)], check=True)
    subprocess.run(["git", "-c", "user.name=Study fixture", "-c", "user.email=fixture@example.invalid",
                    "commit", "--allow-empty", "-qm", "Fixture revision"], cwd=checkout, check=True)
    source = subprocess.check_output(["git", "rev-parse", "HEAD"], cwd=checkout, text=True).strip()
    check_checkout(checkout, source)
    with pytest.raises(ValueError, match="original revision"):
        producer_operation(SimpleNamespace(study="r25", producer_checkout=checkout, producer_python=sys.executable),
                           "matrix_producer_replay.py", {})
    (checkout / "uncommitted.txt").write_text("local modification")
    with pytest.raises(ValueError, match="clean comparison checkout"):
        check_checkout(checkout, source)


def test_public_experiment_names_find_the_correct_scientific_selection(tmp_path):
    from empirical_lawhood.api.experiment_names import experiment_names, native_selections
    from empirical_lawhood.domains.fusion.prospective_control.design import STUDIES as fusion_studies
    from empirical_lawhood.domains.matrix.preparation_reuse_manifests import STUDIES as matrix_studies

    root = Path(__file__).resolve().parents[1]
    catalogue = experiment_names()
    for name, item in catalogue.items():
        assert name == item.experiment_id and (root / item.reference).is_file()
        assert (root / "programmes" / item.programme).is_dir()
    assert set(native_selections("matrix.preparation-reuse").values()) == set(matrix_studies)
    assert set(native_selections("campaign fusion-control-run").values()) == set(fusion_studies)
    assert set(native_selections("joint-description.families").values()) == {
        path.stem for path in (root / "configs/joint-description").glob("R*.json")
    }

    runner = CliRunner()
    result = runner.invoke(app, ["study", "experiment.names", "list", "--label", "E1"])
    assert result.exit_code == 0, result.output
    assert {row["experiment_id"] for row in json.loads(result.stdout)} == {
        "matrix-sector-occurrence-and-survival", "quake-ordinary-player-inquiry",
    }
    result = runner.invoke(app, ["study", "experiment.names", "list", "--programme", "energy/fusion", "--label", "R17"])
    assert result.exit_code == 0
    assert {row["experiment_id"] for row in json.loads(result.stdout)} == {
        "gym-torax-selected-action-efficacy", "gym-torax-preparation-and-heating-action",
    }
    result = runner.invoke(app, ["study", "experiment.names", "show", "--experiment", "E1"])
    assert result.exit_code != 0
    spec = tmp_path / "matrix.json"
    request(spec, {"study": "matrix-handoff-and-later-commitment", "output_directory": "results"},
            workflow="matrix.preparation-reuse")
    result = runner.invoke(app, ["study", "--spec", str(spec), "--validate-spec"])
    assert result.exit_code == 0 and json.loads(result.stdout)["executed"] is False
    assert not (tmp_path / "results").exists()


def test_experiment_citation_binds_run_and_original_files(tmp_path, monkeypatch):
    protocol = tmp_path / "design.json"
    evidence = tmp_path / "seal.json"
    protocol.write_bytes(b'{"revision":1}\n')
    evidence.write_bytes(b'{"worlds":175}\n')
    spec = tmp_path / "request.json"
    inputs = {"command": "record", "experiment": "quake-common-present", "activity": "acquisition",
              "run_id": "native/002", "producing_commit": "b" * 40,
              "protocol": protocol.name, "evidence": evidence.name}
    request(spec, inputs, workflow="experiment.names")
    monkeypatch.chdir(tmp_path.parent)
    runner = CliRunner()
    result = runner.invoke(app, ["study", "--spec", str(spec)])
    assert result.exit_code == 0, result.exception
    record = json.loads(result.stdout)
    assert record["experiment_id"] == "quake-common-present"
    assert record["programme"] == "interactive/quake" and record["run_id"] == "native/002"
    assert record["producing_commit"] == "b" * 40 and record["activity"] == "acquisition"
    assert record["protocol_revision"] == "sha256:" + sha256(protocol.read_bytes()).hexdigest()
    assert record["evidence"] == {"bytes": len(evidence.read_bytes()), "sha256": sha256(evidence.read_bytes()).hexdigest()}
    request(spec, {**inputs, "producing_commit": "main"}, workflow="experiment.names")
    assert runner.invoke(app, ["study", "--spec", str(spec)]).exit_code != 0


def test_descriptive_recipe_selection_preserves_frozen_scientific_inputs(tmp_path):
    from empirical_lawhood.api.joint_description import new_recipe
    target = tmp_path / "recipe.json"
    name = "gym-torax-preparation-and-heating-action"
    result = CliRunner().invoke(app, ["study", "joint-description.families", "new",
                                      "--family", name, "--recipe", str(target)])
    assert result.exit_code == 0, result.exception
    assert json.loads(result.stdout)["experiment_id"] == name
    assert json.loads(target.read_bytes()) == new_recipe("R17")
