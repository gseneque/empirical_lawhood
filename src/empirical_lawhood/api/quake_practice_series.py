# SPDX-License-Identifier: MPL-2.0
"""Run the three E15 terminals. Each production identity is single use."""

import argparse
import fcntl
import json
import os
from pathlib import Path
import shutil
import signal
import subprocess
import tempfile
import time

from empirical_lawhood.adapters.quake.practice_custody import (
    atomic,
    copy_verified,
    digest,
    read,
)
from empirical_lawhood.adapters.quake.practice_live import Experiment
from empirical_lawhood.adapters.quake.practice_world import arrangement, instruction


def wait_for(check, abort, limit=120):
    until = time.monotonic() + limit
    while True:
        if abort.exists():
            raise RuntimeError(str(read(abort)))
        value = check()
        if value:
            return value
        if time.monotonic() > until:
            raise TimeoutError(f"timed out waiting for a peer of {abort.parent}")
        time.sleep(0.07)


def game_tree(d, native):
    game = d / "game"
    for sub in ("ktx/demos", "ktx/maps", "id1", "ezquake", "qw"):
        (game / sub).mkdir(parents=True, exist_ok=True)
    for path in (
        "ktx/server.cfg",
        "ktx/qwprogs.so",
        "ktx/maps/elinherit.bsp",
        "ktx/bots",
        "id1/pak0.pak",
        "id1/pak1.pak",
        "id1/el-client.cfg",
    ):
        if path.endswith(".bsp") and not (native / "game" / path).exists():
            continue
        (game / path).symlink_to(native / "game" / path)
    return game


def sessions(cfg):
    for e in cfg["schedule"]:
        for arm in ("parent", "communication", *e["forks"]):
            yield f"L{e['lineage']:02}-{arm}", arm, dict(e)


def stop_process(p, console=False):
    if p.poll() is None:
        try:
            if console:
                p.stdin.write(b"sv_demostop\nquit\n")
                p.stdin.flush()
            else:
                p.terminate()
            p.wait(timeout=8)
        except (OSError, subprocess.TimeoutExpired):
            p.kill()
            p.wait()
    if p.stdin:
        p.stdin.close()


