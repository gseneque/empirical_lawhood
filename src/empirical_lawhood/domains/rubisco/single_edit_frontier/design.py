# SPDX-License-Identifier: MPL-2.0
"""Scientific requirements and receipt-bound input for the joint optimum receiver."""

from dataclasses import replace

from empirical_lawhood.design.campaigns import CampaignLane, CampaignNode, CampaignNodeKind, CampaignSpec, DecisionRight
from empirical_lawhood.design.recursive_authoring import RecursiveExternalInput, RecursiveInputLink, RecursiveOperationSpec, RecursiveStudyDraft
from empirical_lawhood.design.recursive_input_origins import RecursiveInputOrigin, RecursiveInputOriginKind, RecursiveInputOrigins
from empirical_lawhood.execution.plans import ScientificStage
from empirical_lawhood.science.evidence.evidence import ClaimSpec, EvidenceCeiling, OutcomeAccess, VisibilityCeiling
from empirical_lawhood.science.identity.authority import AuthorityAction, AuthorityPolicy, ResourceBudget, SourceAccessClass
from empirical_lawhood.science.identity.provenance import ObjectIdentity
from empirical_lawhood.science.inquiry.recursive_requirements import ConditionRole, ContributionRole, DevelopmentStudySpec, ScientificConditionScope, ScientificConnectionSpec, ScientificRequirementSpec
from empirical_lawhood.science.models.worlds import WorldKind
from empirical_lawhood.science.records.status import LifecycleStatus

from .records import NS, PHASES, UNIT, FrontierConfig

ACCESS = OutcomeAccess.DEVELOPMENT_VISIBLE
VISIBILITY = VisibilityCeiling.DEVELOPMENT_ONLY
WORLD = "world." + NS
POPULATION = "population.gp-tokara-single-amino-acid-substitutions"
QUESTION = "Which single encoded Galdieria partita Tokara Rubisco edit maximizes productive gas specificity and saturated carboxylation turnover together?"
SOURCE_PORT = "external." + NS + ".portfolio"
SOURCE_BYTES = 32 * 2**20
PRODUCT_BYTES = 2 * 2**20
BUDGET = ResourceBudget(1, 1280 * 2**20, 0, 180, 40 * 2**20, PRODUCT_BYTES)


def stage(phase):
    return ScientificStage.FALSIFY if phase == "assess" else ScientificStage.TRANSFORM


def scientific_root(config):
    claim = ClaimSpec("claim." + NS, WORLD, POPULATION, QUESTION,
        "Relative to the WT at 298.15 K and pH 8, per activated site at saturating RuBP, "
        "with measured free gases and initial product-sink conditions. Met1 and Val1 are nested.",
        UNIT, None, EvidenceCeiling.NON_PROMOTABLE, ACCESS, VISIBILITY,
        "Exposed panels can support point comparisons and exact model implications. A physical optimum "
        "requires simultaneous support on both signs and on every rival at the selected preparation.",
        ("assumption.matched-initial-rate-receiver",))
    return DevelopmentStudySpec("study." + NS, QUESTION, config.supply, WORLD, WorldKind.ANALYTIC_REFERENCE,
        (UNIT,), ("view.gp-met1", "view.gp-val1"), (claim,),
        tuple(sorted((config.supply, config.parent_manifest), key=lambda v: v.object_id)))


def contracts(config):
    assessor = NS + ".assess"
    scope = ScientificConditionScope(config.supply.object_id, WORLD, config.supply.object_id,
        ("specificity", "turnover"), ("dimensionless", "s^-1"), "receiver.gp-joint-optimum",
        "clock.initial-rate-product-sink", "Mature holoenzyme, shared preparation and active-site normalization.",
        source_config_sha256=config.supply.object_fingerprint, population_id=POPULATION)
    rows = []
    for phase, role, condition, falsifier in (
        ("census", ConditionRole.EVIDENTIAL,
         "Sequence-matched preparations with joint 95% support for strict gains and every rival comparison.",
         "An unbounded rival or missing matched preparation leaves the physical ranking unevaluable."),
        ("oxygen", ConditionRole.INFORMATIONAL,
         "Determine whether an oxygen-only productive flux resolves carbon-equivalent four-state alternatives.",
         "Either the carbon curves separate the two alternatives or the oxygen readout fails to recover both specificities."),
    ):
        node = NS + "." + phase
        requirement = ScientificRequirementSpec("requirement." + node, assessor, role, QUESTION, condition,
            scope, assessor, falsifier, (ContributionRole.INSTANCE_PRODUCT,))
        connection = ScientificConnectionSpec("connection." + node, requirement.requirement_id, node,
            "product", phase, assessor, "claim." + NS, ContributionRole.INSTANCE_PRODUCT, falsifier)
        rows.append((requirement, connection))
    return tuple(rows)


