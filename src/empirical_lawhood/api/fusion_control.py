# SPDX-License-Identifier: MPL-2.0
"""Application entry for acquiring or reading the two registered fusion control studies."""

from pathlib import Path
import sys

from empirical_lawhood.api.application_context import application_storage
from empirical_lawhood.api.application_contracts import ApplicationContext
from empirical_lawhood.api.experiment_names import name_for_selection, native_selections
from empirical_lawhood.api.investigations import create_local_workspace
from empirical_lawhood.adapters.simulators.fusion_prospective_control.campaign import (
    StudyReport,
    design,
    run_campaign,
)
from empirical_lawhood.adapters.simulators.fusion_prospective_control.custody import (
    SEALED,
    StudyStore,
)
from empirical_lawhood.domains.fusion.prospective_control.design import (
    CURRENT,
    STUDIES,
    identity,
)
from empirical_lawhood.storage.numerical_provenance import implementation_binding
from empirical_lawhood.storage.run_source_admission import ensure_run_source_entry


def fusion_study(study, workspace, project, commit, *, acquire, verify_originals=False):
    study = native_selections("campaign fusion-control-run").get(study, study)
    if (
        study not in STUDIES
        or len(commit) != 40
        or any(c not in "0123456789abcdef" for c in commit)
    ):
        raise ValueError(
            "select a registered study and an exact lowercase public Git commit"
        )
    workspace, project = Path(workspace).absolute(), Path(project).resolve(strict=True)
    if acquire:
        binding = implementation_binding(project)
        if not binding.observed_checkout_clean or binding.observed_git_head != commit:
            raise ValueError(
                "run the study from the clean checkout at the selected public revision"
            )
        if not workspace.exists():
            create_local_workspace(
                workspace, project_root=project, maximum_parallel_tasks=1
            )
    context = ApplicationContext(
        "fusion.prospective",
        "Prospective simulator control",
        Path(sys.executable).absolute(),
        project,
        workspace / "operator-storage.json",
        maximum_parallel_tasks=1,
    )
    _, _, plane = application_storage(context, for_write=acquire)
    store = StudyStore.for_acquisition(plane, study, commit, acquire=acquire)
    if not acquire:
        report = store.read("report", StudyReport, SEALED)
        if report is None:
            raise ValueError(
                "no completed fusion report in this workspace for the selected study and commit"
            )
        receipt = store.receipt("report")
        if (
            receipt is None
            or receipt.implementation_commit != commit
            or report.run_id != store.run
            or report.design != design(study, commit)
            or store.manifest("report").materialization
            not in receipt.output_materializations
        ):
            raise ValueError(
                "the report differs from its assigned design or original receipt"
            )
        if verify_originals:
            verify_report_products(store, report)
        return report
    protocol = design(study, commit)
    ensure_run_source_entry(
        project_root=project,
        artifact_writer=plane,
        run_id=store.run,
        expected_commit=commit,
        invocation=("campaign.fusion-control-run", study),
        source_bindings=(identity("design", protocol),),
    )
    from empirical_lawhood.adapters.simulators.fusion_prospective_control.native import (
        CurrentSource,
        HeatingSource,
    )

    source = (CurrentSource if study == CURRENT else HeatingSource)(project)
    return run_campaign(study, store, binding.code_sources_sha256, source)


def read_fusion_report(path, study, commit, expected_digest):
    """Authenticate a deposited canonical report and recompute its paired readout on any host."""
    from empirical_lawhood.domains.fusion.prospective_control.evaluation import (
        Roster,
        comparisons,
    )
    from empirical_lawhood.science.records.decoding import (
        decode_canonical_bytes_with_identity,
    )
    from empirical_lawhood.storage.bounded_io import read_bounded_bytes

    study = native_selections("campaign fusion-control-run").get(study, study)
    if study not in STUDIES or not expected_digest:
        raise ValueError(
            "select the registered study and the report SHA-256 from the deposit"
        )
    maximum = 64 * 1024**2
    raw = read_bounded_bytes(Path(path), maximum_bytes=maximum)
    report = decode_canonical_bytes_with_identity(
        raw, StudyReport, maximum_bytes=maximum, expected_sha256=expected_digest
    ).record
    if report.design != design(study, commit):
        raise ValueError(
            "the deposited report belongs to a different study, source or preparation roster"
        )
    assignments = tuple(dict.fromkeys(row.assignment for row in report.rows))
    roster = Roster(report.qualification, assignments)
    if (
        identity("roster", roster) != report.roster
        or comparisons(study, report.rows) != report.comparisons
    ):
        raise ValueError(
            "the deposited assignments or their paired scores differ from the original report"
        )
    return report


def verify_report_products(store, report):
    """Reopen the original native, controller and qualification publications without simulator contact."""
    references = [
        report.roster,
        report.nomination,
        report.qualification,
        *report.held_out.panel_ids,
    ]
    for row in report.rows:
        references.extend((row.acquisition, row.tick))
        if row.assignment.issue:
            issued = row.assignment.issue
            references.extend((issued.proposal, issued.compiled, issued.commitment))
    for cost in report.costs:
        references.extend((identity(cost.task + ".cost", cost), *cost.originals))
        receipt = store.receipt(cost.task)
        publication = store.manifest(cost.task)
        if (
            receipt is None
            or publication is None
            or receipt.implementation_commit != store.sha
            or receipt.output_materializations != (publication.materialization,)
            or receipt.output_logical_artifacts != (publication.logical,)
        ):
            raise ValueError(f"missing or substituted contact receipt for {cost.task}")
    for ref in set(r for r in references if r is not None):
        m = store.manifest(ref.object_id)
        if (
            m is None
            or m.logical.content_sha256 != ref.object_fingerprint
            or m.logical.payload_schema != ref.object_schema
        ):
            raise ValueError(f"missing or substituted original record {ref.object_id}")


def report_summary(report):
    experiment = name_for_selection("campaign fusion-control-run", report.design.study)
    return {
        "experiment_id": experiment.experiment_id,
        "programme": experiment.programme,
        "title": experiment.title,
        "protocol_revision": "sha256:" + report.design.fingerprint(),
        "run_id": report.run_id,
        "study": report.design.study,
        "source_commit": report.design.commit,
        "producing_commit": report.design.commit,
        "report_sha256": report.fingerprint(),
        "source_ready": report.source.ready,
        "source_reasons": report.source.reasons,
        "held_out_passed": sum(report.held_out.within_bounds),
        "held_out_assigned": len(report.held_out.panel_ids),
        "qualification_reasons": report.held_out.reasons,
        "law_qualification": report.qualification.to_document(),
        "response_law": report.response_law.to_document()
        if report.response_law
        else None,
        "assigned_preparations": len(report.design.preparations),
        "policy_view_returns": len(report.rows),
        "comparisons": [row.to_document()["value"] for row in report.comparisons],
    }
