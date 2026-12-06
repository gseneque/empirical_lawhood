# SPDX-License-Identifier: MPL-2.0
"""Configure, commission and supervise the two original participants in a shared world."""

import json
import os
import shlex
import signal
import subprocess
import sys
import time
import uuid
from pathlib import Path
from types import SimpleNamespace

from empirical_lawhood.adapters.quake import public_marks
from empirical_lawhood.adapters.quake.build_inputs import source_checkout
from empirical_lawhood.adapters.quake.installation import (
    digest_file,
    verify_installation,
)
from empirical_lawhood.adapters.quake.public_marks import connect
from empirical_lawhood.adapters.quake.rolling_export import finalize_demo
from empirical_lawhood.api import quake_encounter as quake
from empirical_lawhood.api.quake_encounter import _load
from empirical_lawhood.api.quake_public_readout import (
    nominate_challenge,
    sealed_readout,
    summaries,
)
from empirical_lawhood.api.quake_series.rolling import serve
from empirical_lawhood.methods.public_mark_igus import PROFILE
from empirical_lawhood.storage.file_locks import exclusive_file_lock


def prepare(work, native, storage, staging, seconds, port, calibration=None, block_seconds=300, rehearsal=False, gallery=False,
            transfer=False, fixture_stall=0, fixture_queue=0, reidentification=False, receipt_source=False,
            workload_original=None):
    reidentification = reidentification or receipt_source
    transfer = transfer or reidentification
    work, native, staging = work.resolve(), native.resolve(strict=True), staging.resolve()
    installed = verify_installation(native, public_marks=True, gallery=gallery)
    if receipt_source and "receipt_clocks" not in installed:
        raise ValueError("the receipt-time experiment requires its observer clocks")
    if bool(workload_original) != bool(receipt_source and calibration is None):
        raise ValueError("E14 commissioning requires its original populated standard; science starts fresh")
    if transfer and not {"transfer_queue", "transfer_motion"} <= installed.keys():
        raise ValueError("select the E12 native client and server with queue and movement records")
    if (fixture_stall or fixture_queue) and (not transfer or calibration is not None
            or not 0 <= fixture_stall <= 60 or not 0 <= fixture_queue < 4096):
        raise ValueError("native queue fixtures require disposable E12 commissioning")
    profile = quake._load(storage)
    qualification = None
    if transfer and calibration is not None:
        from empirical_lawhood.api.quake_transfer_archive import commissioning_proof
        qualification = commissioning_proof(calibration, native, gallery, reidentification=reidentification,
                                            receipt_source=receipt_source)
    elif gallery and calibration is not None:
        from empirical_lawhood.api.quake_gallery_commission import verify
        qualification = verify(calibration)
        if qualification["native_sha256"] != digest_file(native):
            raise ValueError("selected gallery differs from its disposable native proof")
    mount = Path(profile["value"]["required_mount_path"])
    if not work.is_relative_to(mount) or not 1 <= port <= 65532 or seconds <= 0:
        raise ValueError("select a new paired world on the authorized evidence volume and a valid port")
    work.mkdir(mode=0o700, parents=True, exist_ok=False)
    staging.mkdir(mode=0o700, parents=True, exist_ok=False)
    nonce = uuid.uuid4().hex
    world = ("gallery." if gallery else "dm6.") + nonce
    root = "quake-" + work.name + "-" + nonce[:8]
    db = staging / "transfer-live.sqlite3" if transfer else work / "public-marks.sqlite3"
    schedule = public_marks.initialize(db, world, gallery=gallery or transfer)
    if transfer:
        from empirical_lawhood.adapters.quake import transfer_port
        from empirical_lawhood.methods.first_use_igus import PROFILE as transfer_profile
        from empirical_lawhood.methods.transfer_design import LIMITS
        design_name = "encounter-12-first-use-transfer.md"
        if reidentification:
            from empirical_lawhood.methods.reidentification_igus import LIMITS
            from empirical_lawhood.methods.reidentification_igus import (
                PROFILE as transfer_profile,
            )
            design_name = "encounter-13-reidentification.md"
        if receipt_source:
            from empirical_lawhood.methods.receipt_igus import LIMITS
            from empirical_lawhood.methods.receipt_igus import (
                PROFILE as transfer_profile,
            )
            from empirical_lawhood.methods.receipt_igus import (
                SPECIFICATION as design_name,
            )
        transfer_config = {"commitments": transfer_port.initialize(db, world, reidentification=reidentification,
                                                                   receipt_source=receipt_source),
                           "limits": LIMITS, "venue": "elgallery" if gallery else "dm6",
                           "motion": str(work / "native-moves.bin")}
        if reidentification:
            transfer_config["profile"] = transfer_profile
        if receipt_source:
            transfer_config["receipt_source"] = True
            transfer_config["server_clocks"] = str(work/"server-receipt-clocks.txt")
        design = source_checkout() / "programmes/interactive/quake/workflows/encounter/protocols" / design_name
        if reidentification and not design.is_file():
            raise ValueError("the frozen successor specification is missing")
        if design.is_file():
            transfer_config["design_sha256"] = digest_file(design)
    gallery_config = None
    if gallery:
        from empirical_lawhood.adapters.quake import gallery_world
        from empirical_lawhood.methods.peer_response_igus import (
            PROFILE as gallery_profile,
        )
        private = work / "native-records"
        gallery_config = {"private": str(private), "commitments": gallery_world.initialize(db, world, private)}
    demo = Path(installed["game_directory"]) / "ktx/demos" / (root + ".mvd")
    configs = {}
    workload=None
    if workload_original:
        from empirical_lawhood.adapters.quake.receipt_workload import (
            prepare as prepare_workload,
        )
        workload=prepare_workload(workload_original, work, db, nonce, load=quake._load,
                                  storage=quake._storage, project=quake.atomic_projection)
    for role in ("A", "B"):
        home = work / role
        stage = staging / role
        stage.mkdir(mode=0o700)
        socket = home / "el.sock"
        if len(os.fsencode(socket)) >= 108:
            raise ValueError("selected client socket exceeds the native address bound")
        result = quake.initialize(project_root=source_checkout(), work_root=home,
                                  socket_path=socket, encounter_id=root + "-" + role.lower(), duration_seconds=seconds)
        path = Path(result["config"])
        config = quake._load(path)
        selected = {**profile, "value": {**profile["value"], "external_root_locator": str(home)}}
        quake.atomic_projection(config["operator_profile"], selected)
        config.update(world_id=world, dependence_root=root, source_generation=10,
                      native_build_manifest=str(native), inquiry_profile=PROFILE,
                      commissioning_profile=quake.PUBLIC_PROFILE, flush_seconds=0.2,
                      commissioning_config=str(calibration / role / "quake.json") if calibration else None,
                      released_projection=str(stage / "released/public-view.json"),
                      public_mark_observer={"role": role, "database": str(db), "schedule_sha256": schedule},
                      rolling_retention={"format": "quake-xz6-v1", "block_seconds": block_seconds,
                                         "demo": str(demo), "staging_directory": str(stage)})
        quake.atomic_projection(path, config)
        if gallery:
            config.update(source_generation=11, inquiry_profile=gallery_profile, gallery=gallery_config)
            quake.atomic_projection(path, config)
        if transfer:
            if workload:
                config["receipt_workload"]=workload
            config.update(source_generation=14 if receipt_source else 13 if reidentification else 12,
                          inquiry_profile=transfer_profile, transfer=transfer_config)
            with public_marks.connect(db) as plan_db:
                keys=transfer_port.keys_for(plan_db,world,transfer_config["commitments"])
                config["transfer_tie_seed"]=str(transfer_port.draw(keys,"ties",f"participant/{role}",2**128))
            if fixture_stall and role=="B":
                config["fixture_stall_seconds"]=fixture_stall
            quake.atomic_projection(path, config)
        quake._storage(config)
        configs[role] = str(path)
    pair = {"schema": "el.quake.public-pair.v1", "world": world, "dependence_root": root,
            "work": str(work), "native": str(native), "observers": configs, "port": port,
            "demo": str(demo), "database": str(db), "commissioning": calibration is None,
            "disposable": calibration is None or rehearsal,
            "review_after_seconds": 3600, "review_after_free_deliveries": 24}
    if gallery:
        pair.update(gallery=gallery_config, schema="el.quake.gallery-pair.v1")
        if qualification and not transfer:
            pair["gallery_commissioning"]=qualification
    if transfer:
        pair.update(schema="el.quake.transfer-pair.v1", transfer=transfer_config)
        if fixture_queue:
            pair["fixture_queue"]=fixture_queue
        if qualification:
            pair["transfer_commissioning"] = qualification
    quake.atomic_projection(work / "pair.json", pair)
    launch = work / "launch"
    source_env = ""
    if transfer:
        import sys
        source_env = ("export PYTHONPATH=" + shlex.quote(str(source_checkout() / "src"))
                      + " UV_PROJECT_ENVIRONMENT=" + shlex.quote(sys.prefix) + "\n")
    launch.write_text("#!/bin/sh\nset -eu\numask 077\nexport OPENBLAS_NUM_THREADS=1 OMP_NUM_THREADS=1 UV_OFFLINE=1 UV_NO_CACHE=1 PYTHONDONTWRITEBYTECODE=1\n"
                      + source_env
                      + "cd " + shlex.quote(str(source_checkout())) + "\n"
                      + "exec uv run --no-sync python scripts/operate_quake.py pair run --config "
                      + shlex.quote(str(work / "pair.json")) + ' "$@"\n')
    launch.chmod(0o700)
    if transfer:
        from empirical_lawhood.api.quake_transfer_archive import launch_binding
        quake.atomic_projection(work/"transfer-binding.json", launch_binding(pair,source_checkout()))
    elif gallery:
        quake.atomic_projection(work/"gallery-binding.json",gallery_world.launch_binding(pair,source_checkout()))
    return work / "pair.json"