def server(cfg, root, native, jobs=None, health=None, native_setup=None):
    worlds = root / "worlds"
    worlds.mkdir(exist_ok=False)
    sockdir = Path(tempfile.mkdtemp(prefix="el15-sockets-"))
    abort = root / "abort.json"
    for tag, arm, entry in (sessions(cfg) if jobs is None else jobs):
        d = worlds / tag
        d.mkdir()
        game = game_tree(d, native)
        if arm == "stock18":
            from empirical_lawhood.adapters.quake.stock_design import server_config

            config = game / "ktx/server.cfg"
            config.unlink()
            config.write_text(server_config(entry["mode"]))
        elif entry.get("map") == "dm6":
            config = game / "ktx/server.cfg"
            content = config.read_text().replace("elinherit", "dm6")
            config.unlink()
            config.write_text(content)
        alias = sockdir / tag
        alias.symlink_to(d, target_is_directory=True)
        engine_game = alias / "game"  # Quake builds some paths in a 128-byte buffer.
        if arm in ("preserved", "shuffled"):
            orig = read(
                worlds / f"L{entry['lineage']:02}-parent" / "founder-state.json"
            )
            entry["founder"] = orig
            entry["initial"] = arrangement(orig, arm)
            # Both paired strangers receive the same tie seeds and hidden allocation.
            entry["actor_seed"] ^= 0x6CA17A3
            entry["allocation_seed"] ^= 0x37A3FD
        if arm == "communication":
            tape = read(worlds / f"L{entry['lineage']:02}-parent" / "reply-tape.json")
            atomic(d / "reply-tape.json", tape)
            entry["communication_seconds"] = tape["duration"]
            (d / "tape.txt").write_text(
                "".join(
                    f"{r['offset']:.17g} {r['donor']['letter']}\n" for r in tape["rows"]
                )
            )
        spec = {"tag": tag, "arm": arm, "entry": entry, "socket_dir": str(sockdir)}
        atomic(d / "spec.json", spec)
        if arm in ("timing", "continued20"):
            (d / "instrument.txt").write_text(entry["instrument"])
        elif arm not in ("stock18", "present19", "exchange21"):
            instruction(d / "control", 1, False, False, entry["initial"])
        env = {
            **os.environ,
            "EL_PRACTICE_DIR": str(d),
            "EL_PRACTICE_SIDE": str(entry["side"]),
            "EL_TRANSFER_MOTION": str(d / "moves.bin"),
            "EL_RECEIPT_TIMELINE": str(d / "clocks.txt"),
        }
        if arm == "stock18":
            env.update(EL_STOCK_DIR=str(d), EL_STOCK_MODE=entry["mode"])
        if arm in ("present19","exchange21"):
            env["EL16_WORLD"] = str(d)
        if cfg.get("succession"):
            env["EL16_WORLD"] = str(d)
            if entry.get("display"):
                (d / "display").write_text(entry["display"])
        if arm == "communication":
            env["EL_PRACTICE_TAPE"] = str(d / "tape.txt")
        print(tag, "starting native server on", cfg["port"], flush=True)
        with (d / "server.log").open("xb") as log:
            p = subprocess.Popen(
                [
                    native / "mvdsv",
                    "-basedir",
                    engine_game,
                    "-game",
                    "ktx",
                    "-ip",
                    "127.0.0.1",
                    "-port",
                    str(cfg["port"]),
                ],
                preexec_fn=native_setup,
                stdin=subprocess.PIPE,
                stdout=log,
                stderr=subprocess.STDOUT,
                env=env,
            )
            try:

                def has_map():
                    if p.poll() is not None:
                        raise RuntimeError(
                            f"native server exited {p.returncode} before opening map"
                        )
                    path = d / "apparatus.tsv"
                    return path.exists() and path.stat().st_size > 600

                wait_for(has_map, abort, 25)
                p.stdin.write(f"sv_demorecord {tag.lower()}\n".encode())
                p.stdin.flush()
                demo = game / "ktx/demos" / (tag.lower() + ".mvd")
                wait_for(demo.is_file, abort, 15)
                atomic(root / "current.json", spec)
                retiring = {}
                began = time.monotonic()
                while not (d / "recorded.json").exists():
                    if health:
                        health()
                    for note in d.glob("retire-*.json"):
                        ok = d / ("retired-" + note.name.removeprefix("retire-"))
                        if ok.exists():
                            continue
                        who = read(note)
                        if note.name not in retiring:
                            uid = who["userid"]
                            if type(uid) != int or uid <= 0:
                                raise ValueError("invalid retiring userid")
                            p.stdin.write(f"kick {uid} succession\n".encode())
                            p.stdin.flush()
                            retiring[note.name] = time.monotonic()
                        elif time.monotonic() - retiring[note.name] > 0.2:
                            with (d / "apparatus.tsv").open("rb") as f:
                                f.seek(-min(4096, f.seek(0, 2)), 2)
                                lines = f.read().split(b"\n")
                            last = lines[-2].split()
                            if arm == "stock18":
                                complete = [line.split(b"\t") for line in lines[1:-1]]
                                frames = [r[0] for r in complete if len(r) == 11 and r[3] == b"roster"]
                                departed = len(frames) >= 2 and not any(
                                    r[0] == frames[-1] and r[3] == b"body" and int(r[5]) == who["userid"]
                                    for r in complete if len(r) == 11
                                )
                            else:
                                departed = int(last[28 if who["role"] == "A" else 29]) == 0
                            if departed:
                                atomic(ok, who)
                            elif time.monotonic() - retiring[note.name] > 10:
                                raise TimeoutError(
                                    "departing native body did not leave the gallery"
                                )
                    if p.poll() is not None or abort.exists():
                        raise RuntimeError(f"native session interrupted {tag}")
                    if (
                        not (d / "armed.json").exists()
                        and time.monotonic() - began > 300
                    ):
                        raise TimeoutError("recorder startup exceeded five minutes")
                    time.sleep(0.15)
            finally:
                stop_process(p, True)
        if p.returncode:
            raise RuntimeError(f"server exited {p.returncode}")
        demo.rename(d / "original.mvd")
        atomic(d / "server-ended.json", {"code": p.returncode})
        wait_for((d / "sealed.json").exists, abort, 240)
    atomic(root / "server-ended.json", {"sessions": 1 if jobs is not None else len(list(sessions(cfg)))})


def await_spec(root, tag):
    path = root / "current.json"
    return wait_for(
        lambda: (s if (s := read(path))["tag"] == tag else None)
        if path.exists()
        else None,
        root / "abort.json",
        300,
    )


