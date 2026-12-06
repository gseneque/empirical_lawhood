# SPDX-License-Identifier: MPL-2.0
"""Prepare original measured comparison inputs and read retained outputs."""
from empirical_lawhood.api.study_requests import parse_study_selection

from hashlib import sha256
from pathlib import Path
from empirical_lawhood.methods.equal_service.extension import ComparisonConfig, ComparisonResult
from empirical_lawhood.methods.equal_service.protocol import PROTOCOL_ID, MAX_BYTES, specification_for, draft_for
from empirical_lawhood.science.records.decoding import decode_canonical_bytes
from empirical_lawhood.science.records.status import OperationalStatus
from empirical_lawhood.storage.bounded_io import read_bounded_bytes
from empirical_lawhood.design.experiment_inputs import ExperimentInputBinding, ExperimentInputSelection


def create_inputs(*, analysis_path, project_root, output_directory, cost_sources=None):
    from empirical_lawhood.api.recursive_authoring import implementation_binding
    raw = read_bounded_bytes(Path(analysis_path), maximum_bytes=MAX_BYTES)
    analysis = decode_canonical_bytes(raw, ComparisonConfig, maximum_bytes=MAX_BYTES)
    if analysis.evidence_scope == "ORIGINAL_MEASURED_WORK":
        if cost_sources is None:
            raise ValueError("original cost analysis requires its retained account source map")
        validate_original_costs(analysis, cost_sources=cost_sources, project_root=project_root)
    spec = specification_for(analysis)
    sources = ExperimentInputSelection("inputs." + spec.specification_id, PROTOCOL_ID,
        (ExperimentInputBinding("analysis", spec.analysis, "analysis.json", len(raw)),))
    source = implementation_binding(project_root)
    destination = Path(output_directory).absolute()
    destination.mkdir(parents=True, exist_ok=False)
    for name, data in (("analysis.json", raw), ("specification.json", spec.canonical_bytes()),
                       ("sources.json", sources.canonical_bytes()), ("source-snapshot.json", source.canonical_bytes())):
        with (destination / name).open("xb") as stream:
            stream.write(data)
    return {"specification": str(destination / "specification.json"), "sources": str(destination / "sources.json"),
            "environment_id": "equal-service", "scope": "OBSERVED_COST_NOT_QUALIFICATION"}


def read_result(*, directory, artifact_writer, specification, instance, payloads, report, products, draft, plan, allow_partial=False):
    if instance.specification != specification.identity or report.get("run_id") != plan.source_plan.object_id:
        raise PermissionError("cost read changes original specification/run")
    base = {"namespace": "equal-service", "scientific_reconstruction_performed": False, "native_acquisition_performed": False}
    if allow_partial or report.get("typed_product_validation") == "DEFERRED":
        return {**base, "scientific_completion": "DEFERRED"}
    key = "experiment-source-" + sha256(specification.analysis.object_id.encode()).hexdigest() + ".json"
    analysis = decode_canonical_bytes(payloads[key], ComparisonConfig, maximum_bytes=MAX_BYTES)
    expected = draft_for(specification, analysis)
    if draft != expected or set(t.task_id for t in plan.tasks) != set(expected.selected_operation_ids):
        raise PermissionError("cost read changes original complete comparison")
    task, = expected.selected_operation_ids
    receipt = products["receipts"].get(task)
    if receipt is None or receipt.operational_status is not OperationalStatus.SUCCEEDED:
        return {**base, "scientific_completion": "INCOMPLETE"}
    product = products["records"].get(task, {}).get(task + ".result")
    if type(product) is not ComparisonResult or product.configuration != specification.analysis:
        raise PermissionError("cost read substitutes an original typed result")
    return {**base, "scientific_completion": "COMPLETED", "result": product.to_document()}


