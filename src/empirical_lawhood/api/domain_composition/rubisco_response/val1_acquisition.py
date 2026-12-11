# SPDX-License-Identifier: MPL-2.0
"""Prepare and operate the exposed Val1 finite-cluster protocol with its original native instruments."""

from datetime import datetime, timedelta, timezone
from hashlib import sha256
import json
import os
from pathlib import Path
import sys
from time import monotonic

from empirical_lawhood.domains.rubisco.electronic.val1_pilot import (
    assigned_units, observe_units, pilot_specification, recovery_condition, score_field_control,
)
from empirical_lawhood.execution.local.bounded_process import BoundedProcessError, run_bounded_command
from empirical_lawhood.storage.bounded_io import bounded_file_sha256
from empirical_lawhood.storage.checksum_manifest import selected_checksum_members
from empirical_lawhood.storage.native_installation import real_path


def _protocol(panel):
    spec, protocol_pin = pilot_specification()
    if panel not in ("electronic", "full"):
        raise ValueError("select the electronic or full Val1 panel")
    members = dict(spec["electronic_members"])
    if panel == "full":
        members.update(spec["additional_water_members"])
    stages = [stage for stage in spec["stages"] if stage.get("panel", panel) == panel]
    return spec, protocol_pin, members, stages


def _runtime(expected, interpreter):
    probe = """import json, sys
from importlib.metadata import PackageNotFoundError, version
installed = {}
for name in sys.argv[1:]:
    try:
        installed[name] = version(name)
    except PackageNotFoundError:
        installed[name] = None
print(json.dumps(installed))"""
    result = run_bounded_command([interpreter, "-I", "-B", "-c", probe, *expected], timeout_seconds=30)
    if result.returncode:
        raise ValueError("the selected native interpreter could not inspect its installed distributions")
    return json.loads(result.stdout)


def _prepare(root, pin, panel, interpreter, output=None):
    spec, protocol_pin, members, stages = _protocol(panel)
    missing = []
    with selected_checksum_members(root, pin) as (roster, original, consumed):
        for name, expected in members.items():
            if name not in roster or not real_path(root / name).is_file():
                missing.append(name)
                continue
            payload = original(name, claimed=expected)
            if output is not None:
                dest = output / name
                dest.parent.mkdir(exist_ok=True, parents=True)
                with dest.open("xb") as fp:
                    fp.write(payload)
    return {"protocol": spec["protocol"], "protocol_sha256": protocol_pin, "panel": panel,
            "producer_revision": spec["source_revision"], "input_manifest_sha256": pin,
            "input_members": members, "missing_members": missing,
            "zero_field_control": spec["zero_field_control"],
            "interpreter": interpreter, "required_runtime": spec["runtime_packages"],
            "installed_runtime": _runtime(spec["runtime_packages"], interpreter),
            "stages": stages}


def _fresh_workspace(source, output):
    directory = real_path(output)
    if directory == source or directory in source.parents or source in directory.parents:
        raise ValueError("select a fresh workspace separate from the original inputs")
    directory.mkdir(exist_ok=False)
    return directory


def prepare_val1_acquisition(root: Path, *, manifest_sha256: str, panel: str, output: Path | None = None,
                             interpreter: Path | None = None):
    """Inspect the original selection or export only its starting bytes and native instruments."""
    source = real_path(root)
    directory = None if output is None else _fresh_workspace(source, output)
    plan = _prepare(source, manifest_sha256, panel, os.path.abspath(interpreter or sys.executable), directory)
    plan["status"] = "MISSING_INPUTS" if plan["missing_members"] else "PREPARED"
    if directory is not None:
        _write_record(directory / "preparation.json", plan)
        if not plan["missing_members"]:
            checksum_file = directory / "SHA256SUMS"
            checksum_file.write_text("".join(
                f"{digest}  ./{name}\n" for name, digest in sorted(plan["input_members"].items())
            ))
            plan["export_manifest_sha256"] = bounded_file_sha256(checksum_file, maximum_bytes=None)[1]
    return plan


