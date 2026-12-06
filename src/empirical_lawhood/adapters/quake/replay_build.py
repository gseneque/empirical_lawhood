# SPDX-License-Identifier: MPL-2.0
"""Build the bounded native playback and optional offline frame capture."""

import json
import shutil
import struct
import subprocess
import tempfile
from pathlib import Path

from empirical_lawhood.adapters.quake.build_inputs import source_checkout
from empirical_lawhood.adapters.quake.installation import bind_file, verify_installation


def add_capture(copy):
    hook = source_checkout() / "configs/quake/native/el_reel.inc"
    main = copy / "src/cl_main.c"
    bridge = copy / "src/el_bridge.c"
    source = main.read_text()
    definition = "void CL_Frame(double time)"
    call = "\n\tcls.framecount++;"
    ipc = "\n\tSys_InitIPC();"
    if any(source.count(anchor) != 1 for anchor in (definition, call, ipc)):
        raise ValueError("pinned ezQuake frame loop differs")
    main.write_text(
        source.replace(definition, hook.read_text() + "\n" + definition)
        .replace(call, "\n\tEL_ReelFrame();" + call)
        .replace(ipc, "\n\t/* Offline playback has no shared desktop FIFO. */")
    )
    # A shared MVD delivers instrumentation for several players. Retain only
    # the selected camera's guard in this private, playback-only bridge.
    guard_update = "        strcpy(world_instance, world_id);"
    bridge_source = bridge.read_text()
    if bridge_source.count(guard_update) != 1:
        raise ValueError("pinned ezQuake native guard decoder differs")
    bridge.write_text(bridge_source.replace(guard_update, """        if (cls.mvdplayback && getenv("EL_REEL_SLOT")) {
            int slot = atoi(getenv("EL_REEL_SLOT"));
            if (slot < 0 || slot >= MAX_CLIENTS || cl.players[slot].userid != connection)
                return true;
        }
""" + guard_update))
    with bridge.open("a") as out:
        out.write(r"""
void EL_ReelGuard(FILE *trace)
{
    fprintf(trace, "%s\t%d\t%d\t%d\t%.17g\t%d\n", world_instance, world_generation,
            connection_generation, body_generation, server_time, server_request);
}
""")
    return {
        "hook": bind_file(hook),
        "main_sha256": bind_file(main)["sha256"],
        "bridge_sha256": bind_file(bridge)["sha256"],
    }


def build(manifest, destination, scratch, *, capture=False):
    if struct.calcsize("@l") < 8:
        raise RuntimeError("large-demo replay requires a 64-bit native file offset")
    source = verify_installation(manifest)
    checkout = Path(source["source_roots"]["ezquake"])
    destination.mkdir(mode=0o700, parents=True, exist_ok=False)
    with tempfile.TemporaryDirectory(dir=scratch) as work:
        copy = Path(work) / "source"
        shutil.copytree(checkout, copy, ignore=shutil.ignore_patterns("build"))
        selected = copy / "src/cl_demo.c"
        original = selected.read_bytes()
        anchor = b"// Read the file completely into memory\n\tif (playbackfile && !FSMMAP_IsMemoryMapped(playbackfile)) {"
        if original.count(anchor) != 1:
            raise ValueError("pinned ezQuake local demo read selection changed")
        selected.write_bytes(
            original.replace(
                anchor,
                b"""// Keep local MVD playback on the bounded native stream when selected.
    if (playbackfile && !FSMMAP_IsMemoryMapped(playbackfile) &&
        !(!strcasecmp(COM_FileExtension(name), "mvd") &&
          !playbackfile->seekingisabadplan)) {""",
            )
        )
        capture_binding = add_capture(copy) if capture else None
        # Older SDL2 headers on the selected native host use the same string key.
        cache = (checkout / "build/CMakeCache.txt").read_text()
        flags = next(
            line.partition("=")[2]
            for line in cache.splitlines()
            if line.startswith("CMAKE_C_FLAGS:STRING=")
        )
        # Preserve the selected build's optional JSON validator.
        validator = next(
            (
                line.partition("=")[2]
                for line in cache.splitlines()
                if line.startswith("JQ_EXECUTABLE:FILEPATH=")
            ),
            "",
        )
        if validator.endswith("-NOTFOUND"):
            validator = "OFF"
        with (destination / "build.log").open("wb") as log:
            subprocess.run(
                [
                    "cmake",
                    "-S",
                    str(copy),
                    "-B",
                    str(copy / "build"),
                    "-DCMAKE_BUILD_TYPE=Release",
                    "-DCMAKE_C_FLAGS=" + flags,
                    "-DJQ_EXECUTABLE:FILEPATH=" + validator,
                    "-DUSE_SYSTEM_LIBS=ON",
                    "-DGIT_SUBMODULE=OFF",
                ],
                stdout=log,
                stderr=subprocess.STDOUT,
                check=True,
            )
            subprocess.run(
                ["cmake", "--build", str(copy / "build"), "--parallel", "4"],
                stdout=log,
                stderr=subprocess.STDOUT,
                check=True,
            )
        (binary,) = (copy / "build").glob("ezquake-linux-*")
        target = destination / "ezquake-replay"
        shutil.copy2(binary, target)
        record = {
            "schema": "el.quake.streaming-replay.v1",
            "selected_installation": bind_file(manifest),
            "original_source": bind_file(checkout / "src/cl_demo.c"),
            "playback_source_sha256": bind_file(selected)["sha256"],
            "binary": bind_file(target),
            "mode": "bounded-local-mvd",
            "original_c_flags": flags,
        }
        if capture:
            record["schema"] = "el.quake.reel-playback.v1"
            record["capture"] = capture_binding
        (destination / "replay.json").write_text(
            json.dumps(record, sort_keys=True, indent=2) + "\n"
        )
        return record
