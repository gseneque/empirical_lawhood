# SPDX-License-Identifier: MPL-2.0
"""Two disjoint original selections feed a receiver for public historical replay."""
from dataclasses import replace

from empirical_lawhood.design.campaigns import CampaignLane, CampaignNode, CampaignNodeKind, CampaignSpec, DecisionRight
from empirical_lawhood.design.recursive_authoring import RecursiveExternalInput, RecursiveInputLink, RecursiveOperationSpec, RecursiveStudyDraft
from empirical_lawhood.execution.plans import ScientificStage
from empirical_lawhood.science.evidence.evidence import ClaimSpec, EvidenceCeiling, OutcomeAccess, VisibilityCeiling
from empirical_lawhood.science.identity.authority import AuthorityAction, AuthorityPolicy, ResourceBudget, SourceAccessClass
from empirical_lawhood.science.identity.provenance import ObjectIdentity
from empirical_lawhood.science.inquiry.recursive_requirements import ConditionRole, ContributionRole, DevelopmentStudySpec, ScientificConditionScope, ScientificConnectionSpec, ScientificRequirementSpec
from empirical_lawhood.science.models.worlds import WorldKind
from empirical_lawhood.science.records.status import LifecycleStatus

from .records import Config, NS, PHASES, UNIT, SourcePanel

ACCESS = OutcomeAccess.DEVELOPMENT_VISIBLE
VISIBILITY = VisibilityCeiling.DEVELOPMENT_ONLY
WORLD = "world." + NS
POPULATION = "population.published-rubisco-preparations"
QUESTION = "Which published Rubisco comparisons resolve turnover and productive specificity, and do earlier mutant effects transfer to a separate gas assay?"
LIMIT = 2**19
BUDGET = ResourceBudget(1, 640 * 2**20, 0, 120, 2**20, LIMIT)


def stage(phase):
    return ScientificStage.FALSIFY if phase == "assess" else ScientificStage.TRANSFORM


def scientific_root(c):
    claim = ClaimSpec("claim." + NS, WORLD, POPULATION, QUESTION,
        "Compare each intervention only within its original assay series and native normalization.",
        UNIT, None, EvidenceCeiling.NON_PROMOTABLE, ACCESS, VISIBILITY,
        "Source independence refers to separately published preparations. All outcomes are publicly exposed.",
        ("assumption.published-assay-identity",))
    return DevelopmentStudySpec("study." + NS, QUESTION, c.historical, WORLD, WorldKind.ANALYTIC_REFERENCE,
        (UNIT,), ("view.historical", "view.observed"), (claim,),
        tuple(sorted((c.historical, c.observations), key=lambda v: v.object_id)))


def contracts(c):
    scope = ScientificConditionScope(c.historical.object_id, WORLD, c.observations.object_id,
        ("specificity", "turnover"), ("dimensionless", "native-rate-unit"), "receiver.within-assay-parent-ratio",
        "clock.source-reported", "Within-panel ratios and independent cross-publication specificity replay.",
        source_config_sha256=c.observations.object_fingerprint, population_id=POPULATION)
    rows = []
    for phase, role, condition, falsifier in (
        ("forward", ConditionRole.INFORMATIONAL, "Predict the two later mutant specificity ratios from only the early assay.",
         "The historical ratios do not improve mean absolute log error over carrying the parent forward."),
        ("observe", ConditionRole.EVIDENTIAL, "Supply both later specificity ratios with their appropriate control.",
         "The later gas assay lacks the assigned variants or its own wild-type reference.")):
        node = NS + "." + phase
        req = ScientificRequirementSpec("requirement." + node, NS + ".assess", role, QUESTION,
            condition, scope, NS + ".assess", falsifier, (ContributionRole.INSTANCE_PRODUCT,))
        conn = ScientificConnectionSpec("connection." + node, req.requirement_id, node,
            "product", phase, NS + ".assess", "claim." + NS, ContributionRole.INSTANCE_PRODUCT, falsifier)
        rows.append((req, conn))
    return tuple(rows)


def externals(c):
    return tuple(RecursiveExternalInput("external." + NS + "." + phase, record.object_id,
        SourcePanel.SCHEMA, "application/json", LIMIT, ACCESS, VISIBILITY, record.object_fingerprint, role)
        for phase, record, role in (("forward", c.historical, "MODEL"), ("observe", c.observations, "OUTCOME")))


def links(c):
    result = []
    for (req, conn), source in zip(contracts(c), externals(c), strict=True):
        node = conn.supplier_operation_id
        result.append(RecursiveInputLink("edge." + node + ".source", node, "source",
            external_input_id=source.input_id, scientific_role=source.scientific_role))
        result.append(RecursiveInputLink("edge." + NS + ".assess." + conn.consumer_input_id,
            NS + ".assess", conn.consumer_input_id, node, "product", scientific_role="HISTORY",
            requirement_id=req.requirement_id, connection_id=conn.connection_id))
    return tuple(sorted(result, key=lambda v: v.edge_id))


def draft(historical, observations):
    from .extension import EXTENSION
    c = Config("assess", ObjectIdentity.from_record(historical.panel_id, historical),
               ObjectIdentity.from_record(observations.panel_id, observations))
    root = scientific_root(c)
    prefix = root.study_id
    budget = ResourceBudget.aggregate((BUDGET,) * len(PHASES))
    permission = AuthorityAction.READ_ONLY_EXPLORATION
    policy = AuthorityPolicy(prefix + ".policy", "human.selected-operator", "researcher.exposed-development",
        (prefix,), frozenset({root.world_kind}), frozenset({permission}), frozenset({SourceAccessClass.NONE}),
        ("supplied-exposed-evidence",), frozenset(), budget, ACCESS)
    node = CampaignNode(prefix + ".analysis", CampaignNodeKind.ANALYSIS_PROPOSAL, CampaignLane.EXPLORATORY,
        ObjectIdentity.from_record(prefix, root), (), LifecycleStatus.ACTIVE)
    campaign = CampaignSpec(prefix + ".campaign", QUESTION, (root.system.object_id,), (WORLD,), (root.claims[0].claim_id,),
        budget, ObjectIdentity.from_record(policy.policy_id, policy), (DecisionRight(prefix + ".right", permission,
        policy.delegate_id, policy.policy_id, True),), (node,), (node.node_id,), (node.node_id,), (), LifecycleStatus.ACTIVE)
    ops = []
    for declaration in EXTENSION.operations:
        config = replace(c, phase=declaration.capability_key.rsplit(".", 1)[1])
        ops.append(RecursiveOperationSpec.from_config(node_id=config.node_id,
            selection=declaration.registration().selection, config_id="config." + config.node_id, config=config,
            obligation_ids=("obligation." + config.node_id,), resource_budget=BUDGET))
    requirements, connections = zip(*contracts(c), strict=True)
    return RecursiveStudyDraft("draft." + NS, QUESTION, campaign, requirements, connections, (),
        tuple(ops), externals(c), links(c), tuple(v.node_id for v in ops), development_study=root)