class SharedWorld:
    def __init__(self, selection):
        self.pair = selection
        self.work = Path(selection["work"])
        self.demo = Path(selection["demo"])
        self.configs = {r: quake._load(p) for r, p in selection["observers"].items()}
        if set(self.configs) != {"A", "B"} or self.configs["A"]["actor_id"] == self.configs["B"]["actor_id"]:
            raise ValueError("pair requires two distinct participants")
        for role, config in self.configs.items():
            if (config["world_id"] != selection["world"] or config["dependence_root"] != selection["dependence_root"]
                    or config.get("gallery") != selection.get("gallery")
                    or config.get("transfer") != selection.get("transfer")
                    or config["rolling_retention"]["demo"] != str(self.demo)
                    or config["public_mark_observer"]["role"] != role
                    or config["public_mark_observer"]["database"] != selection["database"]
                    or config["native_build_manifest"] != selection["native"]):
                raise ValueError("paired configuration differs from the common world binding")
        self.stores = {r: quake._storage(c)[3] for r, c in self.configs.items()}

    def exists(self, path):
        return any(store.exists(path) for store in self.stores.values())

    def finish(self):
        if all((self.work / name).is_file() for name in ("server-ended.json", "capture-ended.json")):
            with exclusive_file_lock(self.work / "shared-demo.lock", blocking=True):
                missing=[r for r,store in self.stores.items() if not store.exists("manifest.json")]
                if (self.pair.get("transfer") or self.pair.get("gallery")) and missing:
                    quake.atomic_projection(self.work/"gallery-interrupted.json",
                                            {"world":self.pair["world"],"observers_without_originals":missing})
                    return
                results = {r: finalize_demo(quake._storage(c, for_write=True)[3], retain_native=True)
                           for r, c in self.configs.items()}
                if results["A"]["sha256"] != results["B"]["sha256"]:
                    raise ValueError("the two independent movie restorations differ")
                quake.atomic_projection(self.work / "shared-demo.json", results)
                if self.pair.get("transfer"):
                    from empirical_lawhood.api.quake_transfer_archive import seal
                    seal(self.pair, results)
                elif self.pair.get("gallery"):
                    from empirical_lawhood.api.quake_gallery_archive import seal
                    seal(self.pair,results)

    def server_ended(self, unused):
        quake.atomic_projection(self.work / "server-ended.json", {"world": self.pair["world"]})
        self.finish()


