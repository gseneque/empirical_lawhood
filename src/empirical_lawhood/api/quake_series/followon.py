# SPDX-License-Identifier: MPL-2.0
"""A local rehearsal is exposed work. This operator has no live production route."""

import json, os, shlex, shutil, subprocess, sys
from pathlib import Path
from empirical_lawhood.adapters.quake.practice_custody import read, atomic, digest
from empirical_lawhood.adapters.quake.inquiry_readout import verify
from empirical_lawhood.api.quake_series_inputs import freeze_package
from .continued import launch, supervise

PROJECT = Path(__file__).resolve().parents[4]


def seal(study, release, native):
    number = {"continued": 20, "exchange": 21, "relay": 22, "expiry": 23}[study]
    native = native.resolve()
    if subprocess.check_output(["git", "status", "--porcelain"], cwd=PROJECT):
        raise ValueError("freeze requires a clean checkout")
    if read(native / "manifest.json")["study"] != study:
        raise ValueError("wrong native apparatus")
    release.mkdir(parents=True, exist_ok=False)
    freeze_package(
        PROJECT,
        release,
        f"configs/quake/native/el_{study}.c",
        "configs/quake/native/el16_print.inc",
        *(
            ["configs/quake/native/el_exchange.c"]
            if study in ("relay", "expiry")
            else []
        ),
        f"programmes/interactive/quake/workflows/encounter/protocols/encounter-{number}-{study}.md",
    )
    atomic(
        release / "binding.json",
        dict(
            study=study,
            native=str(native),
            manifest=digest(native / "manifest.json"),
            head=subprocess.check_output(
                ["git", "rev-parse", "HEAD"], cwd=PROJECT, text=True
            ).strip(),
            files={
                str(p.relative_to(release)): digest(p)
                for p in release.rglob("*")
                if p.is_file()
            },
        ),
    )


def validate(release, study):
    binding = read(release / "binding.json")
    if binding["study"] != study or any(
        digest(release / k) != v for k, v in binding["files"].items()
    ):
        raise ValueError("changed follow-on release")
    native = Path(binding["native"])
    if digest(native / "manifest.json") != binding["manifest"] or any(
        digest(native / k) != v
        for k, v in read(native / "manifest.json")["files"].items()
    ):
        raise ValueError("changed native module")
    return native


def validate_stage(root):
    stage = read(root / "stage.json")
    release = Path(stage["release"])
    if (
        digest(root / "allocation.json") != stage["allocation"]
        or digest(release / "binding.json") != stage["binding"]
    ):
        raise ValueError("changed live assignment")
    cfg = read(root / "allocation.json")
    if (
        os.stat(root).st_dev != stage["device"]
        or shutil.disk_usage(root).free <= cfg["floor"]
    ):
        raise OSError("wrong volume or reserve lost")
    if validate(release, cfg["study"]) != Path(cfg["native"]):
        raise ValueError("wrong native binding")
    return cfg


def status(root):
    cfg = read(root / "allocation.json")
    closed = []
    next_tag = None
    for s in cfg["jobs"]:
        tag = s["tag"]
        if not (root / "worlds" / tag / "sealed.json").exists():
            next_tag = tag
            break
        verify(root, tag)
        closed.append(tag)
    owners = {}
    for p in root.glob("*.owner"):
        pid = int(p.read_text())
        owners[p.stem] = dict(pid=pid, active=Path(f"/proc/{pid}").exists())
    return dict(
        mode=cfg["mode"],
        study=cfg["study"],
        assigned=len(cfg["jobs"]),
        closed=closed,
        next_tag=next_tag,
        interrupted=(root / "abort.json").exists(),
        owners=owners,
        free=shutil.disk_usage(root).free,
        floor=cfg["floor"],
    )


def prepare(a, root):
    if a.mode == "admit":
        raise ValueError("live production is outside the rehearsal allocation")
    if a.mode == "freeze":
        return seal(a.study, root, a.native)
    release = a.release.resolve()
    native = validate(release, a.study)
    if a.mode == "rehearsal":
        if (
            not a.cal
            or not (a.cal / "summary.json").exists()
            or status(a.cal)["next_tag"]
            or read(a.cal / "allocation.json")["study"] != a.study
        ):
            raise ValueError("verified calibration required")
    launch(
        a.study,
        a.mode,
        root,
        native,
        a.port,
        a.cal,
        prepare_only=True,
        assignment=read(a.assignment) if getattr(a, "assignment", None) else None,
    )
    q = shlex.quote
    atomic(
        root / "stage.json",
        dict(
            release=str(release),
            allocation=digest(root / "allocation.json"),
            binding=digest(release / "binding.json"),
            device=os.stat(root).st_dev,
            calibration=digest(a.cal / "summary.json") if a.cal else None,
        ),
    )
    script = root / "launch"
    script.write_text(
        "#!/bin/sh\nset -eu\numask 077\nexport PYTHONDONTWRITEBYTECODE=1\nexport PYTHONPATH="
        + q(str(release / "src"))
        + "\nexec "
        + q(sys.executable)
        + " -u -m empirical_lawhood.api.quake_series.continued "
        + q(str(root))
        + ' "$1"\n'
    )
    script.chmod(0o700)
    print(script)


def operate(a):
    if a.action == "build":
        from empirical_lawhood.adapters.quake.observer_build import build_followon

        build_followon(
            a.study, a.parent.resolve(), a.ktx.resolve(), a.destination.resolve()
        )
        return 0
    root = a.directory.resolve()
    if a.action == "prepare":
        prepare(a, root)
        return 0
    if (root / "stage.json").exists():
        validate_stage(root)
    if read(root / "allocation.json")["study"] != a.study:
        raise ValueError("wrong study")
    if a.action == "run":
        if (root / "worlds").exists() or not (root / "stage.json").exists():
            raise ValueError("a prepared, uncontacted stage is required")
        supervise(root)
        return 0
    info = status(root)
    if a.action == "recover":
        if any(o["active"] for o in info["owners"].values()):
            raise ValueError("active recorder")
        # Never rerun an interrupted contact or select a replacement.
        info["next_untouched"] = [
            s["tag"]
            for s in read(root / "allocation.json")["jobs"]
            if not (root / "worlds" / s["tag"]).exists()
        ]
    elif a.action in ("verify", "export"):
        if info["next_tag"]:
            raise ValueError("partial, use status or recover")
        if a.study == "expiry":
            from empirical_lawhood.adapters.quake.expiry_readout import summary
        elif a.study == "relay":
            from .relay import summary
        elif a.study == "continued":
            from empirical_lawhood.adapters.quake.continued_readout import summary
        else:
            from .exchange import verify_lineage as summary
        result = summary(root)
        if a.action == "export":
            dest = a.output_directory
            dest.mkdir(exist_ok=False, parents=True)
            atomic(dest / "summary.json", result)
        info["summary"] = digest(root / "summary.json")
    print(json.dumps(info, sort_keys=True))
    return 0
