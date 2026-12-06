# SPDX-License-Identifier: MPL-2.0
"""Ordinary prepare/author/run/read contracts for supplied molecular evidence."""
from dataclasses import dataclass
from typing import ClassVar

from empirical_lawhood.science.identity.authority import AuthorityAction, AuthorityPolicy, SourceAccessClass
from empirical_lawhood.science.identity.provenance import ObjectIdentity
from empirical_lawhood.science.evidence.evidence import ClaimSpec, EvidenceCeiling, OutcomeAccess, VisibilityCeiling
from empirical_lawhood.science.experiments.experimental_design import IndependentUnit, UnitAllocation, UnitRoleAssignment
from empirical_lawhood.science.inquiry.recursive_requirements import DevelopmentStudySpec
from empirical_lawhood.science.records.serialization import CanonicalRecord, validate_stable_id
from empirical_lawhood.science.records.status import LifecycleStatus
from empirical_lawhood.science.models.worlds import WorldKind
from empirical_lawhood.design.campaigns import CampaignLane, CampaignNode, CampaignNodeKind, CampaignSpec, DecisionRight
from empirical_lawhood.design.recursive_authoring import RecursiveOperationSpec, RecursiveStudyDraft
from empirical_lawhood.execution.experiment_preparation import (
    DependencyKind, ExperimentCensus, ExperimentDependency, ExperimentPreparation, PreparedExperimentInputs,
)

from .records import MolecularStageConfig, NAMESPACE

QUESTION = "Do supplied molecular observations support the selected surface, population, fate or joint kinetic receiver?"
WORLD = "world.rubisco-foundations.source-conditioned"
ACCESS, VISIBILITY = OutcomeAccess.DEVELOPMENT_VISIBLE, VisibilityCeiling.DEVELOPMENT_ONLY


@dataclass(frozen=True, slots=True)
class MolecularSpecification(CanonicalRecord):
    SCHEMA: ClassVar[str] = "empirical-lawhood/rubisco-foundations/experiment-specification"
    specification_id: str
    evidence: ObjectIdentity
    stage: str
    independent_parent_ids: tuple[str, ...]

    def __post_init__(self):
        from .records import STAGES
        from empirical_lawhood.science.records.serialization import require_sorted_unique_strings
        validate_stable_id(self.specification_id)
        if type(self.evidence) is not ObjectIdentity or (
                self.evidence.object_schema, self.evidence.object_version) != (MolecularStageConfig.SCHEMA, MolecularStageConfig.VERSION):
            raise ValueError("molecular specification changes its complete original evidence type")
        if self.stage not in STAGES:
            raise ValueError("unknown selected molecular receiver")
        require_sorted_unique_strings(self.independent_parent_ids, field_name="independent_parent_ids", allow_empty=False)

    @property
    def identity(self):
        return ObjectIdentity.from_record(self.specification_id, self)


def specification_for(evidence):
    return MolecularSpecification("specification." + NAMESPACE + "." + evidence.fingerprint(),
        evidence.identity, evidence.stage, evidence.independent_parent_ids)


def root_for(evidence):
    claim = ClaimSpec("claim." + evidence.fingerprint(), WORLD, "population." + evidence.fingerprint(), QUESTION,
        "Original source-conditioned assignments; sites, frames, alternatives and sampled futures remain nested.",
        "unit.independent-molecular-parent", None, EvidenceCeiling.NON_PROMOTABLE, ACCESS, VISIBILITY,
        "Input support remains conditional; no fresh experiment, coverage or biological qualification is created.",
        ("assumption.original-source-and-physical-support",))
    return DevelopmentStudySpec("study." + evidence.fingerprint(), QUESTION, evidence.identity, WORLD,
        WorldKind.ANALYTIC_REFERENCE, evidence.independent_parent_ids, (), (claim,),
        tuple(sorted({evidence.identity, *evidence.source_records}, key=lambda p: p.object_id)))


def validate_root(config, context):
    from .extension import ASSESS
    if (context.root != root_for(config) or context.node_id != ASSESS.capability_key
            or context.unit_ids != config.independent_parent_ids or context.selected_unit_ids != config.independent_parent_ids
            or context.outcome_access is not ACCESS or context.visibility_ceiling is not VISIBILITY
            or context.requirements or context.connections or context.external_inputs or context.links
            or len(context.config_inputs) != 1 or context.config_inputs[0].record != config):
        raise ValueError("molecular operation changes its complete original source-conditioned design")


