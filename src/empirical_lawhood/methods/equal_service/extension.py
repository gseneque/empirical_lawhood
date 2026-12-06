# SPDX-License-Identifier: MPL-2.0
"""Compare two sealed acquisition policies at the same delivered service.

Cost observations are original measured, disjoint work. Shared acquisition is
paid once in the actual account and charged to each standalone requesting
policy. Unknown costs and unfinished services never acquire a zero value.
"""
from __future__ import annotations

from dataclasses import dataclass
from decimal import Decimal, localcontext
from typing import ClassVar

from empirical_lawhood.science import CanonicalRecord, ResourceBudget
from empirical_lawhood.science.identity.provenance import ObjectIdentity
from empirical_lawhood.science.records.serialization import (
    require_sorted_unique_ids, require_sorted_unique_strings, validate_stable_id,
)
from empirical_lawhood.methods import Calculation, RecordOutput
from empirical_lawhood.execution.extensions import ExtensionDeclaration
from empirical_lawhood.execution.recursive_provider import RecursiveScientificHooks
from empirical_lawhood.execution.experiment_preparation import ExperimentInputConfigurationDeclaration, ExperimentProtocolDeclaration
from . import protocol
from .discovery import environments, workflows, installations

PREFIX = "empirical-lawhood/equal-service/"
METRICS = ("BILLED_USD", "CPU_SECONDS", "GPU_DEVICE_SECONDS", "HUMAN_SECONDS",
           "RETAINED_BYTES", "TRANSFER_BYTES")


def number(value, *, positive=False):
    if type(value) is not Decimal or not value.is_finite() or value < 0:
        raise ValueError("cost and service values require finite nonnegative Decimal values")
    if positive and value == 0:
        raise ValueError("this bound must be positive")
    if len(value.as_tuple().digits) > 64 or abs(value.as_tuple().exponent) > 64:
        raise ValueError("decimal exceeds the exact supported representation")


def ids(values, name, *, empty=False):
    if type(values) is not tuple:
        raise TypeError(name + " requires an immutable tuple")
    require_sorted_unique_strings(values, field_name=name, allow_empty=empty)
    for value in values:
        validate_stable_id(value)


@dataclass(frozen=True, slots=True)
class Service(CanonicalRecord):
    SCHEMA: ClassVar[str] = PREFIX + "service"
    service_id: str
    receiver_id: str
    material_views: tuple[str, ...]
    permitted_evidence: tuple[str, ...]
    endpoint_names: tuple[str, ...]
    maximum_half_widths: tuple[Decimal, ...]
    coverage: Decimal
    assigned_service_fraction: Decimal
    stopping_rule: str
    purpose: str

    def __post_init__(self):
        for value in (self.service_id, self.receiver_id, self.stopping_rule):
            validate_stable_id(value)
        for key in ("material_views", "permitted_evidence", "endpoint_names"):
            ids(getattr(self, key), key)
        if len(self.maximum_half_widths) != len(self.endpoint_names):
            raise ValueError("service precision must cover the complete endpoint census")
        for value in (*self.maximum_half_widths, self.coverage, self.assigned_service_fraction):
            number(value, positive=True)
        if self.coverage >= 1 or self.assigned_service_fraction > 1:
            raise ValueError("service coverage/fraction lie outside their probability ranges")
        if self.purpose not in ("BINARY_DECISION", "QUANTITATIVE_FORECAST"):
            raise ValueError("service must distinguish decision from quantitative delivery")


@dataclass(frozen=True, slots=True)
class MeasuredCost(CanonicalRecord):
    SCHEMA: ClassVar[str] = PREFIX + "measured-cost"
    metric: str
    value: Decimal | None

    def __post_init__(self):
        if self.metric not in METRICS:
            raise ValueError("metric is not additive disjoint work; elapsed and peak cost stay separate")
        if self.value is not None:
            number(self.value)


@dataclass(frozen=True, slots=True)
class Acquisition(CanonicalRecord):
    SCHEMA: ClassVar[str] = PREFIX + "acquisition"
    acquisition_id: str
    result_id: str
    available_index: int
    source: ObjectIdentity
    costs: tuple[MeasuredCost, ...]
    outcome: str

    def __post_init__(self):
        for value in (self.acquisition_id, self.result_id):
            validate_stable_id(value)
        if type(self.source) is not ObjectIdentity:
            raise TypeError("acquisition needs its original measured cost source")
        if type(self.available_index) is not int or self.available_index < 0:
            raise ValueError("availability needs an exact declared event index")
        require_sorted_unique_ids(self.costs, attribute="metric", field_name="costs")
        if tuple(x.metric for x in self.costs) != METRICS:
            raise ValueError("every metric must be present, including unknown observations")
        for cost in self.costs:
            cost.__post_init__()
        if self.outcome not in ("RETURNED", "FAILED", "CENSORED", "UNAVAILABLE"):
            raise ValueError("acquisition outcome must retain failures and nonreturns")


