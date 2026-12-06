# SPDX-License-Identifier: MPL-2.0
"""Independent arithmetic and adverse boundaries for the molecular receiver."""
from dataclasses import replace
from decimal import Decimal as D
from fractions import Fraction
import pytest

from empirical_lawhood.domains.rubisco.rubisco_foundations.examples import example
from empirical_lawhood.domains.rubisco.rubisco_foundations.records import Bounds
from empirical_lawhood.domains.rubisco.rubisco_foundations.science import assess, measured_specificity, quotient
from empirical_lawhood.domains.rubisco.rubisco_foundations.extension import ASSESS
from empirical_lawhood.domains.rubisco.rubisco_foundations.experiment import specification_for, lower, bind_inputs


@pytest.mark.parametrize("stage", ("surface", "population", "fate", "forecast"))
def test_complete_canonical_calculation(stage):
    evidence = example(stage)
    result = ASSESS(evidence)["assessment"]
    assert result.selection == evidence.identity
    assert result.assigned_count == len(evidence.expected_assignment_ids)
    assert result.new_native_calls == 0
    assert result.disposition == "SUPPORTED"
    spec = specification_for(evidence)
    assert bind_inputs(spec, {"evidence": evidence}).scientific_inputs
    draft, inputs = lower(spec, evidence)
    assert len(draft.operations) == 1 and not inputs


def test_surface_uses_relative_energy_not_absolute_offsets():
    config = example("surface")
    rows = tuple(replace(row, energy_hartree=row.energy_hartree + (D(10) if row.role == "candidate" else D(0)))
        for row in config.surfaces)
    assert assess(replace(config, surfaces=rows)).disposition == "SUPPORTED"


def test_surface_rejects_coordinate_substitution_and_retains_failed_solve():
    config = example("surface")
    with pytest.raises(ValueError, match="nuclei"):
        assess(replace(config, surfaces=(replace(config.surfaces[0], coordinates_sha256="d" * 64), *config.surfaces[1:])))
    failed = replace(config.surfaces[0], converged=False, energy_hartree=None)
    result = assess(replace(config, surfaces=(failed, *config.surfaces[1:])))
    assert result.disposition == "UNRESOLVED" and result.assigned_count == 4 and result.assessed_count == 2


def test_surface_detects_wrong_relative_energy_and_force():
    config = example("surface")
    altered = replace(config.surfaces[0], energy_hartree=D(-101), force_kcx_hartree_per_bohr=D(2))
    assert assess(replace(config, surfaces=(altered, *config.surfaces[1:]))).disposition == "CONTRADICTED"


def test_arrival_weights_use_p_times_a():
    report = assess(example("population"))
    values = {row.quantity_id: row.bounds for row in report.quantities}
    assert values["mode.one.carbon.arrival-weight"] == Bounds(D("0.25"), D("0.25"))
    assert values["mode.two.carbon.arrival-weight"] == Bounds(D("0.75"), D("0.75"))
    assert values["material.fixture.parent.fixture.carbon.productive-efficiency"] == Bounds(D(1), D(1))


def test_unknown_population_cannot_gain_a_narrow_weight():
    row = example("population").population_modes[0]
    with pytest.raises(ValueError, match="unidentified"):
        replace(row, support="UNIDENTIFIED")


def test_conditional_audit_cannot_see_future_and_censoring_keeps_tail_open():
    config = example("fate")
    with pytest.raises(ValueError, match="precede"):
        replace(config.fate_rows[0], issue_seconds=D(3))
    row = replace(config.fate_rows[0], outcome="CENSORED", remaining_time_upper_seconds=None,
        probabilities=(D(0), D(0), D(0), D(1)))
    result = assess(replace(config, fate_rows=(row,)))
    assert result.disposition == "UNRESOLVED"
    assert next(r for r in result.quantities if r.quantity_id.endswith("cycle-time")).bounds.upper is None


