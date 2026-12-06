# SPDX-License-Identifier: MPL-2.0
"""Prepare and verify the E17 timing encounter using its registered inputs."""

import os
import secrets
import shutil
import subprocess
import time
from pathlib import Path

from empirical_lawhood.adapters.quake.build_inputs import (
    native_directory,
    source_checkout,
)
from empirical_lawhood.adapters.quake.practice_custody import atomic, digest, read
from empirical_lawhood.adapters.quake.timing_design import PARAMS, schedules
from empirical_lawhood.api.quake_series_inputs import (
    archive_location,
    freeze_package,
    write_role_launcher,
)

PLAN = "programmes/interactive/quake/workflows/encounter/protocols/encounter-17-when-to-look.md"


def freeze(dest):
    project_root = source_checkout()
    native_root = native_directory(project_root, 17)
    dest.mkdir(parents=True, exist_ok=False)
    freeze_package(project_root, dest, PLAN, "configs/quake/native/el_timing.c", "tests/test_quake_timing.py")
    native = read(native_root / "manifest.json")
    if native["instrument"] != digest(project_root / "configs/quake/native/el_timing.c"):
        raise ValueError("native instrument differs from its source")
    files = {str(p): digest(p) for p in dest.rglob("*") if p.is_file()}
    for f, h in native["files"].items():
        if digest(native_root / f) != h:
            raise ValueError(f)
        files[str(native_root / f)] = h
    files[str(native_root / "manifest.json")] = digest(native_root / "manifest.json")
    atomic(
        dest / "binding.json",
        dict(
            files=files,
            base_commit=subprocess.check_output(
                ["git", "rev-parse", "HEAD"], cwd=project_root, text=True
            ).strip(),
        ),
    )


def configure(root, mode, port, release=None):
    project_root = source_checkout()
    native_root = native_directory(project_root, 17)
    mount, archive_root = archive_location(project_root, 17) if mode == "production" else (None, None)
    root.mkdir(parents=True, exist_ok=False)
    seed = secrets.randbits(128)
    specs = schedules(seed, mode)
    atomic(root / "schedule.json", specs)
    cold = (
        (archive_root / "encounter-17")
        if mode == "production"
        else root / "cold"
    )
    cfg = dict(
        id=secrets.token_hex(4),
        prefix="e17",
        seed=str(seed),
        mode=mode,
        params=PARAMS,
        archive=str(cold),
        native=str(native_root),
        port=port,
        disposable=mode != "production",
        schedule_sha256=digest(root / "schedule.json"),
        floor=512 * 1024**2,
        mount=str(mount) if mode == "production" else None,
    )
    if mode == "production":
        if not mount.is_mount() or cold.exists() or not release:
            raise ValueError(
                "missing bound EL volume, existing series, or missing release"
            )
        cfg["volume_id"] = os.statvfs(mount).f_fsid
    if release:
        cfg["binding"] = str(release / "binding.json")
        cfg["binding_sha256"] = digest(release / "binding.json")
    atomic(root / "config.json", cfg)
    write_role_launcher(project_root, root, release or project_root, 17)


def commissioning(root):
    cfg = read(root / "config.json")
    if not cfg["disposable"] or cfg["mode"] not in ("calibration", "rehearsal"):
        raise ValueError("only a disposable series can be started by commissioning")
    children = []
    try:
        for role in ("server", "client", "recorder"):
            log = (root / f"{role}.log").open("xb")
            try:
                proc = subprocess.Popen(
                    [root / "launch", role], stdout=log, stderr=subprocess.STDOUT
                )
                children.append((role, proc))
            finally:
                log.close()
        until = time.monotonic() + 600
        while any(p.poll() is None for _, p in children):
            for role, p in children:
                if p.returncode not in (0, None):
                    raise RuntimeError(
                        f"{role} exited {p.returncode}; see {root}/{role}.log"
                    )
            if time.monotonic() > until:
                raise TimeoutError("disposable commissioning timed out")
            time.sleep(0.2)
        if (
            any(p.returncode for _, p in children)
            or not (root / "complete.json").is_file()
        ):
            raise RuntimeError("disposable three-terminal run incomplete")
    finally:
        for _, p in children:
            if p.poll() is None:
                p.terminate()
        for _, p in children:
            p.wait()


