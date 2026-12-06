# SPDX-License-Identifier: MPL-2.0
"""Prepare and verify the E18 stock encounter using its registered inputs."""

import os
import secrets
import shutil
import subprocess
from pathlib import Path

from empirical_lawhood.adapters.quake.build_inputs import (
    native_directory,
    series_directory,
    source_checkout,
)
from empirical_lawhood.adapters.quake.practice_custody import atomic, digest, read
from empirical_lawhood.adapters.quake.stock_design import PARAMS, schedule
from empirical_lawhood.api.quake_series_inputs import (
    archive_location,
    freeze_package,
    write_role_launcher,
)

PLAN = "programmes/interactive/quake/workflows/encounter/protocols/encounter-18-stock-worlds.md"
GUIDE = "programmes/interactive/quake/workflows/encounter/encounter-18.md"


def configure(root, mode, port, release=None):
    project_root = source_checkout()
    series_root = series_directory(project_root, 18)
    native_root = native_directory(project_root, 18)
    mount, archive_root = archive_location(project_root, 18) if mode == "production" else (None, None)
    disposable = mode != "production"
    archive = (
        root / "cold"
        if disposable
        else archive_root / "encounter-18"
    )
    if not disposable and (not mount.is_mount() or archive.exists() or not release):
        raise ValueError(
            "Production needs its original EL volume and an unissued destination"
        )
    root.mkdir(parents=True, exist_ok=False)
    seed = 785118 if disposable else secrets.randbits(128)
    specs = schedule(seed, disposable)
    atomic(root / "schedule.json", specs)
    p = dict(PARAMS)
    if disposable:
        p.update(founders=22, newcomers=20, competitive=34)
    cfg = dict(
        encounter=18,
        prefix="e18",
        id=secrets.token_hex(4),
        params=p,
        seed=str(seed),
        mode=mode,
        port=port,
        native=str(native_root),
        archive=str(archive),
        mount=None if disposable else str(mount),
        volume_id=None if disposable else os.statvfs(mount).f_fsid,
        disposable=disposable,
        floor=512 * 1024**2,
        schedule_sha256=digest(root / "schedule.json"),
        playback=str(series_root / "playback"),
        tools=str(series_root / "tools"),
    )
    if release:
        cfg.update(
            binding=str(release / "binding.json"),
            binding_sha256=digest(release / "binding.json"),
        )
    atomic(root / "config.json", cfg)
    write_role_launcher(project_root, root, release or project_root, 18, tools=series_root / "tools")


def media(playback, tools):
    project_root = source_checkout()
    series_root = series_directory(project_root, 18)
    from empirical_lawhood.adapters.quake.installation import bind_file
    from empirical_lawhood.adapters.quake.reel_capture import playback_inputs

    rec, _ = playback_inputs(playback, {})
    d = series_root / "playback"
    d.mkdir(exist_ok=True)
    for key in ("binary",):
        p = Path(rec[key]["path"])
        shutil.copy2(p, d / p.name)
        rec[key] = bind_file(d / p.name)
    atomic(d / "replay.json", rec)
    dest = series_root / "tools"
    dest.mkdir(exist_ok=True)
    for name in ("xvfb-run", "Xvfb", "woff2_decompress"):
        candidate = tools / name if tools else None
        source = candidate if candidate and candidate.is_file() else shutil.which(name)
        if source is None:
            raise FileNotFoundError(f"Select the directory containing {name} with --tools.")
        shutil.copy2(source, dest / name)


def freeze(dest):
    project_root = source_checkout()
    series_root = series_directory(project_root, 18)
    native_root = native_directory(project_root, 18)
    dest.mkdir(parents=True, exist_ok=False)
    import sys
    freeze_package(project_root, dest, GUIDE, PLAN, "configs/quake/native/el_stock.c", "tests/test_quake_stock.py")
    # Exercise the renderer's late resource reads with only the frozen package on its path.
    probe = """from pathlib import Path
from empirical_lawhood.adapters.quake import reel_capture, reel_render
from importlib.resources import files
import sys
package=Path(files("empirical_lawhood"))
assert package.is_relative_to(Path(sys.argv[1]))
reel_capture.playback_inputs(Path(sys.argv[2]),{})
reel_render.implementation()
assert (package/"workbench/assets/InterVariable.woff2").is_file()
"""
    subprocess.run(
        [sys.executable, "-c", probe, str(dest / "src"), str(series_root / "playback")],
        cwd=dest,
        env={
            **os.environ,
            "PYTHONPATH": str(dest / "src"),
            "PYTHONDONTWRITEBYTECODE": "1",
        },
        check=True,
    )
    manifest = read(native_root / "manifest.json")
    if manifest["observer"] != digest(
        project_root / "configs/quake/native/el_stock.c"
    ) or manifest["builder"] != digest(project_root / "src/empirical_lawhood/adapters/quake/observer_build.py"):
        raise ValueError("Native sources differ from binary binding")
    files = {
        str(p): digest(p)
        for base in (dest, series_root / "playback", series_root / "tools")
        for p in base.rglob("*")
        if p.is_file()
    }
    for name, h in manifest["files"].items():
        if digest(native_root / name) != h:
            raise ValueError(name)
        files[str(native_root / name)] = h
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


