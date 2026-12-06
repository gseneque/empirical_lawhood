# SPDX-License-Identifier: MPL-2.0
"""Prepare the pinned ordinary-player bridge and install its licensed native inputs."""

import hashlib
import json
import os
import shutil
import subprocess
import sys
from pathlib import Path

from empirical_lawhood.adapters.quake.build_inputs import source_checkout
from empirical_lawhood.adapters.quake.installation import (
    SCHEMA,
    bind_file,
    digest_file,
    source_pins,
    verify_installation,
)
from empirical_lawhood.domains.quake.native_contracts import ORDINARY_COMMANDS


def replace(path: Path, old: str, new: str) -> None:
    text = path.read_text()
    if text.count(old) != 1:
        raise RuntimeError(f"source anchor mismatch in {path}: {old[:60]!r}")
    path.write_text(text.replace(old, new, 1))


def public_marks_patch(ez: Path) -> None:
    replace(ez / "src/cl_main.c", '\t\tEL_BridgePacket(net_message.data, net_message.cursize);\n\t\tCL_ParseServerMessage();',
            '\t\tEL_BridgePacket(net_message.data, net_message.cursize);\n\t\tCL_ParseServerMessage();\n\t\tEL_BridgePacketEnd();')
    replace(ez / "src/cl_parse.c", '\tCL_ProcessPrint (level, s0);',
            '\tEL_BridgePrint(level, s0, msg_readcount);\n\tCL_ProcessPrint (level, s0);')


