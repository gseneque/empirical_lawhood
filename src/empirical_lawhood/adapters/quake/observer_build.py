# SPDX-License-Identifier: MPL-2.0
"""Build the E17 timing, E18 stock and E19 present native instruments."""

import os
import shutil
import subprocess
import tempfile
from pathlib import Path

from empirical_lawhood.adapters.quake.build_inputs import (
    gallery_installation,
    native_directory,
    series_directory,
    source_checkout,
)
from empirical_lawhood.adapters.quake.installation import verify_installation
from empirical_lawhood.adapters.quake.practice_custody import atomic, digest, read


def build_timing():
    project_root = source_checkout()
    series_root = series_directory(project_root, 17)
    native_root = native_directory(project_root, 17)
    gallery_manifest = gallery_installation(project_root)
    parent_native = native_directory(project_root, 16)
    series_root.mkdir(exist_ok=True)
    old = verify_installation(gallery_manifest, public_marks=True, gallery=True)
    manifest = read(parent_native / "manifest.json")
    with tempfile.TemporaryDirectory(prefix="build-", dir=series_root) as tmp:
        work = Path(tmp)
        dest = work / "native"
        dest.mkdir()
        for name, expected in manifest["files"].items():
            if name == "game/ktx/qwprogs.so":
                continue
            p = parent_native / name
            if digest(p) != expected:
                raise ValueError(f"changed native input {p}")
            target = dest / name
            target.parent.mkdir(exist_ok=True, parents=True)
            os.link(p, target)
        source = work / "ktx"
        shutil.copytree(
            old["source_roots"]["ktx"],
            source,
            ignore=shutil.ignore_patterns(".git", "build"),
        )
        patch = project_root / "configs/quake/native/el_timing.c"
        shutil.copyfile(patch, source / "src/el_gallery.c")
        client = source / "src/client.c"
        text = client.read_text()
        point = "void PlayerPreThink(void)\n{"
        if text.count(point) != 1:
            raise ValueError("different KTX prethink entry")
        client.write_text(
            text.replace(
                point,
                point
                + "\n\textern void EL_TimingContact(gedict_t *);\n\tEL_TimingContact(self);",
            )
        )
        subprocess.run(
            ["cmake", "-S", source, "-B", work / "out", "-DCMAKE_BUILD_TYPE=Release"],
            check=True,
        )
        subprocess.run(
            [
                "cmake",
                "--build",
                work / "out",
                "--target",
                "qwprogs",
                "--parallel",
                "6",
            ],
            check=True,
        )
        shutil.copy2(work / "out/qwprogs.so", dest / "game/ktx/qwprogs.so")
        atomic(
            dest / "manifest.json",
            {
                "base": digest(gallery_manifest),
                "parent": digest(parent_native / "manifest.json"),
                "instrument": digest(patch),
                "prethink": digest(client),
                "files": {
                    str(p.relative_to(dest)): digest(p)
                    for p in dest.rglob("*")
                    if p.is_file()
                },
            },
        )
        dest.rename(native_root)


def replace(path, before, after):
    s = path.read_text()
    if s.count(before) != 1:
        raise ValueError(f"Unexpected source at {path}: {before}")
    path.write_text(s.replace(before, after))


