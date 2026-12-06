# SPDX-License-Identifier: MPL-2.0
"""Build the paired transfer instrument and install native receipt clocks."""

import json
import os
import shutil
import subprocess
from copy import deepcopy
from pathlib import Path

from empirical_lawhood.adapters.quake.build_inputs import source_checkout
from empirical_lawhood.adapters.quake.installation import (
    bind_file,
    digest_file,
    verify_installation,
)


def build_motion(original, destination, log):
    project_root = source_checkout()
    spec = json.loads(
        (
            project_root / "src/empirical_lawhood/package_data/quake/transfer-motion.json"
        ).read_bytes()
    )
    patch = project_root / "configs/quake/native/transfer-motion.patch"
    source = destination / "sources/mvdsv"
    shutil.copytree(
        original["source_roots"]["mvdsv"],
        source,
        ignore=shutil.ignore_patterns("build"),
    )
    if digest_file(patch) != spec["patch"] or any(
        digest_file(source / f) != record["base"] for f, record in spec["files"].items()
    ):
        raise ValueError("unexpected native movement source")
    with log.open("ab") as out:
        for command in (
            ["patch", "--batch", "-p1", "-i", str(patch)],
            [
                "cmake",
                "-S",
                str(source),
                "-B",
                str(source / "build"),
                "-DCMAKE_BUILD_TYPE=Release",
            ],
            ["cmake", "--build", str(source / "build"), "--parallel", "6"],
        ):
            out.write((repr(command) + "\n").encode())
            out.flush()
            subprocess.run(
                command, cwd=source, stdout=out, stderr=subprocess.STDOUT, check=True
            )
    return source, spec


def install_transfer(dm6, gallery, destination):
    project_root = source_checkout()
    bases = {
        name: verify_installation(path, public_marks=True, gallery=name == "gallery")
        for name, path in (("dm6", dm6), ("gallery", gallery))
    }
    spec = json.loads(
        (
            project_root / "src/empirical_lawhood/package_data/quake/transfer-native.json"
        ).read_bytes()
    )
    patch = project_root / "configs/quake/native/transfer-queue.patch"
    if digest_file(patch) != spec["patch"]:
        raise ValueError("queue instrument patch has changed")
    destination.mkdir(parents=True, exist_ok=False, mode=0o700)
    source = destination / "sources/ezquake"
    shutil.copytree(
        bases["dm6"]["source_roots"]["ezquake"],
        source,
        ignore=shutil.ignore_patterns("build"),
    )
    if digest_file(source / "src/el_bridge.c") != spec["base"]:
        raise ValueError("unexpected original public-client source")
    log = destination / "build.log"
    with log.open("xb") as out:
        commands = [
            ["patch", "--batch", "-p1", "-i", str(patch)],
            [
                "cmake",
                "-S",
                str(source),
                "-B",
                str(source / "build"),
                "-DCMAKE_BUILD_TYPE=Release",
                "-DUSE_SYSTEM_LIBS=ON",
                "-DGIT_SUBMODULE=OFF",
                "-DJQ_EXECUTABLE=OFF",
                r"-DCMAKE_C_FLAGS=-DSDL_HINT_APP_NAME=\"SDL_APP_NAME\"",
            ],
            ["cmake", "--build", str(source / "build"), "--parallel", "6"],
        ]
        for command in commands:
            out.write((repr(command) + "\n").encode())
            out.flush()
            subprocess.run(
                command, cwd=source, stdout=out, stderr=subprocess.STDOUT, check=True
            )
    if digest_file(source / "src/el_bridge.c") != spec["bridge"]:
        raise ValueError("built from an unexpected queue instrument")
    (binary,) = [
        p
        for p in (source / "build").glob("ezquake*")
        if p.is_file() and os.access(p, os.X_OK)
    ]
    server, motion = build_motion(bases["dm6"], destination, log)
    for name, base in bases.items():
        dest = destination / name
        dest.mkdir()
        original = Path(base["game_directory"])
        game = dest / "game"
        # Each venue owns its new demo directory, mutable client state and logs.
        for part in ("id1", "ktx"):
            (game / part).mkdir(parents=True)
        (game / "ktx/demos").mkdir()
        shutil.copytree(original / "ktx/bots", game / "ktx/bots")
        files = deepcopy(base["files"])
        for key, rel in (
            ("pak0", "id1/pak0.pak"),
            ("pak1", "id1/pak1.pak"),
            ("client_config", "id1/el-client.cfg"),
            ("server_config", "ktx/server.cfg"),
            ("ktx", "ktx/qwprogs.so"),
            ("gallery_map", "ktx/maps/elgallery.bsp"),
        ):
            if key in files:
                target = game / rel
                target.parent.mkdir(exist_ok=True, parents=True)
                shutil.copyfile(files[key]["path"], target)
                files[key] = bind_file(target)
        census = json.loads(Path(files["source_manifest"]["path"]).read_bytes())
        census["files"]["ezquake"]["src/el_bridge.c"] = spec["bridge"]
        census["files"]["mvdsv"].update(
            {f: r["source"] for f, r in motion["files"].items()}
        )
        manifest = dest / "native-source.json"
        manifest.write_text(json.dumps(census, indent=2, sort_keys=True) + "\n")
        files.update(
            source_manifest=bind_file(manifest),
            build_log=bind_file(log),
            ezquake=bind_file(binary),
            mvdsv=bind_file(server / "build/mvdsv"),
        )
        cfg = {
            **base,
            "files": files,
            "source_roots": {
                **base["source_roots"],
                "ezquake": str(source),
                "mvdsv": str(server),
            },
            "game_directory": str(game),
            "transfer_queue": spec,
            "transfer_motion": motion,
        }
        path = dest / "installation.json"
        path.write_text(json.dumps(cfg, indent=2, sort_keys=True) + "\n")
        verify_installation(path, public_marks=True, gallery=name == "gallery")
        print(path, flush=True)