def child(pair, role, recover):
    config = quake._load(pair["observers"][role])
    if not recover and quake._storage(config)[3].exists("manifest.json"):
        raise FileExistsError("this observer already has an original history")
    report = quake.run(config, commissioning=pair["commissioning"], resume=recover)
    print(json.dumps(report, sort_keys=True), flush=True)
    return int(pair["commissioning"] and report["status"] != "PASS")


def supervise(world, role, config_path):
    pair = world.pair
    if role == "client" and (world.exists("manifest.json") or (world.work / "capture-ended.json").exists()):
        raise FileExistsError("a new client would replace a participant's original connection")
    if role != "client":
        for _ in range(240):
            if all(Path(c["socket_path"]).is_socket() for c in world.configs.values()) and world.demo.is_file():
                break
            time.sleep(0.25)
        else:
            raise RuntimeError("both native client sockets and the shared demo must be present")
    native = verify_installation(pair["native"], public_marks=True, gallery=bool(pair.get("gallery")))
    children, logs = {}, []
    stop = False
    def terminate(*_):
        nonlocal stop
        stop = True
    handlers = {sig: signal.signal(sig, terminate) for sig in (signal.SIGINT, signal.SIGTERM)}
    db = connect(pair["database"])
    began = time.monotonic()
    reviewed = False
    seen = set()
    receipt_review_cursor = 0
    previous_version = None
    report = None
    unexpected_client = False
    try:
        for i, (observer, config) in enumerate(world.configs.items()):
            env = {**os.environ, "OPENBLAS_NUM_THREADS": "1", "OMP_NUM_THREADS": "1"}
            if role == "client":
                bridge = uuid.uuid4().hex
                if pair.get("transfer"):
                    env["EL_TRANSFER_TEST_QUEUE"] = str(pair.get("fixture_queue", 0) if
                                                       pair["commissioning"] and observer=="B" else 0)
                env.update(EL_QUAKE_SOCKET=config["socket_path"], EL_QUAKE_SERVER=f"127.0.0.1:{pair['port']}",
                           EL_QUAKE_BRIDGE_ID=bridge, EL_QUAKE_PUBLIC_MARKS="1")
                command = [native["files"]["ezquake"]["path"], "-nohome", "-window", "-width", "640", "-height", "480",
                           "-basedir", native["game_directory"], "-clientport", str(pair["port"] + i + 1),
                           "-condebug", str(world.work / observer / f"client-{bridge}.log"),
                           "+in_grab_windowed_mouse", "0", "+exec", "el-client.cfg", "+name", "EL-" + observer,
                           "+qport", str(pair["port"] + i + 1)]
            else:
                command = [sys.executable, "-m", "empirical_lawhood.api.quake_encounter", "pair", "run", "--config", str(config_path),
                           role, "--observer", observer]
            log = (world.work / observer / (role + ".log")).open("ab", buffering=0)
            logs.append(log)
            children[observer] = subprocess.Popen(command, env=env, stdin=subprocess.DEVNULL, stdout=log,
                                                   stderr=subprocess.STDOUT, start_new_session=True)
            print(f"{observer} {role} pid {children[observer].pid} · {log.name}", flush=True)
        first_closed = None
        while not stop:
            codes = [p.poll() for p in children.values()]
            if role!="client" and pair.get("gallery") and not pair.get("transfer") and pair["commissioning"]:
                from empirical_lawhood.adapters.quake.gallery_fixture import (
                    advance as fixture_advance,
                )
                fixture_advance(db,pair)
            if role != "client" and pair.get("transfer") and not pair["commissioning"]:
                from empirical_lawhood.adapters.quake.transfer_port import advance
                if pair["transfer"].get("receipt_source"):
                    for rid,observer,raw in db.execute(
                        "SELECT rowid,role,row FROM evidence WHERE kind IN (?,?) AND rowid>? ORDER BY rowid",
                        ("public-mark-transfer-receipt-review","public-mark-receipt-cell-review",receipt_review_cursor)):
                        event=json.loads(raw)
                        print("Opportunity review",observer,event["kind"],event["cutoff"],json.dumps(event["review"]),flush=True)
                        receipt_review_cursor=rid
                if advance(db, pair):
                    break
            elif role != "client" and pair.get("gallery") and not pair["commissioning"]:
                from empirical_lawhood.api.quake_gallery_readout import advance
                if advance(db, pair):
                    break
            if role != "client" and not (pair.get("gallery") or pair.get("transfer")):
                version, = db.execute("PRAGMA data_version").fetchone()
                if version != previous_version:
                    previous_version = version
                    report = summaries(db)
                    nominate_challenge(db, report)
                    for row in report["sends"]:
                        if row["disposition"] in ("one-way-use", "joint-use-candidate"):
                            key = (row["sender"], row["send"], row["disposition"])
                            if key not in seen:
                                print("Candidate exchange", json.dumps(row, sort_keys=True), flush=True)
                                seen.add(key)
                if not reviewed and (report["counts"].get("peer-deliveries-with-free-decision", 0) >= pair["review_after_free_deliveries"]
                                     or time.monotonic()-began >= pair["review_after_seconds"]):
                    print("First review", json.dumps({k:v for k,v in report.items() if k != "sends"}), flush=True)
                    reviewed = True
            if (world.work / "server-ended.json").exists() or (role == "client" and (world.work / "capture-ended.json").exists()):
                break
            if role!="client" and (pair.get("gallery") or pair.get("transfer")) and (world.work/"client-interrupted.json").exists():
                break
            if role == "client" and any(c is not None for c in codes):
                unexpected_client = True
                break
            if all(c is not None for c in codes):
                break
            if any(c is not None for c in codes):
                first_closed = first_closed or time.monotonic()
                if any(c not in (None, 0) for c in codes) or time.monotonic()-first_closed > 60:
                    break
            time.sleep(0.75)
    finally:
        for p in children.values():
            if p.poll() is None:
                p.send_signal(signal.SIGTERM if role == "client" else signal.SIGINT)
        for p in children.values():
            try:
                p.wait(timeout=60)
            except subprocess.TimeoutExpired:
                p.kill()
                p.wait()
        for log in logs:
            log.close()
        for sig, previous in handlers.items():
            signal.signal(sig, previous)
        db.close()
    codes = {r:p.returncode for r,p in children.items()}
    if unexpected_client:
        if pair.get("gallery") or pair.get("transfer"):
            quake.atomic_projection(world.work/"client-interrupted.json",{"world":pair["world"],"exit_codes":codes})
        print(f"Native client ended during capture {codes}", file=sys.stderr)
        return 1
    if role != "client":
        if len(codes) != 2 or any(codes.values()):
            if pair.get("gallery") or pair.get("transfer"):
                quake.atomic_projection(world.work / "capture-ended.json", {"world":pair["world"],"exit_codes":codes,
                                            "reason":"observer-interruption"})
                world.finish()
            print(f"Recorder exits {codes}; original per-observer logs are in {world.work}.", file=sys.stderr)
            return 1
        quake.atomic_projection(world.work / "capture-ended.json", {"world": pair["world"], "exit_codes": codes})
        world.finish()
    return 0


