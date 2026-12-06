# SPDX-License-Identifier: MPL-2.0
"""Explicitly disclosed fixtures for input authoring and focused validation."""
from decimal import Decimal as D
from empirical_lawhood.science.identity.provenance import ObjectIdentity
from .records import Bounds, MolecularStageConfig, SurfaceObservation, PopulationMode, FateAuditRow, KineticMaterial


def _source(name):
    return ObjectIdentity(name, "empirical-lawhood/disclosed-molecular-fixture", "1.0.0", (name.encode().hex() + "0" * 64)[:64])


def example(stage):
    sources = tuple(_source(name) for name in ("fixture.reference", "fixture.settings", "fixture.source"))
    common = dict(record_id="fixture.molecular." + stage, stage=stage, independent_parent_ids=("parent.fixture",), source_records=sources)
    point = lambda value: Bounds(D(value), D(value))
    if stage == "surface":
        rows = tuple(SurfaceObservation("observation." + geometry + "." + role, "material.fixture", "parent.fixture", geometry,
            "a" * 64, "b" * 64, "c" * 64, "composition.fixture", 0, 0, role, sources[1], "start." + role,
            sources[0] if role == "reference" else sources[2], True, D(energy), D("0.1"), D("-0.2"), D("0.000001"), sources[1], sources[1], derivative_audit=sources[1])
            for geometry, energy in (("inner", "-100.01"), ("outer", "-100.00")) for role in ("candidate", "reference"))
        return MolecularStageConfig(**common, expected_assignment_ids=tuple(r.observation_id for r in rows), surfaces=rows)
    if stage == "population":
        rows = tuple(PopulationMode("mode." + name, "material.fixture", "parent.fixture", point("0.5"),
            point(arrival), point("1"), point("0.5"), point("0.25"), sources[2], "TWO_SIDED_EXCHANGE")
            for name, arrival in (("one", "1"), ("two", "3")))
        return MolecularStageConfig(**common, expected_assignment_ids=tuple(r.mode_id for r in rows), population_modes=rows)
    if stage == "fate":
        row = FateAuditRow("assignment.fixture", "parent.fixture", sources[2], sources[0], "clock.fixture.seconds",
            D("0"), D("1"), D("2"), D("1"), True, (D("1"), D("0"), D("0"), D("0")), D("0.2"),
            "CARBON", D("0.2"), D("0"), sources[1])
        return MolecularStageConfig(**common, expected_assignment_ids=(row.assignment_id,), fate_rows=(row,),
            maximum_time_absolute_error_seconds=D("0.01"))
    if stage == "forecast":
        rows = tuple(sorted((KineticMaterial(("row." + view + "." + genotype).lower(), ("material." + view + "." + genotype).lower(),
            view, genotype, "alternative.fixture", "realization.fixture", "parent.fixture",
            point("1.2" if genotype == "I95M" else "1"), point("1"), sources[2], "JOINT_ENCLOSURE")
            for view in ("Met1", "Val1") for genotype in ("WT", "I95M")), key=lambda r: r.row_id))
        return MolecularStageConfig(**common, expected_assignment_ids=tuple(r.row_id for r in rows), kinetics=rows,
            expected_alternative_ids=("alternative.fixture",))
    raise ValueError("unknown disclosed molecular fixture")
