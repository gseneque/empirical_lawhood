# SPDX-License-Identifier: MPL-2.0
"""Command operands for the registered study operations."""

from pathlib import Path
from time import monotonic, process_time
import argparse
import json

from empirical_lawhood.api.study_requests import parse_study_selection


def prepare(argv=None):
    from empirical_lawhood.adapters.rubisco.rubisco_response.forecast_core import (
        CASES,
        build_case,
    )

    cli = argparse.ArgumentParser(description='Prepare a selected observed-core Gp material and read its standard Amber outputs.')
    ops = cli.add_subparsers(dest="operation", required=True)
    build = ops.add_parser("build")
    build.add_argument("--selection", type=Path, required=True)
    build.add_argument("--case", choices=CASES, required=True)
    build.add_argument("--output", type=Path, required=True)
    condition = ops.add_parser("condition")
    condition.add_argument("--build", type=Path, required=True)
    condition.add_argument("--protocol", type=Path, required=True)
    condition.add_argument("--output", type=Path, required=True)
    validation = ops.add_parser("validate")
    for flag in ("build", "condition", "output", "runtime-prefix"):
        validation.add_argument("--" + flag, type=Path, required=True)
    validation.add_argument("--runtime-receipt-sha256", required=True)
    force = ops.add_parser("force")
    force.add_argument("--build", type=Path, required=True)
    force.add_argument("--condition", type=Path, required=True)
    force.add_argument("--threads", type=int, required=True)
    read = ops.add_parser("read")
    read.add_argument("--build", type=Path, required=True)
    read.add_argument("--condition", type=Path)
    archive = argparse.ArgumentParser(add_help=False)
    for name in ("ledger", "native-root", "reference-root", "installation", "installation-manifest"):
        archive.add_argument("--" + name, type=Path, required=True)
    archive.add_argument("--ledger-sha256", required=True)
    archive.add_argument("--installation-manifest-sha256", required=True)
    archive_read = ops.add_parser("read-sander", parents=[archive], help="Read the complete selected native return ledger")
    archive_read.add_argument("--precursor-panel", type=Path, action="append", default=[],
                              help="Compare a selected JSON roster of coupled and outer releases for one material")
    successor = argparse.ArgumentParser(add_help=False, parents=[archive])
    successor.add_argument("--parent-directory", required=True)
    successor.add_argument("--parent-receipt-sha256", required=True)
    successor.add_argument("--parent-restart-sha256", required=True)
    successor.add_argument("--steps", type=int, required=True)
    ops.add_parser("prepare-sander-continuation", parents=[successor], help="Verify a selected gas-free continuation")
    run = ops.add_parser("run-sander-continuation", parents=[successor], help="Run one verified gas-free continuation")
    run.add_argument("--output", type=Path, required=True)
    run.add_argument("--timeout-seconds", type=float, required=True)
    core = ops.add_parser("inspect-periodic-core", help="Read a selected hydrated Val1 return in its original atom order")
    core.add_argument("--native-root", type=Path, required=True)
    core.add_argument("--manifest-sha256", required=True)
    core.add_argument("--material", choices=("V1-WT", "V1-I95M"), required=True)
    core.add_argument("--site-packages", type=Path, required=True)
    core.add_argument("--interpreter", type=Path, required=True)
    oxygen = ops.add_parser("read-oxygen-products", help="Read bound-product geometry from the original oxygen supplement")
    oxygen.add_argument("--original-pdf", type=Path, required=True)
    oxygen.add_argument("--extracted-text", type=Path, required=True)
    crossing = ops.add_parser("read-crossing-orbitals", help="Reconstruct every occupied-space comparison in the selected Val1 return")
    crossing.add_argument("--native-root", type=Path, required=True)
    crossing.add_argument("--manifest-sha256", required=True)
    fields = ops.add_parser("read-crossed-fields", help="Reconstruct the signed field bounds and their recorded recovery")
    fields.add_argument("--native-root", type=Path, required=True)
    fields.add_argument("--manifest-sha256", required=True)
    val1_source = argparse.ArgumentParser(add_help=False)
    val1_source.add_argument("--native-root", type=Path, required=True)
    val1_source.add_argument("--manifest-sha256", required=True)
    ops.add_parser("check-val1-densities", parents=[val1_source],
                   help="Re-evaluate all eight dry GPU densities with CPU PySCF")
    val1_panel = argparse.ArgumentParser(add_help=False, parents=[val1_source])
    val1_panel.add_argument("--panel", choices=("electronic", "full"), required=True)
    val1_panel.add_argument("--interpreter", type=Path, help="Python from the selected native calculation environment")
    inspect = ops.add_parser("prepare-val1-acquisition", parents=[val1_panel],
                             help="Verify the starting panel and optionally export its original inputs")
    inspect.add_argument("--output", type=Path, help="Fresh directory for a portable input selection")
    acquire = ops.add_parser("acquire-val1", parents=[val1_panel],
                             help="Acquire the assigned Val1 states in a fresh local workspace")
    acquire.add_argument("--output", type=Path, required=True)
    acquire.add_argument("--timeout-seconds", type=int, required=True)
    args = parse_study_selection(cli, argv)
    if args.operation == "check-val1-densities":
        from empirical_lawhood.api.domain_composition.rubisco_response.val1_densities import check_val1_densities
        result = check_val1_densities(args.native_root, manifest_sha256=args.manifest_sha256)
        print(json.dumps(result, indent=2, allow_nan=False))
        return
    if args.operation in ("prepare-val1-acquisition", "acquire-val1"):
        from empirical_lawhood.api.domain_composition.rubisco_response.val1_acquisition import (
            acquire_val1, prepare_val1_acquisition,
        )
        selection = dict(manifest_sha256=args.manifest_sha256, panel=args.panel, output=args.output,
                         interpreter=args.interpreter)
        if args.operation == "acquire-val1":
            result = acquire_val1(args.native_root, timeout_seconds=args.timeout_seconds, **selection)
        else:
            result = prepare_val1_acquisition(args.native_root, **selection)
        print(json.dumps(result, indent=2, allow_nan=False))
        return
    if args.operation == "read-crossed-fields":
        from empirical_lawhood.api.domain_composition.rubisco_response.crossed_fields import read_crossed_fields
        print(json.dumps(read_crossed_fields(args.native_root, manifest_sha256=args.manifest_sha256),
                         indent=2, allow_nan=False))
        return
    if args.operation == "read-crossing-orbitals":
        from empirical_lawhood.api.domain_composition.rubisco_response.crossing_orbitals import CrossingOrbitalSources, read_crossing_orbitals
        print(json.dumps(read_crossing_orbitals(CrossingOrbitalSources(args.native_root,args.manifest_sha256)),
                         indent=2,allow_nan=False))
        return
    if args.operation == "read-oxygen-products":
        from empirical_lawhood.api.domain_composition.rubisco_response.tagged_products import read_oxygen_bound_products
        from empirical_lawhood.storage.bounded_io import read_bounded_bytes
        result = read_oxygen_bound_products(
            original_pdf=read_bounded_bytes(args.original_pdf, maximum_bytes=32 * 1024**2),
            extracted_text=read_bounded_bytes(args.extracted_text, maximum_bytes=32 * 1024**2),
        )
        print(json.dumps(result, indent=2, allow_nan=False))
        return
    if args.operation == "inspect-periodic-core":
        from empirical_lawhood.api.domain_composition.rubisco_response.construction_preparation import select_gp_construction_engine
        from empirical_lawhood.api.domain_composition.rubisco_response.observed_core import ObservedCoreSources, inspect_observed_core
        selection = ObservedCoreSources(args.native_root, args.manifest_sha256, args.material)
        engine = select_gp_construction_engine(site_packages=args.site_packages, interpreter=args.interpreter)
        print(json.dumps(inspect_observed_core(selection, engine=engine), indent=2, allow_nan=False))
        return
    if args.operation in ("read-sander", "prepare-sander-continuation", "run-sander-continuation"):
        from empirical_lawhood.api.domain_composition.rubisco_response.sander_archive import (
            SanderArchiveSelection, SanderContinuation, prepare_sander_continuation, read_sander_release_archive,
            run_sander_continuation,
        )
        selection = SanderArchiveSelection(args.ledger, args.ledger_sha256, args.native_root, args.reference_root,
                                          args.installation, args.installation_manifest, args.installation_manifest_sha256)
        if args.operation == "read-sander":
            from empirical_lawhood.api.domain_composition.rubisco_response.sander_archive import SanderPrecursorPanel

            panels = tuple(SanderPrecursorPanel.from_file(path) for path in args.precursor_panel)
            result = read_sander_release_archive(selection, precursor_panels=panels)
        else:
            request = SanderContinuation(args.parent_directory, args.parent_receipt_sha256, args.parent_restart_sha256, args.steps)
            if args.operation == "prepare-sander-continuation":
                result = prepare_sander_continuation(selection, request)
            else:
                result = run_sander_continuation(selection, request, output=args.output, timeout_seconds=args.timeout_seconds)
        print(json.dumps(result, indent=2, allow_nan=False))
        if args.operation == "run-sander-continuation" and result["status"] != "complete":
            raise SystemExit(1)
        return
    if args.operation == "build":
        selection = json.loads(args.selection.read_text())
        for spec in selection.values():
            path = Path(spec["path"])
            if not path.is_absolute():
                spec["path"] = str((args.selection.parent / path).resolve())
        build_case(selection, args.case, args.output)
    elif args.operation == "condition":
        from empirical_lawhood.adapters.rubisco.rubisco_response.forecast_conditioning import (
            condition_case,
        )

        condition_case(args.build, json.loads(args.protocol.read_text()), args.output)
    elif args.operation == "force":
        from empirical_lawhood.adapters.rubisco.rubisco_response.forecast_conditioning import (
            independent_force,
        )

        print(
            json.dumps(
                independent_force(args.build, args.condition, args.threads),
                indent=2,
                allow_nan=False,
            )
        )
    elif args.operation == "validate":
        from empirical_lawhood.adapters.rubisco.rubisco_response.forecast_validation import (
            validate,
        )

        validate(
            args.build,
            args.condition,
            args.output,
            args.runtime_prefix,
            args.runtime_receipt_sha256,
        )
    else:
        from empirical_lawhood.adapters.rubisco.rubisco_response.forecast_conditioning import (
            read_case,
        )

        print(
            json.dumps(read_case(args.build, args.condition), indent=2, allow_nan=False)
        )


