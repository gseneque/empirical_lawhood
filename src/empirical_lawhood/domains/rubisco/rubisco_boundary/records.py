# SPDX-License-Identifier: MPL-2.0
"""Canonical source bytes, causal input separation and complete assay census."""
from dataclasses import dataclass
from hashlib import sha256
import json
from typing import ClassVar
from empirical_lawhood.science.identity.provenance import ObjectIdentity
from empirical_lawhood.science.records.serialization import CanonicalRecord, require_sorted_unique_ids, require_sorted_unique_strings, validate_stable_id

NAMESPACE = "rubisco-boundary"
PREFIX = "empirical-lawhood/" + NAMESPACE
PROTOCOL_ID = NAMESPACE + ".development"
MAX_BYTES = 64 * 1024**2


def encoded(value):
    return json.dumps(value, sort_keys=True, separators=(",", ":"), allow_nan=False)


def decoded(value):
    parsed = json.loads(value)
    if encoded(parsed) != value:
        raise ValueError("boundary payload must use canonical finite numerical JSON")
    return parsed


def identity(record):
    return ObjectIdentity.from_record(record.record_id, record)


@dataclass(frozen=True, slots=True)
class BoundaryScope(CanonicalRecord):
    SCHEMA: ClassVar[str] = PREFIX + "/scope"
    population_id: str
    source_id: str
    receiver_id: str
    clock_id: str
    units: str = "mol/m3;mol/m3/s;s"
    condition: str = "purified-assay"
    host_json: str = "{}"

    def __post_init__(self):
        for x in (self.population_id, self.source_id, self.receiver_id, self.clock_id): validate_stable_id(x)
        if self.units != "mol/m3;mol/m3/s;s" or self.condition not in ("purified-assay", "named-cellular-boundary"):
            raise ValueError("boundary scope requires actual concentration, flux and second units")
        host = decoded(self.host_json)
        if self.condition == "named-cellular-boundary":
            required = {"host", "trophic_light_conditions", "processing", "assembly", "localisation", "active_abundance", "carbon_gain_receiver", "compartment_evidence"}
            if set(host) != required or any(not isinstance(v, str) or not v.strip() for v in host.values()):
                raise ValueError("cellular use requires the complete selected host and compartment evidence")
        elif host:
            raise ValueError("purified assay cannot silently inherit a cellular model")


@dataclass(frozen=True, slots=True)
class BoundaryObservation(CanonicalRecord):
    SCHEMA: ClassVar[str] = PREFIX + "/observation"
    unit_id: str
    prefix_json: str
    outcome_json: str

    def __post_init__(self):
        validate_stable_id(self.unit_id)
        decoded(self.prefix_json)
        decoded(self.outcome_json)


@dataclass(frozen=True, slots=True)
class BoundaryEvidence(CanonicalRecord):
    SCHEMA: ClassVar[str] = PREFIX + "/evidence"
    record_id: str
    scope: BoundaryScope
    independent_unit_ids: tuple[str, ...]
    observations: tuple[BoundaryObservation, ...]
    context_json: str
    original_source_json: str
    original_source_sha256: str
    evidence_scope: str = "SUPPLIED_EVIDENCE_ANALYSIS"

    def __post_init__(self):
        validate_stable_id(self.record_id)
        self.scope.__post_init__()
        require_sorted_unique_strings(self.independent_unit_ids, field_name="independent_unit_ids", allow_empty=False)
        require_sorted_unique_ids(self.observations, attribute="unit_id", field_name="observations")
        if tuple(r.unit_id for r in self.observations) != self.independent_unit_ids or self.evidence_scope != "SUPPLIED_EVIDENCE_ANALYSIS":
            raise ValueError("boundary evidence changes its complete assigned census or evidence ceiling")
        if sha256(self.original_source_json.encode()).hexdigest() != self.original_source_sha256:
            raise ValueError("original source bytes changed")
        source = json.loads(self.original_source_json)
        if encoded(source["model"]) != self.context_json or source["scope"] != {k: getattr(self.scope, k) for k in ("population_id", "source_id", "receiver_id", "clock_id", "units", "condition", "host_json")}:
            raise ValueError("boundary evidence substitutes original scope or model")
        expected = tuple((r["unit_id"], encoded(r["prefix"]), encoded(r["outcome"])) for r in sorted(source["units"], key=lambda r:r["unit_id"]))
        if expected != tuple((r.unit_id, r.prefix_json, r.outcome_json) for r in self.observations):
            raise ValueError("boundary evidence substitutes original numerical inputs")
        decoded(self.context_json)
        for r in self.observations:r.__post_init__()

    @property
    def identity(self): return identity(self)


@dataclass(frozen=True, slots=True)
class BoundaryPredictor(CanonicalRecord):
    SCHEMA: ClassVar[str] = PREFIX + "/predictor"
    unit_id: str
    prefix_json: str
    context_json: str
    def __post_init__(self):
        validate_stable_id(self.unit_id)
        decoded(self.prefix_json)
        decoded(self.context_json)


@dataclass(frozen=True, slots=True)
class BoundaryOutcome(CanonicalRecord):
    SCHEMA: ClassVar[str] = PREFIX + "/outcome"
    unit_id: str
    outcome_json: str
    def __post_init__(self):
        validate_stable_id(self.unit_id)
        decoded(self.outcome_json)


