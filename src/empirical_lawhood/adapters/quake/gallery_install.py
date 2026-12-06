# SPDX-License-Identifier: MPL-2.0
"""Build the gallery geometry and install its verified native apparatus."""

import json
import shutil
import struct
import subprocess
from pathlib import Path

from empirical_lawhood.adapters.quake.build_inputs import (
    source_checkout,
)
from empirical_lawhood.adapters.quake.installation import (
    bind_file,
    digest_file,
    verify_installation,
)


def brush(low, high, texture):
    x, y, z = low
    X, Y, Z = high
    planes = [
        ((x, y, z), (x, y, Z), (x, Y, Z)),
        ((X, Y, Z), (X, y, Z), (X, y, z)),
        ((x, y, z), (X, y, z), (X, y, Z)),
        ((X, Y, Z), (X, Y, z), (x, Y, z)),
        ((x, y, z), (x, Y, z), (X, Y, z)),
        ((X, Y, Z), (x, Y, Z), (x, y, Z)),
    ]
    # Quake point order uses the inward cross product for the plane.
    lines = [
        " ".join("( %d %d %d )" % p for p in reversed(plane)) + f" {texture} 0 0 0 1 1"
        for plane in planes
    ]
    return "{\n" + "\n".join(lines) + "\n}"


def entity(classname, properties=None, geometry=()):
    properties = {"classname": classname, **(properties or {})}
    return (
        "{\n"
        + "\n".join([*(f'"{k}" "{v}"' for k, v in properties.items()), *geometry])
        + "\n}\n"
    )


