# SPDX-License-Identifier: MPL-2.0
"""An observed cost comparison on the existing investigation lifecycle."""
from dataclasses import dataclass
from typing import ClassVar

from empirical_lawhood.science import CanonicalRecord
from empirical_lawhood.science.identity.provenance import ObjectIdentity
from empirical_lawhood.science.records.serialization import validate_stable_id
from empirical_lawhood.science.evidence.evidence import ClaimSpec, EvidenceCeiling, OutcomeAccess, VisibilityCeiling
from empirical_lawhood.science.experiments.experimental_design import IndependentUnit, UnitAllocation, UnitRoleAssignment
from empirical_lawhood.science.identity.authority import AuthorityAction, AuthorityPolicy, SourceAccessClass
from empirical_lawhood.science.inquiry.recursive_requirements import DevelopmentStudySpec
from empirical_lawhood.science.models.worlds import WorldKind
from empirical_lawhood.science.records.status import LifecycleStatus
from empirical_lawhood.design.campaigns import CampaignLane, CampaignNode, CampaignNodeKind, CampaignSpec, DecisionRight
from empirical_lawhood.design.recursive_authoring import RecursiveOperationSpec, RecursiveStudyDraft
from empirical_lawhood.execution.experiment_preparation import DependencyKind, ExperimentCensus, ExperimentDependency, ExperimentPreparation, PreparedExperimentInputs

PROTOCOL_ID = "equal-service.observed"
MAX_BYTES = 32 * 1024**2
QUESTION = "What measured cost did two policies incur for the same delivered service and a later use?"


def analysis_identity(analysis):
    return ObjectIdentity.from_record(analysis.comparison_id, analysis)


def units(analysis):
    return tuple(sorted({c.independent_root_id for c in analysis.cases}))


@dataclass(frozen=True, slots=True)
class ComparisonSpecification(CanonicalRecord):
    SCHEMA: ClassVar[str] = "empirical-lawhood/equal-service/specification"
    specification_id: str
    analysis: ObjectIdentity
    independent_unit_ids: tuple[str, ...]
    question: str = QUESTION

    def __post_init__(self):
        from .extension import ComparisonConfig, ids
        validate_stable_id(self.specification_id)
        if type(self.analysis) is not ObjectIdentity or self.analysis.object_schema != ComparisonConfig.SCHEMA:
            raise TypeError("comparison specification needs its exact measured analysis")
        ids(self.independent_unit_ids, "independent roots")
        if self.question != QUESTION:
            raise ValueError("comparison question is owned by this protocol")

    @property
    def identity(self):
        return ObjectIdentity.from_record(self.specification_id, self)


def specification_for(analysis):
    return ComparisonSpecification("specification.equal-service." + analysis.fingerprint(), analysis_identity(analysis), units(analysis))


def allocation_for(analysis):
    root_ids = units(analysis)
    return UnitAllocation("allocation.equal-service." + analysis.fingerprint(), (analysis_identity(analysis),),
        tuple(IndependentUnit(x, analysis.comparison_id, "family.observed-cost", (), True) for x in root_ids),
        tuple(UnitRoleAssignment(x, "analytical-exposed") for x in root_ids))


def scientific_root(analysis):
    identity = analysis_identity(analysis)
    claim = ClaimSpec("claim." + analysis.comparison_id, "world.observed-policy-work", "population." + analysis.comparison_id,
        QUESTION, "Original paired work with repeated uses grouped within their actual independent roots.",
        "unit.independent-work-root", None, EvidenceCeiling.NON_PROMOTABLE,
        OutcomeAccess.DEVELOPMENT_VISIBLE, VisibilityCeiling.DEVELOPMENT_ONLY,
        "Measured service cost only. Original instrument and scientific-admission limitations remain.",
        ("assumption.original-cost-observations",))
    return DevelopmentStudySpec("study." + analysis.comparison_id, QUESTION, identity, "world.observed-policy-work",
        WorldKind.ANALYTIC_REFERENCE, units(analysis), (), (claim,), (identity,))


