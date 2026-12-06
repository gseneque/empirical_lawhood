# SPDX-License-Identifier: MPL-2.0
"""Bind a retrospective comparison to an explicit workspace, source and storage profile."""
import argparse
import json
import os
from pathlib import Path
import subprocess
import sys

from cryptography.hazmat.primitives.asymmetric.ed25519 import Ed25519PublicKey

from empirical_lawhood.adapters.physical.rubisco_kinetics.mutant_study.extension import STAGES
from empirical_lawhood.adapters.physical.rubisco_kinetics.mutant_study.workspace import (
    ComparisonWorkspace, SELECTION_ENV, command, file_digest,
)
from empirical_lawhood.api.study_requests import parse_study_selection


def signed_json(path, issuer):
    raw = path.read_bytes()
    issuer.verify(path.with_suffix(path.suffix + ".sig").read_bytes(), raw)
    return json.loads(raw)


def issuer_at(root, expected):
    key = root / "keys/issuer.pub"
    if key.resolve(strict=True) != key or file_digest(key) != expected:
        raise ValueError("The comparison issuer differs from the selected SHA-256")
    return Ed25519PublicKey.from_public_bytes(key.read_bytes())


def check_checkout(checkout, expected):
    if (checkout.resolve(strict=True) != checkout
            or command("git", "-C", str(checkout), "rev-parse", "--show-toplevel") != str(checkout)
            or command("git", "-C", str(checkout), "rev-parse", "HEAD") != expected
            or command("git", "-C", str(checkout), "status", "--porcelain")):
        raise ValueError("Select the clean comparison checkout at the complete recorded revision")


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    phases = parser.add_subparsers(dest="operation", required=True)
    read = phases.add_parser("verify", help="Read a signed handover using its trusted issuer digest.")
    read.add_argument("--workspace", required=True, type=Path)
    read.add_argument("--issuer-sha256", required=True)
    for phase in ("repair", "prepare", "author", "run", "recover", "read"):
        op = phases.add_parser(phase)
        for field in ("workspace", "project-root", "history", "operator-profile"):
            op.add_argument("--" + field, required=True, type=Path)
        op.add_argument("--revision", required=True, help="Complete Git ID of the selected source checkout.")
        op.add_argument("--issuer-sha256", help="Trusted public-key digest for an existing controller.")
        if phase == "prepare":
            op.add_argument("--checkpoint-from", type=Path)
        if phase in ("run", "recover"):
            op.add_argument("--stage", choices=STAGES, required=phase == "run")
        if phase == "run":
            op.add_argument("--exercise-interruption", action="store_true")
    args = parse_study_selection(parser, argv)
    root = args.workspace.absolute()
    if root != root.resolve(strict=True):
        raise ValueError("Select a canonical comparison workspace")
    if args.operation == "verify":
        from .readout import verify_manifest

        issuer = issuer_at(root, args.issuer_sha256)
        manifest = verify_manifest(root)
        print(json.dumps({"manifest_sha256": manifest, "result": signed_json(root / "reports/cold-science.json", issuer)}))
        return

    from empirical_lawhood.api.codecs import load_registered_authoring
    from empirical_lawhood.execution.operator_profile import OperatorStorageProfile, resolve_external_root_contract
    from empirical_lawhood.storage.artifacts import GuardedExternalRoot

    project = args.project_root.absolute()
    check_checkout(project, args.revision)
    profile = load_registered_authoring(args.operator_profile, root_schemas={OperatorStorageProfile.SCHEMA: OperatorStorageProfile})
    contract = resolve_external_root_contract(profile, repo_root=project, home_root=Path.home(), for_write=True)
    parent = GuardedExternalRoot(contract).verify(for_write=True, operation_minimum_free_bytes=4 * 1024**3)
    if not root.is_relative_to(parent):
        raise ValueError("Select a workspace within the operator profile's artifact root")
    source, revision = project, args.revision
    locator = root / "service/report-controller.json"
    if locator.exists() and args.operation != "repair":
        if locator.resolve(strict=True) != locator:
            raise ValueError("Controller record has a filesystem alias")
        revision = signed_json(locator, issuer_at(root, args.issuer_sha256))["controller_revision"]
        source = root / "source/controller"
        check_checkout(source, revision)

    options = {"operation": args.operation, "workspace": str(root), "stage": getattr(args, "stage", None),
               "exercise_interruption": getattr(args, "exercise_interruption", False),
               "checkpoint_from": getattr(args, "checkpoint_from", None), "original": None, "repair_report": None}
    location = ComparisonWorkspace(root, source, args.history.resolve(strict=True), revision, contract)
    env = {**os.environ, "PYTHONPATH": str(source / "src"), "PYTHONDONTWRITEBYTECODE": "1",
           SELECTION_ENV: location.environment()}
    if locator.exists() and args.operation != "repair":
        # This is a member of the authenticated original Git tree. It is never installed by this release.
        original = "scripts/operate_rubisco_mutant_comparisons.py"
        if subprocess.run(["git", "cat-file", "-e", revision + ":" + original], cwd=source, capture_output=True).returncode == 0:
            operands = [args.operation, "--workspace", str(root)]
            if options["stage"]:
                operands.extend(["--stage", options["stage"]])
            if options["checkpoint_from"]:
                operands.extend(["--checkpoint-from", str(options["checkpoint_from"].absolute())])
            if options["exercise_interruption"]:
                operands.append("--exercise-interruption")
            return subprocess.run([sys.executable, original, *operands], cwd=source, env=env).returncode
    if options["checkpoint_from"]:
        options["checkpoint_from"] = str(options["checkpoint_from"].absolute())
    return subprocess.run([sys.executable, "-m", "empirical_lawhood.api.rubisco_comparisons.operator"],
                          cwd=source, env=env, input=json.dumps(options), text=True).returncode