@dataclass(frozen=True, slots=True)
class PolicyRequest(CanonicalRecord):
    SCHEMA: ClassVar[str] = PREFIX + "policy-request"
    request_id: str
    case_id: str
    policy_id: str
    issue_index: int
    available_result_ids: tuple[str, ...]
    acquisition_ids: tuple[str, ...]
    omitted_unit_ids: tuple[str, ...]
    omission_audit_probability: Decimal | None
    commitment: ObjectIdentity

    def __post_init__(self):
        for value in (self.request_id, self.case_id, self.policy_id):
            validate_stable_id(value)
        if type(self.issue_index) is not int or self.issue_index < 0:
            raise ValueError("policy issue needs its exact event index")
        for name in ("available_result_ids", "acquisition_ids", "omitted_unit_ids"):
            ids(getattr(self, name), name, empty=True)
        if type(self.commitment) is not ObjectIdentity:
            raise TypeError("request needs the retained pre-reveal commitment")
        p = self.omission_audit_probability
        if self.omitted_unit_ids:
            number(p, positive=True)
            if p > 1:
                raise ValueError("omission audit probability exceeds one")
        elif p is not None:
            raise ValueError("audit probability needs its selected omissions")


@dataclass(frozen=True, slots=True)
class Delivery(CanonicalRecord):
    SCHEMA: ClassVar[str] = PREFIX + "delivery"
    policy_id: str
    assessment: ObjectIdentity
    admitted: bool
    half_widths: tuple[Decimal | None, ...]
    assigned_fraction: Decimal
    coverage: Decimal
    disposition: str
    elapsed_seconds: Decimal | None = None
    idle_seconds: Decimal | None = None
    overhead: Acquisition | None = None
    reused_acquisition_ids: tuple[str, ...] = ()

    def __post_init__(self):
        validate_stable_id(self.policy_id)
        ids(self.reused_acquisition_ids, "policy reused acquisitions", empty=True)
        if type(self.assessment) is not ObjectIdentity or type(self.admitted) is not bool:
            raise TypeError("delivery needs its retained scientific assessment and admission")
        for value in (*self.half_widths, self.elapsed_seconds, self.idle_seconds):
            if value is not None:
                number(value)
        for value in (self.assigned_fraction, self.coverage):
            number(value)
            if value > 1:
                raise ValueError("delivery fractions exceed one")
        if self.disposition not in ("DELIVERED", "CAPPED", "FAILED", "UNRESOLVED"):
            raise ValueError("uncompleted service needs its actual disposition")
        if self.overhead is not None:
            if type(self.overhead) is not Acquisition:
                raise TypeError("overhead requires an original measured account")
            self.overhead.__post_init__()
        if self.elapsed_seconds is not None and self.idle_seconds is not None and self.idle_seconds > self.elapsed_seconds:
            raise ValueError("idle wall time exceeds whole elapsed time")


@dataclass(frozen=True, slots=True)
class PairedCase(CanonicalRecord):
    SCHEMA: ClassVar[str] = PREFIX + "paired-case"
    case_id: str
    independent_root_id: str
    use_index: int
    selected_at_index: int
    service: Service
    deliveries: tuple[Delivery, ...]

    def __post_init__(self):
        validate_stable_id(self.case_id)
        validate_stable_id(self.independent_root_id)
        if type(self.use_index) is not int or self.use_index < 1 or type(self.selected_at_index) is not int or self.selected_at_index < 0:
            raise ValueError("case requires a prospective use number and selection event")
        if type(self.service) is not Service:
            raise TypeError("case needs its exact common service")
        self.service.__post_init__()
        require_sorted_unique_ids(self.deliveries, attribute="policy_id", field_name="deliveries")
        for delivery in self.deliveries:
            delivery.__post_init__()
            if len(delivery.half_widths) != len(self.service.endpoint_names):
                raise ValueError("delivery changes the endpoint census")
        if self.use_index == 1 and any(d.reused_acquisition_ids for d in self.deliveries):
            raise ValueError("first use cannot assert carry-over from a later use")


