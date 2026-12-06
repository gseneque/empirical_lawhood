# SPDX-License-Identifier: MPL-2.0
"""Exact selections for matched surfaces, populations, futures and kinetics.

Sources describe supplied observations. These records grant no native access
and do not certify physical support merely by accepting a value.
"""
from dataclasses import dataclass
from decimal import Decimal
from fractions import Fraction
from typing import ClassVar

from empirical_lawhood.science.identity.provenance import ObjectIdentity
from empirical_lawhood.science.records.serialization import (
    CanonicalRecord, require_sorted_unique_strings, validate_sha256, validate_stable_id,
)

NAMESPACE = "rubisco-foundations"
PROTOCOL_ID = "rubisco-foundations-experiment-v1"
MAX_BYTES = 64 * 2**20
ZERO, ONE = Decimal(0), Decimal(1)
STAGES = ("surface", "population", "fate", "forecast")


def number(value, *, nonnegative=False):
    if type(value) is not Decimal or not value.is_finite() or (nonnegative and value < 0):
        raise ValueError("molecular operands require finite Decimal values in the declared units")


def pin(value):
    if type(value) is not ObjectIdentity:
        raise TypeError("molecular source requires its exact original record identity")


def census(rows, kind, key):
    if type(rows) is not tuple or any(type(r) is not kind for r in rows):
        raise TypeError("molecular census requires exact immutable records")
    ids = tuple(getattr(r, key) for r in rows)
    if ids != tuple(sorted(set(ids))):
        raise ValueError("molecular census must be sorted without duplicate assignments")


@dataclass(frozen=True, slots=True)
class Bounds(CanonicalRecord):
    SCHEMA: ClassVar[str] = "empirical-lawhood/rubisco-foundations/bounds"
    lower: Decimal
    upper: Decimal | None

    def __post_init__(self):
        number(self.lower)
        if self.upper is not None:
            number(self.upper)
            if self.upper < self.lower:
                raise ValueError("interval endpoints are reversed")


def bounded(value, *, probability=False, positive=False):
    if type(value) is not Bounds:
        raise TypeError("a molecular interval requires Bounds")
    value.__post_init__()
    if value.lower < 0 or (positive and value.lower <= 0):
        raise ValueError("physical interval leaves its positive domain")
    if probability and (value.upper is None or value.upper > 1):
        raise ValueError("probability support must remain inside [0,1]")


@dataclass(frozen=True, slots=True)
class SurfaceObservation(CanonicalRecord):
    SCHEMA: ClassVar[str] = "empirical-lawhood/rubisco-foundations/surface-observation"
    observation_id: str
    material_id: str
    independent_parent_id: str
    geometry_id: str
    coordinates_sha256: str
    environment_sha256: str
    proton_map_sha256: str
    composition_id: str
    charge: int
    spin: int
    role: str
    settings: ObjectIdentity
    initialization_id: str
    source: ObjectIdentity
    converged: bool
    energy_hartree: Decimal | None
    force_kcx_hartree_per_bohr: Decimal | None
    force_his302_hartree_per_bohr: Decimal | None
    gradient_check_error_hartree_per_bohr: Decimal | None
    kcx_direction: ObjectIdentity
    his302_direction: ObjectIdentity
    derivative_audit: ObjectIdentity | None = None
    gradient_unit: str = "Eh/PySCF-Bohr-0.52917721092-A"

    def __post_init__(self):
        for name in ("observation_id", "material_id", "independent_parent_id", "geometry_id", "composition_id", "initialization_id"):
            validate_stable_id(getattr(self, name))
        for name in ("coordinates_sha256", "environment_sha256", "proton_map_sha256"):
            validate_sha256(getattr(self, name))
        for name in ("settings", "source", "kcx_direction", "his302_direction"):
            pin(getattr(self, name))
        if self.role not in ("candidate", "reference") or type(self.converged) is not bool:
            raise ValueError("surface observation needs its actual role and convergence outcome")
        if type(self.charge) is not int or type(self.spin) is not int or self.spin < 0:
            raise ValueError("surface charge and spin must be explicit")
        values = (self.energy_hartree, self.force_kcx_hartree_per_bohr,
            self.force_his302_hartree_per_bohr, self.gradient_check_error_hartree_per_bohr)
        for value in values:
            if value is not None:
                number(value)
        if self.converged and any(value is None for value in values[:3]):
            raise ValueError("a converged surface must supply its complete energy and force")
        if self.derivative_audit is not None:
            pin(self.derivative_audit)
        if self.gradient_check_error_hartree_per_bohr is not None and self.derivative_audit is None:
            raise ValueError("a supplied derivative error requires its original independent audit source")
        if self.gradient_unit != "Eh/PySCF-Bohr-0.52917721092-A":
            raise ValueError("surface comparison changes the original PySCF Bohr convention")
        if self.gradient_check_error_hartree_per_bohr is not None and self.gradient_check_error_hartree_per_bohr < 0:
            raise ValueError("gradient audit error cannot be negative")


