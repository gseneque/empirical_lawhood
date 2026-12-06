# SPDX-License-Identifier: MPL-2.0
"""Operate the Galdieria single-edit study through EL's recursive wave services."""

from empirical_lawhood.api.study_requests import parse_study_selection

import argparse
import json
import tarfile
from hashlib import sha256
from pathlib import Path

from empirical_lawhood.api.investigations import create_investigation_service
from empirical_lawhood.api.recursive_authoring import (
    author_recursive_wave,
    explain_recursive_draft,
)
from empirical_lawhood.api.recursive_contributions import (
    authenticate_recursive_contribution,
    export_recursive_contribution,
)
from empirical_lawhood.api.recursive_execution import (
    read_recursive_wave,
    run_recursive_wave,
)
from empirical_lawhood.design.recursive_input_origins import (
    RecursiveInputOrigin,
    RecursiveInputOriginKind,
    RecursiveInputOrigins,
)
from empirical_lawhood.domains.rubisco.rubisco_portfolio_inquiry import (
    recursive_translation,
    science,
)
from empirical_lawhood.domains.rubisco.rubisco_portfolio_inquiry.source_manifest import (
    SOURCE_MANIFEST,
)
from empirical_lawhood.storage.contracts.artifacts import (
    ArtifactProfile,
    ArtifactWriteRequest,
)


def original_portfolio(archive):
    originals = {}
    with tarfile.open(archive, "r:gz") as source:
        names = source.getnames()
        for key, filename, size, digest in SOURCE_MANIFEST:
            name = f"macro/{key}--{filename}"
            member = source.getmember(name)
            if names.count(name) != 1 or not member.isfile() or member.size != size:
                raise ValueError(f"Incorrect original member {name}")
            raw = source.extractfile(member).read(size + 1)
            if sha256(raw).hexdigest() != digest:
                raise ValueError(f"Source hash mismatch for {name}")
            originals[key] = raw
    base = science.source_audit_from_bytes(originals, candidate_ids=("gp.wt",))
    roster = science.complete_candidate_roster(base)
    return science.source_audit_from_bytes(originals, candidate_ids=tuple(v.candidate_id for v in roster))


def source_wave(plane, project, directory, archive):
    audit = original_portfolio(archive)
    draft = recursive_translation.supply_draft(audit, draft_id="draft.gp-single-edit.source")
    (external,) = draft.external_inputs
    root = Path(plane.root.contract.canonical_path)
    relative = "frontier-inputs/portfolio.json"
    plane.write(ArtifactWriteRequest(external.logical_artifact_id, relative, audit.SCHEMA,
        ArtifactProfile.CANONICAL_JSON, "application/json", draft.draft_id, "frontier-inputs",
        audit.canonical_bytes(), external.visibility_ceiling, (), external.outcome_access))
    origins = RecursiveInputOrigins((RecursiveInputOrigin(external.input_id, RecursiveInputOriginKind.SOURCE,
        audit.fingerprint(), external.scientific_role),))
    explain_recursive_draft(draft)
    author_recursive_wave(draft=draft, project_root=project, artifact_writer=plane, output_dir=directory,
        input_bindings=((external.input_id, root / relative),), origins=origins)


def cold_read(plane, directory, contribution, output):
    from empirical_lawhood.domains.rubisco.single_edit_frontier.records import (
        FrontierAssessment,
    )
    manifest = authenticate_recursive_contribution(directory=contribution, artifact_writer=plane)[2]
    report, products, draft, _ = read_recursive_wave(directory=directory, artifact_writer=plane,
        include_products=True, terminal_product_format="references")
    if (draft.contribution_parents != (manifest,) or report["status"] != "SUCCEEDED"
            or report["operational_terminal"] != "AUTHENTICATED" or len(report["connection_assessments"]) != 2):
        raise ValueError("Cold read requires the original contribution, complete operations and both assessments")
    index = {}
    if output is not None:
        output.mkdir(parents=True, exist_ok=True)

    def retain(name, raw):
        index[name] = sha256(raw).hexdigest()
        if output is not None:
            path = output / name
            if path.exists() and path.read_bytes() != raw:
                raise ValueError(f"Existing reading copy differs from original {name}")
            path.write_bytes(raw)

    rows = []
    for task, values in products["records"].items():
        record, = values.values()
        receipt = products["receipts"][task]
        name = task.rsplit(".", 1)[1]
        retain(name + ".json", record.canonical_bytes())
        retain(name + "-receipt.json", receipt.canonical_bytes())
        if type(record) is FrontierAssessment:
            rows.append(record)
    assessment, = rows
    retain("parent-contribution.json", manifest.canonical_bytes())
    retain("cold-read.json", (json.dumps(report, indent=2, sort_keys=True) + "\n").encode())
    print(json.dumps({"run": report["run_id"], "status": report["status"],
        "receipts": len(products["receipts"]), "decision": assessment.target_decision,
        "contribution": manifest.contribution_id, "digests": index}, indent=2), flush=True)


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("phase", choices=("source", "frontier", "read"))
    parser.add_argument("--project", type=Path, required=True)
    parser.add_argument("--profile", type=Path, required=True)
    parser.add_argument("--archive", type=Path)
    parser.add_argument("--evidence-output", type=Path, help="Directory for exact reading copies from a cold read.")
    parser.add_argument("--wave-name", default="frontier", help="Frontier wave directory in the selected workspace.")
    args = parse_study_selection(parser, argv)
    project = args.project.resolve()
    service = create_investigation_service(project_root=project, operator_profile=args.profile)
    plane = service.artifact_writer
    root = Path(plane.root.contract.canonical_path)
    if not args.wave_name.isidentifier():
        raise ValueError("Select a plain frontier wave directory name")
    directory = root / ("source" if args.phase == "source" else args.wave_name)
    contribution = root / "source-contribution"
    if args.phase == "read":
        return cold_read(plane, directory, contribution, args.evidence_output)
    if not directory.exists():
        if args.phase == "source":
            source_wave(plane, project, directory, args.archive or
                project / "tests/fixtures/rubisco/nomination/source-operands.tar.gz")
        else:
            from empirical_lawhood.domains.rubisco.single_edit_frontier.design import (
                frontier_draft,
            )
            manifest = authenticate_recursive_contribution(directory=contribution, artifact_writer=plane)[2]
            draft, origins = frontier_draft(manifest)
            explain_recursive_draft(draft)
            author_recursive_wave(draft=draft, project_root=project, artifact_writer=plane,
                output_dir=directory, contribution_dir=contribution, origins=origins)
    run = run_recursive_wave(directory=directory, project_root=project, artifact_writer=plane,
        terminal_product_format="compact")
    print(json.dumps({"phase": args.phase, "status": run["status"], "run": run["run_id"],
        "new_native_contacts": run["new_native_contact_count"]}), flush=True)
    if run["status"] != "SUCCEEDED":
        raise RuntimeError(str(run.get("task_census", run["status"]))[:1800])
    if args.phase == "source" and not contribution.exists():
        export_recursive_contribution(directory=directory, output_dir=contribution,
            project_root=project, artifact_writer=plane)
        authenticate_recursive_contribution(directory=contribution, artifact_writer=plane)