def clients(cfg, root, native, jobs=None, health=None, native_setup=None):
    for tag, arm, _ in (sessions(cfg) if jobs is None else jobs):
        spec = await_spec(root, tag)
        alias = Path(spec["socket_dir"]) / tag
        d = root / "worlds" / tag
        live = {}
        starts = {}
        attempts = {}
        try:
            started = time.monotonic()
            while not (d / "recorded.json").exists():
                if health:
                    health()
                if (root / "abort.json").exists():
                    raise RuntimeError("other terminal stopped")
                if time.monotonic() - started > 300 and not live:
                    raise TimeoutError("no recorder requested a client")
                for i, role in enumerate("AB"):
                    path = d / f"want-{role}.json"
                    if not path.exists():
                        continue
                    want = read(path)
                    gen = want["generation"]
                    key = (role, gen)
                    if role in live:
                        old, p, log = live[role]
                        if old == gen:
                            joined = Path(want["socket"]).exists()
                            if p.poll() is None and (
                                joined or time.monotonic() - starts[key] < 7
                            ):
                                continue
                            if joined or attempts[key] >= 3:
                                raise RuntimeError(
                                    f"{tag} {role} client failed on attempt {attempts[key]} (bridge opened: {joined})"
                                )
                            # Connection is initiated by the bridge greeting. A process which
                            # never created its socket has neither joined nor supplied a record.
                            stop_process(p)
                            log.close()
                            if Path(want["socket"]).exists():
                                raise RuntimeError(
                                    "bridge opened during graphics-startup shutdown; original preserved"
                                )
                        else:
                            stop_process(p)
                            log.close()
                            wait_for(
                                (d / f"retired-{role}{old}.json").exists,
                                root / "abort.json",
                                15,
                            )
                    attempts[key] = attempts.get(key, 0) + 1
                    starts[key] = time.monotonic()
                    suffix = "" if attempts[key] == 1 else f"-startup{attempts[key]}"
                    env = {
                        **os.environ,
                        "EL_QUAKE_BRIDGE_ID": f"{cfg.get('prefix', 'e15')}.{cfg['id']}.{tag}.{role}{gen}",
                        "EL_QUAKE_PUBLIC_MARKS": "1",
                        "EL_QUAKE_SERVER": f"127.0.0.1:{cfg['port']}",
                        "EL_QUAKE_SOCKET": want["socket"],
                        "SDL_AUDIODRIVER": "dummy",
                        "LD_PRELOAD": str(native / "el-x11-start.so")
                        + (
                            ":" + os.environ["LD_PRELOAD"]
                            if os.environ.get("LD_PRELOAD")
                            else ""
                        ),
                    }
                    sport = cfg["port"] + gen * 2 + i + 1
                    cmd = [
                        native / "ezquake",
                        "-nohome",
                        "-window",
                        "-width",
                        "640",
                        "-height",
                        "480",
                        "-basedir",
                        alias / "game",
                        "-clientport",
                        str(sport),
                        "-condebug",
                        str(alias / f"console-{role}{gen}{suffix}.log"),
                        "+in_grab_windowed_mouse",
                        "0",
                        "+cl_maxfps_menu",
                        "60",
                        "+sys_yieldcpu",
                        "1",
                        "+exec",
                        "el-client.cfg",
                        "+name",
                        "EL-" + role,
                        "+qport",
                        str(sport),
                    ]
                    if arm == "stock18" and spec["entry"]["mode"] == "tdm":
                        cmd.extend(["+team", "red", "+setinfo", "team", "red", "+color", "4"])
                    log = (d / f"client-{role}{gen}{suffix}.log").open("xb")
                    p = subprocess.Popen(
                        cmd,
                        stdout=log,
                        stderr=subprocess.STDOUT,
                        env=env,
                        stdin=subprocess.DEVNULL,
                        preexec_fn=native_setup,
                    )
                    live[role] = (gen, p, log)
                    print(
                        tag,
                        role,
                        want["person"],
                        "joined a fresh native client",
                        flush=True,
                    )
                time.sleep(0.05)
        finally:
            for _, p, log in live.values():
                stop_process(p)
                log.close()
        atomic(d / "client-ended.json", {"roles": list(live)})


def seal(d, cold):
    entries = {}
    for p in sorted(d.iterdir()):
        if p.is_file() and p.name != "sealed.json":
            h = copy_verified(p, cold / p.name)
            entries[p.name] = {"sha256": h, "bytes": p.stat().st_size}
    if (d / "backup.jsonl").exists():
        for line in (d / "backup.jsonl").read_bytes().splitlines():
            item = json.loads(line)
            p = cold / item["file"]
            if (
                p.name in entries
                or p.stat().st_size != item["bytes"]
                or digest(p) != item["sha256"]
            ):
                raise ValueError(f"sealed journal original mismatch {p}")
            entries[p.name] = {"sha256": item["sha256"], "bytes": item["bytes"]}
    required = {
        "original.mvd",
        "apparatus.tsv",
        "clocks.txt",
        "moves.bin",
        "server-ended.json",
        "client-ended.json",
        "recorded.json",
    }
    if not required <= set(entries) or not all(entries[k]["bytes"] for k in required):
        raise ValueError("incomplete original native evidence")
    value = {"schema": "el.quake.practice-seal.v1", "tag": d.name, "files": entries}
    atomic(cold / "seal.json", value)
    # Only this session's verified bulky native spool is released after its archive seal.
    for name in ("original.mvd", "apparatus.tsv", "clocks.txt", "moves.bin"):
        (d / name).unlink()
    atomic(
        d / "sealed.json", {"files": len(entries), "seal": digest(cold / "seal.json")}
    )


