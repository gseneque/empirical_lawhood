# SPDX-License-Identifier: MPL-2.0
"""Assemble original observation records without transcribing numerical values."""
from decimal import Decimal
import json
from pathlib import Path

from empirical_lawhood.domains.rubisco.rubisco_foundations.records import (
    MolecularStageConfig, SurfaceObservation, PopulationMode, FateAuditRow, KineticMaterial,
)
from empirical_lawhood.storage.bounded_io import read_bounded_bytes
from .native_work import _record


def compose_stage(*, inputs_path, output_path):
    path = Path(inputs_path).absolute()
    inputs = json.loads(read_bounded_bytes(path, maximum_bytes=2**20))
    required = {"record_id", "stage", "independent_parent_ids", "expected_assignment_ids", "observations", "parameters"}
    if type(inputs) is not dict or set(inputs) != required:
        raise ValueError("stage composition requires its frozen census, source files and selected parameters")
    stages = {"surface": ("surfaces", SurfaceObservation, "observation_id"),
        "population": ("population_modes", PopulationMode, "mode_id"),
        "fate": ("fate_rows", FateAuditRow, "assignment_id"),
        "forecast": ("kinetics", KineticMaterial, "row_id")}
    if inputs["stage"] not in stages or type(inputs["observations"]) is not list:
        raise ValueError("stage composition changes its selected observation type")
    field, kind, key = stages[inputs["stage"]]
    rows = tuple(sorted((_record(path.parent, item, kind) for item in inputs["observations"]), key=lambda row: getattr(row, key)))
    sources = set()
    for row in rows:
        if kind is SurfaceObservation:
            sources.update((row.source, row.settings, row.kcx_direction, row.his302_direction))
            if row.derivative_audit is not None:
                sources.add(row.derivative_audit)
        elif kind is FateAuditRow:
            sources.update((row.prediction_source, row.outcome_source, row.physical_admission))
        else:
            sources.add(row.source)
    parameters = inputs["parameters"]
    decimal_names = {"energy_tolerance_hartree", "force_tolerance_hartree_per_bohr", "maximum_brier_score",
        "maximum_time_absolute_error_seconds", "audit_alpha"}
    other_names = {"audit_sampling", "alternative_policy", "expected_alternative_ids"}
    if type(parameters) is not dict or set(parameters) - (decimal_names | other_names):
        raise ValueError("stage composition contains an unselected scientific parameter")
    parameters = {name: (Decimal(value) if name in decimal_names and value is not None else
        tuple(value) if name == "expected_alternative_ids" else value) for name, value in parameters.items()}
    result = MolecularStageConfig(record_id=inputs["record_id"], stage=inputs["stage"],
        independent_parent_ids=tuple(inputs["independent_parent_ids"]),
        expected_assignment_ids=tuple(inputs["expected_assignment_ids"]),
        source_records=tuple(sorted(sources, key=lambda source: source.object_id)), **{field: rows}, **parameters)
    destination = Path(output_path).absolute()
    with destination.open("xb") as stream:
        stream.write(result.canonical_bytes())
    return {"evidence": str(destination), "identity": result.identity.to_document(), "new_native_calls": 0}