def draft_for(specification, analysis):
    from .extension import COMPARISON
    root = scientific_root(analysis)
    budget = COMPARISON.resources
    prefix = "equal-service." + analysis.fingerprint()
    policy = AuthorityPolicy("policy." + prefix, "owner.local-researcher", "operator.local-analysis", (PROTOCOL_ID,),
        frozenset((WorldKind.ANALYTIC_REFERENCE,)), frozenset((AuthorityAction.READ_ONLY_EXPLORATION,)),
        frozenset((SourceAccessClass.NONE,)), ("supplied-exposed-evidence",), frozenset(), budget, OutcomeAccess.DEVELOPMENT_VISIBLE)
    node = CampaignNode("design." + prefix, CampaignNodeKind.ANALYSIS_PROPOSAL, CampaignLane.EXPLORATORY,
        ObjectIdentity.from_record(root.study_id, root), (), LifecycleStatus.ACTIVE)
    campaign = CampaignSpec("campaign." + prefix, QUESTION, (root.system.object_id,), (root.world_id,),
        tuple(c.claim_id for c in root.claims), budget, ObjectIdentity.from_record(policy.policy_id, policy),
        (DecisionRight("decision." + prefix, AuthorityAction.READ_ONLY_EXPLORATION, policy.delegate_id, policy.policy_id, True),),
        (node,), (node.node_id,), (node.node_id,), (), LifecycleStatus.ACTIVE)
    operation = RecursiveOperationSpec.from_config(node_id="calculate." + prefix,
        selection=COMPARISON.operation.registration().selection, config_id="config." + prefix, config=analysis,
        obligation_ids=("obligation.complete-paired-census",), resource_budget=budget)
    return RecursiveStudyDraft("draft." + specification.specification_id, QUESTION, campaign, (), (), (),
        (operation,), (), (), (operation.node_id,), development_study=root)


def root_validator(config, context):
    if context.root != scientific_root(config) or context.unit_ids != units(config):
        raise ValueError("comparison changes its actual independent root census or source")


def bind_inputs(specification, records, *, files=None):
    from .extension import ComparisonConfig
    if type(specification) is not ComparisonSpecification or set(records) - {"analysis"} or files:
        raise ValueError("comparison accepts only its selected canonical measured analysis")
    analysis = records.get("analysis")
    if analysis is not None and (type(analysis) is not ComparisonConfig or specification_for(analysis) != specification):
        raise ValueError("comparison original source or complete census differs")
    return PreparedExperimentInputs({} if analysis is None else {"analysis": allocation_for(analysis)}, records)


def prepare(specification, *, scientific_inputs, execution, method_inputs=None, protocol_bytes=None):
    records = {} if method_inputs is None else method_inputs
    bound = bind_inputs(specification, records)
    if bound.scientific_inputs != scientific_inputs or protocol_bytes is not None:
        raise ValueError("comparison changes original inputs or supplies unsupported protocol bytes")
    dependencies = []
    analysis = records.get("analysis")
    if analysis is None:
        dependencies.append(ExperimentDependency("equal-service.analysis", DependencyKind.EXTERNAL_INPUT,
            "Select original measured costs, issued requests and service assessments.", "analysis"))
    for key in ("environment_id", "source_snapshot", "output_root", "workers"):
        if getattr(execution, key) is None:
            dependencies.append(ExperimentDependency("equal-service.execution." + key, DependencyKind.ENVIRONMENT, "Select " + key + "."))
    count = len(specification.independent_unit_ids)
    return ExperimentPreparation(specification.identity,
        ExperimentCensus((("independent-roots", count),), (("independent-roots", 0 if analysis is None else count),),
                         (("operations", 1),), (("canonical-products", 1),), 0),
        tuple(sorted(dependencies, key=lambda x: x.code)), allocation=None if dependencies else allocation_for(analysis),
        draft=None if dependencies else draft_for(specification, analysis), input_records=(), execution=execution,
        specification_record=specification, design_records=() if analysis is None else ((analysis.comparison_id, analysis),))


def validate_instance(*, specification, allocation, draft, source_records):
    if len(source_records) != 1 or source_records[0][0] != specification.analysis.object_id:
        raise ValueError("comparison omits original analysis")
    analysis = source_records[0][1]
    bind_inputs(specification, {"analysis": analysis})
    if allocation != allocation_for(analysis) or draft != draft_for(specification, analysis):
        raise ValueError("comparison instance changes its code-derived design")