def run_role(args):
    os.umask(0o077)
    pair = quake._load(args.config)
    if pair.get("schema") not in ("el.quake.public-pair.v1","el.quake.gallery-pair.v1","el.quake.transfer-pair.v1"):
        raise ValueError("unknown paired encounter")
    if args.observer:
        return child(pair, args.observer, args.role == "recover")
    world = SharedWorld(pair)
    if pair.get("transfer") and args.role!="readout":
        from empirical_lawhood.api.quake_transfer_archive import launch_binding
        if quake._load(world.work/"transfer-binding.json") != launch_binding(pair,source_checkout()):
            raise ValueError("transfer source or configuration differs from its prelaunch binding")
    elif pair.get("gallery") and args.role!="readout":
        from empirical_lawhood.adapters.quake.gallery_world import launch_binding
        if quake._load(world.work/"gallery-binding.json") != launch_binding(pair,source_checkout()):
            raise ValueError("E11 source or configuration differs from its prelaunch binding")
    if args.role == "server":
        native = verify_installation(pair["native"], public_marks=True, gallery=bool(pair.get("gallery")))
        env = None
        if pair.get("gallery"):
            from empirical_lawhood.adapters.quake import gallery_world
            db = connect(pair["database"])
            try:
                keys = gallery_world.get_plan(db, pair["world"], pair["gallery"]["commitments"])
            finally:
                db.close()
            env = {**os.environ, "EL_GALLERY_AUTHOR_LANE":str(gallery_world.schedule(keys)["side"]),
                   "EL_GALLERY_PRIVATE":pair["gallery"]["private"]}
        setup = ("set k_fb_autoadd_limit 0", "set k_fb_autoremove_at 0") if pair["commissioning"] else ()
        if pair.get("transfer"):
            env={**(env or os.environ),"EL_TRANSFER_MOTION":pair["transfer"]["motion"]}
            if pair["transfer"].get("receipt_source"):
                env["EL_RECEIPT_TIMELINE"] = pair["transfer"]["server_clocks"]
        serve(SimpleNamespace(port=pair["port"]), pair, native, world,
              after_server=world.server_ended, console_setup=setup, server_env=env)
        return 0
    if args.role == "readout":
        if (args.through_a is None) != (args.through_b is None):
            raise ValueError("select both participant cutoffs")
        cuts = None if args.through_a is None else {"A": args.through_a, "B": args.through_b}
        if pair.get("transfer"):
            from empirical_lawhood.api.quake_transfer_archive import publish, readout
            result = readout(pair, world.configs, cuts)
            if args.output:
                publish(result, args.output)
                print(args.output/"readout.json")
            else:
                print(json.dumps(result, sort_keys=True))
            return 0
        if pair.get("gallery"):
            from empirical_lawhood.api.quake_gallery_archive import publish, readout
            result=readout(pair,world.configs,cuts)
            if args.output:
                publish(result,args.output)
                print(args.output/"readout.json")
            else:
                print(json.dumps(result,sort_keys=True))
            return 0
        if cuts:
            print(json.dumps(sealed_readout(world.configs, cuts), indent=2, sort_keys=True))
            return 0
        db = connect(pair["database"])
        try:
            print(json.dumps(summaries(db, cuts), indent=2, sort_keys=True))
        finally:
            db.close()
        return 0
    with exclusive_file_lock(world.work / (("recorder" if args.role == "recover" else args.role) + ".lock"), blocking=False):
        return supervise(world, args.role, args.config)


