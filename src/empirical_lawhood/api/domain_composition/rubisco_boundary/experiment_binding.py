# SPDX-License-Identifier: MPL-2.0
from empirical_lawhood.domains.rubisco.rubisco_boundary.records import PROTOCOL_ID,BoundarySpecification
from empirical_lawhood.execution.experiment_preparation import ExperimentRuntimeBinding


def read_result(**kwargs):
    from empirical_lawhood.api.rubisco_boundary import read_result as read
    return read(**kwargs)


EXPERIMENT_RUNTIME_BINDING=ExperimentRuntimeBinding(PROTOCOL_ID,None,read_development_result=read_result,specification_schema=BoundarySpecification.SCHEMA)