def check_editor_release(trials, release):
    """A new offline edit can inherit verified commissioning of identical live code."""
    previous = read(trials / "config.json")
    old = Path(previous["binding"])
    if not previous["disposable"] or digest(old) != previous["binding_sha256"]:
        raise ValueError("A bound disposable source is required")

    def science(binding):
        result = {}
        for name, h in read(binding)["files"].items():
            p = Path(name)
            if digest(p) != h:
                raise ValueError(f"Changed bound input {name}")
            label = (
                str(p.relative_to(binding.parent))
                if p.is_relative_to(binding.parent)
                else name
            )
            if label not in (
                "src/empirical_lawhood/api/quake_stock_reel.py",
                "src/empirical_lawhood/api/quake_series/stock.py",
                "src/empirical_lawhood/api/quake_series/stock_verification.py",
            ):
                result[label] = h
        return result

    if science(old) != science(release / "binding.json"):
        raise ValueError(
            "Scientific or native inputs changed; fresh live commissioning required"
        )


def reedit(root, release, trials):
    from empirical_lawhood.adapters.quake.practice_custody import copy_verified

    check_editor_release(trials, release)
    before = read(trials / "config.json")
    seal = read(trials / "complete.json")
    if digest(trials / "cold/series-seal.json") != seal["seal"]:
        raise ValueError("Changed scientific seal")
    configure(root, "rehearsal", before["port"], release)
    # A separate media-only copy retains the original scientific attribution and seal.
    # Publishing complete.json last prevents a partly staged directory from appearing closed.
    for path in (trials / "cold").rglob("*"):
        rel = path.relative_to(trials / "cold")
        if (
            path.is_file()
            and rel.parts[0] != "reel"
            and not rel.parts[0].startswith(".")
        ):
            copy_verified(path, root / "cold" / rel)
    copy_verified(trials / "complete.json", root / "complete.json")
    atomic(
        root / "edit-source.json",
        dict(
            trials=str(trials),
            seal=seal["seal"],
            acquisition=before["binding_sha256"],
            editor=digest(release / "binding.json"),
        ),
    )


def admit(release, trials, root, port, edit=None):
    cfg = read(trials / "config.json")
    final = read(trials / "cold/readout.json")
    media_root = edit or trials
    if edit:
        check_editor_release(trials, release)
        source = read(edit / "edit-source.json")
        if (
            source["trials"] != str(trials)
            or source["seal"] != digest(trials / "cold/series-seal.json")
            or source["editor"] != digest(release / "binding.json")
        ):
            raise ValueError("Different scientific series or editor")
    film = read(media_root / "cold/reel/manifest.json")
    if film["series"] != digest(trials / "cold/series-seal.json") or film.get(
        "editor_release"
    ) != digest(release / "binding.json"):
        raise ValueError("Unbound film or series")
    if not {"coop", "ffa", "tdm"}.issubset(c["id"] for c in film["cuts"]):
        raise ValueError(
            "All three native cameras must be demonstrated in commissioning"
        )
    if (
        not cfg["disposable"]
        or (not edit and cfg["binding_sha256"] != digest(release / "binding.json"))
        or len(final["worlds"]) != 4
        or any(w.get("status") != "closed" for w in final["worlds"])
        or any(not w["census"].get("usable") for w in final["worlds"])
        or len(film["cuts"]) < 3
    ):
        raise ValueError(
            "Four closed native worlds, actual opportunities and three verified film chapters required"
        )
    for w in final["worlds"]:
        n = w["census"]
        if w["mode"] == "coop" and (
            n["vertical_buttons"] < 2
            or not n["stock_monsters"]
            or set(w["actors"])
            != ({"A", "B", "C", "D"} if w["arm"] == "fresh" else {"A", "B", "C"})
        ):
            raise ValueError("Natural co-op world and successor admission required")
        if w["mode"] == "tdm" and (
            not n.get("received_live") or not n.get("received_other")
        ):
            raise ValueError("Team recipients must receive both message assignments")
    if digest(media_root / "cold/reel/show-reel.mp4") != film["movie_sha256"]:
        raise ValueError("Commissioning movie differs")
    proof = trials / "qualification.json"
    atomic(
        proof,
        dict(
            binding=cfg["binding_sha256"],
            config=digest(trials / "config.json"),
            readout=digest(trials / "cold/readout.json"),
            series=digest(trials / "cold/series-seal.json"),
            film=digest(media_root / "cold/reel/manifest.json"),
            editor=digest(release / "binding.json"),
            film_source=str(media_root),
            worlds=final["worlds"],
        ),
    )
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