def owned_client(pid, supervisor, work, pair):
    proc = Path("/proc") / str(pid)
    args = (proc / "cmdline").read_bytes().split(b"\0")
    native = _load(pair["native"])["files"]["ezquake"]["path"]
    if (proc / "exe").resolve() != Path(native).resolve() or b"-condebug" not in args:
        return False
    log = Path(os.fsdecode(args[args.index(b"-condebug") + 1]))
    if log.parent != work / "B" or not log.name.startswith("client-"):
        return False
    # The shell execs uv. Depending on the installed uv version the Python
    # supervisor may be uv's child or may replace it before spawning ezQuake.
    while pid > 1 and pid != supervisor:
        stat = (Path("/proc") / str(pid) / "stat").read_text()
        pid = int(stat.rsplit(")", 1)[1].split()[1])
    return pid == supervisor


def rehearse(path, disconnect_after=None):
    pair = _load(path)
    if not (pair.get("disposable") or pair["commissioning"]):
        raise ValueError("select a disposable calibration or rehearsal world")
    work = Path(pair["work"])
    if path.resolve() != work / "pair.json":
        raise ValueError("rehearsal must use the prepared launcher's configuration")
    children = {}
    logs = []
    disconnected = False
    ready_at = None
    try:
        for role in ("server", "client", "recorder"):
            log = (work / ("rehearsal-" + role + ".log")).open("xb", buffering=0)
            logs.append(log)
            children[role] = subprocess.Popen(
                [str(work / "launch"), role],
                stdout=log,
                stderr=subprocess.STDOUT,
                stdin=subprocess.DEVNULL,
                start_new_session=True,
            )
            if role == "server":
                for _ in range(100):
                    if Path(pair["demo"]).exists() or children[role].poll() is not None:
                        break
                    time.sleep(0.1)
        observers = [_load(config) for config in pair["observers"].values()]
        cursors = [
            Path(config["rolling_retention"]["staging_directory"]) / "cursor.json"
            for config in observers
        ]
        duration = observers[0]["duration_seconds"]
        until = time.monotonic() + duration + 150
        while time.monotonic() < until:
            if disconnect_after is not None and not disconnected:
                active = all(cursor.is_file() for cursor in cursors)
                if active:
                    ready_at = ready_at or time.monotonic()
                if ready_at and time.monotonic() - ready_at >= disconnect_after:
                    log = (work / "rehearsal-client.log").read_text()
                    pid = int(
                        next(
                            line.split()[3]
                            for line in log.splitlines()
                            if line.startswith("B client pid ")
                        )
                    )
                    if not owned_client(pid, children["client"].pid, work, pair):
                        raise RuntimeError("disposable B client ownership changed")
                    os.kill(pid, signal.SIGTERM)
                    disconnected = True
            if any(
                p.poll() not in (0, None) and not (disconnected and role == "client")
                for role, p in children.items()
            ):
                break
            if all(p.poll() is not None for p in children.values()):
                break
            time.sleep(0.5)
    finally:
        for role in ("recorder", "client", "server"):
            p = children.get(role)
            if p and p.poll() is None:
                if role == "server" and (work / "capture-ended.json").is_file():
                    try:
                        p.wait(60)
                        continue
                    except subprocess.TimeoutExpired:
                        pass
                p.send_signal(signal.SIGINT)
                try:
                    p.wait(60)
                except subprocess.TimeoutExpired:
                    p.kill()
                    p.wait()
        for log in logs:
            log.close()
    codes = {k: p.returncode for k, p in children.items()}
    print(work, codes, flush=True)
    if disconnect_after is not None:
        return int(
            not (
                disconnected
                and (work / "client-interrupted.json").is_file()
                and (work / "gallery-seal.json").is_file()
                and (work / "shared-demo.json").is_file()
            )
        )
    return int(any(codes.values()) or not (work / "shared-demo.json").exists())