def install_clocks(original, destination):
    root = source_checkout()
    base = verify_installation(original, public_marks=True, gallery=True)
    spec = json.loads(
        (
            root / "src/empirical_lawhood/package_data/quake/receipt-clocks.json"
        ).read_bytes()
    )
    patch = root / "configs/quake/native/receipt-clocks.patch"
    if digest_file(patch) != spec["patch"]:
        raise ValueError("native receipt patch differs")
    destination.mkdir(mode=0o700, parents=True, exist_ok=False)
    sources = destination / "sources"
    for name in ("ezquake", "mvdsv"):
        shutil.copytree(
            base["source_roots"][name],
            sources / name,
            ignore=shutil.ignore_patterns("build"),
        )
    for name, record in spec["files"].items():
        if digest_file(sources / name) != record["base"]:
            raise ValueError(f"unexpected source for {name}")
    log = destination / "build.log"
    with log.open("xb") as out:
        subprocess.run(
            ["patch", "--batch", "-p1", "-i", str(patch)],
            cwd=sources,
            stdout=out,
            stderr=subprocess.STDOUT,
            check=True,
        )
        for name in ("ezquake", "mvdsv"):
            source = sources / name
            cmd = [
                "cmake",
                "-S",
                str(source),
                "-B",
                str(source / "build"),
                "-DCMAKE_BUILD_TYPE=Release",
            ]
            if name == "ezquake":
                cmd.extend(
                    [
                        "-DUSE_SYSTEM_LIBS=ON",
                        "-DGIT_SUBMODULE=OFF",
                        "-DJQ_EXECUTABLE=OFF",
                        r"-DCMAKE_C_FLAGS=-DSDL_HINT_APP_NAME=\"SDL_APP_NAME\"",
                    ]
                )
            for command in (
                cmd,
                ["cmake", "--build", str(source / "build"), "--parallel", "6"],
            ):
                out.write((repr(command) + "\n").encode())
                out.flush()
                subprocess.run(
                    command,
                    cwd=source,
                    stdout=out,
                    stderr=subprocess.STDOUT,
                    check=True,
                )
    original_game = Path(base["game_directory"])
    game = destination / "game"
    files = dict(base["files"])
    for role, record in list(files.items()):
        path = Path(record["path"])
        if path.is_relative_to(original_game):
            dest = game / path.relative_to(original_game)
            dest.parent.mkdir(parents=True, exist_ok=True)
            shutil.copyfile(path, dest)
            files[role] = bind_file(dest)
    shutil.copytree(original_game / "ktx/bots", game / "ktx/bots")
    (game / "ktx/demos").mkdir()
    census = json.loads(Path(files["source_manifest"]["path"]).read_bytes())
    for name, rec in spec["files"].items():
        owner, relative = name.split("/", 1)
        census["files"][owner][relative] = rec["source"]
    document = destination / "native-source.json"
    document.write_text(json.dumps(census, sort_keys=True, indent=2) + "\n")
    (binary,) = [
        p
        for p in (sources / "ezquake/build").glob("ezquake*")
        if p.is_file() and os.access(p, os.X_OK)
    ]
    files.update(
        source_manifest=bind_file(document),
        build_log=bind_file(log),
        ezquake=bind_file(binary),
        mvdsv=bind_file(sources / "mvdsv/build/mvdsv"),
    )
    config = {
        **base,
        "files": files,
        "source_roots": {
            **base["source_roots"],
            **{k: str(sources / k) for k in ("ezquake", "mvdsv")},
        },
        "game_directory": str(game),
        "receipt_clocks": spec,
    }
    manifest = destination / "installation.json"
    manifest.write_text(json.dumps(config, sort_keys=True, indent=2) + "\n")
    verify_installation(manifest, public_marks=True, gallery=True)
    print(manifest, flush=True)