def patch(checkouts: Path) -> dict[str, object]:
    project_root = source_checkout()
    native_root = project_root / "configs/quake/native"
    pins = json.loads((project_root / "src/empirical_lawhood/package_data/quake/native-pins.json").read_text())
    for name in ("mvdsv", "ktx", "ezquake"):
        folder = checkouts / name
        revision = subprocess.check_output(["git", "rev-parse", "HEAD"], cwd=folder, text=True).strip()
        if revision != pins[name]["commit"]:
            raise RuntimeError(f"{name} source revision differs from the selected pin")
        dirty = subprocess.check_output(["git", "status", "--porcelain", "--untracked-files=no"], cwd=folder, text=True)
        if dirty:
            raise RuntimeError(f"{name} checkout is modified; use a fresh exact checkout")
    ez, mv, kt = (checkouts / x for x in ("ezquake", "mvdsv", "ktx"))
    commands_header = "/* SPDX-License-Identifier: GPL-2.0-or-later */\nstatic const char *EL_COMMANDS[] = {" + ",".join(json.dumps(x) for x in sorted(ORDINARY_COMMANDS)) + ",NULL};\n"
    for folder in (ez, mv):
        (folder / "src/el_commands.h").write_text(commands_header)
    for name in ("el_bridge.c", "el_bridge.h", "el_observer.c", "el_observer.h"):
        shutil.copyfile(native_root / name, ez / "src" / name)
    for name in ("el_guard.c", "el_guard.h"):
        shutil.copyfile(native_root / name, mv / "src" / name)
    replace(ez / "CMakeLists.txt", 'set(common_headers\n', 'set(common_headers\n        ${SOURCE_DIR}/el_bridge.h\n')
    replace(ez / "CMakeLists.txt", '        ${SOURCE_DIR}/cl_input.c\n', '        ${SOURCE_DIR}/cl_input.c\n        ${SOURCE_DIR}/el_bridge.c\n        ${SOURCE_DIR}/el_observer.c\n')
    for filename in ("cl_main.c", "cl_input.c", "cl_parse.c"):
        path = ez / "src" / filename
        replace(path, '#include "quakedef.h"', '#include "quakedef.h"\n#include "el_bridge.h"')
    replace(ez / "src/cl_main.c", '#include "el_bridge.h"', '#include "el_bridge.h"\n#include "el_observer.h"')
    replace(ez / "src/cl_main.c", '\textratime += time;', '\tEL_ObserverFrame();\n\tEL_BridgeFrame();\n\textratime += time;')
    # MVDSV masks attack when the desktop advertises chat/AFK. The dedicated
    # participant receives controls from its bridge even with the console open.
    replace(ez / "src/cl_main.c", '\t\tif (cif_flags != cl.cif_flags) {',
            '\t\tif (EL_BridgeActive()) cif_flags = 0;\n\t\tif (cif_flags != cl.cif_flags) {')
    replace(ez / "src/cl_cam.c", '#include "quakedef.h"', '#include "quakedef.h"\n#include "el_observer.h"')
    replace(ez / "src/cl_cam.c", '\tint new_track;\n', '\tint new_track;\n\tEL_ObserverFrame();\n\tif (cl.autocam && !EL_ObserverTargetAllowed(cl.spec_track)) Cam_Unlock();\n')
    replace(ez / "src/cl_cam.c", '\tchar st[32];\n', '\tchar st[32];\n\tif (!EL_ObserverTargetAllowed(playernum)) { Cam_Unlock(); return; }\n')
    replace(ez / "src/cl_cam.c", '\t// hack: save +movedown command', '\tEL_ObserverFrame();\n\tif (cl.autocam && !EL_ObserverTargetAllowed(cl.spec_track)) { Cam_Unlock(); return; }\n\n\t// hack: save +movedown command')
    replace(ez / "src/cl_main.c", '\t\tCL_ParseServerMessage();', '\t\tEL_BridgePacket(net_message.data, net_message.cursize);\n\t\tCL_ParseServerMessage();')
    public_marks_patch(ez)
    replace(ez / "src/cl_input.c", '\tCL_AdjustAngles();', '\tif (!EL_BridgeActive()) CL_AdjustAngles();')
    replace(ez / "src/cl_input.c", '\tif (physics_frame) {\n\t\tIN_Move(cmd);', '\tif (physics_frame && !EL_BridgeActive()) {\n\t\tIN_Move(cmd);')
    path = ez / "src/cl_main.c"
    text = path.read_text()
    if text.count('IN_Move(&dummy);') != 3:
        raise RuntimeError("unexpected native input hook census")
    path.write_text(text.replace('IN_Move(&dummy);', 'if (!EL_BridgeActive()) IN_Move(&dummy);'))
    replace(ez / "src/cl_input.c", '\tCL_FinishMove(cmd);', '\tCL_FinishMove(cmd);\n\tEL_BridgeMove(cmd);')
    replace(ez / "src/cl_input.c", '\t// begin a client move command', '\tEL_BridgeHeader(&buf);\n\n\t// begin a client move command')
    # Consume only the explicitly named own-clock/own-effect extension.
    replace(ez / "src/cl_parse.c", 'void CL_ParseStufftext (void) \n{\n\tchar *s = MSG_ReadString();', 'void CL_ParseStufftext (void) \n{\n\tchar *s = MSG_ReadString();\n\tif (EL_BridgeServerText(s)) return;')
    replace(mv / "CMakeLists.txt", '\t"${DIR_SRC}/sv_user.c"', '\t"${DIR_SRC}/sv_user.c"\n\t"${DIR_SRC}/el_guard.c"')
    for filename in ("sv_user.c", "sv_send.c"):
        replace(mv / "src" / filename, '#include "qwsvdef.h"', '#include "qwsvdef.h"\n#include "el_guard.h"')
    replace(mv / "src/sv_send.c", '\t\tSV_WriteClientdataToMessage(client, &msg);', '\t\tEL_GuardContext(client, &msg);\n\t\tSV_WriteClientdataToMessage(client, &msg);')
    replace(mv / "src/sv_user.c", '\tCmd_TokenizeString (s);\n\tsv_player = sv_client->edict;', '\tif (EL_GuardCommand(sv_client, s) || !EL_GuardOrdinaryCommand(sv_client, s)) return;\n\tCmd_TokenizeString (s);\n\tsv_player = sv_client->edict;')
    replace(mv / "src/sv_user.c", '\tif (!inside && (int)sv_speedcheck.value', '\tEL_GuardMove(sv_client, ucmd);\n\tif (!inside && (int)sv_speedcheck.value')
    replace(mv / "src/sv_user.c", '\t// copy humans\' intentions to progs', '\tEL_GuardIntent(sv_client, ucmd);\n\t// copy humans\' intentions to progs')
    replace(mv / "src/sv_user.c", '\t// copy player state to pmove', '\tEL_GuardMove(sv_client, ucmd);\n\t// copy player state to pmove')
    replace(mv / "src/sv_user.c", '\tblocked = PM_PlayerMove ();', '\tblocked = PM_PlayerMove ();\n\tEL_GuardApplied(sv_client, ucmd);')
    replace(mv / "src/sv_user.c", '\tnet_drop = cl->netchan.dropped;', '\t/* EL effects never recover a dropped command by replaying backup input. */\n\tnet_drop = EL_GuardEnabled(cl) ? 0 : cl->netchan.dropped;')
    replace(kt / "include/progs.h", '\tfloat spawn_time;', '\tfloat el_body_generation; /* EL: lifecycle identity only, no policy. */\n\tfloat spawn_time;')
    replace(kt / "src/g_main.c", '\t{ "vw_index",', '\t{ "el_body_generation", FOFS(el_body_generation), F_FLOAT },\n\t{ "vw_index",')
    replace(kt / "src/client.c", '\tself->spawn_time = g_globalvars.time;', '\tself->el_body_generation += 1;\n\tself->spawn_time = g_globalvars.time;')
    replace(kt / "src/world.c", '\tRegisterCvar("k_matchless");', '\tRegisterCvarEx("el_continuing", "0");\n\tRegisterCvar("k_matchless");')
    replace(kt / "src/world.c", '// oldman --> don\'t allow unlimited timelimit + fraglimit\n// also do not allow some weird timelimit\n\tif (deathmatch)', '// oldman --> don\'t allow unlimited timelimit + fraglimit\n// also do not allow some weird timelimit\n\tif (deathmatch && !cvar("el_continuing"))')
    replace(kt / "src/client.c", '\tif (!(CountPlayers() - CountBots()))', '\tif (!(CountPlayers() - CountBots()) && !cvar("el_continuing"))')
    # The configured runtime owns EL automatic respawn through ordinary buttons.
    # Preserve the stock native forced timer for every other participant.
    replace(kt / "src/client.c", '\tif ((g_globalvars.time - self->dead_time) > respawn_time)', '\tif ((g_globalvars.time - self->dead_time) > respawn_time\n\t\t&& !(cvar("el_continuing") && streq(ezinfokey(self, "el_actor"), "EL-IGUS")))')
    files = {}
    for name in ("mvdsv", "ktx", "ezquake"):
        folder = checkouts / name
        paths = subprocess.check_output(["git", "diff", "--name-only"], cwd=folder, text=True).splitlines()
        paths += [f"src/{p.name}" for p in folder.joinpath("src").glob("el_*.c")]
        paths += [f"src/{p.name}" for p in folder.joinpath("src").glob("el_*.h")]
        files[name] = {path: hashlib.sha256((folder / path).read_bytes()).hexdigest() for path in sorted(set(paths))}
    return {"schema": "el.quake.native-source-manifest.v1", "pins": pins, "files": files}


