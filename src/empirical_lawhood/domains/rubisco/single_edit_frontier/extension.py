# SPDX-License-Identifier: MPL-2.0
"""Registered calculations and the receiving operation's two supply assessments."""

from dataclasses import replace

from empirical_lawhood.domains.rubisco.rubisco_portfolio_inquiry.science import PortfolioSupply
from empirical_lawhood.execution.capabilities import CapabilityKind
from empirical_lawhood.execution.extensions import ExtensionDeclaration
from empirical_lawhood.execution.recursive_provider import RecursiveScientificHooks
from empirical_lawhood.methods import Calculation, RecordInput, RecordOutput
from empirical_lawhood.science.identity.provenance import ObjectIdentity
from empirical_lawhood.science.inquiry.recursive_requirements import AssessmentDisposition, AssessmentPhase, RequirementSupplyAssessment

from . import design, science
from .records import NS, PHASES, UNIT, EditCensus, FrontierAssessment, FrontierConfig, OxygenChallenge


def units(config):
    return (UNIT,)


def operands(config):
    return tuple(sorted({config.supply.object_fingerprint, config.parent_manifest.object_fingerprint}))


def validate_root(config, context):
    configs = tuple(sorted((v.record for v in context.config_inputs), key=lambda v: v.node_id))
    expected = tuple(replace(config, phase=p) for p in PHASES)
    requirements, connections = zip(*design.contracts(config), strict=True)
    external, = context.external_inputs
    if (configs != expected or config.node_id != context.node_id or context.root != design.scientific_root(config)
            or context.requirements != requirements or context.connections != connections
            or context.links != design.links(config) or external.input_id != design.SOURCE_PORT
            or external.expected_content_sha256 != config.supply.object_fingerprint
            or external.scientific_role != "MODEL" or external.payload_schema != PortfolioSupply.SCHEMA
            or context.unit_ids != (UNIT,) or context.selected_unit_ids != (UNIT,)
            or context.stage is not design.stage(config.phase) or context.outcome_access is not design.ACCESS
            or context.visibility_ceiling is not design.VISIBILITY):
        raise ValueError("The frontier requires its original supplied panel, assignments, scope and both assessments")


def project(record, requirement, connection):
    if type(record) is not FrontierAssessment:
        return ()
    if (requirement, connection) not in design.contracts(record.config):
        raise ValueError("The receiver must assess its exact declared requirement and supplier")
    port = connection.consumer_input_id
    if port == "census":
        if record.target_decision != "UNRESOLVED" or record.qualified_target_pairs != 0:
            raise ValueError("The physical requirement needs its complete recorded disposition")
        disposition = AssessmentDisposition.UNEVALUABLE
        reasons = ("missing-matched-target-kinetics", "unbounded-rival-advantage")
    else:
        disposition, reasons = AssessmentDisposition.SATISFIED, ()
    evidence = tuple(sorted((getattr(record, port), record.identity), key=lambda v: v.object_id))
    return (RequirementSupplyAssessment("assessment." + NS + "." + port,
        ObjectIdentity.from_record(requirement.requirement_id, requirement),
        ObjectIdentity.from_record(connection.connection_id, connection), AssessmentPhase.INSTANCE,
        disposition, record.config.node_id, evidence, reasons),)


SOURCE = RecordInput("source", PortfolioSupply, design.SOURCE_BYTES)
CENSUS = RecordInput("census", EditCensus, design.PRODUCT_BYTES)
OXYGEN = RecordInput("oxygen", OxygenChallenge, design.PRODUCT_BYTES)


def operation(phase, inputs, output, calculate, applicability):
    return Calculation(NS + "." + phase, "1.0.0", NS + "." + phase + ".v1",
        FrontierConfig, inputs, (RecordOutput("product", output, design.PRODUCT_BYTES),), calculate,
        design.BUDGET, applicability, ("Exposed point measurements retain their original parent and conditions.",
        "Four-state coefficients are conditional on the specified preparation and stationary gas receiver."),
        maximum_config_bytes=8192, kind=CapabilityKind.FALSIFIER if phase == "assess" else CapabilityKind.TRANSFORM,
        stage=design.stage(phase), scientific_hooks=RecursiveScientificHooks(scientific_unit_ids=units,
            scientific_operand_sha256s=operands, scientific_root_validator=validate_root, assessment_projector=project),
        conformance_check_ids=(NS + "." + phase + ".original-scope",)).operation


EXTENSION = ExtensionDeclaration(NS, "1.0.0", (
    operation("assess", (CENSUS, OXYGEN), FrontierAssessment, science.assess,
        "Joint gains, marginal maxima, nondominance and oxygen discrimination for the original source selection."),
    operation("census", (SOURCE,), EditCensus, science.census,
        "Sequence-defined Tokara substitutions with nested initiation alternatives and original measured panels."),
    operation("oxygen", (SOURCE,), OxygenChallenge, science.oxygen_challenge,
        "Analytic stationary and productive gas fluxes anchored to the historical WT kinetics."),
))
