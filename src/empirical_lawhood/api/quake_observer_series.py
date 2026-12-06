# SPDX-License-Identifier: MPL-2.0
"""Server, client and recorder terminals for a bound E17 series."""

import argparse
import fcntl
import os
from pathlib import Path
import secrets
import shutil
import signal
import time

from empirical_lawhood.api.quake_practice_series import await_spec
from empirical_lawhood.api.quake_succession_series import await_end, owned, wait_roles, workers
from empirical_lawhood.adapters.quake.practice_custody import (
    atomic,
    copy_verified,
    digest,
    read,
)
from empirical_lawhood.adapters.quake.succession_custody import restore, seal, volume
from empirical_lawhood.adapters.quake.timing_live import World
from empirical_lawhood.adapters.quake.timing_readout import assess, review

REQUIRED = (
    "original.mvd",
    "apparatus.tsv",
    "clocks.txt",
    "recorded.json",
    "client-ended.json",
    "server-ended.json",
)


def required(spec):
    files = REQUIRED
    if spec.get("kind") == "present19":
        files += ("events.00001.gz", "raw-A1.00001.gz", "raw-B1.00001.gz", "inheritance.json")
    if spec.get("kind") == "stock18":
        files += ("moves.bin", "events.00001.gz", "raw-A1.00001.gz", "raw-B1.00001.gz")
        if spec["mode"] == "coop":
            files += ("raw-A2.00001.gz",)
            if spec["arm"] == "fresh":
                files += ("raw-B2.00001.gz",)
    return files


def archive_world(root, spec, cfg):
    tag = spec["tag"]
    run = root / "sessions" / tag
    d = run / "worlds" / tag
    cold = Path(cfg["archive"]) / "worlds" / tag
    cold.mkdir(parents=True, exist_ok=True)
    if not (cold / "seal.json").exists():
        if not (run / "abort.json").exists() and (run / "started.json").exists():
            atomic(run / "abort.json", dict(reason="interrupted acquisition"))
        wait_roles(root, run)
        if d.exists():
            for p in (d / "game/ktx/demos").glob("*.mvd"):
                p.rename(d / ("partial-" + p.name))
            finished = all(
                (d / f).is_file() and (d / f).stat().st_size > 0 for f in required(spec)
            )
            seal(d, cold, interrupted=not finished, required=required(spec))
        else:
            atomic(
                cold / "seal.json",
                dict(interrupted=True, files={}, bytes=0, compressed=0),
            )
    manifest = read(cold / "seal.json")
    if manifest["interrupted"]:
        result = dict(
            tag=tag,
            status="interrupted",
            reason=read(run / "abort.json")
            if (run / "abort.json").exists()
            else "interrupted before start",
        )
    else:
        item = manifest["files"]["recorded.json"]
        result = restore(dict(path=str(cold / item["stored"]), sha256=item["sha256"]))
    atomic(root / "results" / (tag + ".json"), result)
    return result