@dataclass(frozen=True, slots=True)
class PopulationMode(CanonicalRecord):
    SCHEMA: ClassVar[str] = "empirical-lawhood/rubisco-foundations/population-mode"
    mode_id: str
    material_id: str
    independent_parent_id: str
    occupancy: Bounds
    carbon_arrival_per_activity_per_second: Bounds
    oxygen_arrival_per_activity_per_second: Bounds
    carbon_commitment: Bounds
    oxygen_commitment: Bounds
    source: ObjectIdentity
    support: str

    def __post_init__(self):
        for value in (self.mode_id, self.material_id, self.independent_parent_id):
            validate_stable_id(value)
        bounded(self.occupancy, probability=True)
        for value in (self.carbon_arrival_per_activity_per_second, self.oxygen_arrival_per_activity_per_second):
            bounded(value)
        for value in (self.carbon_commitment, self.oxygen_commitment):
            bounded(value, probability=True)
        pin(self.source)
        if self.support not in ("TWO_SIDED_EXCHANGE", "SUPPORTED_REWEIGHTING", "UNIDENTIFIED"):
            raise ValueError("population support must identify exchange, overlap or its absence")
        if self.support == "UNIDENTIFIED" and self.occupancy != Bounds(ZERO, ONE):
            raise ValueError("unidentified prevalence cannot acquire a narrow population weight")


@dataclass(frozen=True, slots=True)
class FateAuditRow(CanonicalRecord):
    SCHEMA: ClassVar[str] = "empirical-lawhood/rubisco-foundations/fate-audit-row"
    assignment_id: str
    independent_parent_id: str
    prediction_source: ObjectIdentity
    outcome_source: ObjectIdentity
    clock_id: str
    input_available_seconds: Decimal
    issue_seconds: Decimal
    outcome_available_seconds: Decimal
    inclusion_probability: Decimal
    selected_for_audit: bool
    probabilities: tuple[Decimal, Decimal, Decimal, Decimal]
    predicted_cycle_seconds: Decimal
    outcome: str
    observed_cycle_seconds: Decimal
    remaining_time_upper_seconds: Decimal | None
    physical_admission: ObjectIdentity

    def __post_init__(self):
        for value in (self.assignment_id, self.independent_parent_id, self.clock_id):
            validate_stable_id(value)
        for value in (self.prediction_source, self.outcome_source, self.physical_admission):
            pin(value)
        for value in (self.input_available_seconds, self.issue_seconds, self.outcome_available_seconds,
                self.inclusion_probability, self.predicted_cycle_seconds, self.observed_cycle_seconds):
            number(value, nonnegative=True)
        if self.input_available_seconds > self.issue_seconds or self.issue_seconds >= self.outcome_available_seconds:
            raise ValueError("fate prediction must precede outcome access and use only its available prefix")
        if not ZERO < self.inclusion_probability <= ONE or type(self.selected_for_audit) is not bool:
            raise ValueError("audit inclusion needs its original positive probability and selection")
        if type(self.probabilities) is not tuple or len(self.probabilities) != 4:
            raise ValueError("fate prediction requires carbon, oxygen, return and horizon-survival probabilities")
        for value in self.probabilities:
            number(value, nonnegative=True)
        if sum(Fraction(value) for value in self.probabilities) != 1:
            raise ValueError("fate probabilities must sum exactly to one")
        if self.outcome not in ("CARBON", "OXYGEN", "RETURN", "CENSORED", "FAILED", "AMBIGUOUS", "NOT_AUDITED"):
            raise ValueError("fate audit must retain every assigned outcome")
        if (not self.selected_for_audit) != (self.outcome == "NOT_AUDITED"):
            raise ValueError("unselected audits cannot contain a revealed outcome")
        if self.inclusion_probability == 1 and not self.selected_for_audit:
            raise ValueError("a probability-one audit cannot be omitted")
        if self.remaining_time_upper_seconds is not None:
            number(self.remaining_time_upper_seconds, nonnegative=True)
        if self.outcome in ("CARBON", "OXYGEN", "RETURN") and self.remaining_time_upper_seconds not in (None, ZERO):
            raise ValueError("a completed cycle has no unobserved residual time")


