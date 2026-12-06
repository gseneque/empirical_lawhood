# SPDX-License-Identifier: MPL-2.0
"""Authoritative molecular assessment declaration on shared execution."""
from empirical_lawhood.science import ResourceBudget
from empirical_lawhood.methods import Calculation, RecordOutput
from empirical_lawhood.execution.extensions import ExtensionDeclaration
from empirical_lawhood.execution.recursive_provider import RecursiveScientificHooks
from empirical_lawhood.execution.experiment_preparation import ExperimentInputConfigurationDeclaration, ExperimentProtocolDeclaration
from empirical_lawhood.execution.workflow_descriptors import Workflow, WorkflowDeclaration, WorkflowOperation

from .records import MAX_BYTES, NAMESPACE, PROTOCOL_ID, MolecularAssessment, MolecularStageConfig
from .science import assess
from . import experiment


def calculate(config, inputs):
    return {"assessment": assess(config)}


def units(config):
    return config.independent_parent_ids


def operands(config):
    return tuple(sorted({config.fingerprint(), *(p.object_fingerprint for p in config.source_records)}))


ASSESS = Calculation(capability_key=NAMESPACE + ".assess", version="1.0.0",
    implementation_id=NAMESPACE + ".source-conditioned-assessment.v1", config_type=MolecularStageConfig,
    inputs=(), outputs=(RecordOutput("assessment", MolecularAssessment, MAX_BYTES),), calculate=calculate,
    resources=ResourceBudget(1, 512 * 2**20, 0, 120, MAX_BYTES, MAX_BYTES),
    applicability="Matched molecular surfaces, arrival populations, prefix-issued fate audits and joint kinetic ratios.",
    assumptions=("The complete source census retains its physical support and original independent parents.",
        "Supplied support intervals are not promoted to confidence intervals or biological qualification."),
    maximum_config_bytes=MAX_BYTES,
    scientific_hooks=RecursiveScientificHooks(scientific_unit_ids=units, scientific_operand_sha256s=operands,
        scientific_root_validator=experiment.validate_root),
    conformance_check_ids=("molecular.complete-assignment-census", "molecular.common-receiver-and-joint-alternatives"))

EXTENSION = ExtensionDeclaration(NAMESPACE, "1.0.0", (ASSESS.operation,),
    protocols=(ExperimentProtocolDeclaration(PROTOCOL_ID, experiment.MolecularSpecification, experiment.prepare,
        NAMESPACE + "-experiment", maximum_config_bytes=MAX_BYTES, input_record_types=(MolecularStageConfig,),
        bind_inputs=experiment.bind_inputs, validate_instance=experiment.validate_instance,
        configuration_inputs=(ExperimentInputConfigurationDeclaration(NAMESPACE + "-evidence", MolecularStageConfig, MAX_BYTES),)),),
    workflows=(WorkflowDeclaration(Workflow(workflow_id=NAMESPACE,
        title="Foundations-to-Rubisco source-conditioned assessments", kind="supplied molecular observation analysis",
        substrates=("Rubisco molecular and assay observations",), methods=("matched surface comparison", "population-arrival bounds",
            "prospective fate audit", "joint kinetic decision"), environment="base",
        operations=tuple(WorkflowOperation("campaign experiment-" + name, description, ()) for name, description in (
            ("prepare", "bind original complete molecular evidence"), ("author", "freeze source-conditioned analysis"),
            ("run", "calculate the selected molecular receiver"), ("read", "read retained observations and decisions"),
            ("recover", "recover the original analysis without native replay"))), inputs=(),
        input_availability="Supply source-bound observations from existing molecular readers or matched assays.",
        scientific_ceiling="Source-conditioned analysis. Physical support, simultaneous coverage and biological qualification remain separate.",
        first_missing_prerequisite="Select the completed original observations and their declared receiver.",
        guide="programmes/biology/photosynthesis/workflows/rubisco-response/foundations-chain.md",
        verification_owners=("tests/test_rubisco_foundations.py",)),
        "Source-conditioned molecular assessments with complete failure and alternative censuses", catalogue_order=49),))
