# SPDX-License-Identifier: MPL-2.0
"""Public environment and workflow facts for observed cost comparison."""
from dataclasses import replace

from empirical_lawhood.execution.discovery_descriptors import EnvironmentDeclaration
from empirical_lawhood.execution.installation_descriptors import WorkflowInstallationDeclaration
from empirical_lawhood.execution.workflow_descriptors import Workflow, WorkflowDeclaration, WorkflowOperation

environments = (EnvironmentDeclaration(route_id="equal-service", python_version="3.11.14",
    distribution_versions=(), lock_path="uv.lock", python_implementation="CPython", descriptor_version="1.0.0",
    dependency_groups=(), supported_platforms=(("Linux", "x86_64"),)),)
workflows = (WorkflowDeclaration(Workflow(workflow_id="equal-service-comparison", title="Compare measured cost at equal service",
    kind="supplied observed scientific cost analysis", substrates=("original paired work accounts",),
    methods=("causal policy access", "paired bounded-cost uncertainty", "actual reuse accounting"), environment="base",
    operations=tuple(WorkflowOperation("campaign experiment-" + name, meaning, ()) for name, meaning in (
        ("prepare", "bind original costs and complete paired service"), ("author", "retain the selected comparison"),
        ("run", "assess actual measured cost and missingness"), ("read", "read original comparison without recomputation"),
        ("recover", "recover original completed work"))), inputs=(),
    input_availability="Supply canonical comparison data using api.equal_service.create_inputs.",
    scientific_ceiling="Observed service costs. No unobserved counterfactual or biological qualification.",
    first_missing_prerequisite="Select original work, commitments, service assessments and external workspace.",
    guide="programmes/foundations/reusable-service/workflows/equal-service/guide.md",
    verification_owners=("tests/test_equal_service.py",)), "Observed equal-service analysis", catalogue_order=58),)
installations = (WorkflowInstallationDeclaration(workflow_id="equal-service-comparison", profile_id="standard",
    adapter_module="empirical_lawhood.methods.equal_service", adapter_version="1.0.0", controller_environment="equal-service",
    workers=(), external_software=(), source_prerequisites=("Original measured comparison inputs.",),
    continuing_source_prerequisites=(), descriptor_version="1.0.0"),)

# The archive application issues domain-specific work before passing its two observed
# uses to the same native comparison as an authored equal-service experiment.
archive = WorkflowDeclaration(
    replace(workflows[0].workflow,
            workflow_id="archive-service", title="Reproduce the two archive receivers",
            substrates=("paired Arctic model outputs", "archived EPW eigenvalue curves"),
            methods=("finite decision panels", "strict temperature gates", "measured equal service"),
            input_availability="The source guide maps the original two tables and 240 curves to a relocatable input kit.",
            first_missing_prerequisite="Select an authenticated input kit and a fresh external study workspace.",
            scientific_ceiling="Two retrospective receiver studies. Repeated uses within each archive share a dependence root.",
            guide="programmes/foundations/reusable-service/workflows/archive-service/guide.md",
            verification_owners=("tests/test_archive_services.py", "tests/test_archive_portfolio.py")),
    "Retrospective archive decisions and measured service cost", catalogue_order=59)
workflows = (*workflows, archive)
installations = (*installations, replace(installations[0], workflow_id="archive-service",
    source_prerequisites=("Two bound tables and the original workchain curves.",
                          "The complete portfolio also needs the selected historical archives and R environment.")))
