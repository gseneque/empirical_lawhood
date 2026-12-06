# SPDX-License-Identifier: MPL-2.0
"""Offline native playback and per-frame verification against the selected MVD."""

from __future__ import annotations

from collections import defaultdict
from importlib.resources import files
import json
import os
from pathlib import Path
import shutil
import signal
import subprocess

from .installation import bind_file, digest_file, verify_installation
from .reel_demo import MAX_INTERVAL_MS
from empirical_lawhood.domains.quake.reel import FPS


def playback_inputs(directory, sources):
    record = json.loads((directory / "replay.json").read_text())
    if record.get("schema") != "el.quake.reel-playback.v1" or not record.get("capture"):
        raise ValueError("build an offline playback client with --capture")
    for key in ("binary", "selected_installation"):
        if bind_file(Path(record[key]["path"])) != record[key]:
            raise ValueError(f"changed playback {key}")
    assets = verify_installation(record["selected_installation"]["path"])["files"]
    for source in sources.values():
        if any(source["assets"][k] != assets[k]["sha256"] for k in ("pak0", "pak1")):
            raise ValueError("selected playback assets differ from this encounter")
    return record, assets


def capture(work, playback, assets, demo, source, scene):
    game = work / "game"
    (game / "id1").mkdir(parents=True)
    qw = game / "qw"
    qw.mkdir()
    for i in (0, 1):
        (game / "id1" / f"pak{i}.pak").symlink_to(assets[f"pak{i}"]["path"])
    if geometry := source.get("map_asset"):
        original = Path(geometry["path"])
        if original.name != source["map"] + ".bsp":
            raise ValueError("selected custom map has a different name")
        maps = game / "id1" / "maps"
        maps.mkdir()
        target = maps / original.name
        shutil.copyfile(original, target)
        if target.stat().st_size != geometry["bytes"] or digest_file(target) != geometry["sha256"]:
            raise ValueError("custom map differs from the selected encounter")
    (qw / "source.mvd").symlink_to(demo)
    (qw / "reel.cfg").write_bytes(
        files("empirical_lawhood").joinpath("package_data/quake/reel.cfg").read_bytes()
    )
    # Capture a margin so the trim uses measured presentation time, including when seeking.
    start = max(0, scene["start_ms"] / 1000 - 0.30)
    count = scene["frames"] + round((scene["start_ms"] / 1000 - start) * FPS) + 2
    env = dict(
        os.environ,
        HOME=str(work),
        XDG_CACHE_HOME=str(work / "cache"),
        XDG_CONFIG_HOME=str(work / "config"),
        LIBGL_ALWAYS_SOFTWARE="1",
        SDL_VIDEODRIVER="x11",
        SDL_AUDIODRIVER="dummy",
        LP_NUM_THREADS="4",
        EL_QUAKE_SOCKET="",
        EL_QUAKE_BRIDGE_ID="",
        EL_REEL_SLOT=str(source["slot"]),
        EL_REEL_PLAYER=source["player"],
        EL_REEL_START=str(start),
        EL_REEL_ORIGIN=str(source["origin_seconds"]),
        EL_REEL_FRAMES=str(count),
        EL_REEL_TRACE=str(work / "native.tsv"),
    )
    args = [
        "xvfb-run",
        "-a",
        "-s",
        "-screen 0 1280x960x24 -nolisten tcp +extension GLX",
        playback["binary"]["path"],
        "-nohome",
        "-window",
        "-width",
        "1152",
        "-height",
        "864",
        "-basedir",
        str(game),
        "+in_grab_windowed_mouse",
        "0",
        "+exec",
        "reel.cfg",
        "+demo_capture_dir",
        "film",
        "+playdemo",
        "source.mvd",
    ]
    log = work / "client.log"
    with log.open("wb") as output:
        with subprocess.Popen(
            args,
            cwd=work,
            env=env,
            stdout=output,
            stderr=subprocess.STDOUT,
            start_new_session=True,
        ) as proc:
            try:
                code = proc.wait(
                    timeout=120 + 2 * count / FPS + scene["start_ms"] / 30000
                )
            except BaseException:
                os.killpg(proc.pid, signal.SIGTERM)
                raise
    if code or not (work / "native.tsv").is_file():
        raise RuntimeError(
            f"{scene['id']} playback failed ({code}): {log.read_bytes()[-1800:].decode(errors='replace')}"
        )
    rows = [line.split("\t") for line in (work / "native.tsv").read_text().splitlines()]
    folders = list((game / "film").glob("capture_*"))
    if (
        len(rows) != count
        or len(folders) != 1
        or len(list(folders[0].glob("shot-*.jpg"))) != count
    ):
        raise ValueError(f"incomplete native capture for {scene['id']}")
    return folders[0], rows


def verify_camera(scene, source, rows, guards):
    """Choose the nearest real first frame, and authenticate every presented frame."""
    count = scene["frames"]
    target = scene["start_ms"] / 1000
    first = min(range(len(rows)), key=lambda i: abs(float(rows[i][1]) - target))
    clock = float(rows[first][1])
    if abs(clock - target) > 1 / FPS or first + count > len(rows):
        raise ValueError(
            f"{scene['id']} native capture misses the selected interval ({clock} vs {target})"
        )
    lookup = defaultdict(list)
    for g in guards:
        lookup[
            (g.world, g.generation, g.user, g.body, float(g.server), g.request)
        ].append(g)
    identity = tuple(scene["evidence"][0]["clock"]["identity"])
    trace = []
    for j, row in enumerate(rows[first : first + count]):
        (
            index,
            time,
            slot,
            user,
            map_name,
            world,
            gen,
            connection,
            body,
            server,
            request,
        ) = row
        observed = (world, int(gen), int(connection))
        if (
            int(index) != first + j
            or int(slot) != source["slot"]
            or int(user) != int(connection)
            or observed != identity
            or map_name != f"maps/{source['map']}.bsp"
        ):
            raise ValueError(
                f"{scene['id']} wrong camera, world, player or map at frame {j}: {row}"
            )
        now = float(time)
        if abs(now - clock - j / FPS) > 0.002:
            raise ValueError(f"{scene['id']} playback cadence differs at frame {j}")
        matches = lookup.get((*observed, int(body), float(server), int(request)), ())
        g = min(matches, key=lambda g: abs(g.ms - now * 1000), default=None)
        if g is None or abs(g.ms - now * 1000) > MAX_INTERVAL_MS:
            raise ValueError(
                f"{scene['id']} frame {j} has no matching native guard: {row}"
            )
        trace.append(
            {
                "frame": j,
                "native_frame": int(index),
                "demo_seconds": time,
                "slot": int(slot),
                "userid": int(user),
                "map": map_name,
                "native": g.record(),
                "residual_ms": now * 1000 - g.ms,
            }
        )
    return first, trace