def recorder(cfg, root, native):
    cold = Path(cfg["archive"])
    abort = root / "abort.json"
    bundle = cold / "worlds"
    bundle.mkdir(parents=True, exist_ok=False)
    copy_verified(root / "config.json", cold / "config.json")
    donors = []
    overview = []
    for tag, arm, _ in sessions(cfg):
        spec = await_spec(root, tag)
        d = root / "worlds" / tag
        dst = bundle / tag
        dst.mkdir()
        atomic(d / "armed.json", {"disposable": cfg["disposable"]})
        exp = Experiment(cfg, spec["entry"], d, dst, donors)
        exp.socket_dir = Path(spec["socket_dir"])
        result = exp.run(arm)
        candidates = result.pop("candidates")
        atomic(d / "eligible-migrants.json", candidates)
        donors.extend(candidates)
        atomic(d / "recorded.json", result)
        wait_for(
            lambda: (d / "server-ended.json").exists()
            and (d / "client-ended.json").exists(),
            abort,
            45,
        )
        seal(d, dst)
        overview.append(result)
    atomic(
        cold / "series-seal.json",
        {
            "id": cfg["id"],
            "units": len(cfg["schedule"]),
            "sessions": overview,
            "config_sha256": digest(cold / "config.json"),
            "release_sha256": cfg["release_sha256"],
            "seals": {
                tag: digest(bundle / tag / "seal.json") for tag, _, _ in sessions(cfg)
            },
        },
    )
    atomic(
        root / "complete.json",
        {"archive": str(cold), "seal": digest(cold / "series-seal.json")},
    )
    print("Sealed encounter", cold / "series-seal.json", flush=True)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("config", type=Path)
    parser.add_argument("role", choices=("server", "client", "recorder"))
    a = parser.parse_args()
    return run_role(a.config, a.role)


def run_role(config_path, role):
    os.umask(0o077)
    root = config_path.resolve().parent
    cfg = read(config_path)
    native = Path(cfg["native"])
    if (root / "complete.json").exists() or (root / "abort.json").exists():
        raise SystemExit(
            "bound identity has already completed or stopped; its prefix is preserved"
        )
    if cfg.get("mount") and (
        not os.path.ismount(cfg["mount"])
        or os.statvfs(cfg["mount"]).f_fsid != cfg["volume_id"]
    ):
        raise SystemExit("EL volume is absent")
    if shutil.disk_usage(root).free < cfg["floor"] + 32 * 1024**2:
        raise SystemExit("internal staging reserve unavailable")
    if cfg.get("fixture") and not cfg["disposable"]:
        raise SystemExit("operator fixture is confined to a disposable installation")
    binding = Path(cfg["binding"])
    if digest(binding) != cfg["release_sha256"]:
        raise SystemExit("release manifest changed")
    if not cfg["disposable"]:
        check = read(root / "ready.json")
        if (
            check["config"] != digest(config_path)
            or check["release"] != digest(binding)
            or not check["passed"]
        ):
            raise SystemExit("production binding differs from commissioning")
    manifest = read(binding)
    for fn, h in manifest["files"].items():
        if digest(Path(fn)) != h:
            raise SystemExit(f"frozen release differs at {fn}")
    lock = (root / (role + ".lock")).open("a")
    fcntl.flock(lock, fcntl.LOCK_EX | fcntl.LOCK_NB)
    if (root / (role + ".started")).exists():
        raise SystemExit("this terminal already used the bound identity")
    (root / (role + ".started")).touch(exist_ok=False)

    def stop(*_):
        raise KeyboardInterrupt

    signal.signal(signal.SIGTERM, stop)
    try:
        {"server": server, "client": clients, "recorder": recorder}[role](
            cfg, root, native
        )
    except BaseException as exc:
        if not (root / "abort.json").exists():
            atomic(root / "abort.json", {"role": role, "error": repr(exc)})
        raise


if __name__ == "__main__":
    main()