def _write_record(path, value):
    temp = path.with_suffix(".new")
    temp.write_text(json.dumps(value, indent=2, sort_keys=True, allow_nan=False) + "\n")
    temp.replace(path)


def _sealed_prediction(root):
    folder = root / "crossed-results-01"
    payload = (folder / "prospective-predictions.json").read_bytes()
    pin = sha256(payload).hexdigest()
    prediction = json.loads(payload)
    if (pin != (folder / "prediction.sha256").read_text().strip()
            or prediction["states_sha256"] != bounded_file_sha256(root / "crossed-fields-01/states.json", maximum_bytes=None)[1]
            or prediction["worker_sha256"] != bounded_file_sha256(root / "measure_gp_edit_fields.py", maximum_bytes=None)[1]):
        raise ValueError("the frozen field prediction differs from its preparation or native worker")
    return pin


def _run_stage(stage, directory, deadline, end_utc, prior, interpreter, control_pin):
    name = stage["name"]
    units = assigned_units(stage["assignments"], directory)
    entry = {"stage": name, "units": dict.fromkeys(units, "NOT_ENTERED")}
    reason = None
    if (directory / "STOP").exists():
        reason = "STOP_REQUESTED"
    elif monotonic() >= deadline:
        reason = "TIME_LIMIT"
    elif any(prior[r]["status"] not in ("RETURNED", "PARTIAL", "NOT_REQUIRED") for r in stage["requires"]):
        reason = "MISSING_PREDECESSOR"
    elif name == "relaxation-recovery" and not units:
        original = prior["relaxation"]["units"].values()
        reason = "NOT_REQUIRED" if all(r == "RETURNED" for r in original) else "MISSING_PREDECESSOR"
    elif name == "wet-I95M-recovery":
        decision = recovery_condition(directory)
        if decision != "ENTER":
            reason = decision
    if reason:
        return {**entry, "status": reason}
    if name in ("cold-direct", "field-audit"):
        if _sealed_prediction(directory) != prior["field-prediction"].get("prediction_sha256"):
            raise ValueError("a new direct measurement requires its frozen prediction")
    if name in ("cold-direct", "field-audit", "wet-I95M-recovery"):
        selection = (directory / "zero-field-selection.json").read_bytes()
        if sha256(selection).hexdigest() != control_pin:
            raise ValueError("the fixed-host zero-field control changed after selection")
    folder = directory / stage["native_output"]
    if stage["assignments"].startswith("lattice-C-"):
        folder.mkdir(exist_ok=True)
    arguments = [end_utc if item == "{deadline}" else item for item in stage["arguments"]]
    # Only byte-pinned native code and sibling imports have been admitted to this fresh workspace.
    argv = [interpreter, "-B", str(directory / stage["worker"]), *arguments]
    start = monotonic()
    if start >= deadline:
        return {**entry, "status": "TIME_LIMIT"}
    env = {k: v for k, v in os.environ.items() if k not in ("PYTHONPATH", "PYTHONHOME", "PYTHONOPTIMIZE")}
    threads = 4 if name in ("field-prediction", "occupied-orbitals", "cpu-density") else 8
    env.update(PYTHONDONTWRITEBYTECODE="1", OMP_NUM_THREADS=str(threads),
               OPENBLAS_NUM_THREADS=str(threads), MKL_NUM_THREADS=str(threads))
    record = directory / "execution" / name
    record.mkdir()
    _write_record(record / "entered.json", {**entry, "arguments": arguments, "worker": stage["worker"]})
    try:
        result = run_bounded_command(argv, cwd=directory, environment=env, timeout_seconds=deadline-start,
                                     maximum_stdout_bytes=16*1024**2, maximum_stderr_bytes=16*1024**2)
        (record / "stdout.log").write_bytes(result.stdout)
        (record / "stderr.log").write_bytes(result.stderr)
        entry["returncode"] = result.returncode
        entry["status"] = "RETURNED" if result.returncode == 0 else "FAILED"
    except BoundedProcessError as exc:
        entry.update(status="FAILED", error=str(exc))
    entry["wall_seconds"] = monotonic() - start
    entry["units"] = observe_units(stage, folder, units)
    if name == "field-prediction" and entry["status"] == "RETURNED":
        entry["prediction_sha256"] = _sealed_prediction(directory)
    if name == "field-audit" or (name == "wet-I95M-recovery" and (folder / "finished.json").is_file()):
        entry["fixed_host_comparison"] = score_field_control(
            directory / "crossed-results-01", json.loads(selection),
            folder / "field" if name == "wet-I95M-recovery" else None)
    if entry["status"] == "RETURNED" and any(
            row not in ("RETURNED", "MEASURED") for row in entry["units"].values()):
        entry["status"] = "PARTIAL"
    _write_record(record / "return.json", entry)
    return entry


