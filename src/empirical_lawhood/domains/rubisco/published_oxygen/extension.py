# SPDX-License-Identifier: MPL-2.0
"""Register the public assay transfer calculation and its assessed connections."""
from dataclasses import replace

from empirical_lawhood.execution.capabilities import CapabilityKind
from empirical_lawhood.execution.extensions import ExtensionDeclaration
from empirical_lawhood.execution.recursive_provider import RecursiveScientificHooks
from empirical_lawhood.methods import Calculation, RecordInput, RecordOutput
from empirical_lawhood.science.identity.provenance import ObjectIdentity
from empirical_lawhood.science.inquiry.recursive_requirements import AssessmentDisposition, AssessmentPhase, RequirementSupplyAssessment

from . import design, science
from .records import Assessment, Config, Forecast, NS, Observations, PHASES, SourcePanel, UNIT


def units(config):
    return (UNIT,)


def operands(c):
    return tuple(sorted((c.historical.object_fingerprint, c.observations.object_fingerprint)))


def validate_root(c, context):
    configs = tuple(sorted((v.record for v in context.config_inputs), key=lambda v: v.node_id))
    req, conn = zip(*design.contracts(c), strict=True)
    if (configs != tuple(replace(c, phase=p) for p in PHASES) or context.node_id != c.node_id
            or context.root != design.scientific_root(c) or context.external_inputs != design.externals(c)
            or context.requirements != req or context.connections != conn or context.links != design.links(c)
            or context.unit_ids != (UNIT,) or context.selected_unit_ids != (UNIT,)
            or context.stage is not design.stage(c.phase) or context.outcome_access is not design.ACCESS
            or context.visibility_ceiling is not design.VISIBILITY):
        raise ValueError("The assay design requires both original panels, their full census and their declared receiver")


def project(result, req, conn):
    if type(result) is not Assessment:
        return ()
    if (req, conn) not in design.contracts(result.config):
        raise ValueError("Assessment must identify the original supplier and receiver")
    port = conn.consumer_input_id
    if port == "observe":
        passed = len(result.scores) == 2
    else:
        passed = result.mean_abs_log_error < result.carry_parent_mean_abs_log_error
    disposition = AssessmentDisposition.SATISFIED if passed else AssessmentDisposition.FALSIFIED
    evidence = (ObjectIdentity.from_record(NS + ".assess", result), getattr(result, port))
    return (RequirementSupplyAssessment("assessment." + NS + "." + port,
        ObjectIdentity.from_record(req.requirement_id, req), ObjectIdentity.from_record(conn.connection_id, conn),
        AssessmentPhase.INSTANCE, disposition, result.config.node_id, tuple(sorted(evidence, key=lambda v:v.object_id)),
        () if passed else ("failed-published-comparison",)),)


def operation(phase, inputs, output, func, scope):
    return Calculation(NS + "." + phase, "1.0.0", NS + "." + phase + ".v1", Config, inputs,
        (RecordOutput("product", output, design.LIMIT),), func, design.BUDGET, scope,
        ("Open historical outcomes, source-native units and exact source identity.",),
        maximum_config_bytes=8192, kind=CapabilityKind.FALSIFIER if phase == "assess" else CapabilityKind.TRANSFORM,
        stage=design.stage(phase), scientific_hooks=RecursiveScientificHooks(scientific_unit_ids=units,
        scientific_operand_sha256s=operands, scientific_root_validator=validate_root, assessment_projector=project),
        conformance_check_ids=(NS + "." + phase + ".original-scope",)).operation


SOURCE = RecordInput("source", SourcePanel, design.LIMIT)
EXTENSION = ExtensionDeclaration(NS, "1.0.0", (
    operation("assess", (RecordInput("forward", Forecast, design.LIMIT), RecordInput("observe", Observations, design.LIMIT)),
              Assessment, science.assess, "Score historical specificity transfer on the two matched edits and their common control."),
    operation("forward", (SOURCE,), Forecast, science.forward, "Forecast relative specificity from earlier measurements."),
    operation("observe", (SOURCE,), Observations, science.observe, "Recover the original published endpoint contrasts and gas roles."),
))
