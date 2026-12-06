# SPDX-License-Identifier: MPL-2.0
"""Build the E15 and E16 native inheritance apparatus from verified parents."""

import hashlib
import json
import shutil
import subprocess
import tempfile
import zipfile
from pathlib import Path

from empirical_lawhood.adapters.quake.build_inputs import (
    gallery_installation,
    practice_parent,
    selected_path,
    source_checkout,
    workspace,
)
from empirical_lawhood.adapters.quake.gallery_install import brush, entity
from empirical_lawhood.adapters.quake.installation import (
    digest_file,
    verify_installation,
)
from empirical_lawhood.adapters.quake.practice_custody import atomic, digest, read


def room(directory, old, tool_dir):
    original = Path(old["files"]["gallery_geometry"]["path"])
    shutil.copyfile(original.parent / "gallery.wad", directory / "gallery.wad")
    geometry = original.read_text()
    previous = brush((-4, -128, -80), (4, 128, 208), "clip")
    assert geometry.count(previous) == 1
    geometry = geometry.replace(
        previous, brush((-8, -128, -80), (8, 128, 208), "stone")
    )
    for i, x in enumerate((-94, 94)):
        for j, y in enumerate((-42, 42)):
            geometry += entity(
                "el_pointer", {"origin": f"{x} {y} 72", "targetname": f"el_pin{i}{j}"}
            )
    (directory / "elinherit.map").write_text(geometry)
    for name, args in (
        ("qbsp", []),
        ("vis", ["-threads", "1"]),
        ("light", ["-threads", "1", "-minlight", "80"]),
    ):
        subprocess.run([tool_dir / name, *args, "elinherit"], cwd=directory, check=True)
    if (directory / "elinherit.pts").exists() or not (
        directory / "elinherit.prt"
    ).is_file():
        raise ValueError("partitioned gallery has an open hull")


def build_practice(dest):
    project_root = source_checkout()
    gallery_manifest = gallery_installation(project_root)
    tools_archive = selected_path("EL_QUAKE_MAP_TOOLS", workspace(project_root) / "map-tools.zip")
    old = verify_installation(gallery_manifest, public_marks=True, gallery=True)
    dest.mkdir(parents=True, exist_ok=False)
    game = dest / "game"
    for sub in ("id1", "ktx/maps", "ktx/demos", "qw", "ezquake"):
        (game / sub).mkdir(parents=True, exist_ok=True)
    for key, name in (
        ("pak0", "id1/pak0.pak"),
        ("pak1", "id1/pak1.pak"),
        ("client_config", "id1/el-client.cfg"),
    ):
        shutil.copyfile(old["files"][key]["path"], game / name)
    shutil.copytree(Path(old["game_directory"]) / "ktx/bots", game / "ktx/bots")
    cfg = (
        Path(old["files"]["server_config"]["path"])
        .read_text()
        .replace("elgallery", "elinherit")
    )
    # Native Quake chat flood protection would suppress many admissible replies.
    cfg = (
        cfg.rstrip().removesuffix("map elinherit") + "floodprot 10 1 1\nmap elinherit\n"
    )
    (game / "ktx/server.cfg").write_text(cfg)
    for key in ("mvdsv", "ezquake"):
        shutil.copy2(old["files"][key]["path"], dest / key)
    with tempfile.TemporaryDirectory(prefix="el15-build-") as tmp:
        work = Path(tmp)
        source = work / "ktx"
        shutil.copytree(
            old["source_roots"]["ktx"],
            source,
            ignore=shutil.ignore_patterns("build", ".git"),
        )
        # The parent verification binds the patched E11 KTX source closure.
        shutil.copyfile(
            project_root / "configs/quake/native/el_practice.c", source / "src/el_gallery.c"
        )
        subprocess.run(
            ["cmake", "-S", source, "-B", work / "build", "-DCMAKE_BUILD_TYPE=Release"],
            check=True,
        )
        subprocess.run(
            [
                "cmake",
                "--build",
                work / "build",
                "--target",
                "qwprogs",
                "--parallel",
                "6",
            ],
            check=True,
        )
        shutil.copyfile(work / "build/qwprogs.so", game / "ktx/qwprogs.so")
        pins = json.loads(
            (
                project_root / "src/empirical_lawhood/package_data/quake/gallery-build.json"
            ).read_text()
        )["tools"]
        with zipfile.ZipFile(tools_archive) as archive:
            for name in ("libembree.so.2", "libtbb.so.2", "libtbbmalloc.so.2"):
                (work / name).write_bytes(
                    archive.read(
                        next(
                            k for k in archive.namelist() if k.endswith("/bin/" + name)
                        )
                    )
                )
            for name, digest in pins.items():
                data = archive.read(
                    next(k for k in archive.namelist() if k.endswith("/bin/" + name))
                )
                if hashlib.sha256(data).hexdigest() != digest:
                    raise ValueError("compiler digest differs")
                path = work / name
                path.write_bytes(data)
                path.chmod(0o700)
        geometry = dest / "geometry"
        geometry.mkdir()
        room(geometry, old, work)
        shutil.copy2(geometry / "elinherit.bsp", game / "ktx/maps/elinherit.bsp")
    subprocess.run(
        [
            "cc",
            "-O2",
            "-fPIC",
            "-shared",
            project_root / "configs/quake/native/el_x11_start.c",
            "-o",
            dest / "el-x11-start.so",
            "-lX11",
        ],
        check=True,
    )
    files = {
        str(p.relative_to(dest)): digest_file(p)
        for p in sorted(dest.rglob("*"))
        if p.is_file()
    }
    manifest = {
        "parent": str(gallery_manifest),
        "parent_sha256": digest_file(gallery_manifest),
        "files": files,
    }
    (dest / "manifest.json").write_text(
        json.dumps(manifest, sort_keys=True, indent=2) + "\n"
    )