@dataclass(frozen=True, slots=True)
class MetricBound(CanonicalRecord):
    SCHEMA: ClassVar[str] = PREFIX + "metric-bound"
    metric: str
    maximum_policy_cost_per_root: Decimal | None

    def __post_init__(self):
        if self.metric not in METRICS:
            raise ValueError("unknown metric bound")
        if self.maximum_policy_cost_per_root is not None:
            number(self.maximum_policy_cost_per_root, positive=True)


@dataclass(frozen=True, slots=True)
class ComparisonConfig(CanonicalRecord):
    SCHEMA: ClassVar[str] = PREFIX + "comparison-config"
    comparison_id: str
    clock_id: str
    policy_ids: tuple[str, ...]
    baseline_result_ids: tuple[str, ...]
    cases: tuple[PairedCase, ...]
    acquisitions: tuple[Acquisition, ...]
    requests: tuple[PolicyRequest, ...]
    metric_bounds: tuple[MetricBound, ...]
    alpha: Decimal = Decimal("0.05")
    evidence_scope: str = "ORIGINAL_MEASURED_WORK"
    scope: str = "OBSERVED_EQUAL_SERVICE_NOT_UNOBSERVED_COUNTERFACTUAL_COST"

    def __post_init__(self):
        validate_stable_id(self.comparison_id)
        validate_stable_id(self.clock_id)
        ids(self.policy_ids, "policies")
        if len(self.policy_ids) != 2:
            raise ValueError("comparison needs exactly two ordered policies")
        ids(self.baseline_result_ids, "baseline results", empty=True)
        for rows, field, key in ((self.cases, "cases", "case_id"), (self.acquisitions, "acquisitions", "acquisition_id"),
                                 (self.requests, "requests", "request_id"), (self.metric_bounds, "metric bounds", "metric")):
            if type(rows) is not tuple or len(rows) > 16384:
                raise ValueError(field + " needs a bounded immutable census")
            require_sorted_unique_ids(rows, attribute=key, field_name=field)
            for row in rows:
                row.__post_init__()
        if not self.cases or tuple(x.metric for x in self.metric_bounds) != METRICS:
            raise ValueError("comparison requires cases and all metric bounds, including unknown bounds")
        if self.evidence_scope not in ("ORIGINAL_MEASURED_WORK", "EXPOSED_TEST_FIXTURE"):
            raise ValueError("comparison needs its actual evidence scope")
        number(self.alpha, positive=True)
        if self.alpha >= 1 or self.scope != "OBSERVED_EQUAL_SERVICE_NOT_UNOBSERVED_COUNTERFACTUAL_COST":
            raise ValueError("invalid comparison coverage or scope")
        if any(tuple(d.policy_id for d in c.deliveries) != self.policy_ids for c in self.cases):
            raise ValueError("every case must retain both assigned policies")
        if len({a.result_id for a in self.acquisitions}) != len(self.acquisitions):
            raise ValueError("one result cannot be renamed into repeated physical acquisition")
        if len({a.source.object_fingerprint for a in self.acquisitions}) != len(self.acquisitions):
            raise ValueError("one actual cost source cannot be charged as different acquisitions")
        costs = (*self.acquisitions, *(d.overhead for c in self.cases for d in c.deliveries if d.overhead is not None))
        if len({a.source.object_fingerprint for a in costs}) != len(costs):
            raise ValueError("acquisition and overhead accounts must describe disjoint measured work")
        if set(self.baseline_result_ids) & {a.result_id for a in self.acquisitions}:
            raise ValueError("new acquisition cannot also be declared free baseline evidence")


@dataclass(frozen=True, slots=True)
class MetricComparison(CanonicalRecord):
    SCHEMA: ClassVar[str] = PREFIX + "metric-comparison"
    metric: str
    use_index: int
    assigned_cases: int
    matched_cases: int
    independent_roots: int
    policy_costs: tuple[Decimal | None, ...]
    actual_cost: Decimal | None
    mean_second_minus_first: Decimal | None
    interval: tuple[Decimal, Decimal] | None
    percent_of_second: Decimal | None
    disposition: str


@dataclass(frozen=True, slots=True)
class ComparisonResult(CanonicalRecord):
    SCHEMA: ClassVar[str] = PREFIX + "comparison-result"
    configuration: ObjectIdentity
    policy_ids: tuple[str, ...]
    metrics: tuple[MetricComparison, ...]
    unmatched_case_ids: tuple[str, ...]
    charged_acquisition_ids: tuple[tuple[str, tuple[str, ...]], ...]
    repeated_use_observed: bool
    evidence_scope: str = "ORIGINAL_MEASURED_WORK"
    interval_method: str = "SIMULTANEOUS_BOUNDED_ROOT_HOEFFDING_OR_UNAVAILABLE"
    scope: str = "ACTUAL_OBSERVED_SERVICE_COSTS_NO_BIOLOGICAL_QUALIFICATION"