def lower(specification, evidence):
    from .extension import ASSESS
    root = root_for(evidence)
    budget = ASSESS.resources
    prefix = root.study_id
    policy = AuthorityPolicy(prefix + ".policy", "human.selected-operator", "researcher.exposed-development",
        (NAMESPACE + ".development",), frozenset({WorldKind.ANALYTIC_REFERENCE}),
        frozenset({AuthorityAction.READ_ONLY_EXPLORATION}), frozenset({SourceAccessClass.NONE}),
        ("supplied-exposed-evidence",), frozenset(), budget, ACCESS)
    node = CampaignNode(prefix + ".proposal", CampaignNodeKind.ANALYSIS_PROPOSAL, CampaignLane.EXPLORATORY,
        ObjectIdentity.from_record(root.study_id, root), (), LifecycleStatus.ACTIVE)
    campaign = CampaignSpec(prefix + ".campaign", QUESTION, (root.system.object_id,), (WORLD,), (root.claims[0].claim_id,),
        budget, ObjectIdentity.from_record(policy.policy_id, policy),
        (DecisionRight(prefix + ".right", AuthorityAction.READ_ONLY_EXPLORATION, policy.delegate_id, policy.policy_id, True),),
        (node,), (node.node_id,), (node.node_id,), (), LifecycleStatus.ACTIVE)
    operation = RecursiveOperationSpec.from_config(node_id=ASSESS.capability_key,
        selection=ASSESS.operation.registration().selection, config_id="config." + evidence.fingerprint(), config=evidence,
        obligation_ids=("obligation." + evidence.fingerprint(),), resource_budget=budget)
    return RecursiveStudyDraft("draft." + specification.specification_id, QUESTION, campaign, (), (), (),
        (operation,), (), (), (ASSESS.capability_key,), development_study=root), ()


def allocation_for(evidence):
    return UnitAllocation("allocation." + evidence.fingerprint(), (evidence.identity,),
        tuple(IndependentUnit(unit, evidence.record_id, "family." + NAMESPACE, (), True)
            for unit in evidence.independent_parent_ids),
        tuple(UnitRoleAssignment(unit, "development") for unit in evidence.independent_parent_ids))


def bind_inputs(specification, records, *, files=None):
    specification.__post_init__()
    if set(records) - {"evidence"} or files:
        raise ValueError("molecular binding adds unselected source operands")
    evidence = records.get("evidence")
    if evidence is not None:
        if type(evidence) is not MolecularStageConfig or specification_for(evidence) != specification:
            raise ValueError("molecular binding changes exact evidence, stage or parent census")
        evidence.__post_init__()
    return PreparedExperimentInputs({} if evidence is None else {"evidence": allocation_for(evidence)}, records)


def prepare(specification, *, scientific_inputs, execution, method_inputs=None, protocol_bytes=None):
    records = {} if method_inputs is None else method_inputs
    bound = bind_inputs(specification, records)
    if scientific_inputs != bound.scientific_inputs or protocol_bytes is not None:
        raise ValueError("molecular preparation changes its declared original inputs")
    dependencies = [] if "evidence" in records else [ExperimentDependency("rubisco-foundations.evidence",
        DependencyKind.EXTERNAL_INPUT, "Supply the complete original selected molecular observations.", "evidence")]
    dependencies.extend(ExperimentDependency("rubisco-foundations.execution." + key, DependencyKind.ENVIRONMENT,
        "Select explicit " + key + ".") for key in ("environment_id", "source_snapshot", "output_root", "workers")
        if getattr(execution, key) is None)
    allocation, draft, inputs = None, None, ()
    if not dependencies:
        evidence = records["evidence"]
        allocation, (draft, inputs) = allocation_for(evidence), lower(specification, evidence)
    count = len(specification.independent_parent_ids)
    return ExperimentPreparation(specification.identity,
        ExperimentCensus((("independent-parents", count),), (("independent-parents", 0 if allocation is None else count),),
            (("operations", 1),), (("canonical-products", 1),), 0), tuple(sorted(dependencies, key=lambda d: d.code)),
        allocation=allocation, draft=draft, input_records=inputs, execution=execution, specification_record=specification,
        design_records=() if "evidence" not in records else ((records["evidence"].record_id, records["evidence"]),))


def validate_instance(*, specification, allocation, draft, source_records):
    if len(source_records) != 1:
        raise ValueError("molecular instance requires its complete original evidence selection")
    object_id, evidence = source_records[0]
    bind_inputs(specification, {"evidence": evidence})
    if object_id != evidence.record_id or allocation != allocation_for(evidence) or draft != lower(specification, evidence)[0]:
        raise ValueError("molecular instance changes the original code-derived design")
