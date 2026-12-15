# SPDX-License-Identifier: MPL-2.0
"""Researcher commands for preparing native Quake installations and encounter series."""
import argparse
import json
import os
from pathlib import Path

from empirical_lawhood.adapters.quake.build_inputs import (
    native_directory,
    series_directory,
    source_checkout,
)
from empirical_lawhood.api.experiment_names import name_for_selection


ENCOUNTERS = {"practice": 15, "succession": 16, "timing": 17, "stock": 18, "present": 19, "continued": 20, "exchange": 21, "relay": 22, "expiry": 23}


def paths(parser, *names, options=False):
    for name in names:
        if options:
            parser.add_argument("--" + name, type=Path, required=True)
        else:
            parser.add_argument(name, type=Path)


def add_commands(sub):
    native = sub.add_parser("native", help="Prepare, install or rebuild the native apparatus")
    native.set_defaults(operator=run_native)
    ops = native.add_subparsers(dest="action", required=True)
    paths(ops.add_parser("prepare"), "checkouts", "manifest", options=True)
    install = ops.add_parser("install")
    paths(install, "directory", "id1", options=True)
    install.add_argument("--workers", type=int, default=4)
    paths(ops.add_parser("public-client"), "base", "destination")
    paths(ops.add_parser("gallery"), "base", "destination", "tools")
    paths(ops.add_parser("transfer-client"), "dm6", "gallery", "destination")
    paths(ops.add_parser("receipt-clocks"), "original", "destination")
    replay = ops.add_parser("replay")
    paths(replay, "installation", "destination", "scratch", options=True)
    replay.add_argument("--capture", action="store_true", help="Include offline camera and frame trace")

    pair = sub.add_parser("pair", help="Configure, rehearse or run a paired encounter")
    pair.set_defaults(operator=run_pair)
    ops = pair.add_subparsers(dest="action", required=True)
    conf = ops.add_parser("configure")
    paths(conf, "work", "native", "storage", "staging", options=True)
    conf.add_argument("--port", type=int, required=True)
    conf.add_argument("--seconds", type=int, default=86400)
    conf.add_argument("--block-seconds", type=int, default=300)
    conf.add_argument("--calibration", type=Path)
    for flag in ("rehearsal", "gallery", "transfer", "reidentification", "receipt-source"):
        conf.add_argument("--" + flag, action="store_true")
    conf.add_argument("--workload-original", type=Path, help="Sealed E13 inputs for disposable E14 commissioning")
    conf.add_argument("--fixture-stall", type=float, default=0)
    conf.add_argument("--fixture-queue", type=int, default=0)
    run = ops.add_parser("run")
    paths(run, "config", options=True)
    run.add_argument("role", choices=("server", "client", "recorder", "recover", "readout"))
    run.add_argument("--observer", choices=("A", "B"), help=argparse.SUPPRESS)
    run.add_argument("--through-a", type=int)
    run.add_argument("--through-b", type=int)
    run.add_argument("--output", type=Path)
    rehearse = ops.add_parser("rehearse")
    paths(rehearse, "config")
    rehearse.add_argument("--disconnect-after", type=float)

    rolling = sub.add_parser("rolling-role", help="Run or inspect a rolling encounter role")
    rolling.set_defaults(operator=rolling_role)
    paths(rolling, "config", options=True)
    rolling.add_argument("--port", type=int, required=True)
    rolling.add_argument("role", choices=("server", "client", "recorder", "recover", "commission", "finalize", "archive-status"))

    series = sub.add_parser("series", help="Build, prepare and verify ordinary encounter studies")
    series.set_defaults(operator=run_series)
    studies = series.add_subparsers(dest="study", required=True)
    for name, number in ENCOUNTERS.items():
        experiment = name_for_selection("scripts/operate_quake.py series", name)
        command = studies.add_parser(experiment.experiment_id, aliases=(name,), help=f"{experiment.title} (E{number})")
        command.set_defaults(study=name)
        ops = command.add_subparsers(dest="action", required=True)
        build = ops.add_parser("build", help="Build this encounter's native apparatus")
        if name in ("continued","exchange","relay","expiry"):
            paths(build,"parent","ktx","destination",options=True)
            prepare=ops.add_parser("prepare")
            prepare.add_argument("mode",choices=("freeze","calibration","rehearsal","admit"))
            paths(prepare,"directory")
            prepare.add_argument("--port",type=int,default=29400+number)
            for option in ("native","release","cal","auto","assignment"):
                prepare.add_argument("--"+option,type=Path)
            for action in ("run","status","recover","verify","export"):
                cmd=ops.add_parser(action)
                paths(cmd,"directory")
                if action=="export":
                    cmd.add_argument("--output-directory",type=Path,required=True)
            continue
        if name == "practice":
            paths(build, "directory")
        elif name == "stock":
            build.add_argument("--reuse-client", type=Path)
        prep = ops.add_parser("prepare", help="Prepare the release or a bound encounter directory")
        if name == "practice":
            paths(prep, "release", "folder")
            for flag in ("freeze", "fixture", "disposable", "usb-rehearsal"):
                prep.add_argument("--" + flag, action="store_true")
            prep.add_argument("--seconds", type=float)
        else:
            modes = {"succession": ("freeze", "fixture", "autonomous", "production"),
                     "timing": ("freeze", "calibration", "rehearsal", "production", "run"),
                     "stock": ("media", "freeze", "rehearsal", "run", "reedit", "production"),
                     "present": ("freeze", "calibration", "rehearsal", "admit", "run")}
            prep.add_argument("mode", choices=modes[name])
            paths(prep, "directory")
            prep.add_argument("--release", type=Path)
            if name == "succession":
                prep.add_argument("--usb", action="store_true")
            if name == "stock":
                for param in ("trials", "edit", "tools"):
                    prep.add_argument("--" + param, type=Path)
            if name == "present":
                for param in ("cal", "auto"):
                    prep.add_argument("--" + param, type=Path)
        prep.add_argument("--port", type=int, default={
            "practice": 29075, "succession": 29116, "timing": 29117, "stock": 29218, "present": 29319}[name])
        if name in ("practice", "succession"):
            paths(ops.add_parser("verify"), "production", "fixture", "autonomous")
            reader = ops.add_parser("read", help="Read the series archive")
            paths(reader, "archive")
            if name == "practice":
                reader.add_argument("--output", type=Path)
                paths(ops.add_parser("assess"), "archive", "output")
            else:
                reader.add_argument("--verify", action="store_true")
                paths(ops.add_parser("history"), "output")
                finish = ops.add_parser("finish")
                paths(finish, "root")
                finish.add_argument("--attach", action="store_true")
        elif name == "timing":
            check = ops.add_parser("verify")
            paths(check, "release", "calibration", "rehearsal", "production")
            check.add_argument("--port", type=int, default=29217)
        elif name == "stock":
            paths(ops.add_parser("verify"), "archive")