def install(directory, id1, workers):
    project_root = source_checkout()
    if workers < 1:
        raise ValueError("workers must be positive")
    destination = directory.resolve()
    if destination.exists():
        raise ValueError("installation destination must be new; preserve earlier build records")
    assets = {name: (id1 / f"{name}.pak").resolve(strict=True) for name in ("pak0", "pak1")}
    for value in assets.values():
        with value.open("rb") as stream:
            if stream.read(4) != b"PACK":
                raise ValueError(f"not a Quake PAK archive: {value}")
    destination.mkdir(parents=True)
    checkouts = destination / "sources"
    checkouts.mkdir()
    log_path = destination / "build.log"
    pins = source_pins()
    with log_path.open("w", buffering=1) as log:
        def run(command: list[str], cwd: Path | None = None) -> None:
            log.write(json.dumps({"argv": command, "cwd": str(cwd) if cwd else None}) + "\n")
            print(" ".join(command), flush=True)
            subprocess.run(command, cwd=cwd, stdout=log, stderr=subprocess.STDOUT, check=True)
        for name in ("mvdsv", "ktx", "ezquake"):
            folder = checkouts / name
            run(["git", "clone", "--no-checkout", "--filter=blob:none", pins[name]["url"], str(folder)])
            run(["git", "checkout", "--detach", pins[name]["commit"]], folder)
            if name != "ktx":
                run(["git", "submodule", "update", "--init", "src/qwprot"], folder)
        source_manifest = destination / "native-source.json"
        source_manifest.write_text(json.dumps(patch(checkouts), indent=2, sort_keys=True) + "\n")
        for name in ("mvdsv", "ktx", "ezquake"):
            folder = checkouts / name
            command = ["cmake", "-S", str(folder), "-B", str(folder / "build"), "-DCMAKE_BUILD_TYPE=Release"]
            if name == "ezquake":
                command += ["-DUSE_SYSTEM_LIBS=ON", "-DGIT_SUBMODULE=OFF"]
            if name == "ktx":
                command += ["-DBOT_SUPPORT=ON"]
            run(command)
            run(["cmake", "--build", str(folder / "build"), "--parallel", str(workers)])
    game = destination / "game"
    (game / "id1").mkdir(parents=True)
    (game / "ktx/demos").mkdir(parents=True)
    for name, path in assets.items():
        shutil.copy2(path, game / "id1" / f"{name}.pak")
    bot_source = checkouts / "ktx/resources/example-configs/ktx/bots"
    shutil.copytree(bot_source, game / "ktx/bots")
    shutil.copy2(project_root / "configs/quake/server.cfg", game / "ktx/server.cfg")
    shutil.copy2(project_root / "configs/quake/client.cfg", game / "id1/el-client.cfg")
    ktx_candidates = [p for p in (checkouts / "ktx/build").glob("*qwprogs*.so") if p.is_file()]
    if len(ktx_candidates) != 1:
        raise RuntimeError("expected one native KTX qwprogs shared library")
    shutil.copy2(ktx_candidates[0], game / "ktx/qwprogs.so")
    binary_dir = destination / "bin"
    binary_dir.mkdir()
    ez_candidates = [p for p in (checkouts / "ezquake/build").glob("ezquake*") if p.is_file() and os.access(p, os.X_OK)]
    if len(ez_candidates) != 1:
        raise RuntimeError("expected one built ezQuake executable, including its platform suffix")
    shutil.copy2(ez_candidates[0], binary_dir / "ezquake")
    shutil.copy2(checkouts / "mvdsv/build/mvdsv", binary_dir / "mvdsv")
    files_map = {
        "mvdsv": binary_dir / "mvdsv",
        "ktx": game / "ktx/qwprogs.so",
        "ezquake": binary_dir / "ezquake",
        "pak0": game / "id1/pak0.pak",
        "pak1": game / "id1/pak1.pak",
        "server_config": game / "ktx/server.cfg",
        "client_config": game / "id1/el-client.cfg",
        "source_manifest": source_manifest,
        "build_log": log_path,
    }
    value = {"schema": SCHEMA, "pins": pins, "files": {role: bind_file(path) for role, path in files_map.items()},
             "source_roots": {name: str(checkouts / name) for name in ("mvdsv", "ktx", "ezquake")},
             "game_directory": str(game), "bot_routes": {p.relative_to(game / "ktx/bots").as_posix(): digest_file(p) for p in (game / "ktx/bots").rglob("*") if p.is_file()}, "asset_provenance": "operator-supplied-licensed-quake",
             "native_acceptance": "not_yet_commissioned", "platform": sys.platform}
    manifest = destination / "installation.json"
    manifest.write_text(json.dumps(value, indent=2, sort_keys=True) + "\n")
    verify_installation(manifest)
    return manifest


