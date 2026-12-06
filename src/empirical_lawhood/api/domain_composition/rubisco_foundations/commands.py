# SPDX-License-Identifier: MPL-2.0
"""Select molecular sources and use the existing native or assessment lifecycle."""
from __future__ import annotations

from empirical_lawhood.api.study_requests import parse_study_selection

import argparse
import json
from pathlib import Path


def main(argv=None, *, project_root=None):
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--project-root", type=Path, default=project_root or Path.cwd())
    sub = parser.add_subparsers(dest="action", required=True)
    fixture = sub.add_parser("example", help="Write an explicitly disclosed numerical input fixture")
    fixture.add_argument("--stage", choices=("surface", "population", "fate", "forecast"), required=True)
    fixture.add_argument("--output", type=Path, required=True)
    for name in ("prepare-force", "prepare-phase", "prepare-extraction", "compose-stage"):
        command = sub.add_parser(name)
        command.add_argument("--inputs", type=Path, required=True)
        command.add_argument("--output", type=Path, required=True)
    extract = sub.add_parser("extract-surface", help="Authenticate original force arrays and derive selected signed projections")
    extract.add_argument("--operator-profile", type=Path, required=True)
    extract.add_argument("--directory", type=Path, required=True)
    extract.add_argument("--inputs", type=Path, required=True)
    extract.add_argument("--output", type=Path, required=True)
    collection = sub.add_parser("read-collection", help="Read original equilibrium or physical first-passage acquisitions")
    collection.add_argument("--operator-profile", type=Path, required=True)
    collection.add_argument("--inputs", type=Path, required=True)
    collection.add_argument("--output", type=Path, required=True)
    analyze = sub.add_parser("analyze", help="Freeze supplied source observations and execute their selected assessment")
    analyze.add_argument("--evidence", type=Path, required=True)
    analyze.add_argument("--workspace", type=Path, required=True)
    analyze.add_argument("--workers", type=int, default=1)
    for name in ("author-native", "run-native", "read-native", "read", "recover"):
        command = sub.add_parser(name)
        command.add_argument("--operator-profile", type=Path, required=True)
        command.add_argument("--directory", type=Path, required=True)
        if name == "author-native":
            command.add_argument("--job", type=Path, required=True)
            command.add_argument("--work-directory", type=Path, required=True)
        if name == "run-native":
            command.add_argument("--workers", type=int, default=1)
    args = parse_study_selection(parser, argv)
    project = args.project_root.absolute()
    if args.action == "example":
        from empirical_lawhood.domains.rubisco.rubisco_foundations.examples import (
            example,
        )
        with args.output.open("xb") as stream:
            stream.write(example(args.stage).canonical_bytes())
        result = {"file": str(args.output.absolute()), "scope": "DISCLOSED_FIXTURE_NOT_MOLECULAR_EVIDENCE"}
    elif args.action == "prepare-force":
        from empirical_lawhood.api.domain_composition.rubisco_foundations.native_work import (
            prepare_force_inputs,
        )
        result = prepare_force_inputs(inputs_path=args.inputs, output_path=args.output)
    elif args.action == "prepare-phase":
        from empirical_lawhood.api.domain_composition.rubisco_foundations.native_work import (
            prepare_phase_inputs,
        )
        result = prepare_phase_inputs(inputs_path=args.inputs, output_directory=args.output)
    elif args.action == "compose-stage":
        from empirical_lawhood.api.domain_composition.rubisco_foundations.compose import (
            compose_stage,
        )
        result = compose_stage(inputs_path=args.inputs, output_path=args.output)
    elif args.action == "prepare-extraction":
        from empirical_lawhood.api.domain_composition.rubisco_foundations.native_extraction import (
            prepare_surface_extraction,
        )
        result = prepare_surface_extraction(inputs_path=args.inputs, output_directory=args.output)
    else:
        from empirical_lawhood.api.investigations import create_investigation_service
        if args.action == "analyze":
            from empirical_lawhood.api.domain_composition.rubisco_foundations.service import (
                create_inputs,
            )
            from empirical_lawhood.api.investigations import (
                create_local_workspace,
                experiment_preparation_report,
                prepare_investigation,
            )
            workspace = create_local_workspace(args.workspace, project_root=project, maximum_parallel_tasks=args.workers)
            selected = create_inputs(evidence_path=args.evidence, project_root=project,
                output_directory=workspace.scratch_root / "inputs")
            service = create_investigation_service(project_root=project, operator_profile=workspace.profile_path)
            preparation = prepare_investigation(service, specification_path=Path(selected["specification"]),
                source_selection_path=Path(selected["sources"]), environment_id="environment.rubisco-foundations.base")
            result = experiment_preparation_report(preparation)
            if not preparation.executable:
                print(json.dumps(result, indent=2))
                return 2
            directory = workspace.artifact_root / "molecular-assessment"
            service.author(preparation=preparation, output_dir=directory)
            service.run(directory=directory, maximum_parallel_tasks=args.workers)
            result = service.read(directory=directory)
            result = {"workspace": str(args.workspace.absolute()), "directory": str(directory),
                "operator_profile": str(workspace.profile_path), "result": result}
        else:
            service = create_investigation_service(project_root=project, operator_profile=args.operator_profile)
            if args.action == "extract-surface":
                from empirical_lawhood.api.domain_composition.rubisco_foundations.native_extraction import (
                    extract_surface_from_wave,
                )
                result = extract_surface_from_wave(directory=args.directory, artifact_writer=service.artifact_writer,
                    inputs_path=args.inputs, output_directory=args.output)
            elif args.action == "read-collection":
                from empirical_lawhood.api.domain_composition.rubisco_foundations.native_collection import (
                    read_native_collection,
                )
                result = read_native_collection(inputs_path=args.inputs, artifact_writer=service.artifact_writer,
                    output_directory=args.output)
            elif args.action == "author-native":
                from empirical_lawhood.api.domain_composition.rubisco_foundations.native_work import (
                    author_native_job,
                )
                result = author_native_job(job_path=args.job, project_root=project, work_directory=args.work_directory,
                    artifact_writer=service.artifact_writer, output_dir=args.directory)
            elif args.action == "run-native":
                from empirical_lawhood.api.recursive_execution import run_recursive_wave
                result = run_recursive_wave(directory=args.directory, project_root=project,
                    artifact_writer=service.artifact_writer, maximum_parallel_tasks=args.workers)
            elif args.action == "read-native":
                from empirical_lawhood.api.recursive_execution import (
                    read_recursive_wave,
                )
                result = read_recursive_wave(directory=args.directory, artifact_writer=service.artifact_writer)
            else:
                result = getattr(service, args.action)(directory=args.directory)
    print(json.dumps(result, indent=2, default=lambda value: value.to_document() if hasattr(value, "to_document") else str(value)))
    return 0