@dataclass(frozen=True, slots=True)
class KineticMaterial(CanonicalRecord):
    SCHEMA: ClassVar[str] = "empirical-lawhood/rubisco-foundations/kinetic-material"
    row_id: str
    material_id: str
    processing_view: str
    genotype: str
    alternative_id: str
    realization_id: str
    dependence_group_id: str
    saturated_carboxylation_per_active_site_per_second: Bounds
    specificity: Bounds
    source: ObjectIdentity
    support_kind: str

    def __post_init__(self):
        for value in (self.row_id, self.material_id, self.alternative_id, self.realization_id, self.dependence_group_id):
            validate_stable_id(value)
        if self.processing_view not in ("Met1", "Val1") or self.genotype not in ("WT", "I95M"):
            raise ValueError("kinetic evidence changes a required processing view or genotype")
        bounded(self.saturated_carboxylation_per_active_site_per_second)
        bounded(self.specificity)
        pin(self.source)
        if self.support_kind not in ("JOINT_ENCLOSURE", "JOINT_SAMPLE", "FIXED_REALIZATION"):
            raise ValueError("kinetic evidence must retain its joint support interpretation")
        if self.support_kind in ("JOINT_SAMPLE", "FIXED_REALIZATION") and any(value.upper != value.lower
                for value in (self.saturated_carboxylation_per_active_site_per_second, self.specificity)):
            raise ValueError("point realizations cannot silently acquire interval support")


@dataclass(frozen=True, slots=True)
class MolecularStageConfig(CanonicalRecord):
    SCHEMA: ClassVar[str] = "empirical-lawhood/rubisco-foundations/stage-config"
    record_id: str
    stage: str
    independent_parent_ids: tuple[str, ...]
    source_records: tuple[ObjectIdentity, ...]
    expected_assignment_ids: tuple[str, ...]
    surfaces: tuple[SurfaceObservation, ...] = ()
    population_modes: tuple[PopulationMode, ...] = ()
    fate_rows: tuple[FateAuditRow, ...] = ()
    kinetics: tuple[KineticMaterial, ...] = ()
    energy_tolerance_hartree: Decimal = Decimal("0.001")
    force_tolerance_hartree_per_bohr: Decimal = Decimal("0.001")
    maximum_brier_score: Decimal = Decimal("0.01")
    maximum_time_absolute_error_seconds: Decimal | None = None
    audit_sampling: str = "COMPLETE"
    audit_alpha: Decimal = Decimal("0.05")
    alternative_policy: str = "ROBUST_FOR_EVERY_SELECTED_ALTERNATIVE"
    expected_alternative_ids: tuple[str, ...] = ()
    scope: str = "SOURCE_CONDITIONED_MOLECULAR_ANALYSIS_NO_BIOLOGICAL_QUALIFICATION"

    def __post_init__(self):
        validate_stable_id(self.record_id)
        if self.stage not in STAGES:
            raise ValueError("unknown molecular stage")
        for name in ("independent_parent_ids", "expected_assignment_ids"):
            require_sorted_unique_strings(getattr(self, name), field_name=name, allow_empty=False)
        if type(self.source_records) is not tuple or not self.source_records:
            raise ValueError("molecular analysis requires original source records")
        for value in self.source_records:
            pin(value)
        if tuple(p.object_id for p in self.source_records) != tuple(sorted({p.object_id for p in self.source_records})):
            raise ValueError("source records must have unique sorted identities")
        for value in (self.energy_tolerance_hartree, self.force_tolerance_hartree_per_bohr, self.maximum_brier_score):
            number(value, nonnegative=True)
        if self.maximum_time_absolute_error_seconds is not None:
            number(self.maximum_time_absolute_error_seconds, nonnegative=True)
        number(self.audit_alpha)
        if not ZERO < self.audit_alpha < ONE or self.audit_sampling not in ("COMPLETE", "INDEPENDENT_BERNOULLI_PARENTS"):
            raise ValueError("fate audit requires its selected randomization scheme and error probability")
        if self.stage == "fate":
            if self.audit_sampling == "COMPLETE" and any(row.inclusion_probability != 1 for row in self.fate_rows):
                raise ValueError("a complete audit must select every original parent with probability one")
            for parent in self.independent_parent_ids:
                group = [r for r in self.fate_rows if r.independent_parent_id == parent]
                if len({(r.inclusion_probability, r.selected_for_audit) for r in group}) != 1:
                    raise ValueError("nested audit descendants must retain their common parent selection and probability")
        if self.alternative_policy not in ("ROBUST_FOR_EVERY_SELECTED_ALTERNATIVE", "UNIFORM_PHYSICAL_CONCLUSION"):
            raise ValueError("physical-alternative quantifier is missing")
        require_sorted_unique_strings(self.expected_alternative_ids, field_name="expected_alternative_ids")
        choices = (("surface", self.surfaces, SurfaceObservation, "observation_id"),
            ("population", self.population_modes, PopulationMode, "mode_id"),
            ("fate", self.fate_rows, FateAuditRow, "assignment_id"),
            ("forecast", self.kinetics, KineticMaterial, "row_id"))
        sources = set(self.source_records)
        for stage, rows, kind, key in choices:
            census(rows, kind, key)
            if bool(rows) != (stage == self.stage):
                raise ValueError("molecular stage mixes operands from different questions")
            if rows and tuple(getattr(r, key) for r in rows) != self.expected_assignment_ids:
                raise ValueError("analysis omits assigned, failed or unassessed entries")
            for row in rows:
                pins = ((row.prediction_source, row.outcome_source, row.physical_admission)
                    if kind is FateAuditRow else (row.source, row.settings, row.kcx_direction, row.his302_direction)
                    if kind is SurfaceObservation else (row.source,))
                if kind is SurfaceObservation and row.derivative_audit is not None:
                    pins = (*pins, row.derivative_audit)
                if not set(pins).issubset(sources):
                    raise ValueError("a supplied operand lacks its selected original source")
            if rows:
                field = "dependence_group_id" if kind is KineticMaterial else "independent_parent_id"
                if {getattr(row, field) for row in rows} != set(self.independent_parent_ids):
                    raise ValueError("molecular stage changes its complete independent-parent census")
        if self.stage == "forecast" and not self.expected_alternative_ids:
            raise ValueError("joint forecast requires the complete physical-alternative census")
        if self.scope != "SOURCE_CONDITIONED_MOLECULAR_ANALYSIS_NO_BIOLOGICAL_QUALIFICATION":
            raise ValueError("input records cannot promote scientific scope")

    @property
    def identity(self):
        return ObjectIdentity.from_record(self.record_id, self)