def read(argv=None):
    from empirical_lawhood.api.domain_composition.rubisco_response.forecast_returns import (
        read_forecast_returns,
    )
    from empirical_lawhood.adapters.rubisco.rubisco_response.forecast_core import (
        write_json,
    )

    cli = argparse.ArgumentParser(description='Independently join the four selected startup and geometry returns, including failed trials.')
    for flag in ("native-root", "evidence", "output"):
        cli.add_argument("--" + flag, required=True, type=Path)
    args = parse_study_selection(cli, argv)
    write_json(args.output, read_forecast_returns(args.native_root, args.evidence))


def transfer(argv=None):

    cli = argparse.ArgumentParser(description='Measure transfer of paired Rubisco kinetics on whole held-out LSU backgrounds.')
    cli.add_argument("operation", choices=("geometry", "predict", "score", "recursive"))
    cli.add_argument("--evidence", required=True, type=Path)
    cli.add_argument("--archive", type=Path)
    cli.add_argument("--reference", type=Path)
    cli.add_argument("--project-root", type=Path)
    cli.add_argument("--workspace", type=Path)
    cli.add_argument("--output", type=Path, required=True)
    args = parse_study_selection(cli, argv)
    if args.operation in ("predict", "score") and args.archive is None:
        cli.error("predict and score require the native source --archive")
    if args.operation == "geometry" and args.reference is None:
        cli.error("geometry requires the dry structural --reference")
    start, cpu = monotonic(), process_time()
    if args.operation == "recursive" and (
        args.project_root is None or args.workspace is None
    ):
        cli.error("recursive requires --project-root and --workspace")
    from empirical_lawhood.api.domain_composition.rubisco_response.interface_forecast import (
        measure_interface_transfer,
    )

    value = measure_interface_transfer(
        args.operation,
        evidence=args.evidence,
        archive=args.archive,
        reference=args.reference,
        project_root=args.project_root,
        workspace=args.workspace,
    )
    value = {
        "result": value,
        "wall_s": monotonic() - start,
        "cpu_s": process_time() - cpu,
    }
    with args.output.open("x") as f:
        json.dump(value, f, indent=2, sort_keys=True, allow_nan=False)
        f.write("\n")
