# SPDX-License-Identifier: MPL-2.0
"""Build the native materials requirement, its suppliers and the returned threshold assessment."""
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

from .records import Config, NS, PHASES, UNIT, Panel, QUESTIONS

ACCESS = OutcomeAccess.DEVELOPMENT_VISIBLE
VISIBILITY = VisibilityCeiling.DEVELOPMENT_ONLY
LIMIT = 8 * 2**20
BUDGET = ResourceBudget(1, 768 * 2**20, 0, 120, 2*LIMIT, LIMIT)


def stage(phase):
    return ScientificStage.FALSIFY if phase == "assess" else ScientificStage.TRANSFORM


def scientific_root(c):
    scope = NS + "." + c.problem
    world = "world." + scope
    claim = ClaimSpec("claim."+scope, world, "population."+scope, QUESTIONS[c.problem],
        "At each fixed material coordinate, apply its declared strict threshold to the masked and returned bounds.",
        UNIT,None,EvidenceCeiling.NON_PROMOTABLE,ACCESS,VISIBILITY,
        "Public retrospective outcomes. Solver controls, shared specimens and repeated temperatures remain attached to their material.",
        ("assumption.native-units",))
    return DevelopmentStudySpec("study."+scope,QUESTIONS[c.problem],c.historical,world,WorldKind.ANALYTIC_REFERENCE,
        (UNIT,),("view.baseline","view.return"),(claim,),tuple(sorted((c.historical,c.observations),key=lambda x:x.object_id)))


def contracts(c):
    root=scientific_root(c)
    scope=ScientificConditionScope(c.historical.object_id,root.world_id,c.observations.object_id,
        ("paired-endpoint",),("source-native",),"receiver."+c.problem,"clock.public-source-revision",
        "Material source, independent unit, physical units and strict threshold are fixed before and after returning the archive evidence.",
        source_config_sha256=c.observations.object_fingerprint,population_id="population."+NS+"."+c.problem)
    out=[]
    for phase,role,condition,falsifier in (
        ("forward",ConditionRole.INFORMATIONAL,"Supply the complete assigned baseline and its missing coordinates.",
          "An assignment, material, source locator, physical unit or threshold differs between the two panels."),
        ("observe",ConditionRole.EVIDENTIAL,"Does the returned evidence resolve at least one assigned threshold decision?",
          "Every returned assignment still spans a decision boundary or lacks required observations.")):
        supplier=NS+"."+phase
        key=NS+"."+c.problem+"."+phase
        req=ScientificRequirementSpec("requirement."+key,NS+".assess",role,QUESTIONS[c.problem],condition,scope,
             NS+".assess",falsifier,(ContributionRole.INSTANCE_PRODUCT,))
        conn=ScientificConnectionSpec("connection."+key,req.requirement_id,supplier,"product",phase,NS+".assess",
             root.claims[0].claim_id,ContributionRole.INSTANCE_PRODUCT,falsifier)
        out.append((req,conn))
    return tuple(out)


def externals(c):
    return tuple(RecursiveExternalInput("external."+NS+"."+phase,record.object_id,Panel.SCHEMA,
        "application/json",LIMIT,ACCESS,VISIBILITY,record.object_fingerprint,role)
        for phase,record,role in (("forward",c.historical,"MODEL"),("observe",c.observations,"OUTCOME")))


def links(c):
    values=[]
    for (req,conn),source in zip(contracts(c),externals(c),strict=True):
        node=conn.supplier_operation_id
        values.extend((RecursiveInputLink("edge."+node+".source",node,"source",external_input_id=source.input_id,
                       scientific_role=source.scientific_role),
                       RecursiveInputLink("edge."+NS+".assess."+conn.consumer_input_id,NS+".assess",conn.consumer_input_id,
                       node,"product",scientific_role="HISTORY",requirement_id=req.requirement_id,connection_id=conn.connection_id)))
    return tuple(sorted(values,key=lambda x:x.edge_id))


def draft(a,b):
    from .extension import EXTENSION
    c=Config("assess",a.problem,ObjectIdentity.from_record(a.panel_id,a),ObjectIdentity.from_record(b.panel_id,b))
    root=scientific_root(c)
    prefix=root.study_id
    budget=ResourceBudget.aggregate((BUDGET,)*len(PHASES))
    permission=AuthorityAction.READ_ONLY_EXPLORATION
    policy=AuthorityPolicy(prefix+".policy","human.selected-operator","researcher.exposed-development",
        (prefix,),frozenset({root.world_kind}),frozenset({permission}),frozenset({SourceAccessClass.NONE}),
        ("supplied-exposed-evidence",),frozenset(),budget,ACCESS)
    node=CampaignNode(prefix+".analysis",CampaignNodeKind.ANALYSIS_PROPOSAL,CampaignLane.EXPLORATORY,
        ObjectIdentity.from_record(prefix,root),(),LifecycleStatus.ACTIVE)
    campaign=CampaignSpec(prefix+".campaign",QUESTIONS[c.problem],(root.system.object_id,),(root.world_id,),
        (root.claims[0].claim_id,),budget,ObjectIdentity.from_record(policy.policy_id,policy),
        (DecisionRight(prefix+".right",permission,policy.delegate_id,policy.policy_id,True),),
        (node,),(node.node_id,),(node.node_id,),(),LifecycleStatus.ACTIVE)
    ops=[]
    for decl in EXTENSION.operations:
        config=replace(c,phase=decl.capability_key.rsplit(".",1)[1])
        ops.append(RecursiveOperationSpec.from_config(node_id=config.node_id,selection=decl.registration().selection,
            config_id="config."+config.node_id,config=config,obligation_ids=("obligation."+config.node_id,),resource_budget=BUDGET))
    req,conn=zip(*contracts(c),strict=True)
    return RecursiveStudyDraft("draft."+NS+"."+c.problem,QUESTIONS[c.problem],campaign,req,conn,(),tuple(ops),externals(c),
        links(c),tuple(op.node_id for op in ops),development_study=root)
