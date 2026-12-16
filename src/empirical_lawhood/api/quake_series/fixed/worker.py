# SPDX-License-Identifier: MPL-2.0
"""Native roles use the original stage package and a signed fixed-study coordinator."""

import os
import shutil
import sys
import time
from pathlib import Path

from empirical_lawhood.adapters.quake.practice_custody import (
    atomic,
    copy_verified,
    digest,
    read,
)
from empirical_lawhood.api.quake_practice_series import (
    await_spec,
    clients,
    server,
    wait_for,
)
from empirical_lawhood.api.quake_series import continued, followon, retention

from .design import (
    BUDGET,
    GIB,
    LABEL,
    identity,
    issue,
    persist,
    require,
    stage_path,
    validate,
)


def budget(spent, used, remaining, *, next_size=0):
    # Projection at the higher of measured qualification and current average cost.
    done = 4992 - remaining
    seconds = (
        spent
        + max(3284.34 / 312, spent / max(1, done) if done >= 176 else 0) * remaining
    )
    size = (
        used
        + max(220296082 / 312, used / max(1, done) if done >= 176 else 0) * remaining
    )
    require(
        0 <= remaining <= 4992
        and seconds <= BUDGET["live"]
        and size <= BUDGET["originals"]
        and used + next_size <= BUDGET["originals"],
        "projected budget exceeded",
    )
    return dict(
        spent_s=spent,
        used_bytes=used,
        remaining=remaining,
        projected_s=seconds,
        projected_bytes=size,
    )


def guard(stage, b, cfg, command):
    live = read(stage / "start.json")
    require(
        live["stage"] == digest(stage / "stage.json")
        and live["protocol"] == identity(b),
        "unbound start",
    )
    left = live["remaining"]
    prior = live["used"]
    for j in cfg["jobs"]:
        tag = j["tag"]
        elapsed = (time.monotonic_ns() - live["start"]) / 1e9
        room = budget(live["spent"] + elapsed, prior, left, next_size=32 * 2**20)
        retention.confirm(b["targets"], BUDGET["originals"] - prior)
        require(
            shutil.disk_usage(stage).free > 5 * GIB
            and (stage.stat().st_dev == read(stage / "stage.json")["device"]),
            "wrong local storage",
        )
        require(
            digest(stage / "allocation.json")
            == read(stage / "stage.json")["allocation"],
            "assignment changed",
        )
        require(time.time() < command["until"], "launch window expired")
        if cfg["study"] == "relay" and tag == "test0":
            from empirical_lawhood.adapters.quake.exchange_live import history
            from empirical_lawhood.methods.relay_igus import fit

            observations = history(stage, "practice")["observations"]
            try:
                fit(observations)
            except ValueError as exc:
                persist(stage / "fit-failure.json", dict(label=LABEL, error=str(exc)))
                raise
        persist(
            stage / (tag + ".gate"),
            dict(label=LABEL, tag=tag, room=room, wall=time.time_ns()),
        )
        yield (tag, j["kind"], j)
        left -= len(j["slots"])
        p = stage / "originals" / tag
        prior += sum(f.stat().st_size for f in p.iterdir() if f.is_file())


def recorder(root, cfg, jobs):
    if cfg["study"] == "relay":
        from empirical_lawhood.adapters.quake.relay_live import record
    else:
        from empirical_lawhood.adapters.quake.exchange_live import record
    for tag, _, spec in jobs:
        original = await_spec(root, tag)
        require(
            original["entry"] == spec and (root / (tag + ".gate")).exists(),
            "world not assigned",
        )
        d = root / "worlds" / tag
        print(tag, "open", time.time(), flush=True)
        result = record(d, original["socket_dir"], spec, cfg)
        atomic(d / "recorded.json", result)
        for peer in ("client", "server"):
            wait_for((d / f"{peer}-ended.json").exists, root / "abort.json", 60)
        paths = {p.name: p for p in d.iterdir() if p.is_file() and not p.is_symlink()}
        require(
            {
                "apparatus.tsv",
                "original.mvd",
                "clocks.txt",
                "events.00001.gz",
                "raw-A1.00001.gz",
                "raw-B1.00001.gz",
            }
            <= paths.keys(),
            "incomplete world",
        )
        cold = root / "originals" / tag
        hashes = {name: copy_verified(p, cold / name) for name, p in paths.items()}
        atomic(cold / "manifest.json", hashes)
        retention.streams(cold, True)
        atomic(d / "sealed.json", dict(sha=digest(cold / "manifest.json")))
        print(
            tag,
            "sealed",
            sum(p.stat().st_size for p in paths.values()),
            time.time(),
            flush=True,
        )


def role(stage, role):
    require(role in ("server", "clients", "recorder"), "unknown role")
    root = stage.parents[2]
    b = issue(root)
    cfg = followon.validate_stage(stage)
    (u,) = [row for row in b["units"] if row["founder"] == cfg["founder"]]
    require(
        stage == stage_path(root, u, cfg["study"])
        and cfg["source"] == continued.sources(),
        "role source or path drift",
    )
    require(
        Path(continued.__file__)
        .resolve()
        .is_relative_to(Path(b["release"][cfg["study"]]["path"])),
        "wrong role package",
    )
    validate(stage, b, u, cfg["study"])
    with (stage / (role + ".owner")).open("x") as f:
        f.write(str(os.getpid()))
    jobs = [(j["tag"], j["kind"], j) for j in cfg["jobs"]]
    if role == "server":
        command = read(root / "ledger/launch.json")["permit"]
        server(cfg, stage, Path(cfg["native"]), guard(stage, b, cfg, command))
    elif role == "clients":
        clients(cfg, stage, Path(cfg["native"]), jobs)
    else:
        recorder(stage, cfg, jobs)


if __name__ == "__main__":
    stage = Path(sys.argv[1])
    try:
        role(stage, sys.argv[2])
    except BaseException as exc:
        if not isinstance(exc, FileExistsError) and not (stage / "abort.json").exists():
            atomic(stage / "abort.json", dict(role=sys.argv[2], error=repr(exc)))
        raise