def build_stock(reuse_client=None):
    project_root = source_checkout()
    series_root = series_directory(project_root, 18)
    native_root = native_directory(project_root, 18)
    gallery_manifest = gallery_installation(project_root)
    parent_native = native_directory(project_root, 17)
    series_root.mkdir(exist_ok=True)
    old = verify_installation(gallery_manifest, public_marks=True, gallery=True)
    manifest = read(parent_native / "manifest.json")
    with tempfile.TemporaryDirectory(dir=series_root) as tmp:
        work = Path(tmp)
        dest = work / "native"
        for name, expected in manifest["files"].items():
            if name in ("game/ktx/qwprogs.so", "ezquake") or name.endswith(".bsp"):
                continue
            p = parent_native / name
            if digest(p) != expected:
                raise ValueError(p)
            target = dest / name
            target.parent.mkdir(exist_ok=True, parents=True)
            os.link(p, target)
        roots = old["source_roots"]
        for module in ("ktx", "ezquake"):
            shutil.copytree(
                roots[module],
                work / module,
                ignore=shutil.ignore_patterns(".git", "build", "build-*"),
            )
        src = work / "ktx/src"
        patch = project_root / "configs/quake/native/el_stock.c"
        shutil.copyfile(patch, src / "el_gallery.c")
        hooks = [
            (
                "buttons.c",
                "SUB_CalcMove(self->pos2, self->speed, button_wait);",
                'EL_StockEvent("press",self,PROG_TO_EDICT(self->s.v.enemy));',
            ),
            (
                "doors.c",
                "SUB_CalcMove(self->pos2, self->speed, door_hit_top);",
                'EL_StockEvent("engage",self,activator);',
            ),
            (
                "doors.c",
                "SUB_CalcMove(self->pos1, self->speed, door_hit_bottom);",
                'EL_StockEvent("return",self,NULL);',
            ),
            ("items.c", "// armor touch sound", 'EL_StockEvent("take",self,other);'),
            (
                "items.c",
                "self->model = self->mdl;\t// restore original model",
                'if (!strncmp(self->classname,"item_armor",10)) EL_StockEvent("restore",self,NULL);',
            ),
        ]
        for name, point, hook in hooks:
            replace(
                src / name,
                point,
                "extern void EL_StockEvent(const char *,gedict_t *,gedict_t *);\n\t"
                + hook
                + "\n\t"
                + point,
            )
        bridge = work / "ezquake/src/el_bridge.c"
        replace(
            bridge,
            "name_length = (size_t)(separator - line);",
            "int team = line[0] == '(' && separator > line && separator[-1] == ')';\n    if (team) line++;\n    name_length = (size_t)(separator - line) - team;",
        )
        replace(
            bridge,
            'json_pack("{s:s#,s:i}", "sender", line, (int)name_length, "offset", end - 3)',
            'json_pack("{s:s#,s:i,s:s}", "sender", line, (int)name_length, "offset", end - 3, "channel", team ? "team" : "public")',
        )
        with (dest / "build.log").open("wb") as log:
            for name, target, options in [
                ("ktx", "qwprogs", []),
                (
                    "ezquake",
                    None,
                    [
                        "-DUSE_SYSTEM_LIBS=ON",
                        "-DGIT_SUBMODULE=OFF",
                        "-DJQ_EXECUTABLE=OFF",
                        r"-DCMAKE_C_FLAGS=-DSDL_HINT_APP_NAME=\"SDL_APP_NAME\"",
                    ],
                ),
            ]:
                if name == "ezquake" and reuse_client is not None:
                    prev = read(reuse_client / "manifest.json")
                    if (
                        prev["bridge"] != digest(bridge)
                        or prev["base"] != digest(gallery_manifest)
                        or digest(reuse_client / "ezquake") != prev["files"]["ezquake"]
                    ):
                        raise ValueError(
                            "Cached client differs from selected source or binary"
                        )
                    os.link(reuse_client / "ezquake", dest / "ezquake")
                    continue
                out = work / (name + "-build")
                subprocess.run(
                    [
                        "cmake",
                        "-S",
                        work / name,
                        "-B",
                        out,
                        "-DCMAKE_BUILD_TYPE=Release",
                        *options,
                    ],
                    stdout=log,
                    stderr=subprocess.STDOUT,
                    check=True,
                )
                subprocess.run(
                    [
                        "cmake",
                        "--build",
                        out,
                        *(["--target", target] if target else []),
                        "--parallel",
                        "8",
                    ],
                    stdout=log,
                    stderr=subprocess.STDOUT,
                    check=True,
                )
                if target:
                    shutil.copy2(out / "qwprogs.so", dest / "game/ktx/qwprogs.so")
                else:
                    (binary,) = (
                        p
                        for p in out.glob("ezquake*")
                        if p.is_file() and os.access(p, os.X_OK)
                    )
                    shutil.copy2(binary, dest / "ezquake")
        atomic(
            dest / "manifest.json",
            dict(
                base=digest(gallery_manifest),
                parent=digest(parent_native / "manifest.json"),
                observer=digest(patch),
                builder=digest(Path(__file__)),
                bridge=digest(bridge),
                files={
                    str(p.relative_to(dest)): digest(p)
                    for p in dest.rglob("*")
                    if p.is_file()
                },
            ),
        )
        dest.rename(native_root)


