# SPDX-License-Identifier: MPL-2.0
"""Render a verified edit, check the assembled media, and return its provenance."""

from __future__ import annotations

from fractions import Fraction
from importlib.resources import files
import json
from pathlib import Path
import shutil
import subprocess
import tempfile
import wave

import numpy as np

from empirical_lawhood.domains.quake.reel import FPS
from . import reel_capture, reel_demo
from .installation import bind_file, digest_file


def media(command, *args, **kwargs):
    return subprocess.run([command, "-v", "error", *args], check=True, **kwargs)


def audio_cut(folder, first, count, captured, joined):
    with wave.open(str(folder / "audio.wav"), "rb") as stream:
        raw_rate = stream.getframerate()
        if (stream.getnchannels(), stream.getsampwidth()) != (2, 2):
            raise ValueError("expected stereo 16-bit native PCM")
        raw = np.frombuffer(
            stream.readframes(stream.getnframes()), dtype="<i2"
        ).reshape(-1, 2)
    if abs(len(raw) / raw_rate - captured / FPS) > 0.10 or not len(raw):
        raise ValueError("native audio and captured frames disagree")
    # The native mixer writes in discrete blocks. Trim by capture-frame phase, then
    # interpolate onto an exact 48 kHz grid so audio joins cannot accumulate drift.
    n = count * (48000 // FPS)
    positions = (first + np.arange(n) * FPS / 48000) * len(raw) / captured
    data = np.column_stack(
        [np.interp(positions, np.arange(len(raw)), channel) for channel in raw.T]
    )
    fade = min(384, n // 2)
    data[:fade] *= np.linspace(0, 1, fade)[:, None]
    data[-fade:] *= np.linspace(1, 0, fade)[:, None]
    joined.writeframes(np.rint(data).astype("<i2").tobytes())
    return {
        "native_rate": raw_rate,
        "native_samples": len(raw),
        "output_samples": n,
        "rms": float(np.sqrt(np.mean(data**2))),
    }


def encode(dest, base, font, scene, folder, trace, first, start_frame, checks):
    from PIL import Image
    from . import reel_layout

    cues = {c["frame"]: reel_layout.caption(font, c["text"]) for c in scene["cues"]}
    args = [
        "ffmpeg",
        "-v",
        "error",
        "-f",
        "rawvideo",
        "-pixel_format",
        "rgb24",
        "-video_size",
        "1920x1080",
        "-framerate",
        str(FPS),
        "-i",
        "pipe:0",
        "-an",
        "-c:v",
        "libx264",
        "-crf",
        "18",
        "-preset",
        "veryfast",
        "-threads",
        "4",
        "-filter_threads",
        "2",
        "-vf",
        "scale=out_color_matrix=bt709:out_range=limited,format=yuv420p,setsar=1",
        "-colorspace",
        "bt709",
        "-color_primaries",
        "bt709",
        "-color_trc",
        "bt709",
        "-video_track_timescale",
        "30000",
        dest,
    ]
    proc = subprocess.Popen(args, stdin=subprocess.PIPE)
    try:
        previous = None
        for i, row in enumerate(trace):
            if i in cues:
                base.paste(cues[i], (640, 1020))
            seconds = float(row["demo_seconds"])
            when = row["native"]["body"], int(seconds * 10)
            if when != previous:
                reel_layout.clock_text(base, font, when[0], seconds)
                previous = when
            base.paste(
                reel_layout.gameplay(folder / f"shot-{first + i:06}.jpg"), (640, 60)
            )
            if i in (0, len(trace) - 1):
                checks[start_frame + i] = base.resize((320, 180), Image.Resampling.BOX)
            proc.stdin.write(base.tobytes())
        proc.stdin.close()
        if proc.wait() != 0:
            raise RuntimeError(f"FFmpeg failed for {scene['id']}")
    finally:
        if proc.poll() is None:
            proc.kill()
            proc.wait()
        proc.stdin.close()


def escape_metadata(text):
    return "".join(("\\" if c in "\\;#=" else "") + c for c in text)


def assemble(work, movie, title, cuts, chapters):
    playlist = ["ffconcat version 1.0"]
    before = 0
    for path, stop in cuts:
        after = round(Fraction(stop * 1_000_000, FPS))
        playlist.extend(
            [f"file '{path.name}'", f"duration {(after - before) / 1_000_000:.6f}"]
        )
        before = after
    (work / "cuts.ffconcat").write_text("\n".join(playlist) + "\n")
    meta = [";FFMETADATA1", "title=" + escape_metadata(title)]
    for c in chapters:
        meta.extend(
            [
                "[CHAPTER]",
                f"TIMEBASE=1/{FPS}",
                f"START={c['start_frame']}",
                f"END={c['end_frame']}",
                "title=" + escape_metadata(c["question"]),
            ]
        )
    (work / "chapters.ffmeta").write_text("\n".join(meta) + "\n")
    media(
        "ffmpeg",
        "-f",
        "concat",
        "-safe",
        "1",
        "-i",
        "cuts.ffconcat",
        "-i",
        "joined.wav",
        "-f",
        "ffmetadata",
        "-i",
        "chapters.ffmeta",
        "-map",
        "0:v:0",
        "-map",
        "1:a:0",
        "-map_metadata",
        "2",
        "-map_chapters",
        "2",
        "-c:v",
        "copy",
        "-c:a",
        "aac",
        "-b:a",
        "144k",
        "-movflags",
        "+faststart",
        movie,
        cwd=work,
    )


def verify(movie, frames, chapters, checks):
    report = json.loads(
        media(
            "ffprobe",
            "-show_streams",
            "-show_chapters",
            "-of",
            "json",
            movie,
            capture_output=True,
        ).stdout
    )
    (video,) = [s for s in report["streams"] if s["codec_type"] == "video"]
    (audio,) = [s for s in report["streams"] if s["codec_type"] == "audio"]
    if (
        int(video["nb_frames"]),
        video["width"],
        video["height"],
        video["avg_frame_rate"],
        video["codec_name"],
        video["pix_fmt"],
    ) != (frames, 1920, 1080, "30/1", "h264", "yuv420p"):
        raise ValueError("assembled video format or frame count differs")
    if (audio["codec_name"], audio["channels"], int(audio["sample_rate"])) != (
        "aac",
        2,
        48000,
    ):
        raise ValueError("assembled audio differs")
    for stream in (video, audio):
        if abs(float(stream["duration"]) - frames / FPS) > 0.002:
            raise ValueError("assembled stream duration differs")
    for a, b in zip(report["chapters"], chapters, strict=True):
        if a["tags"]["title"] != b["question"] or any(
            abs(
                Fraction(a[key]) * Fraction(a["time_base"])
                - Fraction(b[key + "_frame"], FPS)
            )
            > Fraction(1, 1000)
            for key in ("start", "end")
        ):
            raise ValueError("assembled chapter title or boundary differs")
    media(
        "ffmpeg",
        "-xerror",
        "-threads",
        "3",
        "-i",
        movie,
        "-map",
        "0:v",
        "-map",
        "0:a",
        "-f",
        "null",
        "-",
    )
    errors = []
    for i, expected in checks.items():
        buf = media(
            "ffmpeg",
            "-ss",
            f"{max(0, i - 0.25) / FPS:.8f}",
            "-threads",
            "2",
            "-i",
            movie,
            "-frames:v",
            "1",
            "-filter_threads",
            "1",
            "-vf",
            "scale=320:180:flags=area",
            "-pix_fmt",
            "rgb24",
            "-f",
            "rawvideo",
            "pipe:1",
            capture_output=True,
        ).stdout
        diff = np.abs(
            np.frombuffer(buf, dtype=np.uint8).reshape(180, 320, 3).astype(float)
            - np.asarray(expected)
        )
        error = {
            "frame": i,
            "editorial_mae": float(diff[:, :106].mean()),
            "gameplay_mae": float(diff[10:170, 107:].mean()),
        }
        if max(error["editorial_mae"], error["gameplay_mae"]) > 6:
            raise ValueError(
                f"decoded panel or gameplay differs from the captured composition: {error}"
            )
        errors.append(error)
    return {
        "full_decode": True,
        "stream_durations": [video["duration"], audio["duration"]],
        "frame_comparisons": errors,
        "chapters": report["chapters"],
    }


def render(plan, paths, playback_dir, stage, scratch):
    from PIL import __version__ as pillow_version
    from . import reel_layout

    admitted = [
        (c, s)
        for c in plan["chapters"]
        for s in c["scenes"]
        if s["status"] == "admitted"
    ]
    if not admitted:
        raise ValueError("no scenes admitted in the selected reel plan")
    playback, assets = reel_capture.playback_inputs(playback_dir, plan["sources"])
    guards = {}
    for name, path in paths.items():
        source = plan["sources"][name]
        scenes = [s for _, s in admitted if s["source"] == name]
        windows = [
            (s["start_ms"] - 1000, s["start_ms"] + s["frames"] * 1000 / FPS + 1000)
            for s in scenes
        ]
        selected = reel_demo.scan(
            path, {}, windows, prefix=source["demo"]["storage"] == "sealed-prefix"
        )[3]
        guards.update({s["id"]: selected[i] for i, s in enumerate(scenes)})
    result = {
        "schema": "el.quake.reel-render.v1",
        "playback": playback,
        "cuts": [],
        "chapters": [],
        "omitted": [
            {"id": s["id"], "reason": s["reason"]}
            for c in plan["chapters"]
            for s in c["scenes"]
            if s["status"] == "omitted"
        ],
    }
    movie = stage / "show-reel.mp4"
    (stage / "traces").mkdir()
    with tempfile.TemporaryDirectory(dir=scratch, prefix="reel-media-") as tmp:
        work = Path(tmp).absolute()
        font = reel_layout.prepare_font(work)
        result["font"] = {
            "name": "Inter",
            "woff2_sha256": digest_file(font.with_suffix(".woff2")),
            "ttf_sha256": digest_file(font),
        }
        total, cuts, checks = 0, [], {}
        with wave.open(str(work / "joined.wav"), "wb") as joined:
            joined.setparams((2, 2, 48000, 0, "NONE", "not compressed"))
            for chapter in plan["chapters"]:
                begin = total
                for scene in chapter["scenes"]:
                    if scene["status"] != "admitted":
                        continue
                    key = scene["id"]
                    source = plan["sources"][scene["source"]]
                    base = reel_layout.panel(font, chapter, source, scene)
                    with tempfile.TemporaryDirectory(dir=work, prefix="clip-") as clip:
                        folder, rows = reel_capture.capture(
                            Path(clip),
                            playback,
                            assets,
                            paths[scene["source"]],
                            source,
                            scene,
                        )
                        first, trace = reel_capture.verify_camera(
                            scene, source, rows, guards.pop(key)
                        )
                        dest = work / f"cut{len(cuts):03}.mp4"
                        encode(
                            dest, base, font, scene, folder, trace, first, total, checks
                        )
                        sound = audio_cut(folder, first, len(trace), len(rows), joined)
                    trace_path = stage / "traces" / (key + ".jsonl")
                    with trace_path.open("x") as out:
                        for row in trace:
                            out.write(json.dumps(row, separators=(",", ":")) + "\n")
                    cuts.append((dest, total + len(trace)))
                    result["cuts"].append(
                        {
                            "id": key,
                            "source": scene["source"],
                            "frames": len(trace),
                            "start_frame": total,
                            "first_demo_seconds": trace[0]["demo_seconds"],
                            "last_demo_seconds": trace[-1]["demo_seconds"],
                            "trace": str(trace_path.relative_to(stage)),
                            "trace_sha256": digest_file(trace_path),
                            "audio": sound,
                        }
                    )
                    total += len(trace)
                if total > begin:
                    result["chapters"].append(
                        {
                            "question": chapter["question"],
                            "start_frame": begin,
                            "end_frame": total,
                        }
                    )
        assemble(work, movie, plan["title"], cuts, result["chapters"])
        result["quality"] = verify(movie, total, result["chapters"], checks)
    result.update(
        frames=total,
        movie_sha256=digest_file(movie),
        pillow=pillow_version,
        numpy=np.__version__,
    )
    result["tools"] = {
        tool: bind_file(Path(shutil.which(tool)))
        for tool in ("ffmpeg", "ffprobe", "xvfb-run", "Xvfb", "woff2_decompress")
    }
    result["versions"] = {
        t: subprocess.check_output([t, "-version"], text=True).splitlines()[0]
        for t in ("ffmpeg", "ffprobe")
    }
    return result


def implementation():
    paths = (
        "domains/quake/reel.py",
        "api/quake_reel.py",
        "api/quake_encounter.py",
        "adapters/quake/reel_capture.py",
        "adapters/quake/reel_layout.py",
        "adapters/quake/reel_render.py",
        "adapters/quake/reel_demo.py",
        "adapters/quake/rolling_blocks.py",
        "adapters/quake/rolling_store.py",
        "adapters/quake/rolling_export.py",
        "package_data/quake/reel.cfg",
    )
    return {k: digest_file(Path(files("empirical_lawhood").joinpath(k))) for k in paths}