@dataclass(frozen=True, slots=True)
class QuantityResult(CanonicalRecord):
    SCHEMA: ClassVar[str] = "empirical-lawhood/rubisco-foundations/quantity-result"
    quantity_id: str
    unit: str
    bounds: Bounds
    disposition: str
    explanation: str

    def __post_init__(self):
        validate_stable_id(self.quantity_id)
        if not self.unit or type(self.bounds) is not Bounds or not self.explanation:
            raise ValueError("result requires its named quantity, units and exact interval meaning")
        if self.disposition not in ("SUPPORTED", "CONTRADICTED", "UNRESOLVED", "ESTIMATE"):
            raise ValueError("unknown scientific disposition")


@dataclass(frozen=True, slots=True)
class MolecularAssessment(CanonicalRecord):
    SCHEMA: ClassVar[str] = "empirical-lawhood/rubisco-foundations/assessment"
    selection: ObjectIdentity
    stage: str
    disposition: str
    quantities: tuple[QuantityResult, ...]
    assigned_count: int
    assessed_count: int
    independent_parent_ids: tuple[str, ...]
    source_records: tuple[ObjectIdentity, ...]
    unresolved: tuple[str, ...]
    interpretation: str = "CONDITIONAL_SUPPORT_ENCLOSURES_NOT_NEW_CONFIDENCE_OR_BIOLOGICAL_QUALIFICATION"
    new_native_calls: int = 0

    def __post_init__(self):
        pin(self.selection)
        if self.stage not in STAGES or self.disposition not in ("SUPPORTED", "CONTRADICTED", "UNRESOLVED"):
            raise ValueError("invalid selected stage or scientific disposition")
        census(self.quantities, QuantityResult, "quantity_id")
        if not 0 <= self.assessed_count <= self.assigned_count or self.new_native_calls != 0:
            raise ValueError("molecular readout loses assignment counts or invents native acquisition")
        require_sorted_unique_strings(self.independent_parent_ids, field_name="independent_parent_ids", allow_empty=False)
        require_sorted_unique_strings(self.unresolved, field_name="unresolved")
        if self.interpretation != "CONDITIONAL_SUPPORT_ENCLOSURES_NOT_NEW_CONFIDENCE_OR_BIOLOGICAL_QUALIFICATION":
            raise ValueError("molecular assessment cannot promote supplied evidence")

    @property
    def identity(self):
        return ObjectIdentity.from_record("assessment." + self.selection.object_fingerprint, self)