def build_map(directory, tools):
    directory = Path(directory)
    directory.mkdir(parents=True, exist_ok=True)
    # WAD2 mip textures, made here from four ramps in the ordinary Quake palette.
    data = bytearray(12)
    entries = []
    for name, base in (
        ("stone", 5),
        ("plate", 100),
        ("ledge", 32),
        ("rail", 72),
        ("clip", 8),
    ):
        key = name.encode().ljust(16, b"\0")
        start = len(data)
        data.extend(struct.pack("<16s6I", key, 32, 32, 40, 1064, 1320, 1384))
        for size in (32, 16, 8, 4):
            data.extend(
                base + ((x // max(1, size // 4) + y // max(1, size // 4)) % 2) * 3
                for y in range(size)
                for x in range(size)
            )
        entries.append(
            struct.pack(
                "<iii4B16s",
                start,
                len(data) - start,
                len(data) - start,
                68,
                0,
                0,
                0,
                key,
            )
        )
    data[:12] = struct.pack("<4sii", b"WAD2", len(entries), len(data))
    (directory / "gallery.wad").write_bytes(data + b"".join(entries))
    walls = [
        ((-272, -144, -96), (272, 144, -80)),
        ((-272, -144, 208), (272, 144, 224)),
        ((-272, -144, -80), (-256, 144, 208)),
        ((256, -144, -80), (272, 144, 208)),
        ((-256, -144, -80), (256, -128, 208)),
        ((-256, 128, -80), (256, 144, 208)),
    ]
    world = [brush(a, b, "stone") for a, b in walls]
    world.extend(
        [
            brush((-4, -128, -80), (4, 128, 208), "clip"),
            brush((-4, -128, -80), (4, 128, -48), "rail"),
            brush((-256, 80, -80), (-4, 128, 16), "ledge"),
            brush((4, -128, -80), (256, -80, 16), "ledge"),
        ]
    )
    entities = [
        entity(
            "worldspawn",
            {"wad": "gallery.wad", "message": "Gallery", "light": "190"},
            world,
        )
    ]
    for i, sign in enumerate((-1, 1)):
        x = sign * 128
        a, b = (
            ((-255, -127, -16), (-5, 79, 0))
            if i == 0
            else ((5, -79, -16), (255, 127, 0))
        )
        entities.extend(
            [
                entity(
                    "func_wall", {"targetname": f"el_floor{i}"}, [brush(a, b, "plate")]
                ),
                entity(
                    "el_pointer", {"origin": f"{x} 0 112", "targetname": f"el_tip{i}"}
                ),
                entity(
                    "info_player_deathmatch",
                    {
                        "origin": f"{x} 0 72",
                        "angle": str(180 * i),
                        "targetname": f"el_spawn{i}",
                    },
                ),
                entity("light", {"origin": f"{x} 0 176", "light": "550"}),
            ]
        )
    entities.append(entity("info_player_start", {"origin": "-128 -32 72"}))
    (directory / "elgallery.map").write_text("".join(entities))
    for name, args in (
        ("qbsp", []),
        ("vis", ["-threads", "1"]),
        ("light", ["-threads", "1", "-minlight", "80"]),
    ):
        subprocess.run(
            [str(tools / name), *args, "elgallery"], cwd=directory, check=True
        )
    if (directory / "elgallery.pts").exists() or not (
        directory / "elgallery.prt"
    ).exists():
        raise ValueError("gallery has an open hull")
    return directory / "elgallery.bsp"


def replace(path, old, new):
    data = path.read_text()
    if data.count(old) != 1:
        raise ValueError(f"unexpected native anchor in {path}: {old}")
    path.write_text(data.replace(old, new))


def patch_source(original, source):
    project_root = source_checkout()
    shutil.copytree(original, source, ignore=shutil.ignore_patterns("build"))
    shutil.copyfile(
        project_root / "configs/quake/native/el_gallery.c", source / "src/el_gallery.c"
    )
    replace(
        source / "CMakeLists.txt",
        '"${DIR_SRC}/native_lib.c"',
        '"${DIR_SRC}/native_lib.c"\n    "${DIR_SRC}/el_gallery.c"',
    )
    replace(
        source / "src/world.c",
        "\tframecount++;",
        "\tframecount++;\n#ifndef Q3_VM\n\textern void EL_GalleryFrame(void);\n\tEL_GalleryFrame();\n#endif",
    )
    replace(
        source / "src/client.c",
        "\tHM_log_spawn_point(self, spot);",
        "#ifndef Q3_VM\n\textern gedict_t *EL_GallerySpawn(gedict_t *, gedict_t *);\n\tspot = EL_GallerySpawn(self, spot);\n#endif\n\tHM_log_spawn_point(self, spot);",
    )
    replace(
        source / "src/g_spawn.c",
        "void SP_func_wall(void);",
        "void SP_func_wall(void);\nvoid SP_el_pointer(void);",
    )
    replace(
        source / "src/g_spawn.c",
        '\t{ "func_wall",',
        '#ifndef Q3_VM\n\t{ "el_pointer", SP_el_pointer },\n#endif\n\t{ "func_wall",',
    )


def install(base, destination, tools):
    project_root = source_checkout()
    package_data = project_root / "src/empirical_lawhood/package_data/quake"
    old = verify_installation(base, public_marks=True)
    manifest = destination / "installation.json"
    if manifest.exists():
        verify_installation(manifest, gallery=True)
        return manifest
    destination.mkdir(mode=0o700, parents=True, exist_ok=False)
    source = destination / "sources/ktx"
    patch_source(Path(old["source_roots"]["ktx"]), source)
    census = json.loads((package_data / "native-source-census-gallery.json").read_bytes())
    for name, expected in census["files"]["ktx"].items():
        if digest_file(source / name) != expected:
            raise ValueError(f"gallery patch differs at {name}")
    game = destination / "game"
    for sub in ("id1", "ktx/maps", "ktx/demos"):
        (game / sub).mkdir(parents=True)
    files = dict(old["files"])
    for key, name in (
        ("pak0", "id1/pak0.pak"),
        ("pak1", "id1/pak1.pak"),
        ("client_config", "id1/el-client.cfg"),
    ):
        target = game / name
        shutil.copyfile(files[key]["path"], target)
        files[key] = bind_file(target)
    shutil.copytree(Path(old["game_directory"]) / "ktx/bots", game / "ktx/bots")
    server = game / "ktx/server.cfg"
    server.write_text(
        Path(files["server_config"]["path"])
        .read_text()
        .replace("dm6", "elgallery")
        .replace("DM6", "gallery")
        .replace("k_fb_enabled 1", "k_fb_enabled 0")
        .replace("k_fb_autoadd_limit 4", "k_fb_autoadd_limit 0")
        .replace("k_fb_autoremove_at 4", "k_fb_autoremove_at 0")
    )
    log = destination / "build.log"
    with log.open("wb") as out:
        for command in (
            [
                "cmake",
                "-S",
                str(source),
                "-B",
                str(source / "build"),
                "-DCMAKE_BUILD_TYPE=Release",
            ],
            [
                "cmake",
                "--build",
                str(source / "build"),
                "--target",
                "qwprogs",
                "--parallel",
                "6",
            ],
        ):
            out.write((repr(command) + "\n").encode())
            out.flush()
            subprocess.run(command, stdout=out, stderr=subprocess.STDOUT, check=True)
    geometry = destination / "geometry"
    bsp = build_map(geometry, tools)
    shutil.copyfile(bsp, game / "ktx/maps/elgallery.bsp")
    shutil.copyfile(source / "build/qwprogs.so", game / "ktx/qwprogs.so")
    shutil.copyfile(
        package_data / "native-source-census-gallery.json",
        destination / "native-source.json",
    )
    shutil.copyfile(package_data / "gallery-build.json", destination / "gallery-build.json")
    for role, path in (
        ("ktx", game / "ktx/qwprogs.so"),
        ("gallery_map", game / "ktx/maps/elgallery.bsp"),
        ("gallery_geometry", geometry / "elgallery.map"),
        ("gallery_build", destination / "gallery-build.json"),
        ("server_config", server),
        ("build_log", log),
        ("source_manifest", destination / "native-source.json"),
    ):
        files[role] = bind_file(path)
    manifest.write_text(
        json.dumps(
            {
                **old,
                "files": files,
                "game_directory": str(game),
                "source_roots": {**old["source_roots"], "ktx": str(source)},
            },
            sort_keys=True,
            indent=2,
        )
        + "\n"
    )
    verify_installation(manifest, gallery=True)
    return manifest