def acquisition_from_retained_account(*, acquisition_id, result_id, available_index, outcome, directory, artifact_writer):
    """Project an authenticated original account; omitted measurements stay unknown."""
    from empirical_lawhood.api.work_costs import read_work_cost_account
    from empirical_lawhood.methods.equal_service.extension import Acquisition, MeasuredCost, METRICS
    original = read_work_cost_account(directory=Path(directory), artifact_writer=artifact_writer)
    account, summary = original["account"], original["summary"]
    values = tuple(MeasuredCost(name, summary["billed_usd"] if name == "BILLED_USD"
                               else summary["quantities"].get(name, {}).get("value")) for name in METRICS)
    return Acquisition(acquisition_id, result_id, available_index, account.identity, values, outcome), account


def validate_original_costs(analysis, *, cost_sources, project_root):
    """Authenticate every selected account and reject overlapping physical work."""
    from empirical_lawhood.api.investigations import create_investigation_service
    rows = (*analysis.acquisitions, *(d.overhead for c in analysis.cases for d in c.deliveries if d.overhead is not None))
    if set(cost_sources) != {row.acquisition_id for row in rows}:
        raise ValueError("cost sources must cover all acquisitions and known overhead exactly once")
    services, physical = {}, set()
    bills = []
    for row in rows:
        source = cost_sources[row.acquisition_id]
        if type(source) is not dict or set(source) != {"operator_profile", "directory"}:
            raise ValueError("each cost source needs its original profile and retained account directory")
        profile = str(Path(source["operator_profile"]).absolute())
        if profile not in services:
            services[profile] = create_investigation_service(project_root=Path(project_root), operator_profile=Path(profile))
        projected, account = acquisition_from_retained_account(acquisition_id=row.acquisition_id, result_id=row.result_id,
            available_index=row.available_index, outcome=row.outcome, directory=source["directory"],
            artifact_writer=services[profile].artifact_writer)
        if projected != row:
            raise ValueError("selected cost values differ from the authenticated measured account")
        for work in account.work:
            key = work.subject.object_fingerprint
            if key in physical:
                raise ValueError("comparison accounts overlap the same original physical work")
            physical.add(key)
        for bill in account.billing_windows:
            from datetime import datetime
            start, end = datetime.fromisoformat(bill.started_at_utc), datetime.fromisoformat(bill.ended_at_utc)
            if any(resource == bill.resource_id and max(start, s) < min(end, e) for resource, s, e in bills):
                raise ValueError("comparison accounts overlap an original provider billing interval")
            bills.append((bill.resource_id, start, end))


def main(argv=None):
    import argparse
    import json
    from empirical_lawhood.api.investigations import create_local_workspace, create_investigation_service, prepare_investigation, experiment_preparation_report
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("operation", choices=("prepare", "run", "read", "recover"))
    parser.add_argument("--workspace", type=Path, required=True)
    parser.add_argument("--project-root", type=Path, default=Path(__file__).resolve().parents[3])
    parser.add_argument("--analysis", type=Path)
    parser.add_argument("--cost-sources", type=Path)
    args = parse_study_selection(parser, argv)
    workspace = args.workspace.absolute()
    profile = workspace / "operator-storage.json"
    if args.operation == "prepare" and not profile.exists():
        create_local_workspace(workspace, project_root=args.project_root)
    service = create_investigation_service(project_root=args.project_root, operator_profile=profile)
    inputs, authored = workspace / "artifacts" / "inputs", workspace / "artifacts" / "investigation"
    if args.operation == "prepare":
        if args.analysis is None:
            parser.error("prepare requires --analysis")
        source_map = None if args.cost_sources is None else json.loads(args.cost_sources.read_text())
        create_inputs(analysis_path=args.analysis, project_root=args.project_root, output_directory=inputs, cost_sources=source_map)
        prepared = prepare_investigation(service, specification_path=inputs / "specification.json",
            source_selection_path=inputs / "sources.json", environment_id="equal-service")
        print(json.dumps(experiment_preparation_report(prepared), indent=2))
        if not prepared.executable:
            return 2
        service.author(preparation=prepared, output_dir=authored)
    else:
        result = getattr(service, args.operation)(directory=authored)
        print(json.dumps(result, indent=2, default=str))
    return 0