def test_wrong_future_prediction_fails_and_partial_audit_is_not_full_service():
    config = example("fate")
    row = replace(config.fate_rows[0], probabilities=(D(0), D(1), D(0), D(0)))
    assert assess(replace(config, fate_rows=(row,))).disposition == "CONTRADICTED"
    row = replace(config.fate_rows[0], inclusion_probability=D("0.5"))
    assert assess(replace(config, fate_rows=(row,), audit_sampling="INDEPENDENT_BERNOULLI_PARENTS")).disposition == "UNRESOLVED"


def test_joint_strict_turnover_and_inclusive_specificity():
    config = example("forecast")
    assert assess(config).disposition == "SUPPORTED"
    rows = tuple(replace(r, saturated_carboxylation_per_active_site_per_second=Bounds(D(1), D(1))) for r in config.kinetics)
    assert assess(replace(config, kinetics=rows)).disposition == "CONTRADICTED"


def test_one_bad_view_and_missing_view_cannot_disappear():
    config = example("forecast")
    rows = tuple(replace(r, specificity=Bounds(D("0.9"), D("0.9"))) if r.processing_view == "Val1" and r.genotype == "I95M" else r
        for r in config.kinetics)
    assert assess(replace(config, kinetics=rows, alternative_policy="UNIFORM_PHYSICAL_CONCLUSION")).disposition == "CONTRADICTED"
    rows = config.kinetics[:-1]
    with pytest.raises(ValueError, match="omits"):
        assess(replace(config, kinetics=rows, expected_assignment_ids=tuple(r.row_id for r in rows)))


def test_joint_samples_do_not_gain_simultaneous_support():
    config = example("forecast")
    assert assess(replace(config, kinetics=tuple(replace(r, support_kind="JOINT_SAMPLE") for r in config.kinetics))).disposition == "UNRESOLVED"


def test_direct_specificity_and_zero_reference_remain_honest():
    point = lambda x: Bounds(D(x), D(x))
    actual = measured_specificity(carbon_flux=point(2), oxygen_flux=point(1),
        free_carbon_activity=point(4), free_oxygen_activity=point(6))
    assert actual == point(3)
    assert quotient(point(1), point(0)).upper is None
    third = quotient(point(1), point(3))
    assert Fraction(third.lower) <= Fraction(1, 3) <= Fraction(third.upper)


def test_declared_census_refuses_removed_failure():
    config = example("surface")
    with pytest.raises(ValueError, match="omits"):
        replace(config, surfaces=config.surfaces[:-1])


def test_parent_design_interval_clips_extreme_ht_draw_without_reversing_bounds():
    config = example("fate")
    rows = tuple(replace(config.fate_rows[0], assignment_id=f"assignment.{i:03}", independent_parent_id=f"parent.{i:03}",
        probabilities=(D(0), D(1), D(0), D(0)), inclusion_probability=D("0.1")) for i in range(100))
    result = assess(replace(config, fate_rows=rows, expected_assignment_ids=tuple(r.assignment_id for r in rows),
        independent_parent_ids=tuple(r.independent_parent_id for r in rows), audit_sampling="INDEPENDENT_BERNOULLI_PARENTS"))
    value = next(r.bounds for r in result.quantities if r.quantity_id == "population.audit-brier-support")
    assert D(0) <= value.lower <= value.upper <= D(2)


def test_arrival_weight_nonterminating_ratio_is_outward_enclosed():
    config = example("population")
    rows = (config.population_modes[0], replace(config.population_modes[1],
        carbon_arrival_per_activity_per_second=Bounds(D(2), D(2))))
    result = assess(replace(config, population_modes=rows))
    value = next(r.bounds for r in result.quantities if r.quantity_id == "mode.one.carbon.arrival-weight")
    assert Fraction(value.lower) <= Fraction(1, 3) <= Fraction(value.upper)


def test_native_job_rejects_missing_sources_before_native_contact(tmp_path):
    import json
    from empirical_lawhood.api.domain_composition.rubisco_foundations.native_work import author_native_job
    path = tmp_path / "job.json"
    path.write_text(json.dumps({"operation": "force", "selection": "absent.json"}))
    with pytest.raises(ValueError, match="missing"):
        author_native_job(job_path=path, project_root=tmp_path, work_directory=tmp_path,
            artifact_writer=None, output_dir=tmp_path / "out")