def rolling_role(args):
    from empirical_lawhood.api.quake_series.rolling import run_role
    return run_role(args)


def run_native(a):
    from empirical_lawhood.adapters.quake import (
        client_install,
        gallery_install,
        native_install,
        replay_build,
    )

    if a.action == "prepare":
        result = native_install.patch(a.checkouts.resolve())
        a.manifest.parent.mkdir(parents=True, exist_ok=True)
        a.manifest.write_text(json.dumps(result, indent=2, sort_keys=True) + "\n")
        print(a.manifest)
    elif a.action == "install":
        print(native_install.install(a.directory, a.id1, a.workers))
    elif a.action == "public-client":
        native_install.install_public_client(a.base.resolve(), a.destination.resolve())
    elif a.action == "gallery":
        os.umask(0o077)
        print(gallery_install.install(a.base.resolve(), a.destination.resolve(), a.tools.resolve()))
    elif a.action == "transfer-client":
        client_install.install_transfer(a.dm6, a.gallery, a.destination.resolve())
    elif a.action == "receipt-clocks":
        client_install.install_clocks(a.original, a.destination.resolve())
    else:
        print(json.dumps(replay_build.build(a.installation, a.destination, a.scratch, capture=a.capture), indent=2))
    return 0


def run_pair(a):
    from empirical_lawhood.api.quake_series import paired

    os.umask(0o077)
    if a.action == "run":
        return paired.run_role(a)
    if a.action == "rehearse":
        return paired.rehearse(a.config, a.disconnect_after)
    print(paired.prepare(a.work, a.native, a.storage, a.staging, a.seconds, a.port,
                         calibration=a.calibration, block_seconds=a.block_seconds, rehearsal=a.rehearsal,
                         gallery=a.gallery, transfer=a.transfer, reidentification=a.reidentification,
                         receipt_source=a.receipt_source, workload_original=a.workload_original,
                         fixture_stall=a.fixture_stall, fixture_queue=a.fixture_queue))
    return 0