def links(config):
    rows = []
    for requirement, connection in contracts(config):
        node = connection.supplier_operation_id
        rows.append(RecursiveInputLink("edge." + node + ".source", node, "source",
            external_input_id=SOURCE_PORT, scientific_role="MODEL"))
        rows.append(RecursiveInputLink("edge." + connection.assessment_operation_id + "." + connection.consumer_input_id,
            connection.assessment_operation_id, connection.consumer_input_id, node, "product",
            scientific_role="HISTORY", requirement_id=requirement.requirement_id, connection_id=connection.connection_id))
    return tuple(sorted(rows, key=lambda v: v.edge_id))


def campaign(root):
    prefix = root.study_id
    budget = ResourceBudget.aggregate((BUDGET,) * len(PHASES))
    permission = AuthorityAction.READ_ONLY_EXPLORATION
    policy = AuthorityPolicy(prefix + ".policy", "human.selected-operator", "researcher.exposed-development",
        (root.study_id,), frozenset({root.world_kind}), frozenset({permission}), frozenset({SourceAccessClass.NONE}),
        ("supplied-exposed-evidence",), frozenset(), budget, ACCESS)
    node = CampaignNode(prefix + ".analysis", CampaignNodeKind.ANALYSIS_PROPOSAL, CampaignLane.EXPLORATORY,
        ObjectIdentity.from_record(root.study_id, root), (), LifecycleStatus.ACTIVE)
    return CampaignSpec(prefix + ".campaign", QUESTION, (root.system.object_id,), (WORLD,), (root.claims[0].claim_id,),
        budget, ObjectIdentity.from_record(policy.policy_id, policy),
        (DecisionRight(prefix + ".right", permission, policy.delegate_id, policy.policy_id, True),),
        (node,), (node.node_id,), (node.node_id,), (), LifecycleStatus.ACTIVE)


def frontier_draft(manifest):
    from .extension import EXTENSION
    product, = manifest.products
    if product.role is not ContributionRole.DESIGN_OPERAND or (product.outcome_access, product.visibility_ceiling) != (ACCESS, VISIBILITY):
        raise ValueError("The study requires an exposed, receipt-bound portfolio contribution")
    parent = ObjectIdentity.from_record(manifest.contribution_id, manifest)
    config = FrontierConfig("assess", product.record, parent)
    root = scientific_root(config)
    operations = []
    for declaration in EXTENSION.operations:
        phase_config = replace(config, phase=declaration.capability_key.rsplit(".", 1)[1])
        operations.append(RecursiveOperationSpec.from_config(node_id=phase_config.node_id,
            selection=declaration.registration().selection, config_id="config." + phase_config.node_id, config=phase_config,
            obligation_ids=("obligation." + phase_config.node_id,), resource_budget=BUDGET))
    external = RecursiveExternalInput(SOURCE_PORT, product.artifact.artifact_id, product.record.object_schema,
        "application/json", SOURCE_BYTES, ACCESS, VISIBILITY, product.artifact.sha256, scientific_role="MODEL")
    requirements, connections = zip(*contracts(config), strict=True)
    draft = RecursiveStudyDraft("draft." + NS, QUESTION, campaign(root), requirements, connections, (),
        tuple(operations), (external,), links(config), tuple(v.node_id for v in operations),
        development_study=root, contribution_parents=(manifest,))
    origin = RecursiveInputOrigin(SOURCE_PORT, RecursiveInputOriginKind.CONTRIBUTION, product.artifact.sha256,
        product.role.value, parent, product.product_id, product.producing_receipt)
    return draft, RecursiveInputOrigins((origin,))
