# SPDX-License-Identifier: MPL-2.0
"""Static installation facts for pure molecular assessment."""
from empirical_lawhood.execution.discovery_descriptors import EnvironmentDeclaration
from empirical_lawhood.execution.installation_descriptors import WorkflowInstallationDeclaration

ENVIRONMENT_DECLARATIONS = (EnvironmentDeclaration(route_id="rubisco-foundations", python_version="3.11.14",
    distribution_versions=(), lock_path="uv.lock", python_implementation="CPython", descriptor_version="1.0.0",
    dependency_groups=(), supported_platforms=(("Linux", "x86_64"),)),)

WORKFLOW_INSTALLATIONS = (WorkflowInstallationDeclaration(workflow_id="rubisco-foundations", profile_id="standard",
    adapter_module="empirical_lawhood.domains.rubisco.rubisco_foundations", adapter_version="1.0.0",
    controller_environment="rubisco-foundations", workers=(), external_software=(),
    source_prerequisites=("Select complete canonical molecular evidence, original source identities and an explicit local or production profile.",),
    continuing_source_prerequisites=(), descriptor_version="1.0.0"),)