def verified(root, release, mode):
    cfg = read(root / "config.json")
    archive = Path(cfg["archive"])
    done = read(root / "complete.json")
    seal = read(archive / "series-seal.json")
    if (
        not cfg["disposable"]
        or cfg["mode"] != mode
        or cfg["binding_sha256"] != digest(release / "binding.json")
        or done["seal"] != digest(archive / "series-seal.json")
        or cfg["schedule_sha256"] != digest(archive / "schedule.json")
        or seal["readout"] != digest(archive / "readout.json")
    ):
        raise ValueError("disposable evidence identity failed")
    data = []
    for spec in read(root / "schedule.json"):
        tag = spec["tag"]
        path = archive / "worlds" / tag / "seal.json"
        facts = read(path)
        if facts["interrupted"] or digest(path) != seal["worlds"][tag]:
            raise ValueError(f"unfinished disposable world {tag}")
        result = archive / "results" / (tag + ".json")
        if digest(result) != facts["files"]["recorded.json"]["sha256"]:
            raise ValueError(f"changed world result {tag}")
        for item in facts["files"].values():
            if digest(path.parent / item["stored"]) != item["stored_sha256"]:
                raise ValueError(f"changed original {tag}/{item['stored']}")
        data.append((spec, read(result), facts["compressed"], facts["bytes"]))
    return data


def prepare(release, calibration, rehearsal, root, port):
    cal = verified(calibration, release, "calibration")
    auto = verified(rehearsal, release, "rehearsal")
    measures = []
    for spec, r, _, _ in cal:
        t = r["test"]
        if not (
            r["all_words_bound"]
            and t["pre_signal"]
            and t["covered"]
            and t["caught"] is spec["expected_hit"]
            and t["first_direct_after_cue_ms"] is not None
            and t["direct_cue_ms"] <= t["commit_local_ms"]
        ):
            raise ValueError(f"native catch/miss commissioning failed at {spec['tag']}")
        measures.append(
            dict(
                delay=spec["delay"],
                caught=t["caught"],
                native_interval_ms=t["native_delay_ms"],
                native_tick_median_ms=r["median_native_tick_ms"],
                max_tick_ms=r["max_native_tick_ms"],
                cue_to_socket_ms=t["cue_delivery_ms"],
                socket_to_commit_ms=t["commit_after_socket_ms"],
                receipt_to_direct_ms=t["first_direct_after_cue_ms"],
                sample_width_ms=t["width_ms"],
                pulse_width_ms=t["pulse_width_ms"],
                error_ms=t["executed_offset_ms"] - t["chosen_ms"],
            )
        )
    if len({(r["delay"], r["caught"]) for r in measures}) != 4:
        raise ValueError("missing calibration cell")
    max_error = max(abs(r["error_ms"]) for r in measures)
    separation = min(
        r["native_interval_ms"] for r in measures if r["delay"] == "late"
    ) - max(r["native_interval_ms"] for r in measures if r["delay"] == "early")
    if (
        separation
        <= max(x["sample_width_ms"] + x["pulse_width_ms"] for x in measures)
        + 2 * max_error
    ):
        raise ValueError("one window could reach both pulse intervals")
    if len(auto) != 10 or {s.get("rule") for s, r, _, _ in auto if "rule" in s} != {
        "current",
        "joint",
    }:
        raise ValueError("missing autonomous organization or rule rehearsal")
    for spec, r, _, _ in auto:
        if not (
            len(r["offers"]) == 13
            and r["all_words_bound"]
            and r["cost"]["ticks"]
            and r["replays"][spec["actor"]]["first_difference"] is None
        ):
            raise ValueError(f"ordinary receiver or replay failed for {spec['tag']}")
    # Apparatus coverage, never a criterion on the direction of an autonomous scientific effect.
    if not all(
        any(o["advance_in_lag"] is True for o in r["registers_at_offer"])
        for s, r, _, _ in auto
        if s["actor"] in ("SS", "AB")
    ):
        raise ValueError("the older mark never reached the specified register")
    for group in ("P001", "Q001", "Q002"):
        poses = [r["pose"] for s, r, _, _ in auto if s["group"] == group]
        if any(p != poses[0] for p in poses):
            raise ValueError(f"initial embodiment mismatch {group}")
    proof = dict(
        calibration=str(calibration),
        calibration_seal=digest(calibration / "cold/series-seal.json"),
        rehearsal=str(rehearsal),
        rehearsal_seal=digest(rehearsal / "cold/series-seal.json"),
        binding=digest(release / "binding.json"),
        parameters=PARAMS,
        calibrated=measures,
        separation_ms=separation,
        worst_error_ms=max_error,
        disposable_worlds=len(cal) + len(auto),
        maximum_original_bytes=max(x[3] for x in auto),
        maximum_archive_bytes=max(x[2] for x in auto),
    )
    proof_path = release.parent / (release.name + "-commissioning.json")
    atomic(proof_path, proof)
    configure(root, "production", port, release)
    if (
        shutil.disk_usage(root).free
        < read(root / "config.json")["floor"] + proof["maximum_original_bytes"]
    ):
        raise OSError("insufficient hot space for a commissioned world")
    atomic(
        root / "ready.json",
        dict(
            proof=str(proof_path),
            proof_sha256=digest(proof_path),
            binding=proof["binding"],
            config=digest(root / "config.json"),
        ),
    )
    print(root / "launch", flush=True)
