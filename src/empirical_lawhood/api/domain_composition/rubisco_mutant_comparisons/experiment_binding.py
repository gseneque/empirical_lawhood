# SPDX-License-Identifier: MPL-2.0
from empirical_lawhood.adapters.physical.rubisco_kinetics.mutant_study.extension import (
    PROTOCOL,
    Selection,
    StageReturn,
)
from empirical_lawhood.execution.experiment_preparation import ExperimentRuntimeBinding


def read_result(*, products, specification, **kwargs):
    from empirical_lawhood.adapters.physical.rubisco_kinetics.mutant_study.execution import (
        verify_stage,
    )

    node = specification.node_id
    value = products["records"].get(node, {}).get(node + ".product")
    if value is None:
        return {"scientific_completion": "INCOMPLETE"}
    if type(value) is not StageReturn or value.selection != specification:
        raise PermissionError("scientific return differs from its issued selection")
    verify_stage(value)
    return {
        "scientific_completion": "COMPLETED",
        "phase": specification.phase,
        "retained": value.to_document(),
    }


EXPERIMENT_RUNTIME_BINDING = ExperimentRuntimeBinding(
    PROTOCOL,
    None,
    read_development_result=read_result,
    specification_schema=Selection.SCHEMA,
)