def change(source, old, new):
    if source.count(old) != 1:
        raise ValueError(f"native input differs at {old!r}")
    return source.replace(old, new)


def apparatus(original):
    s = original.read_text()
    s = change(
        s, "void SP_el_pointer", '#include "el16_apparatus.inc"\n\nvoid SP_el_pointer'
    )
    s = change(
        s,
        "plate[0]=part",
        'stock16=streq(mapname,"dm6");\n    start16();\n    if(stock16) return;\n    plate[0]=part',
    )
    s = change(
        s,
        "stroke\\tlatched\\n",
        "stroke\\tlatched\\tpanel\\tmode\\tpulse\\tspent\\td00\\td01\\td10\\td11\\tshown0\\tshown1\\tdisplay_index\\n",
    )
    s = change(
        s,
        'if (!streq(mapname,"elinherit") || framecount<3)',
        'if ((!streq(mapname,"elinherit") && !streq(mapname,"dm6")) || framecount<3)',
    )
    s = change(s, "tape_frame(now,body[0]);", "panel16(now);")
    s = change(s, "if (running && prior_body", "if (!stock16 && running && prior_body")
    s = change(
        s,
        "marks[r]=max(-2,min(2,marks[r]+(handle>0 ? 1 : -1)));",
        "{ marks[r]=max(-2,min(2,marks[r]+(handle>0 ? 1 : -1))); record16(now,r,handle>0?1:-1); }",
    )
    s = change(s, "if (contacts>=threshold", "if (!mode16 && contacts>=threshold")
    s = change(
        s,
        "stroke++; latch_end=now+8;",
        "stroke++; if(mode16==0 || mode16==3) latch_end=now+8; else if(!pulse16 && !spent16) { pulse16=stroke; latch_end=now+8; }",
    )
    s = change(
        s,
        "powered=stroke>0 && now<latch_end;",
        "powered=stroke>0 && now<latch_end && mode16!=2 && !spent16;\n        if(mode16==1 || mode16==2) { spent16=1; latch_end=0; }",
    )
    s = change(
        s,
        "float z=plate[side_a]->s.v.origin[2],",
        "float z=stock16 ? 0 : plate[side_a]->s.v.origin[2],",
    )
    s = change(
        s,
        "plate[side_a]->s.v.velocity",
        "float nz=112+(now<needle_end ? 16*needle_sign : 0);\n    if(!stock16) {\n    plate[side_a]->s.v.velocity",
    )
    s = change(
        s,
        "    float nz=112+(now<needle_end ? 16*needle_sign : 0);\n    setorigin",
        "    setorigin",
    )
    s = change(s, "    struct timespec mt;", "    }\n    struct timespec mt;")
    s = change(s, "int ground=body[0]", "int ground=!stock16 && body[0]")
    s = change(s, "NUM_FOR_EDICT(needle)", "(stock16?0:NUM_FOR_EDICT(needle))")
    for i in range(2):
        for j in range(2):
            ed = f"NUM_FOR_EDICT(pin[{i}][{j}])"
            s = change(s, ed, f"(stock16?0:{ed})")
    s = change(
        s,
        '%d\\t%d\\n",\n        ++frame',
        '%d\\t%d\\t%d\\t%d\\t%d\\t%d\\t%d\\t%d\\t%d\\t%d\\t%d\\t%d\\n",\n        ++frame',
    )
    s = change(s, '%d\\t%d\\n",\n        ++frame', '%d\\t%d\\t%d\\n",\n        ++frame')
    ids = ",".join(
        f"(play16?NUM_FOR_EDICT(display16[{i}][{j}]):0)"
        for i in range(2)
        for j in range(2)
    )
    return change(
        s,
        "stroke>0 && now<latch_end);",
        f"stroke>0 && now<latch_end,control16,mode16,pulse16,spent16,{ids},shown16[0],shown16[1],index16);",
    )


