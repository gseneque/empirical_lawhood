# SPDX-License-Identifier: MPL-2.0
"""Command operands for the registered study operations."""

from hashlib import sha256
from pathlib import Path
from tempfile import TemporaryDirectory
import argparse
import json
import os
import subprocess

from empirical_lawhood.api.study_requests import parse_study_selection
from empirical_lawhood.api.experiment_names import name_for_selection, native_selections


def reproduce(argv=None):
    from empirical_lawhood.api.preparation_reuse_operands import (
        STUDIES,
        WORKFLOW,
        export_recursive_inputs,
        rebuild_released_archive,
    )
    from empirical_lawhood.api.preparation_reuse_reproduction import (
        reproduce_preparation_reuse,
    )

    parser = argparse.ArgumentParser(description='Checkout entry point for the R23–R27 exposed scientific reproduction.')
    names = native_selections("matrix.preparation-reuse")
    parser.add_argument("--study", choices=(*names, *STUDIES, "all"), default="all")
    parser.add_argument("--output-directory", required=True, type=Path)
    parser.add_argument(
        "--operand-directory", type=Path, default=Path.cwd() / WORKFLOW / "operands"
    )
    parser.add_argument(
        "--rebuild-archives",
        action="store_true",
        help="Repackage the disclosed source members using the release manifests.",
    )
    parser.add_argument(
        "--series-directory", type=Path, help="Source copy of the released R-series evidence."
    )
    parser.add_argument(
        "--tier2-directory", type=Path, help="Source copy of the original disclosed Tier 2 lineage."
    )
    parser.add_argument(
        "--export-recursive-inputs",
        action="store_true",
        help="Write the original R25 or R26 input selection for the supported recursive workflow.",
    )
    parser.add_argument(
        "--native-cohort",
        choices=("Q", "E", "calibration", "retained", "disjoint"),
        help="Reacquire a published R23 or R24 cohort from its frozen native inputs.",
    )
    parser.add_argument("--root-index", type=int, help="Select a single native root for a spot check.")
    parser.add_argument(
        "--from-seals",
        action="store_true",
        help="Recompute every R24 root from its original sealed control and reveal.",
    )
    parser.add_argument(
        "--workers", type=int, default=1, help="Independent workers for native replication or the R24 sealed-control read."
    )
    args = parse_study_selection(parser, argv)
    args.study = names.get(args.study, args.study)
    if args.from_seals and (args.rebuild_archives or args.study not in ("r24", "all")):
        parser.error("--from-seals selects R24 or all studies")
    if args.native_cohort and (
        args.study not in ("r23", "r24")
        or args.from_seals
        or args.rebuild_archives
        or args.export_recursive_inputs
    ):
        parser.error("Select one R23 or R24 cohort for a native replication")
    if args.root_index is not None and not args.native_cohort:
        parser.error("--root-index selects a native spot check")
    if args.workers < 1 or (args.workers != 1 and not (args.from_seals or args.native_cohort)):
        parser.error("Select a positive worker count for sealed reconstruction or native replication")
    if args.export_recursive_inputs:
        if (
            args.study not in ("r25", "r26")
            or args.rebuild_archives
            or args.from_seals
            or args.series_directory
            or args.tier2_directory
        ):
            parser.error("Select just R25 or R26 to export its closed recursive inputs")
        export_recursive_inputs(
            directory=args.operand_directory, study=args.study, destination=args.output_directory
        )
        return
    args.output_directory.mkdir(parents=True, exist_ok=True)
    sources = {
        k: v for k, v in (("series", args.series_directory), ("tier2", args.tier2_directory)) if v is not None
    }
    for study in STUDIES if args.study == "all" else (args.study,):
        if args.rebuild_archives:
            needed = {"series", "tier2"} if study == "r27" else {"series"}
            if not needed <= sources.keys():
                parser.error("Select the source directories identified in the operand manifest")
            output = args.output_directory / f"{study}.zip"
            rebuild_released_archive(
                directory=args.operand_directory, study=study, sources=sources, destination=output
            )
        else:
            if sources:
                parser.error("Source directories are used with --rebuild-archives")
            if args.native_cohort:
                from empirical_lawhood.api.preparation_reuse_native import reproduce_native_roots

                report = reproduce_native_roots(
                    study=study,
                    cohort=args.native_cohort,
                    directory=args.operand_directory,
                    root_index=args.root_index,
                    workers=args.workers,
                )
                selection = "all" if args.root_index is None else f"r{args.root_index:03d}"
                output = args.output_directory / f"{study}-{args.native_cohort}-{selection}.json"
            else:
                report = reproduce_preparation_reuse(
                    study=study,
                    operand_directory=args.operand_directory,
                    from_seals=args.from_seals and study == "r24",
                    workers=args.workers,
                )
                output = args.output_directory / f"{study}.json"
            raw = (json.dumps(report, sort_keys=True, indent=2, allow_nan=False) + "\n").encode()
            with TemporaryDirectory(dir=args.output_directory) as temporary:
                staged = Path(temporary) / "report"
                staged.write_bytes(raw)
                try:
                    output.hardlink_to(staged)
                except FileExistsError:
                    if output.read_bytes() != raw:
                        raise ValueError(f"Different result already exists at {output}") from None
        experiment = name_for_selection("matrix.preparation-reuse", study)
        print(experiment.experiment_id, study.upper(), sha256(output.read_bytes()).hexdigest(), output, flush=True)


