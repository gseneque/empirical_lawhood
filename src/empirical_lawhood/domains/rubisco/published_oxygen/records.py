# SPDX-License-Identifier: MPL-2.0
"""Source-selected observations, independent gas calculations and within-assay contrasts."""
from dataclasses import dataclass
from decimal import Decimal
from typing import ClassVar

from empirical_lawhood.science.identity.provenance import ObjectIdentity
from empirical_lawhood.science.records.serialization import CanonicalRecord, validate_sha256

NS = "rubisco-published-oxygen"
P = "empirical-lawhood/" + NS + "/"
UNIT = "unit.published-assay-panel"
PHASES = ("assess", "forward", "observe")


@dataclass(frozen=True, slots=True)
class Source(CanonicalRecord):
    SCHEMA: ClassVar[str] = P + "source"
    filename: str
    sha256: str
    locator: str

    def __post_init__(self):
        validate_sha256(self.sha256)
        if not self.locator or not self.filename:
            raise ValueError("Each observation needs an exact source and locator")


@dataclass(frozen=True, slots=True)
class Sample(CanonicalRecord):
    SCHEMA: ClassVar[str] = P + "sample"
    sample_id: str
    label: str
    study: str
    units: str
    turnover: Decimal | None
    specificity: Decimal | None
    kc: Decimal | None
    ko: Decimal | None
    oxygen_turnover: Decimal | None
    oxygen_origin: str
    conditions: str
    replication: str
    source: Source


@dataclass(frozen=True, slots=True)
class Pair(CanonicalRecord):
    SCHEMA: ClassVar[str] = P + "pair"
    parent: str
    changed: str
    change: str


@dataclass(frozen=True, slots=True)
class FiniteAssay(CanonicalRecord):
    SCHEMA: ClassVar[str] = P + "finite-assay"
    enzyme: str
    condition: str
    carbon_um: Decimal
    oxygen_um: Decimal
    carbon_rate: Decimal
    oxygen_rate: Decimal
    product_specificity: Decimal
    source: Source


@dataclass(frozen=True, slots=True)
class RateDifference(CanonicalRecord):
    SCHEMA: ClassVar[str] = P + "rate-difference"
    channel: str
    contrast: str
    estimate: Decimal
    lower: Decimal
    upper: Decimal
    adjusted_p: Decimal
    source: Source


@dataclass(frozen=True, slots=True)
class AtomContact(CanonicalRecord):
    SCHEMA: ClassVar[str] = P + "deposited-contact"
    chain: str
    atoms: str
    distance_angstrom: Decimal
    source: Source


@dataclass(frozen=True, slots=True)
class IsotopeEffect(CanonicalRecord):
    SCHEMA: ClassVar[str] = P + "published-isotope-effect"
    measured: Decimal
    kinetic_model: Decimal
    equilibrium: Decimal
    source: Source


@dataclass(frozen=True, slots=True)
class CrystalState(CanonicalRecord):
    SCHEMA: ClassVar[str] = P + "crystal-state"
    pdb: str
    chains: tuple[str, ...]
    aa222: str
    aa290: str
    source: Source


@dataclass(frozen=True, slots=True)
class SourcePanel(CanonicalRecord):
    SCHEMA: ClassVar[str] = P + "source-panel"
    panel_id: str
    samples: tuple[Sample, ...]
    pairs: tuple[Pair, ...]
    finite_assays: tuple[FiniteAssay, ...] = ()
    rate_differences: tuple[RateDifference, ...] = ()
    deposited_contacts: tuple[AtomContact, ...] = ()
    oxygen_isotope: IsotopeEffect | None = None
    crystal_states: tuple[CrystalState, ...] = ()

    def __post_init__(self):
        ids = {s.sample_id for s in self.samples}
        if not ids or len(ids) != len(self.samples):
            raise ValueError("The sampled rows need distinct identities")
        for p in self.pairs:
            if p.parent == p.changed or {p.parent, p.changed} - ids:
                raise ValueError("Pair endpoints must be separate roster members")


@dataclass(frozen=True, slots=True)
class Config(CanonicalRecord):
    SCHEMA: ClassVar[str] = P + "config"
    phase: str
    historical: ObjectIdentity
    observations: ObjectIdentity

    @property
    def node_id(self):
        return NS + "." + self.phase


@dataclass(frozen=True, slots=True)
class GasResult(CanonicalRecord):
    SCHEMA: ClassVar[str] = P + "gas-result"
    sample_id: str
    oxygen_origin: str
    oxygen_only_at_200: Decimal | None
    carbon_at_10_200: Decimal | None
    oxygen_at_10_200: Decimal | None
    specificity_from_rates: Decimal | None
    largest_absolute_equation_residual: Decimal | None


@dataclass(frozen=True, slots=True)
class Forecast(CanonicalRecord):
    SCHEMA: ClassVar[str] = P + "forecast"
    source: ObjectIdentity
    gas_results: tuple[GasResult, ...]
    specificity_retentions: tuple[tuple[str, Decimal], ...]
    rr_wt_carbon_150_zero_oxygen: Decimal
    rr_wt_product_specificity: Decimal
    rr_wt_carbon_initial_slope_at_200: Decimal


@dataclass(frozen=True, slots=True)
class Contrast(CanonicalRecord):
    SCHEMA: ClassVar[str] = P + "contrast"
    pair: Pair
    rate_units: str
    rate_ratio: Decimal | None
    specificity_ratio: Decimal | None
    joint_direction: str


@dataclass(frozen=True, slots=True)
class Observations(CanonicalRecord):
    SCHEMA: ClassVar[str] = P + "observations"
    source: ObjectIdentity
    contrasts: tuple[Contrast, ...]
    gas_results: tuple[GasResult, ...]
    observed_specificities: tuple[tuple[str, Decimal], ...]
    finite_assays: tuple[FiniteAssay, ...]
    rate_differences: tuple[RateDifference, ...]
    deposited_contacts: tuple[AtomContact, ...]
    oxygen_isotope: IsotopeEffect | None
    crystal_states: tuple[CrystalState, ...]


@dataclass(frozen=True, slots=True)
class Score(CanonicalRecord):
    SCHEMA: ClassVar[str] = P + "score"
    edit: str
    predicted_fraction: Decimal
    observed_fraction: Decimal
    abs_log_error: Decimal
    carry_parent_abs_log_error: Decimal


@dataclass(frozen=True, slots=True)
class Assessment(CanonicalRecord):
    SCHEMA: ClassVar[str] = P + "assessment"
    config: Config
    forward: ObjectIdentity
    observe: ObjectIdentity
    scores: tuple[Score, ...]
    mean_abs_log_error: Decimal
    carry_parent_mean_abs_log_error: Decimal
    direction_matches: int
    classifications: tuple[tuple[str, int], ...]
    equation_checks_max_residual: Decimal
    rr_wt_absolute_test: tuple[tuple[str, Decimal, Decimal, Decimal], ...]
    plantago_reported_rate_contrasts: tuple[tuple[str, int], ...]
    cross_preparation_slope_with_measured_oxygen: Decimal