def _sum(values):
    values = tuple(values)
    if any(v is None for v in values):
        return None
    with localcontext() as ctx:
        ctx.prec = 256
        return sum(values, Decimal(0))


def _matched(case):
    s = case.service
    return all(d.admitted and d.disposition == "DELIVERED" and d.coverage >= s.coverage
               and d.assigned_fraction >= s.assigned_service_fraction
               and (s.purpose == "BINARY_DECISION" or all(
                   v is not None and v <= target for v, target in zip(d.half_widths, s.maximum_half_widths, strict=True)))
               for d in case.deliveries)


def _compare(config):
    config.__post_init__()
    cases = {c.case_id: c for c in config.cases}
    acquisitions = {a.acquisition_id: a for a in config.acquisitions}
    requested = {(c, p): set() for c in cases for p in config.policy_ids}
    visible = {p: set(config.baseline_result_ids) for p in config.policy_ids}
    seen_requests = set()
    first_charged_use = {}
    acquisition_roots = {}
    for req in sorted(config.requests, key=lambda r: (r.issue_index, r.request_id)):
        if req.case_id not in cases or req.policy_id not in visible:
            raise ValueError("request changes the selected case or policy")
        case = cases[req.case_id]
        if req.issue_index < case.selected_at_index:
            raise ValueError("case must be selected before its policy request")
        allowed = set(config.baseline_result_ids)
        for key in seen_requests:
            old = key
            if old.policy_id == req.policy_id:
                allowed.update(acquisitions[a].result_id for a in old.acquisition_ids
                               if acquisitions[a].available_index <= req.issue_index)
        if not set(req.available_result_ids) <= allowed:
            raise ValueError("policy saw a future, unrequested or other-policy-only result")
        for aid in req.acquisition_ids:
            if aid not in acquisitions:
                raise ValueError("requested acquisition lacks its actual outcome and cost")
            a = acquisitions[aid]
            if acquisition_roots.setdefault(aid, case.independent_root_id) != case.independent_root_id:
                raise ValueError("shared physical work couples cases; use their common dependence root")
            if a.available_index <= req.issue_index:
                raise ValueError("new request was not sealed before its result became available")
            if case.selected_at_index >= a.available_index:
                raise ValueError("later use was selected after its outcome")
            previous = first_charged_use.get((req.policy_id, aid))
            if previous is not None and previous != case.use_index:
                raise ValueError("later use must declare reuse instead of billing old work again")
            first_charged_use[(req.policy_id, aid)] = case.use_index
            requested[req.case_id, req.policy_id].add(aid)
        seen_requests.add(req)
    consumed = set().union(*requested.values())
    if consumed != set(acquisitions):
        raise ValueError("actual acquisition census contains unassigned work")
    for case in config.cases:
        for delivery in case.deliveries:
            for aid in delivery.reused_acquisition_ids:
                if aid not in acquisitions or acquisitions[aid].available_index > case.selected_at_index:
                    raise ValueError("reuse needs an existing result available before the new use")
                if first_charged_use.get((delivery.policy_id, aid), case.use_index) >= case.use_index:
                    raise ValueError("reuse must reference work acquired earlier by the same policy")
                if acquisition_roots[aid] != case.independent_root_id:
                    raise ValueError("reused physical work retains its original independent root")
    matched = {c.case_id for c in config.cases if _matched(c)}
    uses = (0, *sorted({c.use_index for c in config.cases}))
    alpha_each = config.alpha / Decimal(len(uses) * len(METRICS))
    results = []
    for use in uses:
        selected = tuple(c for c in config.cases if use == 0 or c.use_index == use)
        for bound in config.metric_bounds:
            costs = {aid: next(x.value for x in a.costs if x.metric == bound.metric)
                     for aid, a in acquisitions.items()}
            charged = [set().union(*(requested[c.case_id, p] for c in selected)) for p in config.policy_ids]
            def overhead(cases_, policy=None):
                return _sum(None if d.overhead is None else next(x.value for x in d.overhead.costs if x.metric == bound.metric)
                            for c in cases_ for d in c.deliveries if policy is None or d.policy_id == policy)
            policy_costs = tuple(_sum((_sum(costs[a] for a in ids_), overhead(selected, p)))
                                 for p, ids_ in zip(config.policy_ids, charged, strict=True))
            actual = _sum((_sum(costs[a] for a in set().union(*charged)), overhead(selected)))
            roots = sorted({c.independent_root_id for c in selected})
            deltas = []
            complete = all(c.case_id in matched for c in selected)
            if complete:
                for root in roots:
                    subset = tuple(c for c in selected if c.independent_root_id == root)
                    totals = tuple(_sum((_sum(costs[a] for a in set().union(*(requested[c.case_id, p] for c in subset))),
                                         overhead(subset, p))) for p in config.policy_ids)
                    if None in totals:
                        complete = False
                        break
                    if bound.maximum_policy_cost_per_root is not None and max(totals) > bound.maximum_policy_cost_per_root:
                        raise ValueError("observed cost exceeds the predeclared bounded-cost interval assumption")
                    deltas.append(totals[1] - totals[0])
            mean = None if not complete else _sum(deltas) / Decimal(len(roots))
            interval = None
            if mean is not None and bound.maximum_policy_cost_per_root is not None:
                radius = (bound.maximum_policy_cost_per_root * (Decimal(2) * (Decimal(2) / alpha_each).ln() / Decimal(len(roots))).sqrt()).next_plus()
                interval = ((mean - radius).next_minus(), (mean + radius).next_plus())
            percent = None
            if complete and policy_costs[1] is not None and policy_costs[1] > 0:
                percent = Decimal(100) * (policy_costs[1] - policy_costs[0]) / policy_costs[1]
            state = "UNMATCHED_OR_CENSORED" if not all(c.case_id in matched for c in selected) else "UNPRICED" if not complete else "DESCRIPTIVE_ONLY"
            if interval is not None:
                state = "POSITIVE_SAVING_BOUND" if interval[0] > 0 else "NEGATIVE_SAVING_BOUND" if interval[1] < 0 else "UNRESOLVED_SAVING"
            results.append(MetricComparison(bound.metric, use, len(selected), sum(c.case_id in matched for c in selected),
                len(roots), policy_costs, actual, mean, interval, percent, state))
    return ComparisonResult(ObjectIdentity.from_record(config.comparison_id, config), config.policy_ids,
        tuple(results), tuple(sorted(set(cases) - matched)),
        tuple((p, tuple(sorted(set().union(*(requested[c.case_id, p] for c in config.cases))))) for p in config.policy_ids),
        any(c.use_index > 1 and any(d.reused_acquisition_ids for d in c.deliveries) for c in config.cases), evidence_scope=config.evidence_scope)


