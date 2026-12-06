# SPDX-License-Identifier: MPL-2.0
"""Public facts for supplied local-exposure evidence and causal prediction."""
from empirical_lawhood.execution.workflow_descriptors import Workflow, WorkflowDeclaration, WorkflowInput, WorkflowOperation
from empirical_lawhood.execution.discovery_descriptors import EnvironmentDeclaration
from empirical_lawhood.execution.installation_descriptors import WorkflowInstallationDeclaration

_EXPOSED = WorkflowInput('programmes/biology/photosynthesis/workflows/rubisco-boundary/exposed-example.json',
                         'Exposed analytical software fixture', 'rubisco-boundary.definition.v1')

WORKFLOW_DECLARATIONS=(WorkflowDeclaration(Workflow(
    workflow_id='rubisco-boundary',title='Local Rubisco exposure and prospective delivery',
    kind='source-bound supplied-evidence analysis',substrates=('independent assay preparations with original clocks',),
    methods=('causal delivery and predicted consumption','independent local-exposure and mass-balance assessment'),
    environment='rubisco-boundary',operations=tuple(WorkflowOperation('campaign experiment-'+op,description,
        (_EXPOSED.path,) if op == 'prepare' else ()) for op,description in (
        ('prepare','bind original supplied assay evidence'),('author','freeze causal inputs and assessment operands'),
        ('run','issue forecasts then assess independent observations'),('read','read original retained findings'),('recover','recover original attempts'))),
    inputs=(_EXPOSED,),input_availability='Supply source-bound canonical evidence or use the exposed numerical fixture.',
    scientific_ceiling='Assessed supplied observations at declared uncertainty; no automatic biological qualification.',
    first_missing_prerequisite='Select actual assay records, sensitivity bounds, models, tolerances and clock.',
    guide='programmes/biology/photosynthesis/workflows/rubisco-boundary/guide.md',
    verification_owners=('tests/test_rubisco_boundary.py',)),
    'Source-bound local exposure and prospective delivery assessment',catalogue_order=87),)
ENVIRONMENTS=(EnvironmentDeclaration(route_id='rubisco-boundary',python_version='3.11.14',
    distribution_versions=(('numpy','2.4.6'),('scipy','1.17.1')),lock_path='uv.lock',python_implementation='CPython',
    descriptor_version='1.0.0',dependency_groups=(),supported_platforms=(('Linux','x86_64'),)),)
INSTALLATIONS=(WorkflowInstallationDeclaration(workflow_id='rubisco-boundary',profile_id='standard',
    adapter_module='empirical_lawhood.domains.rubisco.rubisco_boundary',adapter_version='1.0.0',
    controller_environment='rubisco-boundary',workers=(),external_software=(),
    source_prerequisites=('Select source-bound assay records and measured uncertainty.',),
    continuing_source_prerequisites=(),descriptor_version='1.0.0'),)