def recorder(root, cfg):
    if cfg.get("encounter") == 19:
        from empirical_lawhood.adapters.quake.present_live import World as WorldType
        from empirical_lawhood.adapters.quake.present_readout import assess as score, review as summarize
    elif cfg.get("encounter") == 18:
        from empirical_lawhood.adapters.quake.stock_live import World as WorldType
        from empirical_lawhood.adapters.quake.stock_readout import (
            assess as score,
            review as summarize,
        )
    else:
        WorldType, score, summarize = World, assess, review
    archive = Path(cfg["archive"])
    volume(cfg)
    archive.mkdir(exist_ok=True, parents=True)
    for name in ("config.json", "ready.json"):
        if (root / name).exists():
            copy_verified(root / name, archive / name)
    if cfg.get("binding"):
        copy_verified(Path(cfg["binding"]), archive / "binding.json")
    if not cfg["disposable"]:
        if not cfg.get("binding"):
            raise ValueError("Production requires a frozen source binding")
        proof = read(root / "ready.json")
        copy_verified(Path(proof["proof"]), archive / "commissioning.json")
        release = Path(cfg["binding"]).parent
        for p in release.rglob("*"):
            if p.is_file() and "__pycache__" not in p.parts:
                copy_verified(p, archive / "release" / p.relative_to(release))
        if cfg.get("encounter") in (18, 19):
            names = ("native", "stock_native") if cfg["encounter"] == 19 else ("native", "playback", "tools")
            for name in names:
                base = Path(cfg[name])
                for file in base.rglob("*"):
                    if file.is_file():
                        copy_verified(file, archive / name / file.relative_to(base))
    for name in ("sessions", "results", "assignments"):
        (root / name).mkdir(exist_ok=True)
    specs = read(root / "schedule.json")
    copy_verified(root / "schedule.json", archive / "schedule.json")
    summaries = {}
    sealed_bytes = 0
    for i, spec in enumerate(specs):
        tag = spec["tag"]
        path = root / "results" / (tag + ".json")
        run = root / "sessions" / tag
        if path.exists():
            manifest = read(archive / "worlds" / tag / "seal.json")
            if (
                not manifest["interrupted"]
                and digest(path) != manifest["files"]["recorded.json"]["sha256"]
            ):
                raise ValueError(f"closed result changed for {tag}")
            summaries[tag] = read(path)
        elif run.exists():
            summaries[tag] = archive_world(root, spec, cfg)
        elif cfg.get("encounter") == 19 and sealed_bytes + cfg["params"]["world_bytes"] > cfg["params"]["series_bytes"]:
            break
        else:
            volume(cfg)
            if cfg.get("encounter") == 19 and (shutil.disk_usage(root).free < cfg["floor"] + cfg["params"]["world_bytes"] or shutil.disk_usage(archive).free < cfg["params"]["world_bytes"] + cfg["floor"]):
                raise OSError("E19 capacity reserve at a closed-world boundary")
            if (
                shutil.disk_usage(root).free < cfg["floor"] + 32 * 1024**2
                or shutil.disk_usage(archive).free < 64 * 1024**2
            ):
                raise OSError("capacity reserve at world boundary")
            while not all(owned(root, r) for r in ("server", "client")):
                time.sleep(0.15)
            assigned = root / "assignments" / (spec["group"] + ".json")
            if not assigned.exists():
                atomic(
                    assigned,
                    dict(
                        group=spec["group"],
                        tags=[s["tag"] for s in specs if s["group"] == spec["group"]],
                        assigned_ns=time.time_ns(),
                    ),
                )
            copy_verified(assigned, archive / "assignments" / assigned.name)
            run.mkdir()
            atomic(run / "started.json", dict(tag=tag, started_ns=time.time_ns()))
            cold = archive / "worlds" / tag
            cold.mkdir(parents=True, exist_ok=False)
            atomic(root / "ticket.json", spec)
            print(
                f"{i + 1}/{len(specs)}  {tag}  recording on {spec.get('map', 'dm6')}",
                flush=True,
            )
            try:
                started = await_spec(run, tag)
                d = run / "worlds" / tag
                atomic(d / "armed.json", dict(disposable=cfg["disposable"]))
                raw = WorldType(cfg, spec, d, started["socket_dir"]).run()
                result = score(spec, raw, d)
                atomic(d / "recorded.json", result)
                await_end(root, run, d)
                seal(d, cold, required=required(spec))
                wait_roles(root, run)
                atomic(path, result)
                summaries[tag] = result
            except BaseException as exc:
                atomic(run / "abort.json", dict(error=repr(exc)))
                raise
        if cfg.get("encounter") == 19:
            sealed_bytes += read(archive / "worlds" / tag / "seal.json")["compressed"]
        copy_verified(path, archive / "results" / path.name)
        if i + 1 == len(specs) or specs[i + 1]["group"] != spec["group"]:
            current = summarize(specs[: i + 1], summaries, cfg["params"])
            progress = current["opportunities_only"] if cfg.get("encounter") == 19 else current
            atomic(root / "progress.json", progress)
            atomic(archive / "progress.json", progress)
            if spec["group"] in ("P008", "Q004", "H008"):
                snapshot = current.get("opportunities_only", current)
                atomic(archive / (spec["group"] + "-review.json"), snapshot)
            print(
                f"{spec['group']} closed  {len(summaries)} world dispositions",
                flush=True,
            )
    final = summarize(specs, summaries, cfg["params"])
    if cfg.get("encounter") == 19:
        final["sealed_world_bytes"] = sealed_bytes
        final["closure"] = "schedule" if len(summaries) == len(specs) else "byte ceiling"
    atomic(archive / "readout.json", final)
    seals = {tag: digest(archive / "worlds" / tag / "seal.json") for tag in summaries}
    atomic(
        archive / "series-seal.json",
        dict(
            config=digest(root / "config.json"),
            schedule=cfg["schedule_sha256"],
            release=cfg.get("binding_sha256"),
            worlds=seals,
            readout=digest(archive / "readout.json"),
        ),
    )
    atomic(
        root / "complete.json",
        dict(
            worlds=len(summaries),
            readout=digest(archive / "readout.json"),
            seal=digest(archive / "series-seal.json"),
        ),
    )
    copy_verified(root / "complete.json", archive / "complete.json")


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("config", type=Path)
    parser.add_argument("role", choices=("server", "client", "recorder"))
    args = parser.parse_args()
    run_role(args.config, args.role)


