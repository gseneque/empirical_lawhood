# SPDX-License-Identifier: MPL-2.0
"""Supported native panel operations and custody for the recursive materials search."""
from empirical_lawhood.execution.installation_descriptors import WorkflowInstallationDeclaration
from empirical_lawhood.execution.workflow_descriptors import Workflow, WorkflowDeclaration, WorkflowOperation

WORKFLOW_DECLARATIONS = (WorkflowDeclaration(
    Workflow(workflow_id="superconductivity-recursive-search", title="Recursive superconductivity screening",
        kind="retrospective archive screening and matched policy comparison",
        substrates=("archived EPW curves", "Cerqueira crystalline phases", "historical materials benchmark"),
        methods=("costed prerequisite search", "native supplier and parent panels", "matched phase repair"),
        environment="locked CPU environment; four workers, optional crystallographic and historical benchmark runtimes",
        operations=(
            WorkflowOperation("campaign recursive-author", "author the supplier or receiving threshold panel", ()),
            WorkflowOperation("campaign recursive-development-run", "execute or resume an authored panel", ()),
            WorkflowOperation("campaign recursive-development-result", "authenticate the original terminal panel", ())),
        inputs=(), input_availability="The paper contains 240 curves; full replay also requires the selected portfolio and historical benchmark.",
        scientific_ceiling="Archived phase and workchain returns at the registered strict threshold, with missing outcomes retained.",
        first_missing_prerequisite="Select the original portfolio and operator profile, or use the portable reviewer selection.",
        guide="programmes/materials/superconductivity/workflows/recursive-search/guide.md",
        verification_owners=("tests/test_superconductivity_recursive_search.py", "tests/test_superconductivity_archive_investigations.py")),
    "Costed search over existing materials archives", catalogue_order=79),)

WORKFLOW_INSTALLATIONS = (WorkflowInstallationDeclaration(
    workflow_id="superconductivity-recursive-search", profile_id="standard",
    adapter_module="empirical_lawhood.domains.materials.superconductivity",
    adapter_version="1.0.0", controller_environment="base", workers=(), external_software=(),
    source_prerequisites=("Retained portfolio for historical reads or the released reviewer packet for offline checks.",),
    continuing_source_prerequisites=("Full replay requires the authorized historical materials evaluator and data.",),
    descriptor_version="1.0.0"),)
