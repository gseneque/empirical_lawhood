# SPDX-License-Identifier: MPL-2.0
"""Assignments and native observation boundaries of the funded Val1 finite-cluster pilot."""

from hashlib import sha256
from importlib.resources import files
import json
from math import fsum, isfinite

from empirical_lawhood.domains.rubisco.electronic.field_contrast import HARTREE_KCAL_MOL, STATE_SIGNS

HOSTS = ("V1-WT", "V1-I95M")
HYDRATIONS = ("dry", "wet")
RECOVERY_CELL = "V1-I95M-wet-O-II"


def pilot_specification():
    raw = files("empirical_lawhood.package_data").joinpath("scientific_originals/val1/protocol.json").read_bytes()
    return json.loads(raw), sha256(raw).hexdigest()


def assigned_units(selection, root):
    target = [f"{host}-{water}-{state}" for water in HYDRATIONS for state in STATE_SIGNS for host in HOSTS]
    dry = [name for name in target if "-dry-" in name]
    if selection == "primary":
        return ["source-C-P", "source-C-TS", "source-C-R", "source-O-I", "source-O-II", *target]
    if selection == "target":
        return target
    if selection == "dry":
        return dry
    if selection == "crossings":
        return [f"{host}-{water}" for water in HYDRATIONS for host in HOSTS]
    if selection in ("water", "reciprocal-water"):
        waters = HYDRATIONS if selection == "water" else ("wet",)
        return [f"{host}-{water}/{seed}" for host in HOSTS for water in waters
                for seed in (11031, 22063, 33091)]
    if selection == "protons":
        return [f"{cell}-{position}" for cell in dry for position in ("KCX", "mid", "O3")]
    if selection == "failed-relaxations":
        return [cell for cell in target if (root / "relax-results-01" / cell / "failure.json").is_file()]
    if selection == "wet-recovery":
        return [RECOVERY_CELL]
    if selection.startswith("lattice-C-"):
        return [selection]
    raise ValueError("unknown Val1 assignment group")


def recovery_condition(root):
    """Distinguish an unnecessary retry from an absent predecessor measurement."""
    cell = root / "crossed-results-01" / RECOVERY_CELL
    if (cell / "audit.json").is_file():
        return "NOT_REQUIRED"
    scan = root / "crossing-results-01/V1-I95M-wet/completed.json"
    if not (cell / "missing.json").is_file() or not scan.is_file():
        return "MISSING_PREDECESSOR"
    return "ENTER" if json.loads(scan.read_bytes())["bracket_fraction"] is None else "NOT_REQUIRED"


def score_field_control(primary, selection, recovery=None):
    """Compare both predictors against the same converged four-state direct references for each host."""
    predictions = json.loads(((recovery or primary) / "prospective-predictions.json").read_bytes())["rows"]
    blocks = {}
    for host in HOSTS:
        for water in HYDRATIONS:
            predicted, observed = [], []
            missing = []
            for state, sign in STATE_SIGNS.items():
                cell = f"{host}-{water}-{state}"
                directory = recovery if recovery and cell == RECOVERY_CELL else primary
                path = directory / cell / "audit.json"
                audit = json.loads(path.read_bytes()) if path.is_file() else {}
                row = predictions[cell]
                point = row["frozen_density_shift_Eh"]
                if not row["original_reference_converged"] or audit.get("converged") is not True:
                    missing.append(cell)
                    continue
                if (audit["state"] != cell or point != audit["prediction_Eh"]
                        or not all(isfinite(v) for v in (point, audit["shift_Eh"]))):
                    raise ValueError("the field control requires matched finite predictions and direct references")
                predicted.append(sign * point)
                observed.append(sign * audit["shift_Eh"])
            key = f"{host}-{water}"
            if missing:
                blocks[key] = {"status": "UNEVALUABLE", "missing": missing}
                continue
            reference = HARTREE_KCAL_MOL * fsum(observed)
            errors = {"zero": abs(selection["fixed_host_shift_kcal_mol"] - reference),
                      "frozen_density": abs(HARTREE_KCAL_MOL * fsum(predicted) - reference)}
            blocks[key] = {"status": "MEASURED", "observed_kcal_mol": reference,
                           "absolute_errors_kcal_mol": errors,
                           "within_tolerance": {k: e <= selection["absolute_tolerance_kcal_mol"]
                                                for k, e in errors.items()}}
    return {"blocks": blocks, "assigned_blocks": len(blocks),
            "evaluable_blocks": sum(v["status"] == "MEASURED" for v in blocks.values()),
            "correct_blocks": {k: sum(v.get("within_tolerance", {}).get(k, False) for v in blocks.values())
                               for k in ("zero", "frozen_density")}}


def observe_units(stage, folder, units):
    name = stage["name"]
    rows = {}
    forecasts = {}
    if name == "field-prediction" and (folder / "prospective-predictions.json").is_file():
        forecasts = json.loads((folder / "prospective-predictions.json").read_bytes())["rows"]
        if set(forecasts) != set(units):
            raise ValueError("the field prediction must include every assigned host, hydration and state")
    for unit in units:
        directory = folder / unit
        if name in ("occupied-orbitals", "cpu-density"):
            report = folder / (unit + ".json")
            value = json.loads(report.read_bytes()) if report.is_file() else {}
            flag = "original_completed" if name == "occupied-orbitals" else "original_scf_converged"
            rows[unit] = ("MEASURED" if value.get(flag) is True else "FAILED" if "error" in value
                          else "UNEVALUABLE" if value else "NOT_RETURNED")
        elif name == "field-prediction":
            rows[unit] = ("MEASURED" if forecasts[unit]["original_reference_converged"]
                          else "MISSING_REFERENCE") if unit in forecasts else "NOT_RETURNED"
        else:
            if name == "proton-location":
                directory = folder / "results" / unit
            success = directory / ("audit.json" if name == "field-audit" else "completed.json")
            if name == "wet-I95M-recovery":
                success = folder / "finished.json"
            if success.is_file():
                rows[unit] = "RETURNED"
            elif (directory / "failure.json").is_file():
                rows[unit] = "FAILED"
            elif (directory / "missing.json").is_file():
                rows[unit] = "MISSING_REFERENCE"
            else:
                rows[unit] = "NOT_RETURNED"
    return rows