def install_public_client(base, destination):
    project_root = source_checkout()
    native_root = project_root / "configs/quake/native"
    original = verify_installation(base, signed_pitch=True)
    previous = json.loads(Path(original["files"]["source_manifest"]["path"]).read_bytes())
    package = project_root / "src/empirical_lawhood/package_data/quake"
    if previous != json.loads((package / "native-source-census-signed-pitch.json").read_bytes()):
        raise ValueError("select the signed-pitch installation as the build input")
    destination.mkdir(mode=0o700, parents=True, exist_ok=True)
    if (destination / "installation.json").exists():
        return verify_installation(destination / "installation.json", public_marks=True)
    source = destination / "sources/ezquake"
    if not source.exists():
        shutil.copytree(original["source_roots"]["ezquake"], source,
                        ignore=shutil.ignore_patterns("build"))
        for name in ("el_bridge.h", "el_bridge.c"):
            shutil.copy2(native_root / name, source / "src" / name)
        public_marks_patch(source)
    census = json.loads((package / "native-source-census.json").read_bytes())
    for name, expected in census["files"]["ezquake"].items():
        if digest_file(source / name) != expected:
            raise ValueError(f"public client source differs at {name}")
    source_manifest = destination / "native-source.json"
    source_manifest.write_text(json.dumps(census, indent=2, sort_keys=True) + "\n")
    build = source / "build"
    log = destination / "build.log"
    for help_file in source.glob("help_*.json"):
        json.loads(help_file.read_bytes())
    commands = [
        ["cmake", "-S", str(source), "-B", str(build), "-DCMAKE_BUILD_TYPE=Release",
         "-DUSE_SYSTEM_LIBS=ON", "-DGIT_SUBMODULE=OFF", "-DJQ_EXECUTABLE=OFF",
         r'-DCMAKE_C_FLAGS=-DSDL_HINT_APP_NAME=\"SDL_APP_NAME\"'],
        ["cmake", "--build", str(build), "--parallel", "6"],
    ]
    with log.open("ab") as out:
        for command in commands:
            out.write((repr(command) + "\n").encode())
            out.flush()
            subprocess.run(command, stdout=out, stderr=subprocess.STDOUT, check=True)
    binary, = [p for p in build.glob("ezquake*") if p.is_file() and os.access(p, os.X_OK)]
    game = destination / "game"
    (game / "id1").mkdir(parents=True)
    (game / "ktx/demos").mkdir(parents=True)
    prior = Path(original["game_directory"])
    shutil.copytree(prior / "ktx/bots", game / "ktx/bots")
    files = original["files"].copy()
    for role, relative in (("pak0", "id1/pak0.pak"), ("pak1", "id1/pak1.pak"),
                           ("client_config", "id1/el-client.cfg"), ("ktx", "ktx/qwprogs.so")):
        target = game / relative
        shutil.copyfile(files[role]["path"], target)
        files[role] = bind_file(target)
    server = game / "ktx/server.cfg"
    base_config = Path(files["server_config"]["path"]).read_text()
    if base_config.count("set k_fb_autoremove_at 0") != 1:
        raise ValueError("unexpected bot population configuration")
    server.write_text(base_config.replace("set k_fb_autoremove_at 0", "set k_fb_autoremove_at 4"))
    files.update(server_config=bind_file(server), ezquake=bind_file(binary),
                 source_manifest=bind_file(source_manifest), build_log=bind_file(log))
    manifest = destination / "installation.json"
    manifest.write_text(json.dumps({**original, "files": files, "game_directory": str(game),
                                  "source_roots": {**original["source_roots"], "ezquake": str(source)}},
                                  indent=2, sort_keys=True) + "\n")
    verify_installation(manifest, public_marks=True)
    print(manifest)
