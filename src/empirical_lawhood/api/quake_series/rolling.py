# SPDX-License-Identifier: MPL-2.0
"""Operate the native server, ordinary client or recorder of one rolling encounter."""

import json
import os
import subprocess
import sys
import threading
import time
import uuid
from contextlib import redirect_stderr, redirect_stdout
from pathlib import Path

from empirical_lawhood.adapters.quake.installation import verify_installation
from empirical_lawhood.adapters.quake.rolling_export import finalize_demo
from empirical_lawhood.api import quake_encounter as quake
from empirical_lawhood.storage.file_locks import exclusive_file_lock


class Tee:
    def __init__(self, terminal, log):
        self.terminal, self.log = terminal, log

    def write(self, data):
        self.log.write(data)
        self.log.flush()
        return self.terminal.write(data)

    def flush(self):
        self.log.flush()
        self.terminal.flush()


def finish(config):
    store = quake._storage(config, for_write=True)[3]
    if store.exists("manifest.json"):
        try:
            result = finalize_demo(store)
        except BlockingIOError:
            return
        print(json.dumps(result), flush=True)


def serve(args, config, native, store, *, after_server=finish, console_setup=(), server_env=None):
    with exclusive_file_lock(store.work / "server.lock", blocking=False):
        if store.demo.exists() or store.exists("manifest.json"):
            raise FileExistsError(
                "Encounter has a demo or manifest. Starting a server would create a different world."
            )
        ended = store.work / "capture-ended.json"
        if ended.exists():
            raise FileExistsError(ended)
        command = [
            native["files"]["mvdsv"]["path"],
            "-basedir",
            native["game_directory"],
            "-game",
            "ktx",
            "-ip",
            "127.0.0.1",
            "-port",
            str(args.port),
        ]
        with (
            (store.work / "server.log").open("ab", buffering=0) as log,
            subprocess.Popen(
                command,
                stdin=subprocess.PIPE,
                stdout=subprocess.PIPE,
                stderr=subprocess.STDOUT,
                start_new_session=True,
                env=server_env,
            ) as server,
        ):

            def send(line):
                try:
                    server.stdin.write(line)
                    server.stdin.flush()
                except (OSError, ValueError):
                    pass

            def output():
                for line in server.stdout:
                    log.write(line)
                    sys.stdout.buffer.write(line)
                    sys.stdout.buffer.flush()

            for line in console_setup:
                send((line + "\n").encode())
            send(("sv_demorecord " + store.demo.stem + "\n").encode())
            out = threading.Thread(target=output)
            out.start()

            # A pipe or a terminal can supply console commands. Use os.read without
            # Python's buffered stdin lock so shutdown can join the output cleanly.
            def forward():
                while data := os.read(0, 4096):
                    send(data)

            threading.Thread(target=forward, daemon=True).start()
            try:
                while server.poll() is None:
                    if ended.exists():
                        break
                    time.sleep(0.5)
            except KeyboardInterrupt:
                pass
            finally:
                if server.poll() is None:
                    send(b"quit\n")
                    try:
                        server.wait(12)
                    except subprocess.TimeoutExpired:
                        server.terminate()
                        server.wait(10)
                out.join()
    after_server(config)


def record(args, config, store):
    role = args.role
    if role != "recover" and store.exists("manifest.json"):
        raise FileExistsError(
            "This selection has original records. Review before same-world recovery."
        )
    for _ in range(120):
        if Path(config["socket_path"]).is_socket() and store.demo.is_file():
            break
        time.sleep(0.25)
    else:
        raise RuntimeError(
            "The selected native demo and client socket must be present."
        )
    if store.demo.is_symlink():
        raise ValueError("invalid native demo location")
    with (
        (store.work / "recorder.log").open("a", buffering=1) as log,
        redirect_stdout(Tee(sys.stdout, log)),
        redirect_stderr(Tee(sys.stderr, log)),
    ):
        try:
            report = quake.run(
                config, resume=role == "recover", commissioning=role == "commission"
            )
        except (TimeoutError, ConnectionError) as error:
            print(f"Recorder closed with retained evidence: {error}", file=sys.stderr)
            return 1
        print(json.dumps(report, sort_keys=True), flush=True)
    reader = quake._storage(config)[3]
    hint, _ = reader.cursor()
    closure = reader.read(f"epochs/{hint['epoch']:08}/closure.json")
    if closure["reason"] == "selected-duration-completed":
        quake.atomic_projection(
            store.work / "capture-ended.json",
            {"reason": closure["reason"], "checkpoint": hint["checkpoint"]},
        )
    finish(config)
    return 0


def run_role(args):
    os.umask(0o077)
    config = quake._load(args.config)
    store = quake._storage(config, for_write=args.role != "archive-status")[3]
    if args.role == "archive-status":
        return quake.main(["archive-status", "--config", str(args.config)])
    if args.role == "finalize":
        print(json.dumps(finalize_demo(store)), flush=True)
        return 0
    native = verify_installation(config["native_build_manifest"])
    if args.role == "server":
        serve(args, config, native, store)
    elif args.role == "client":
        if (
            store.exists("manifest.json")
            or (store.work / "capture-ended.json").exists()
        ):
            raise FileExistsError(
                "A new client cannot recreate the original native connection."
            )
        bridge_id = uuid.uuid4().hex
        os.environ.update(
            EL_QUAKE_SOCKET=config["socket_path"],
            EL_QUAKE_SERVER=f"127.0.0.1:{args.port}",
            EL_QUAKE_BRIDGE_ID=bridge_id,
        )
        exe = native["files"]["ezquake"]["path"]
        os.execv(
            exe,
            [
                exe,
                "-nohome",
                "-window",
                "-width",
                "800",
                "-height",
                "600",
                "-basedir",
                native["game_directory"],
                "-condebug",
                str(store.work / f"client-{bridge_id}.log"),
                "+in_grab_windowed_mouse",
                "0",
                "+exec",
                "el-client.cfg",
            ],
        )
    else:
        return record(args, config, store)
    return 0
