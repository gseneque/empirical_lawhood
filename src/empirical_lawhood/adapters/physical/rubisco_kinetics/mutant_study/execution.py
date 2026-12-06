# SPDX-License-Identifier: MPL-2.0
"""Retain and verify the public archive selections and immutable per-case stage evidence."""

import os
import signal
from pathlib import Path
from .workspace import selected_workspace, file_digest, guard, meter, read, save, sign, verified


def verify_inputs(s):
    workspace = selected_workspace()
    guard(workspace.root)
    protocol_path = "protocol.json"
    if s.phase == "recovery" and s.protocol_digest != file_digest(workspace.root / protocol_path):
        protocol_path = "service/recovery-checkpoint.json"
        checkpoint = verified(workspace.root / protocol_path)
        if (
            checkpoint["protocol_sha256"] != file_digest(workspace.root / "protocol.json")
            or not checkpoint["all_first_batch_reveals_absent"]
        ):
            raise PermissionError("checkpoint changed the original protocol or cutoff")
        if any(file_digest(workspace.root / p) != h for p, h in checkpoint["files"].items()):
            raise PermissionError("original recovery checkpoint changed")
    for name, pin in (
        ("keys/issuer.pub", s.issuer_sha256),
        ("repair/report.json", s.repair_report),
        ("source-manifest.json", s.source_manifest),
        (protocol_path, s.protocol_digest),
    ):
        if file_digest(workspace.root / name) != pin:
            raise PermissionError(f"issued input differs at {name}")
    if not verified(workspace.root / "repair/report.json")["passed"]:
        raise PermissionError("solver repair unavailable")
    manifest = verified(workspace.root / "source-manifest.json")
    verified(workspace.root / "protocol.json")
    for name, entry in manifest["originals"].items():
        if file_digest(workspace.root / "original" / name) != entry["sha256"]:
            raise PermissionError(f"archive source differs at {name}")


def verify_stage(product):
    workspace = selected_workspace()
    s = product.selection
    verify_inputs(s)
    report = workspace.root / "reports" / (s.phase + ".json")
    evidence = workspace.root / "reports" / (s.phase + "-evidence.json")
    if (file_digest(report), file_digest(evidence)) != (
        product.report_sha256,
        product.evidence_sha256,
    ):
        raise PermissionError("stage receipt differs from original signed product")
    verified(report)
    for filename, pin in verified(evidence)["files"].items():
        path = workspace.root / filename
        if (
            path.resolve() != path
            or not path.is_relative_to(workspace.root)
            or file_digest(path) != pin
        ):
            raise PermissionError("stage evidence or issue/reveal product differs")


def execute_stage(s):
    workspace = selected_workspace()
    from . import search, kinetics
    from ..mutant_archives import tobacco, gallionella
    from .extension import StageReturn

    verify_inputs(s)
    report = workspace.root / "reports" / (s.phase + ".json")
    evidence = workspace.root / "reports" / (s.phase + "-evidence.json")
    if (
        report.with_suffix(".json.sig").exists()
        and evidence.with_suffix(".json.sig").exists()
    ):
        product = StageReturn(s, file_digest(report), file_digest(evidence))
        verify_stage(product)
        return product.report_sha256, product.evidence_sha256
    with meter("stage-" + s.phase):
        if s.phase == "controls":
            starts = search.controls()
            tob = tobacco(workspace.root / "original")
            gall = gallionella(workspace.root / "original")
            save(workspace.root / "reports/tobacco-decoded.json", tob)
            save(workspace.root / "reports/gallionella-decoded.json", gall)
            result = {
                "search": starts,
                "tobacco_panel": tob["native_panel"],
                "gallionella": gall["core"],
                "parent": "CbbM_base",
                "form_II_screen_calibration": "unavailable",
                "biological_doob_calls": 0,
            }
            files = [
                workspace.root / "reports" / n
                for n in (
                    "young-archived-curves.json",
                    "tobacco-decoded.json",
                    "gallionella-decoded.json",
                )
            ]
        else:
            prev = verified(workspace.root / "reports/controls-evidence.json")["files"]
            for n, pin in prev.items():
                if file_digest(workspace.root / n) != pin:
                    raise PermissionError("control product differs")
            if s.phase == "search":
                result = search.run()
                files = [
                    p
                    for pool in ("DMS", "HOFF")
                    for p in (workspace.root / "issues" / pool).rglob("*.json")
                ]
            elif s.phase == "recovery":
                result = search.recovery_exercise()
                files = list((workspace.root / "recovery-replay").rglob("*.json"))
            else:
                result = kinetics.run(
                    read(workspace.root / "reports/tobacco-decoded.json"),
                    read(workspace.root / "reports/gallionella-decoded.json"),
                )
                files = list((workspace.root / "issues/kinetics").rglob("*.json"))
        if not report.exists():
            save(report, result)
        sign(report)
        save(
            evidence,
            {
                "selection": s.to_document(),
                "files": {
                    p.relative_to(workspace.root).as_posix(): file_digest(p)
                    for p in sorted(files)
                },
            },
        )
        sign(evidence)
    return file_digest(report), file_digest(evidence)


def interrupt_own_run():
    """Simulate loss of this opted-in controller before its worker publishes a task receipt."""
    workspace = selected_workspace()
    record = verified(workspace.root / "service/recovery-challenge.json")
    owner = record["controller_pid"]
    if (
        Path(f"/proc/{owner}/stat").read_text().split()[21]
        != record["process_start_tick"]
    ):
        raise PermissionError("interruption challenge is from another controller")
    current = os.getpid()
    lineage = {current}
    while current > 1 and owner not in lineage:
        status = Path(f"/proc/{current}/status").read_text().splitlines()
        current = int(next(row for row in status if row.startswith("PPid:")).split()[1])
        lineage.add(current)
    if owner <= 1 or owner not in lineage:
        raise PermissionError(
            "the selected interruption must belong to this investigation process"
        )
    os.kill(owner, signal.SIGTERM)
    os._exit(75)