def build_succession(dest):
    project_root = source_checkout()
    gallery_manifest = gallery_installation(project_root)
    includes = project_root / "configs/quake/native"
    old = verify_installation(gallery_manifest, public_marks=True, gallery=True)
    parent, src = practice_parent(project_root)
    release = parent / "binding.json"
    for name, h in read(src / "manifest.json")["files"].items():
        if digest(src / name) != h:
            raise ValueError(name)
    dest.mkdir(parents=True, exist_ok=False)
    shutil.copytree(src / "game", dest / "game", copy_function=shutil.copy2)
    for name in ("ezquake", "el-x11-start.so"):
        shutil.copy2(src / name, dest / name)
    (dest / "game/ktx/qwprogs.so").unlink()  # The new link only.
    outputs = {}
    with tempfile.TemporaryDirectory(prefix="el16-build-") as tmp:
        for name, target in (("ktx", "qwprogs"), ("mvdsv", "mvdsv")):
            source = Path(tmp) / name
            shutil.copytree(
                old["source_roots"][name],
                source,
                ignore=shutil.ignore_patterns(".git", "build"),
            )
            if name == "ktx":
                p = source / "src/el_gallery.c"
                p.write_text(
                    apparatus(parent / "configs/quake/native/el_practice.c")
                )
                shutil.copy2(
                    includes / "el16_apparatus.inc", p.with_name("el16_apparatus.inc")
                )
            else:
                p = source / "src/pr2_cmds.c"
                s = change(
                    p.read_text(),
                    "void PF2_sprint(int entnum",
                    "extern char *EL16_Print(client_t *, int, char *);\nvoid PF2_sprint(int entnum",
                )
                p.write_text(
                    change(
                        s,
                        "// do not print to client in such state",
                        "s = EL16_Print(client, level, s);\n\t// do not print to client in such state",
                    )
                )
                p = source / "src/el_guard.c"
                p.write_text(p.read_text() + '\n#include "el16_print.inc"\n')
                shutil.copy2(includes / "el16_print.inc", p.with_name("el16_print.inc"))
            outputs[name] = {
                str(x.relative_to(source)): digest(x)
                for x in (source / "src").rglob("*")
                if x.is_file()
            }
            subprocess.run(
                [
                    "cmake",
                    "-S",
                    source,
                    "-B",
                    source / "build",
                    "-DCMAKE_BUILD_TYPE=Release",
                ],
                check=True,
            )
            subprocess.run(
                [
                    "cmake",
                    "--build",
                    source / "build",
                    "--target",
                    target,
                    "--parallel",
                    "6",
                ],
                check=True,
            )
            sub = "qwprogs.so" if name == "ktx" else "mvdsv"
            shutil.copy2(
                source / "build" / sub,
                dest / ("game/ktx/qwprogs.so" if name == "ktx" else sub),
            )
    files = {
        str(p.relative_to(dest)): digest(p)
        for p in sorted(dest.rglob("*"))
        if p.is_file()
    }
    atomic(
        dest / "manifest.json",
        {
            "files": files,
            "sources": outputs,
            "parent": digest(release),
            "original_geometry": digest(src / "game/ktx/maps/elinherit.bsp"),
        },
    )
