# SPDX-License-Identifier: MPL-2.0
"""Public source selection and original-result reading without new native calls."""
from hashlib import sha256
from pathlib import Path

from empirical_lawhood.domains.rubisco.rubisco_foundations import experiment
from empirical_lawhood.domains.rubisco.rubisco_foundations.records import MAX_BYTES, PROTOCOL_ID, MolecularAssessment, MolecularStageConfig
from empirical_lawhood.storage.bounded_io import read_bounded_bytes
from empirical_lawhood.science.records.decoding import decode_canonical_bytes
from empirical_lawhood.science.records.status import OperationalStatus
from empirical_lawhood.design.experiment_inputs import ExperimentInputBinding, ExperimentInputSelection


def create_inputs(*, evidence_path, project_root, output_directory):
    """Copy complete canonical original evidence and derive its exact specification."""
    from empirical_lawhood.api.recursive_authoring import implementation_binding
    destination = Path(output_directory).absolute()
    if destination.exists():
        raise FileExistsError("molecular input selection requires a fresh destination")
    raw = read_bounded_bytes(Path(evidence_path), maximum_bytes=MAX_BYTES)
    evidence = decode_canonical_bytes(raw, MolecularStageConfig, maximum_bytes=MAX_BYTES)
    specification = experiment.specification_for(evidence)
    sources = ExperimentInputSelection("inputs.rubisco-foundations." + specification.fingerprint(), PROTOCOL_ID,
        (ExperimentInputBinding("evidence", evidence.identity, "evidence.json", len(raw)),))
    snapshot = implementation_binding(project_root)
    payloads = {"evidence.json": raw, "specification.json": specification.canonical_bytes(),
        "sources.json": sources.canonical_bytes(), "source-snapshot.json": snapshot.canonical_bytes()}
    destination.mkdir(parents=True, exist_ok=False)
    for name, value in payloads.items():
        (destination / name).write_bytes(value)
    return {"specification": str(destination / "specification.json"), "sources": str(destination / "sources.json"),
        "source_snapshot": str(destination / "source-snapshot.json"), "stage": evidence.stage,
        "new_native_calls": 0, "biological_qualification": "NOT_ESTABLISHED"}


def read_result(*, directory, artifact_writer, specification, instance, payloads, report, products, draft, plan, allow_partial=False):
    if type(specification) is not experiment.MolecularSpecification or instance.specification != specification.identity:
        raise PermissionError("molecular retained read substitutes its original specification")
    base = {"stage": specification.stage, "independent_parent_ids": specification.independent_parent_ids,
        "new_native_calls": 0, "scientific_reconstruction_performed": False,
        "biological_qualification": "NOT_ESTABLISHED"}
    if allow_partial or report.get("typed_product_validation") == "DEFERRED":
        return {**base, "scientific_completion": "DEFERRED"}
    name = "experiment-source-" + sha256(specification.evidence.object_id.encode()).hexdigest() + ".json"
    evidence = decode_canonical_bytes(payloads[name], MolecularStageConfig, maximum_bytes=MAX_BYTES)
    experiment.bind_inputs(specification, {"evidence": evidence})
    task = "rubisco-foundations.assess"
    if set(t.task_id for t in plan.tasks) != {task} or report.get("run_id") != plan.source_plan.object_id:
        raise PermissionError("molecular retained read changes its original task or run census")
    receipt = products["receipts"].get(task)
    if receipt is None or receipt.operational_status is not OperationalStatus.SUCCEEDED:
        return {**base, "scientific_completion": "INCOMPLETE"}
    result = products["records"].get(task, {}).get(task + ".assessment")
    if (type(result) is not MolecularAssessment or result.selection != evidence.identity
            or receipt.task_id != task or receipt.run_id != plan.source_plan.object_id):
        raise PermissionError("molecular retained result lost its original producing receipt or exact evidence")
    return {**base, "scientific_completion": "COMPLETED", "assessment": result.to_document()}