PRODUCER_REVISIONS = {"r25": "2369c6236460b3f60551849985620c995f95febd",
                      "r26": "7aae07c0317035e773ee47207bd2933efeb31d18"}


def replay(argv=None):

    from empirical_lawhood.api.preparation_reuse_operands import open_released_operands, WORKFLOW

    parser = argparse.ArgumentParser(description="Replay R25 or R26 through its authenticated producer.")
    names = {k: v for k, v in native_selections("matrix.preparation-reuse").items() if v in PRODUCER_REVISIONS}
    parser.add_argument("study", choices=(*names, *PRODUCER_REVISIONS))
    parser.add_argument("operation", choices=("prepare", "run", "recover", "read"))
    parser.add_argument("--producer-checkout", type=Path, required=True)
    parser.add_argument("--producer-python", type=Path, required=True, help="Interpreter in the producer's locked environment.")
    parser.add_argument("--workspace", type=Path, required=True)
    parser.add_argument("--inputs", type=Path, help="Directory of exported recursive inputs for prepare.")
    parser.add_argument("--operand-directory", type=Path, default=Path.cwd() / WORKFLOW / "operands")
    parser.add_argument("--workers", type=int, default=8)
    args = parse_study_selection(parser, argv)
    args.study = names.get(args.study, args.study)
    if args.workers < 1 or (args.operation == "prepare" and args.inputs is None):
        parser.error("select a positive worker count and the original inputs for preparation")
    with open_released_operands(args.operand_directory, args.study) as released:
        record = {"members": released.members, "inputs": {
            "study": args.study, "operation": args.operation, "producer_checkout": str(args.producer_checkout.absolute()),
            "workspace": str(args.workspace.absolute()), "workers": args.workers,
            "inputs": str(args.inputs.absolute()) if args.inputs else None}}
    return producer_operation(args, "matrix_producer_replay.py", record)


def producer_operation(args, module, request):

    checkout = args.producer_checkout.absolute()
    if (checkout != checkout.resolve(strict=True)
            or subprocess.check_output(["git", "rev-parse", "--show-toplevel"], cwd=checkout, text=True).strip() != str(checkout)
            or subprocess.check_output(["git", "rev-parse", "HEAD"], cwd=checkout, text=True).strip() != PRODUCER_REVISIONS[args.study]
            or subprocess.check_output(["git", "status", "--porcelain"], cwd=checkout)):
        raise ValueError("Choose the clean source tree at the study's original revision")
    entry = Path(__file__).resolve().parents[2] / "api" / module
    env = {**os.environ, "PYTHONPATH": str(checkout / "src"), "PYTHONDONTWRITEBYTECODE": "1"}
    return subprocess.run([str(args.producer_python.absolute()), str(entry)], cwd=checkout, env=env,
                          text=True, input=json.dumps(request)).returncode


def closed_reduction(argv=None):

    parser = argparse.ArgumentParser(description="Recompute a settled R25/R26 reduction in its original environment.")
    names = {k: v for k, v in native_selections("matrix.preparation-reuse").items() if v in PRODUCER_REVISIONS}
    parser.add_argument("study", choices=(*names, *PRODUCER_REVISIONS))
    for field in ("producer-checkout", "producer-python", "profile", "authored-directory", "output-directory"):
        parser.add_argument("--" + field, type=Path, required=True)
    parser.add_argument("--artifact-root-contract", type=Path)
    parser.add_argument("--exposed-complete-control", action="store_true")
    args = parse_study_selection(parser, argv)
    args.study = names.get(args.study, args.study)
    record = {key: str(value.absolute()) if isinstance(value, Path) else value for key, value in vars(args).items()}
    record["project_root"] = record.pop("producer_checkout")
    del record["producer_python"]
    record["expected_git"] = PRODUCER_REVISIONS[args.study]
    return producer_operation(args, "closed_matrix_panels.py", record)
