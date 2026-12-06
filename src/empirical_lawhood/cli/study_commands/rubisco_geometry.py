# SPDX-License-Identifier: MPL-2.0
"""Command operands for the registered study operations."""

from hashlib import sha256
from pathlib import Path
import argparse
import json

from empirical_lawhood.api.study_requests import parse_study_selection


def construction(argv=None):
    from empirical_lawhood.api.domain_composition.rubisco_response.construction_operations import (
        FIELDS,
        run_construction_operation,
    )

    parser = argparse.ArgumentParser(description='Prepare or read a Gp construction with the selected application context.')
    parser.add_argument("operation", choices=tuple(FIELDS))
    parser.add_argument("--context", type=Path, required=True)
    parser.add_argument("--operator-profile", type=Path, required=True)
    parser.add_argument("--request", type=Path, required=True)
    args = parse_study_selection(parser, argv)
    record = run_construction_operation(
        args.operation,
        context_path=args.context,
        operator_profile=args.operator_profile,
        request_path=args.request,
    )
    print(json.dumps(record, sort_keys=True), flush=True)


def crystal_sites(argv=None):
    from empirical_lawhood.domains.rubisco.rubisco_response.gp_crystal_sites import (
        SELECTIONS,
        select_gp_crystal_sites,
    )
    from empirical_lawhood.storage.bounded_io import (
        read_bounded_bytes,
    )

    parser = argparse.ArgumentParser(description='Freeze one source-specific inherited-coordinate candidate for independent evaluation.')
    parser.add_argument("--deposition", required=True, type=Path)
    parser.add_argument("--refinement", required=True, type=Path)
    parser.add_argument("--selection", required=True, choices=SELECTIONS)
    parser.add_argument("--output", required=True, type=Path)
    args = parse_study_selection(parser, argv)
    result = select_gp_crystal_sites(
        read_bounded_bytes(args.deposition, maximum_bytes=8 * 2**20),
        read_bounded_bytes(args.refinement, maximum_bytes=8 * 2**20),
        args.selection,
    )
    with args.output.open("xb") as out:
        out.write(result)
    print(sha256(result).hexdigest(), args.output)


def validation(argv=None):
    from empirical_lawhood.api.domain_composition.rubisco_response.molprobity_validation import (
        MolProbitySelection,
        validate_structure,
    )

    parser = argparse.ArgumentParser(description='Export, locally validate and independently review matched relaxed Gp constructions.')
    sub = parser.add_subparsers(dest="command", required=True)
    for command in ("export", "export-parent", "run", "assess"):
        p = sub.add_parser(command)
        p.add_argument("--context", required=True, type=Path)
        p.add_argument("--operator-profile", required=True, type=Path)
        p.add_argument("--output-directory", required=True, type=Path)
        if command in ("export", "export-parent"):
            p.add_argument("--authoring-directory", required=True, type=Path)
            if command == "export":
                p.add_argument("--scaffold-directory", required=True, type=Path)
        else:
            p.add_argument("--export-directory", required=True, type=Path)
            p.add_argument("--export-sha256", required=True)
            p.add_argument("--runtime-receipt-sha256", required=True)
        if command == "run":
            p.add_argument("--runtime-prefix", required=True, type=Path)
            p.add_argument("--timeout-seconds", required=True, type=int)
            p.add_argument(
                "--restraint",
                action="append",
                nargs=2,
                default=[],
                metavar=("ABSOLUTE_CIF", "SHA256"),
            ).operand_types = (Path, str)
        if command == "assess":
            p.add_argument("--run-directory", required=True, type=Path)
            p.add_argument("--run-sha256", required=True)
    args = parse_study_selection(parser, argv)
    args.restraint = tuple(tuple(pair) for pair in getattr(args, "restraint", ()))
    result = validate_structure(MolProbitySelection(**vars(args)))
    print(json.dumps(result, sort_keys=True))


def backbone(argv=None):
    from empirical_lawhood.api.domain_composition.rubisco_response.kcx_backbone_read import (
        BackboneSelection,
        assess_files,
    )
    from empirical_lawhood.adapters.rubisco.rubisco_response.molprobity_projection import (
        file_sha,
    )

    parser = argparse.ArgumentParser(description='Score the Gp 209–211 KCX neighbourhood against the original native observations.')
    for option in (
        "export-directory",
        "component-directory",
        "runtime-prefix",
        "output-directory",
    ):
        parser.add_argument("--" + option, required=True, type=Path)
    for option in (
        "material",
        "export-sha256",
        "components-sha256",
        "runtime-receipt-sha256",
    ):
        parser.add_argument("--" + option, required=True)
    parser.add_argument("--timeout-seconds", type=int, required=True)
    args = parse_study_selection(parser, argv)
    try:
        selection = BackboneSelection(**vars(args))
    except ValueError as error:
        parser.error(str(error))
    path = assess_files(selection)
    print(json.dumps(dict(record=str(path), sha256=file_sha(path))))