def build_present():
    project_root = source_checkout()
    series_root = series_directory(project_root, 19)
    native_root = native_directory(project_root, 19)
    gallery_manifest = gallery_installation(project_root)
    parent_native = native_directory(project_root, 16)
    series_root.mkdir(exist_ok=True)
    old = verify_installation(gallery_manifest, public_marks=True, gallery=True)
    patch = project_root / "configs/quake/native/el_present.c"
    with tempfile.TemporaryDirectory(dir=series_root) as tmp:
        work = Path(tmp)
        dest = work / "native"
        for name, expected in read(parent_native / "manifest.json")["files"].items():
            src = parent_native / name
            if digest(src) != expected:
                raise ValueError(src)
            if name not in ("game/ktx/qwprogs.so", "mvdsv"):
                target = dest / name
                target.parent.mkdir(parents=True, exist_ok=True)
                os.link(src, target)
        src = work / "ktx"
        shutil.copytree(
            old["source_roots"]["ktx"],
            src,
            ignore=shutil.ignore_patterns(".git", "build"),
        )
        shutil.copy2(patch, src / "src/el_gallery.c")
        client = src / "src/client.c"
        point = "void PlayerPreThink(void)\n{"
        replace(
            client,
            point,
            point
            + "\n    extern void EL_PresentContact(gedict_t *);\n    EL_PresentContact(self);",
        )
        with (dest / "build.log").open("wb") as log:
            for command in (
                ["cmake", "-S", src, "-B", work / "out", "-DCMAKE_BUILD_TYPE=Release"],
                [
                    "cmake",
                    "--build",
                    work / "out",
                    "--target",
                    "qwprogs",
                    "--parallel",
                    "8",
                ],
            ):
                subprocess.run(
                    command, check=True, stdout=log, stderr=subprocess.STDOUT
                )
        shutil.copy2(work / "out/qwprogs.so", dest / "game/ktx/qwprogs.so")
        sv = work / "mvdsv"
        shutil.copytree(
            old["source_roots"]["mvdsv"],
            sv,
            ignore=shutil.ignore_patterns(".git", "build"),
        )
        cmds = sv / "src/pr2_cmds.c"
        replace(
            cmds,
            "void PF2_sprint(int entnum",
            "extern char *EL16_Print(client_t *, int, char *);\nvoid PF2_sprint(int entnum",
        )
        point = "// do not print to client in such state"
        replace(cmds, point, "s = EL16_Print(client, level, s);\n\t" + point)
        guard = sv / "src/el_guard.c"
        guard.write_text(guard.read_text() + '\n#include "el19_print.inc"\n')
        inc = project_root / "configs/quake/native/el16_print.inc"
        text = inc.read_text()
        for before, after in (
            (" && original[3] == 'B'", ""),
            (
                '"%s/route", getenv("EL16_WORLD")',
                '"%s/route-%c", getenv("EL16_WORLD"), original[3]',
            ),
        ):
            if text.count(before) != 1:
                raise ValueError(before)
            text = text.replace(before, after)
        (sv / "src/el19_print.inc").write_text(text)
        with (dest / "build.log").open("ab") as log:
            for command in (
                [
                    "cmake",
                    "-S",
                    sv,
                    "-B",
                    work / "server",
                    "-DCMAKE_BUILD_TYPE=Release",
                ],
                [
                    "cmake",
                    "--build",
                    work / "server",
                    "--target",
                    "mvdsv",
                    "--parallel",
                    "8",
                ],
            ):
                subprocess.run(
                    command, check=True, stdout=log, stderr=subprocess.STDOUT
                )
        shutil.copy2(work / "server/mvdsv", dest / "mvdsv")
        atomic(
            dest / "manifest.json",
            dict(
                instrument=digest(patch),
                builder=digest(Path(__file__)),
                parent=digest(parent_native / "manifest.json"),
                patched_prethink=digest(client),
                files={
                    str(p.relative_to(dest)): digest(p)
                    for p in dest.rglob("*")
                    if p.is_file()
                },
            ),
        )
        dest.rename(native_root)


def build_followon(study, parent, ktx, destination):
    """Compile a new gallery module against the licensed local client installation."""
    from .gallery_install import patch_source

    if study not in ("continued", "exchange", "relay", "expiry") or destination.exists():
        raise ValueError("select a new follow-on installation")
    project = source_checkout()
    patch = project / "configs/quake/native" / ("el_" + study + ".c")
    dest = destination
    dest.mkdir(parents=True, mode=0o700)
    original = read(parent / "manifest.json")
    for name, sha in original["files"].items():
        p = parent / name
        if not p.resolve().is_relative_to(parent.resolve()) or digest(p) != sha:
            raise ValueError("changed local native parent")
        if name not in ("game/ktx/qwprogs.so", "build.log"):
            (dest / name).parent.mkdir(parents=True, exist_ok=True)
            shutil.copy2(p, dest / name)
    with tempfile.TemporaryDirectory(prefix="module-", dir=dest.parent) as tmp:
        work = Path(tmp)
        src = work / "ktx"
        patch_source(ktx, src)
        shutil.copyfile(patch, src / "src/el_gallery.c")
        if study in ("relay","expiry"):
            shutil.copyfile(patch.with_name("el_exchange.c"),src / "src/el_exchange.c")
        point = "void PlayerPreThink(void)\n{"
        client = src / "src/client.c"
        replace(
            client,
            point,
            point
            + "\n\textern void EL_InquiryContact(gedict_t *);\n\tEL_InquiryContact(self);",
        )
        source = {
            str(p.relative_to(src)): digest(p)
            for p in sorted(src.rglob("*"))
            if p.is_file() and ".git" not in p.parts
        }
        with (dest / "build.log").open("xb") as log:
            for cmd in (
                [
                    "cmake",
                    "-S",
                    src,
                    "-B",
                    work / "build",
                    "-DCMAKE_BUILD_TYPE=Release",
                ],
                [
                    "cmake",
                    "--build",
                    work / "build",
                    "--target",
                    "qwprogs",
                    "--parallel",
                    "5",
                ],
            ):
                subprocess.run(cmd, check=True, stdout=log, stderr=subprocess.STDOUT)
        shutil.copy2(work / "build/qwprogs.so", dest / "game/ktx/qwprogs.so")
    atomic(
        dest / "manifest.json",
        dict(
            study=study,
            parent=digest(parent / "manifest.json"),
            instrument=digest(patch),
            builder=digest(Path(__file__)),
            sources=source,
            files={
                str(p.relative_to(dest)): digest(p)
                for p in dest.rglob("*")
                if p.is_file()
            },
        ),
    )
