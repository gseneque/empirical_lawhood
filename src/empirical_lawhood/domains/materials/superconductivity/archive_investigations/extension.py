# SPDX-License-Identifier: MPL-2.0
"""Register the materials archive assessment, source transformations and recursive supply checks."""
from dataclasses import replace

from empirical_lawhood.execution.capabilities import CapabilityKind
from empirical_lawhood.execution.extensions import ExtensionDeclaration
from empirical_lawhood.execution.recursive_provider import RecursiveScientificHooks
from empirical_lawhood.methods import Calculation, RecordInput, RecordOutput
from empirical_lawhood.science.identity.provenance import ObjectIdentity
from empirical_lawhood.science.inquiry.recursive_requirements import AssessmentDisposition, AssessmentPhase, RequirementSupplyAssessment

from . import design
from .records import Assessment, Baseline, Config, NS, PHASES, Panel, Return, UNIT, assess, read_panel


def units(config):
    return (UNIT,)


def operands(c):
    return tuple(sorted((c.historical.object_fingerprint,c.observations.object_fingerprint)))


def validate(c,context):
    req,conn=zip(*design.contracts(c),strict=True)
    if (tuple(sorted((v.record for v in context.config_inputs),key=lambda v:v.node_id))
            !=tuple(replace(c,phase=p) for p in PHASES) or context.root!=design.scientific_root(c)
            or context.node_id!=c.node_id or context.external_inputs!=design.externals(c)
            or context.requirements!=req or context.connections!=conn or context.links!=design.links(c)
            or context.unit_ids!=(UNIT,) or context.selected_unit_ids!=(UNIT,) or context.stage!=design.stage(c.phase)
            or context.outcome_access!=design.ACCESS or context.visibility_ceiling!=design.VISIBILITY):
        raise ValueError("Archive study root, sources or assigned scope differ")


def project(result,req,conn):
    if type(result) is not Assessment:
        return ()
    if (req,conn) not in design.contracts(result.config):
        raise ValueError("Unknown returning connection")
    port=conn.consumer_input_id
    supplied=bool(result.decisions) if port=="forward" else any(d.returned!="UNEVALUABLE" for d in result.decisions)
    disposition=AssessmentDisposition.SATISFIED if supplied else AssessmentDisposition.UNEVALUABLE
    evidence=(ObjectIdentity.from_record(NS+".assess",result),getattr(result,port))
    return (RequirementSupplyAssessment("assessment."+NS+"."+result.config.problem+"."+port,
        ObjectIdentity.from_record(req.requirement_id,req),ObjectIdentity.from_record(conn.connection_id,conn),
        AssessmentPhase.INSTANCE,disposition,result.config.node_id,tuple(sorted(evidence,key=lambda v:v.object_id)),
        () if supplied else ("missing-discriminating-observation",)),)


def operation(phase,inputs,output,func,scope):
    return Calculation(NS+"."+phase,"1.0.0",NS+"."+phase+".v1",Config,inputs,
        (RecordOutput("product",output,design.LIMIT),),func,design.BUDGET,scope,
        ("Retrospective materials comparison with explicit specimen and numerical uncertainty.",),
        maximum_config_bytes=8192,kind=CapabilityKind.FALSIFIER if phase=="assess" else CapabilityKind.TRANSFORM,
        stage=design.stage(phase),scientific_hooks=RecursiveScientificHooks(scientific_unit_ids=units,
        scientific_operand_sha256s=operands,scientific_root_validator=validate,assessment_projector=project),
        conformance_check_ids=(NS+"."+phase+".source-scope",)).operation


SOURCE=RecordInput("source",Panel,design.LIMIT)
EXTENSION=ExtensionDeclaration(NS,"1.0.0",(
    operation("assess",(RecordInput("forward",Baseline,design.LIMIT),RecordInput("observe",Return,design.LIMIT)),
              Assessment,assess,"Assess the same threshold before and after the evidence return."),
    operation("forward",(SOURCE,),Baseline,read_panel,"Read the assigned cases at the stated information cutoff."),
    operation("observe",(SOURCE,),Return,read_panel,"Read the returned material observations under the same declared conditions."),
))
