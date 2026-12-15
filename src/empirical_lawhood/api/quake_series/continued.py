# SPDX-License-Identifier: MPL-2.0
"""Supervise the three independent native roles, stop on error and seal all originals."""

import os
from pathlib import Path
import shutil
import subprocess
import sys
import time
import secrets
from empirical_lawhood.adapters.quake.practice_custody import (
    atomic,
    read,
    digest,
    copy_verified,
)
from empirical_lawhood.api.quake_practice_series import (
    server,
    clients,
    await_spec,
    wait_for,
)
from empirical_lawhood.adapters.quake.continued_design import block


def sources():
    project = Path(__file__).resolve().parents[4]
    return {
        str(p.relative_to(project)): digest(p)
        for p in (project / "src/empirical_lawhood").rglob("*.py")
    }


def launch(
    study,
    mode,
    root,
    native,
    port,
    calibration=None,
    *,
    prepare_only=False,
    assignment=None,
):
    root, native = Path(root).resolve(), Path(native).resolve()
    parent = read(native / "manifest.json")
    project = Path(__file__).resolve().parents[4]
    if study != parent["study"] or parent["instrument"] != digest(
        project / f"configs/quake/native/el_{study}.c"
    ):
        raise ValueError("native hook drifted")
    for k, v in parent["files"].items():
        if digest(native / k) != v:
            raise ValueError("native installation drifted")
    if mode not in ("calibration", "rehearsal"):
        raise ValueError("only exposed follow-on stages are open")
    root.mkdir(mode=0o700, parents=True, exist_ok=False)
    seed = secrets.randbits(60)
    config = dict(
        study=study,
        id=secrets.token_hex(4),
        prefix="follow",
        port=port,
        mode=mode,
        native=str(native),
        native_sha=digest(native / "manifest.json"),
        floor=4 * 1024**3,
        seed=seed,
        source=sources(),
        head=subprocess.check_output(
            ["git", "-C", str(project), "rev-parse", "HEAD"], text=True
        ).strip(),
    )
    if study == "expiry":
        from empirical_lawhood.adapters.quake.expiry_design import design

        jobs = design(seed, mode == "calibration")
    elif study == "relay":
        from empirical_lawhood.adapters.quake.relay_design import design

        if not assignment:
            raise ValueError("verified histories required")
        jobs = design(seed, **assignment, calibration=mode == "calibration")
        config["qualification"] = assignment
    elif study == "continued":
        jobs = block(seed, mode == "calibration")
        config["latency"] = (
            [30]
            if mode == "calibration"
            else read(Path(calibration) / "summary.json")["latencies"]
        )
    else:
        from empirical_lawhood.adapters.quake.exchange_design import lineage

        jobs = lineage(seed, mode == "calibration")
    if assignment is not None and study != "relay":
        if mode != "rehearsal":
            raise ValueError("qualification requires rehearsal")
        from .qualification import assigned

        jobs = assigned(study, seed, assignment)
        config["qualification"] = assignment
    config["jobs"] = jobs
    atomic(root / "allocation.json", config)
    if prepare_only:
        return
    supervise(root)


def supervise(root):
    procs = []
    try:
        for name in ("server", "clients", "recorder"):
            log = (root / f"{name}.log").open("xb")
            procs.append(
                subprocess.Popen(
                    (
                        [str(root / "launch"), name]
                        if (root / "launch").exists()
                        else [
                            sys.executable,
                            "-u",
                            "-m",
                            "empirical_lawhood.api.quake_series.continued",
                            str(root),
                            name,
                        ]
                    ),
                    stdout=log,
                    stderr=subprocess.STDOUT,
                )
            )
            log.close()
        while any(p.poll() is None for p in procs):
            if any(p.poll() not in (0, None) for p in procs):
                raise RuntimeError(f"native role failed in {root}")
            time.sleep(0.2)
        if any(p.returncode for p in procs):
            raise RuntimeError("incomplete role")
    except BaseException as error:
        atomic(root / "abort.json", dict(error=str(error)))
        for p in procs:
            p.wait(timeout=65)
        raise


def role(root, name):
    if name == "client":
        name = "clients"
    if name not in ("server", "clients", "recorder"):
        raise ValueError("unknown role")
    if (root / "stage.json").is_file():
        from .followon import validate_stage

        validate_stage(root)
    with (root / (name + ".owner")).open("x") as owner:
        owner.write(str(os.getpid()))
    cfg = read(root / "allocation.json")
    if cfg["source"] != sources() or cfg["mode"] not in ("calibration", "rehearsal"):
        raise ValueError("changed source or stage")
    jobs = [(s["tag"], s["kind"], s) for s in cfg["jobs"]]
    native = Path(cfg["native"])
    if name in ("server", "clients"):
        return {"server": server, "clients": clients}[name](cfg, root, native, jobs)
    if name != "recorder":
        raise ValueError("unknown role")
    if cfg["study"] == "expiry":
        from empirical_lawhood.adapters.quake.expiry_live import record
    elif cfg["study"] == "relay":
        from empirical_lawhood.adapters.quake.relay_live import record
    elif cfg["study"] == "continued":
        from empirical_lawhood.adapters.quake.continued_live import record
    else:
        from empirical_lawhood.adapters.quake.exchange_live import record
    for tag, _, spec in jobs:
        original = await_spec(root, tag)
        d = root / "worlds" / tag
        if (
            original["entry"] != spec
            or shutil.disk_usage(root).free < cfg["floor"] + 1024**3
        ):
            raise ValueError("allocation or storage changed")
        print(tag, "open", time.time(), flush=True)
        result = record(d, original["socket_dir"], spec, cfg)
        atomic(d / "recorded.json", result)
        for peer in ("client", "server"):
            wait_for((d / f"{peer}-ended.json").exists, root / "abort.json", 60)
        paths = {p.name: p for p in d.iterdir() if p.is_file() and not p.is_symlink()}
        if not {
            "apparatus.tsv",
            "original.mvd",
            "clocks.txt",
            "events.00001.gz",
            "raw-A1.00001.gz",
        } <= set(paths):
            raise ValueError("missing native original")
        hashes = {
            k: copy_verified(p, root / "originals" / tag / k) for k, p in paths.items()
        }
        atomic(root / "originals" / tag / "manifest.json", hashes)
        atomic(
            d / "sealed.json",
            dict(sha=digest(root / "originals" / tag / "manifest.json")),
        )
        print(
            tag,
            "sealed",
            sum(p.stat().st_size for p in paths.values()),
            time.time(),
            flush=True,
        )


if __name__ == "__main__":
    directory = Path(sys.argv[1])
    try:
        role(directory, sys.argv[2])
    except BaseException as exc:
        if not isinstance(exc, FileExistsError):
            atomic(directory / "abort.json", {"role": sys.argv[2], "error": str(exc)})
        raise
