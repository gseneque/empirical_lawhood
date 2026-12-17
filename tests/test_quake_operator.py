# SPDX-License-Identifier: MPL-2.0
"""Exercise the public encounter operator and original frozen role conventions."""
import json
import os
from pathlib import Path
import subprocess

import pytest

from empirical_lawhood.adapters.quake.practice_custody import digest
from empirical_lawhood.api import quake_encounter
from empirical_lawhood.api.quake_series_inputs import write_role_launcher


def write(path, value):
    path.parent.mkdir(exist_ok=True, parents=True)
    path.write_text(json.dumps(value))
    return path


def test_researcher_can_prepare_an_observer_rehearsal(tmp_path, monkeypatch):
    work = tmp_path / "Quake workspace"
    monkeypatch.setenv("EL_QUAKE_WORK", str(work))
    result = quake_encounter.main(["series", "timing", "prepare", "rehearsal", "small world", "--port", "29141"])
    root = work / "quake-e17/small world"
    config = json.loads((root / "config.json").read_bytes())
    assert result == 0 and config["disposable"] and config["port"] == 29141
    assert len(json.loads((root / "schedule.json").read_bytes())) > 0
    launcher = root / "launch"
    subprocess.run(["sh", "-n", str(launcher)], check=True)
    assert "operate_quake.py series-role" in launcher.read_text()
    assert not (root / "complete.json").exists()


@pytest.mark.parametrize(("selection", "module"), [
    ({"schema": "el.quake.experimental-inheritance.v1"}, "quake_practice_series"),
    ({"succession": True}, "quake_succession_series"),
    ({"prefix": "e17"}, "quake_observer_series"),
    ({"encounter": 18}, "quake_observer_series"),
    ({"encounter": 19}, "quake_observer_series"),
])
def test_bound_role_selects_its_existing_encounter_service(tmp_path, monkeypatch, selection, module):
    from importlib import import_module

    calls = []
    config = write(tmp_path / "config.json", selection)
    owner = import_module("empirical_lawhood.api." + module)
    monkeypatch.setattr(owner, "run_role", lambda path, role: calls.append((path, role)))
    assert quake_encounter.main(["series-role", "--config", str(config), "--role", "recorder"]) == 0
    assert calls == [(config, "recorder")]


@pytest.mark.parametrize("legacy", [False, True])
def test_frozen_role_launch_preserves_bound_source_and_argument_boundaries(tmp_path, legacy):
    project = tmp_path / "current checkout"
    project.mkdir()
    release = tmp_path / "frozen release"
    root = tmp_path / "new world"
    script = release / "scripts" / ("launch_quake_succession.py" if legacy else "operate_quake.py")
    script.parent.mkdir(parents=True)
    script.write_text("# original role implementation\n")
    binding = write(release / "binding.json", {"files": {str(script): digest(script)}})
    config = write(root / "config.json", {"disposable": False, "binding": str(binding), "release_sha256": digest(binding)})
    write_role_launcher(project, root, release, 16)
    fake = tmp_path / "uv"
    fake.write_text("#!/bin/sh\nprintf '%s\\n' \"$PYTHONPATH\" \"$@\"\n")
    fake.chmod(0o700)
    output = subprocess.check_output([root / "launch", "recorder"], text=True,
                                     env={**os.environ, "PATH": str(tmp_path) + os.pathsep + os.environ["PATH"]})
    arguments = [str(config), "recorder"] if legacy else ["series-role", "--config", str(config), "--role", "recorder"]
    assert output.splitlines() == [str(release / "src"), "run", "--no-sync", "python", str(script), *arguments]
    script.write_text("# different bytes\n")
    with pytest.raises(ValueError, match="authenticate"):
        write_role_launcher(project, root, release, 16)


def test_succession_reader_rejects_changed_world_before_opening_registry(tmp_path):
    write(tmp_path / "series-seal.json", {"worlds": {"first": "0" * 64}})
    write(tmp_path / "worlds/first/seal.json", {"files": {}})
    with pytest.raises(ValueError, match="World seal"):
        quake_encounter.main(["series", "succession", "read", str(tmp_path), "--verify"])
    assert not (tmp_path / "registry.sqlite3").exists()


def test_one_script_owns_quake_researcher_entry():
    scripts = Path(__file__).resolve().parents[1] / "scripts"
    assert sorted(path.name for path in scripts.glob("*quake*.py")) == ["operate_quake.py"]


def test_sealed_succession_registry_can_be_read_without_writing_it(tmp_path):
    import sqlite3
    from empirical_lawhood.adapters.quake.succession_design import Registry

    path = tmp_path / "registry.sqlite3"
    writer = Registry(path, {})
    writer.db.close()
    before = path.read_bytes()
    registry = Registry(path, {}, read_only=True)
    try:
        assert registry.rows("select * from jobs") == []
        with pytest.raises(sqlite3.OperationalError, match="readonly"):
            registry.db.execute("delete from jobs")
    finally:
        registry.db.close()
    assert path.read_bytes() == before


def test_scientific_names_select_the_original_quake_series_operands():
    import argparse
    from empirical_lawhood.api.experiment_names import native_selections
    from empirical_lawhood.api.quake_series.commands import ENCOUNTERS, add_commands

    parser = argparse.ArgumentParser()
    add_commands(parser.add_subparsers(dest="command"))
    names = native_selections("scripts/operate_quake.py series")
    assert set(names.values()) == set(ENCOUNTERS)
    for public, native in names.items():
        operands = ["build", "directory"] if native == "practice" else ["build"]
        if native in ("continued", "exchange", "relay", "expiry"):
            operands.extend(["--parent", "original", "--ktx", "source", "--destination", "separate"])
        assert parser.parse_args(["series", public, *operands]) == parser.parse_args(["series", native, *operands])
    assert parser.parse_args(["series", "quake-common-present", "prepare", "admit", "fresh"]).study == "present"