def run_role(config: Path, role: str):
    """Run a bound server, ordinary client or recorder for E17–E19."""
    if role not in ("server", "client", "recorder"):
        raise ValueError("Unknown encounter role")
    root = config.resolve().parent
    cfg = read(config)
    if cfg.get("encounter", 17) not in (17, 18, 19):
        raise ValueError("Unsupported observer encounter")
    os.umask(0o077)
    if digest(root / "schedule.json") != cfg["schedule_sha256"]:
        raise ValueError("allocation schedule changed")
    if cfg.get("binding"):
        binding = Path(cfg["binding"])
        if digest(binding) != cfg["binding_sha256"]:
            raise ValueError("frozen source identity changed")
        for file, expected in read(binding)["files"].items():
            if digest(Path(file)) != expected:
                raise ValueError(f"changed frozen input {file}")
    if not cfg["disposable"]:
        if not cfg.get("binding"):
            raise ValueError("Production requires a frozen source binding")
        proof = read(root / "ready.json")
        if (
            proof["config"] != digest(config)
            or proof["binding"] != digest(binding)
            or proof["proof_sha256"] != digest(Path(proof["proof"]))
        ):
            raise ValueError("commissioning or release identity changed")
    if (root / "complete.json").exists() and not (
        cfg.get("encounter") == 18 and role == "recorder"
    ):
        print("Series sealed", read(root / "complete.json"))
        return
    with (root / (role + ".lock")).open("a") as lock:
        fcntl.flock(lock, fcntl.LOCK_EX | fcntl.LOCK_NB)
        instance = secrets.token_hex(12)
        atomic(root / (role + "-instance.json"), dict(instance=instance))

        def terminate(*_):
            raise KeyboardInterrupt

        signal.signal(signal.SIGTERM, terminate)
        try:
            if role == "recorder":
                if (root / "suspended.json").exists():
                    (root / "suspended.json").rename(
                        root / f"suspension-{time.time_ns()}.json"
                    )
                if not (root / "complete.json").exists():
                    recorder(root, cfg)
                if cfg.get("encounter") == 18:
                    from empirical_lawhood.api.quake_stock_reel import publish

                    volume(cfg)
                    publish(root, cfg)
            else:
                while (root / "suspended.json").exists() and not owned(
                    root, "recorder"
                ):
                    time.sleep(0.15)
                workers(root, cfg, role, instance)
        except BaseException as exc:
            if role == "recorder":
                atomic(root / "suspended.json", dict(role=role, error=repr(exc)))
            raise


if __name__ == "__main__":
    main()