def acquire_val1(root: Path, *, manifest_sha256: str, panel: str, output: Path, timeout_seconds: int,
                 interpreter: Path | None = None):
    """Acquire new measurements in an exclusive workspace, then seal its native records for the readers."""
    if type(timeout_seconds) is not int or timeout_seconds <= 0:
        raise ValueError("select a positive run time limit in seconds")
    source = real_path(root)
    end_utc = (datetime.now(timezone.utc) + timedelta(seconds=timeout_seconds)).isoformat()
    deadline = monotonic() + timeout_seconds
    directory = _fresh_workspace(source, output)
    record = {"status": "PREPARING", "source_manifest_sha256": manifest_sha256,
              "deadline_utc": end_utc, "stages": {}}
    journal = directory / "execution.json"
    _write_record(journal, record)
    try:
        plan = _prepare(source, manifest_sha256, panel, os.path.abspath(interpreter or sys.executable), directory)
        _write_record(directory / "preparation.json", plan)
        control = directory / "zero-field-selection.json"
        _write_record(control, plan["zero_field_control"])
        record["zero_field_selection_sha256"] = sha256(control.read_bytes()).hexdigest()
        record["stages"] = {stage["name"]: {"status": "NOT_ENTERED",
            "units": dict.fromkeys(assigned_units(stage["assignments"], directory), "NOT_ENTERED")}
            for stage in plan["stages"]}
        if plan["missing_members"] or plan["installed_runtime"] != plan["required_runtime"]:
            record["status"] = "MISSING_PREREQUISITES"
        else:
            (directory / "execution").mkdir()
            for stage in plan["stages"]:
                name = stage["name"]
                record.update(status="RUNNING", current_stage=name)
                _write_record(journal, record)
                record["stages"][name] = _run_stage(stage, directory, deadline, end_utc, record["stages"],
                                                    plan["interpreter"], record["zero_field_selection_sha256"])
            record.pop("current_stage", None)
            full = all(s["status"] in ("RETURNED", "NOT_REQUIRED") for s in record["stages"].values())
            record["status"] = "RETURNED" if full else "PARTIAL"
    except BaseException as exc:
        _write_record(journal, {**record, "status": "INTERRUPTED", "error": f"{type(exc).__name__}: {exc}"})
        raise
    _write_record(journal, record)
    # Digest every emitted byte, including failed attempts. The checksum file has an independent receipt.
    manifest = directory / "SHA256SUMS"
    with manifest.open("x") as fp:
        for path in sorted(directory.rglob("*")):
            if path != manifest and path.is_file():
                pin = bounded_file_sha256(real_path(path), maximum_bytes=None)[1]
                fp.write(f"{pin}  ./{path.relative_to(directory).as_posix()}\n")
    return {**record, "directory": str(directory),
            "manifest_sha256": bounded_file_sha256(manifest, maximum_bytes=None)[1]}