def build_series(a):
    from empirical_lawhood.adapters.quake import inheritance_build, observer_build

    if a.study == "practice":
        inheritance_build.build_practice(a.directory.resolve())
    elif a.study == "succession":
        inheritance_build.build_succession(native_directory(source_checkout(), 16))
    elif a.study == "stock":
        observer_build.build_stock(a.reuse_client)
    elif a.study == "timing":
        observer_build.build_timing()
    else:
        observer_build.build_present()


def practice_operation(a):
    from empirical_lawhood.adapters.quake import practice_readout
    from empirical_lawhood.api.quake_series import practice

    if a.action == "prepare":
        os.umask(0o077)
        release = a.release.resolve()
        if a.freeze:
            practice.freeze(release)
        print(practice.configure(a.folder, release, disposable=a.disposable, fixture=a.fixture,
                                 seconds=a.seconds, port=a.port, usb_rehearsal=a.usb_rehearsal))
    elif a.action == "verify":
        print(practice.bind(a.production, a.fixture, a.autonomous))
    else:
        result = practice_readout.assess(a.archive) if a.action == "assess" else practice_readout.series(a.archive)
        if a.output:
            with a.output.open("x") as stream:
                json.dump(result, stream, indent=2)
        else:
            print(json.dumps(result, indent=2))


def succession_operation(a):
    from empirical_lawhood.api.quake_series import (
        succession,
        succession_closeout,
        succession_history,
    )
    from empirical_lawhood.api.quake_series_inputs import archive_location

    if a.action == "prepare":
        if a.mode == "freeze":
            succession.freeze(a.directory.resolve())
        else:
            release = a.release or series_directory(source_checkout(), 16) / "release"
            succession.configure(a.directory.resolve(), release.resolve(), a.mode, a.port, a.usb)
    elif a.action == "verify":
        succession.bind(a.production, a.fixture, a.autonomous)
    elif a.action == "read":
        print(json.dumps(succession.read_archive(a.archive, verify=a.verify), indent=2))
    elif a.action == "history":
        _, folder = archive_location(source_checkout(), 15, for_write=False)
        succession_history.check(folder / "encounter-15", a.output)
    else:
        (succession_closeout.attach if a.attach else succession_closeout.finish)(a.root.resolve())


def observer_operation(a):
    from empirical_lawhood.api.quake_series import (
        present,
        stock,
        stock_verification,
        timing,
    )

    if a.study == "stock" and a.action == "verify":
        print(json.dumps(stock_verification.verify(a.archive.resolve()), indent=2))
        return
    if a.study == "stock" and a.mode == "media":
        stock.media(a.directory, a.tools)
        return
    base = series_directory(source_checkout(), ENCOUNTERS[a.study])
    if a.action == "verify":
        timing.prepare(base / a.release, base / a.calibration, base / a.rehearsal, base / a.production, a.port)
        return
    root = base / a.directory
    release = base / a.release if a.release else None
    study = {"timing": timing, "stock": stock, "present": present}[a.study]
    if a.mode == "freeze":
        study.freeze(root)
    elif a.mode == "run":
        timing.commissioning(root)
    elif a.study == "stock" and a.mode in ("reedit", "production"):
        if not a.release or not a.trials:
            raise ValueError("Select --release and --trials for the stock comparison.")
        if a.mode == "reedit":
            stock.reedit(root, release, base / a.trials)
        else:
            stock.admit(release, base / a.trials, root, a.port, base / a.edit if a.edit else None)
    elif a.study == "present" and a.mode == "admit":
        if not all((a.release, a.cal, a.auto)):
            raise ValueError("Select --release, --cal and --auto for present admission.")
        present.admit(root, release, base / a.cal, base / a.auto, a.port)
    else:
        study.configure(root, a.mode, a.port, release)


def run_series(a):
    if a.study in ("continued","exchange","relay","expiry"):
        from .followon import operate
        return operate(a)
    if a.action == "build":
        build_series(a)
    elif a.study == "practice":
        practice_operation(a)
    elif a.study == "succession":
        succession_operation(a)
    else:
        observer_operation(a)
    return 0