def compare(config):
    with localcontext() as context:
        context.prec = 256
        return _compare(config)


def calculate(config, inputs):
    return {"result": compare(config)}


def operand_hashes(config):
    return (config.fingerprint(),)


COMPARISON = Calculation(capability_key="equal-service.compare", version="1.0.0",
    implementation_id="equal-service.measured-paired.v1", config_type=ComparisonConfig,
    inputs=(), outputs=(RecordOutput("result", ComparisonResult, 16 * 1024**2),), calculate=calculate,
    resources=ResourceBudget(1, 512 * 1024**2, 0, 120, 32 * 1024**2, 16 * 1024**2),
    applicability="Two causally issued policies, common service, measured disjoint acquisitions and actual reuse.",
    assumptions=("Declared event order and original scientific/cost assessments are truthful.",
                 "Distinct independent_root_id values are independent; repeated uses within a root are dependent.",
                 "Optional Hoeffding bounds require the declared deterministic per-root cost ceilings."),
    maximum_config_bytes=32 * 1024**2,
    scientific_hooks=RecursiveScientificHooks(scientific_unit_ids=protocol.units,
        scientific_operand_sha256s=operand_hashes, scientific_root_validator=protocol.root_validator))
EXTENSION = ExtensionDeclaration("equal-service", "1.0.0", (COMPARISON.operation,),
    protocols=(ExperimentProtocolDeclaration(protocol.PROTOCOL_ID, protocol.ComparisonSpecification, protocol.prepare,
        "equal-service-experiment", maximum_config_bytes=32 * 1024**2, input_record_types=(ComparisonConfig,),
        bind_inputs=protocol.bind_inputs, validate_instance=protocol.validate_instance,
        configuration_inputs=(ExperimentInputConfigurationDeclaration("equal-service-analysis", ComparisonConfig, 32 * 1024**2),)),),
    workflows=workflows, environments=environments, installations=installations)