def _table(record, kind):
    validate_stable_id(record.record_id)
    record.scope.__post_init__()
    if (record.evidence.object_schema, record.evidence.object_version) != (BoundaryEvidence.SCHEMA, BoundaryEvidence.VERSION):
        raise ValueError("boundary table changes original evidence revision")
    require_sorted_unique_ids(record.rows, attribute="unit_id", field_name="rows")
    for r in record.rows:
        if type(r) is not kind:raise TypeError("wrong boundary row role")
        r.__post_init__()


@dataclass(frozen=True, slots=True)
class BoundaryPredictors(CanonicalRecord):
    SCHEMA: ClassVar[str] = PREFIX + "/predictors"
    record_id: str
    scope: BoundaryScope
    evidence: ObjectIdentity
    rows: tuple[BoundaryPredictor, ...]
    def __post_init__(self):_table(self, BoundaryPredictor)
    @property
    def identity(self):return identity(self)


@dataclass(frozen=True, slots=True)
class BoundaryOutcomes(CanonicalRecord):
    SCHEMA: ClassVar[str] = PREFIX + "/outcomes"
    record_id: str
    scope: BoundaryScope
    evidence: ObjectIdentity
    rows: tuple[BoundaryOutcome, ...]
    def __post_init__(self):_table(self, BoundaryOutcome)
    @property
    def identity(self):return identity(self)


@dataclass(frozen=True, slots=True)
class BoundarySpecification(CanonicalRecord):
    SCHEMA: ClassVar[str] = PREFIX + "/specification"
    specification_id: str
    evidence: ObjectIdentity
    scope: BoundaryScope
    independent_unit_ids: tuple[str, ...]
    tolerances_json: str
    calculation: str = "causal-delivery-and-local-exposure"
    def __post_init__(self):
        validate_stable_id(self.specification_id)
        self.scope.__post_init__()
        require_sorted_unique_strings(self.independent_unit_ids, field_name="independent_unit_ids", allow_empty=False)
        if self.evidence.object_schema != BoundaryEvidence.SCHEMA or self.calculation != "causal-delivery-and-local-exposure":
            raise ValueError("boundary specification changes evidence or supported model")
        decoded(self.tolerances_json)
    @property
    def identity(self):return ObjectIdentity.from_record(self.specification_id, self)


@dataclass(frozen=True, slots=True)
class BoundaryOperationConfig(CanonicalRecord):
    SCHEMA: ClassVar[str] = PREFIX + "/operation-config"
    config_id: str
    phase: str
    specification: ObjectIdentity
    scope: BoundaryScope
    independent_unit_ids: tuple[str, ...]
    predictors: ObjectIdentity
    outcomes: ObjectIdentity | None
    tolerances_json: str | None
    def __post_init__(self):
        validate_stable_id(self.config_id)
        self.scope.__post_init__()
        if self.phase not in ("predict", "assess") or not self.config_id.endswith("."+self.phase):raise ValueError("invalid boundary phase")
        if self.phase == "predict" and (self.outcomes is not None or self.tolerances_json is not None):raise ValueError("prediction must not receive held-out outcomes or assessment tolerances")
        if self.phase == "assess":
            if self.outcomes is None or self.outcomes.object_schema != BoundaryOutcomes.SCHEMA:raise ValueError("assessment needs its original outcomes")
            decoded(self.tolerances_json)
    @property
    def node_id(self):return self.config_id.removeprefix("config.")


@dataclass(frozen=True, slots=True)
class BoundaryPrediction(CanonicalRecord):
    SCHEMA: ClassVar[str] = PREFIX + "/prediction"
    unit_id: str
    prediction_json: str
    def __post_init__(self):
        validate_stable_id(self.unit_id)
        decoded(self.prediction_json)


def _product(record, kind, phase):
    record.config.__post_init__()
    if record.config.phase != phase or record.record_id != record.config.node_id + ".product":raise ValueError("boundary product changes its original producing operation")
    if tuple(r.unit_id for r in record.rows) != record.config.independent_unit_ids:raise ValueError("boundary product loses assigned units")
    for r in record.rows:
        if type(r) is not kind:raise TypeError("boundary product changes its row role")
        r.__post_init__()


@dataclass(frozen=True, slots=True)
class BoundaryForecast(CanonicalRecord):
    SCHEMA: ClassVar[str] = PREFIX + "/forecast"
    record_id: str
    config: BoundaryOperationConfig
    rows: tuple[BoundaryPrediction, ...]
    def __post_init__(self):_product(self, BoundaryPrediction, "predict")
    @property
    def identity(self):return identity(self)


@dataclass(frozen=True, slots=True)
class BoundaryFinding(CanonicalRecord):
    SCHEMA: ClassVar[str] = PREFIX + "/finding"
    unit_id: str
    finding_json: str
    disposition: str
    reason_codes: tuple[str, ...]
    def __post_init__(self):
        validate_stable_id(self.unit_id)
        decoded(self.finding_json)
        if self.disposition not in ("SATISFIED", "FALSIFIED", "UNEVALUABLE"):raise ValueError("invalid boundary disposition")


@dataclass(frozen=True, slots=True)
class BoundaryAssessment(CanonicalRecord):
    SCHEMA: ClassVar[str] = PREFIX + "/assessment"
    record_id: str
    config: BoundaryOperationConfig
    forecast: ObjectIdentity
    rows: tuple[BoundaryFinding, ...]
    def __post_init__(self):_product(self, BoundaryFinding, "assess")
    @property
    def identity(self):return identity(self)
