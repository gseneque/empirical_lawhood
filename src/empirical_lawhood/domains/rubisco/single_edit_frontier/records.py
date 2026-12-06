# SPDX-License-Identifier: MPL-2.0
"""Typed operands for the finite, exposed single-edit experiment."""

from dataclasses import dataclass
from decimal import Decimal
from typing import ClassVar

from empirical_lawhood.domains.rubisco.rubisco_foundations.records import Bounds
from empirical_lawhood.domains.rubisco.rubisco_portfolio_inquiry.science import PortfolioSupply
from empirical_lawhood.science.identity.provenance import ObjectIdentity
from empirical_lawhood.science.inquiry.scientific_contributions import ContributionManifest
from empirical_lawhood.science.records.serialization import CanonicalRecord

NS = "rubisco-single-edit-frontier"
PREFIX = "empirical-lawhood/" + NS + "/"
ALPHABET = "ACDEFGHIKLMNPQRSTVWY"
UNIT = "unit.exposed-portfolio"
PHASES = ("assess", "census", "oxygen")


@dataclass(frozen=True, slots=True)
class FrontierConfig(CanonicalRecord):
    SCHEMA: ClassVar[str] = PREFIX + "config"
    phase: str
    supply: ObjectIdentity
    parent_manifest: ObjectIdentity
    target_parent: str = "gp.wt"
    near_ratio: Decimal = Decimal("1.02")
    simultaneous_coverage: Decimal = Decimal("0.95")

    def __post_init__(self):
        if (self.phase not in PHASES or self.target_parent != "gp.wt"
                or self.supply.object_schema != PortfolioSupply.SCHEMA
                or self.parent_manifest.object_schema != ContributionManifest.SCHEMA
                or self.near_ratio != Decimal("1.02") or self.simultaneous_coverage != Decimal("0.95")):
            raise ValueError("The frozen target, source, comparison or optimality criterion changed")

    @property
    def node_id(self):
        return NS + "." + self.phase


@dataclass(frozen=True, slots=True)
class PanelMember(CanonicalRecord):
    SCHEMA: ClassVar[str] = PREFIX + "panel-member"
    candidate: str
    parent: str
    background: str
    edits: tuple[str, ...]
    turnover_per_second: Decimal | None
    specificity: Decimal | None
    target_sequence_edit: str | None
    source: str
    turnover_token: str
    specificity_token: str
    biological_admission: str


@dataclass(frozen=True, slots=True)
class EditCensus(CanonicalRecord):
    SCHEMA: ClassVar[str] = PREFIX + "census"
    supply: ObjectIdentity
    lsu: str
    ssu_met1: str
    ssu_val1: str
    edits: tuple[str, ...]
    members: tuple[PanelMember, ...]
    catalogue_ids: tuple[str, ...]
    parent_kcat: Decimal
    parent_kc_um: Decimal
    parent_specificity: Decimal


@dataclass(frozen=True, slots=True)
class KineticCase(CanonicalRecord):
    SCHEMA: ClassVar[str] = PREFIX + "kinetic-case"
    material: str
    kcat_c: str
    kc: str
    ko: str
    specificity: str
    carbon_flux: tuple[str, ...]
    oxygen_only_flux: str
    recovered_specificity: str
    independent_checks: int


@dataclass(frozen=True, slots=True)
class OxygenChallenge(CanonicalRecord):
    SCHEMA: ClassVar[str] = PREFIX + "oxygen-challenge"
    supply: ObjectIdentity
    cases: tuple[KineticCase, ...]
    oxygen_um: Decimal
    carbon_um: tuple[Decimal, ...]


@dataclass(frozen=True, slots=True)
class PanelRanking(CanonicalRecord):
    SCHEMA: ClassVar[str] = PREFIX + "panel-ranking"
    background: str
    immediate_parent: str
    eligible_singles: tuple[str, ...]
    missing_endpoints: tuple[str, ...]
    joint_point_gains: tuple[str, ...]
    pareto_point: tuple[str, ...]
    common_point_maximum: tuple[str, ...]
    maximum_turnover: tuple[str, ...]
    maximum_specificity: tuple[str, ...]
    within_factor_of_both: tuple[str, ...]


@dataclass(frozen=True, slots=True)
class TransferBoundary(CanonicalRecord):
    SCHEMA: ClassVar[str] = PREFIX + "transfer-boundary"
    donor_edit: str
    donor_parent: str
    donor_mutant: str
    target_edit: str
    turnover_ratio: str
    specificity_ratio: str
    turnover_transport_threshold: str
    specificity_transport_threshold: str


@dataclass(frozen=True, slots=True)
class PhysicalCandidates(CanonicalRecord):
    SCHEMA: ClassVar[str] = PREFIX + "physical-candidates"
    certified_joint_maxima: tuple[str, ...]
    certified_near_both: tuple[str, ...]
    excluded_joint_maxima: tuple[str, ...]
    remaining_joint_candidates: int
    target_turnover_support: Bounds
    target_specificity_support: Bounds
    target_rival_turnover: Bounds
    target_rival_specificity: Bounds


@dataclass(frozen=True, slots=True)
class FrontierAssessment(CanonicalRecord):
    SCHEMA: ClassVar[str] = PREFIX + "assessment"
    config: FrontierConfig
    census: ObjectIdentity
    oxygen: ObjectIdentity
    lsu_edits: int
    ssu_edits: int
    processing_view_assignments: int
    target_member_ids: tuple[str, ...]
    target_mutants_with_both_reported_endpoints: tuple[str, ...]
    unresolved_edits: int
    qualified_target_pairs: int
    upper_rival_turnover_advantage: Decimal | None
    upper_rival_specificity_advantage: Decimal | None
    target_decision: str
    computed_panels: tuple[PanelRanking, ...]
    marker_turnover_ratio: str
    opposite_specificity_ratios: tuple[str, str]
    oxygen_flux_ratio_threshold: str
    independent_equation_checks: int
    catalogue_rows: tuple[str, ...]
    donor_boundary: TransferBoundary
    physical: PhysicalCandidates
    new_biological_preparations: int = 0

    @property
    def identity(self):
        return ObjectIdentity.from_record(NS + ".assessed", self)
