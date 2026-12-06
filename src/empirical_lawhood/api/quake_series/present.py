# SPDX-License-Identifier: MPL-2.0
"""Prepare and verify the E19 present encounter using its registered inputs."""

import os
import secrets
import subprocess

from empirical_lawhood.adapters.quake.build_inputs import (
    native_directory,
    source_checkout,
)
from empirical_lawhood.adapters.quake.practice_custody import atomic, digest, read
from empirical_lawhood.adapters.quake.present_design import PARAMS, schedules
from empirical_lawhood.api.quake_series_inputs import (
    archive_location,
    freeze_package,
    write_role_launcher,
)

PLAN = "programmes/interactive/quake/workflows/encounter/protocols/encounter-19-common-present.md"


def freeze(dest):
    project_root = source_checkout()
    native_root = native_directory(project_root, 19)
    stock_native = native_directory(project_root, 18)
    dest.mkdir(parents=True, exist_ok=False)
    freeze_package(project_root, dest, PLAN, "configs/quake/native/el_present.c", "configs/quake/native/el16_print.inc",
                   "tests/test_quake_present.py", "programmes/interactive/quake/workflows/encounter/encounter-19.md")
    h = {str(p): digest(p) for p in dest.rglob("*") if p.is_file()}
    m = read(native_root / "manifest.json")
    if m["instrument"] != digest(project_root / "configs/quake/native/el_present.c") or m[
        "builder"
    ] != digest(project_root / "src/empirical_lawhood/adapters/quake/observer_build.py"):
        raise ValueError("native source or builder changed")
    for base in (native_root, stock_native):
        for f, expected in read(base / "manifest.json")["files"].items():
            if digest(base / f) != expected:
                raise ValueError(base / f)
            h[str(base / f)] = expected
        h[str(base / "manifest.json")] = digest(base / "manifest.json")
    atomic(
        dest / "binding.json",
        dict(
            files=h,
            commit=subprocess.check_output(
                ["git", "rev-parse", "HEAD"], cwd=project_root, text=True
            ).strip(),
        ),
    )


def configure(root, mode, port, release=None):
    project_root = source_checkout()
    native_root = native_directory(project_root, 19)
    stock_native = native_directory(project_root, 18)
    mount, archive_root = archive_location(project_root, 19) if mode == "production" else (None, None)
    if mode == "production" and not release:
        raise ValueError("production requires a frozen release")
    seed = secrets.randbits(120)
    specs = schedules(seed, mode)
    params = dict(PARAMS)
    if mode != "production":
        params.update(
            founder_epoch=22 if mode == "calibration" else 14,
            descendant_epoch=7 if mode == "calibration" else 9,
            stock_seconds=4,
        )
    cold = (
        archive_root / "encounter-19"
        if mode == "production"
        else root / "cold"
    )
    if mode == "production" and (
        not mount.is_mount() or cold.exists() or any(s["fixture"] for s in specs)
    ):
        raise ValueError("bound volume, fresh archive and autonomous schedule required")
    root.mkdir(parents=True, exist_ok=False)
    atomic(root / "schedule.json", specs)
    cfg = dict(
        id=secrets.token_hex(5),
        encounter=19,
        prefix="e19",
        seed=str(seed),
        mode=mode,
        params=params,
        archive=str(cold),
        native=str(native_root),
        stock_native=str(stock_native),
        port=port,
        disposable=mode != "production",
        schedule_sha256=digest(root / "schedule.json"),
        floor=params["reserve"],
        mount=str(mount) if mode == "production" else None,
    )
    if mode == "production":
        cfg["volume_id"] = os.statvfs(mount).f_fsid
    if release:
        cfg.update(
            binding=str(release / "binding.json"),
            binding_sha256=digest(release / "binding.json"),
        )
    atomic(root / "config.json", cfg)
    write_role_launcher(project_root, root, release or project_root, 19)


def admit(root, release, cal, auto, port):
    from empirical_lawhood.adapters.quake.present_readout import qualify

    evidence = qualify(cal, auto)
    for trial in (cal, auto):
        cfg = read(trial / "config.json")
        if cfg.get("binding_sha256") != digest(release / "binding.json"):
            raise ValueError("qualification has a different source binding")
    proof = release.parent / (release.name + "-qualification.json")
    atomic(proof, evidence)
    configure(root, "production", port, release)
    atomic(
        root / "ready.json",
        dict(
            config=digest(root / "config.json"),
            binding=digest(release / "binding.json"),
            proof=str(proof),
            proof_sha256=digest(proof),
        ),
    )
