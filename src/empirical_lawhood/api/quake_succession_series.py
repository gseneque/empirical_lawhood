# SPDX-License-Identifier: MPL-2.0
"""Run one of the three persistent E16 terminals against the bound installation."""

import argparse
import ctypes
import fcntl
import json
import os
from pathlib import Path
import shutil
import signal
import secrets
import time

from empirical_lawhood.api.quake_practice_series import await_spec, clients, server
from empirical_lawhood.adapters.quake.practice_custody import (
    atomic,
    copy_verified,
    digest,
    read,
)
from empirical_lawhood.adapters.quake.succession_custody import seal, volume
from empirical_lawhood.adapters.quake.succession_design import Registry
from empirical_lawhood.adapters.quake.succession_live import Succession

ROLES = ("server", "client", "recorder")


def owned(root, role):
    with (root / (role + ".lock")).open("a") as f:
        try:
            fcntl.flock(f, fcntl.LOCK_EX | fcntl.LOCK_NB)
        except BlockingIOError:
            return True
        return False


def workers(root, cfg, role, instance):
    native = Path(cfg["native"])
    pid = os.getpid()
    libc = ctypes.CDLL(None, use_errno=True)

    def native_setup():
        # Linux PR_SET_PDEATHSIG, including a parent exit before prctl took effect.
        if libc.prctl(1, signal.SIGTERM, 0, 0, 0) or os.getppid() != pid:
            os._exit(125)

    next_check = 0

    def health():
        nonlocal next_check
        if time.monotonic() >= next_check:
            next_check = time.monotonic() + 1.0
            if not owned(root, "recorder"):
                raise InterruptedError("recorder stopped during native acquisition")

    last = None
    while not (root / "complete.json").exists():
        if (root / "suspended.json").exists():
            if last is not None:
                return
            time.sleep(0.2)
            continue
        path = root / "ticket.json"
        spec = read(path) if path.exists() else None
        if not spec or spec["tag"] == last:
            time.sleep(0.2)
            continue
        tag = last = spec["tag"]
        run = root / "sessions" / tag
        if (run / (role + "-finished.json")).exists() or (run / "abort.json").exists():
            continue
        admission = run / (role + "-admitted.json")
        if admission.exists():
            continue
        atomic(admission, {"instance": instance})
        if (run / "abort.json").exists():
            atomic(
                run / (role + "-finished.json"),
                {"instance": instance, "admitted": False},
            )
            continue
        arm = spec["kind"]
        installation = native
        if arm == "present19" and spec["mode"] != "gallery":
            arm = "stock18"
            installation = Path(cfg["stock_native"])
        args = [(tag, arm, spec)]
        try:
            (server if role == "server" else clients)(
                cfg, run, installation, args, health, native_setup
            )
        except BaseException as e:
            if not (run / "abort.json").exists():
                atomic(run / "abort.json", {"role": role, "error": repr(e)})
            raise
        finally:
            atomic(run / (role + "-finished.json"), {"pid": os.getpid()})


def wait_roles(root, run):
    def finished(role):
        if (run / (role + "-finished.json")).exists() or not owned(root, role):
            return True
        if (run / "abort.json").exists():
            admission = run / (role + "-admitted.json")
            current = root / (role + "-instance.json")
            return not admission.exists() or (
                current.exists() and read(current) != read(admission)
            )
        return False

    while not all(finished(r) for r in ROLES[:2]):
        time.sleep(0.15)


def await_end(root, run, d):
    deadline = time.monotonic() + 65
    while not all((d / (r + "-ended.json")).exists() for r in ROLES[:2]):
        if (
            (run / "abort.json").exists()
            or time.monotonic() > deadline
            or not all(owned(root, r) for r in ROLES[:2])
        ):
            raise RuntimeError("native roles ended before custody")
        time.sleep(0.1)


def save_db(reg, archive):
    import sqlite3

    dst = archive / "registry.next"
    with sqlite3.connect(dst) as out:
        reg.db.backup(out)
    os.replace(dst, archive / "registry.sqlite3")


def recover(root, cfg, reg, archive):
    for row in reg.rows("select * from jobs where state='active'"):
        spec = json.loads(row["spec"])
        tag = spec["tag"]
        run = root / "sessions" / tag
        run.mkdir(parents=True, exist_ok=True)
        d = run / "worlds" / tag
        cold = archive / "worlds" / tag
        if not (run / "abort.json").exists():
            atomic(
                run / "abort.json", {"reason": "interrupted before final disposition"}
            )
        wait_roles(root, run)
        cold.mkdir(parents=True, exist_ok=True)
        if not (cold / "seal.json").exists() and d.exists():
            for p in (d / "game/ktx/demos").glob("*"):
                if p.is_file():
                    p.rename(d / ("partial-" + p.name))
            seal(d, cold, True)
        # Recover a completely sealed world if only the registry commit was interrupted.
        disposition = "interrupted"
        summary = {"error": read(run / "abort.json"), "tag": tag, "endpoint": None}
        if (cold / "seal.json").exists() and not read(cold / "seal.json")[
            "interrupted"
        ]:
            from empirical_lawhood.adapters.quake.succession_custody import restore

            info = read(cold / "seal.json")["files"]["recorded.json"]
            summary = restore(
                {"path": str(cold / info["stored"]), "sha256": info["sha256"]}
            )
            from empirical_lawhood.adapters.quake.succession_readout import assess_world

            science = assess_world(cold, spec)
            atomic(cold / "science.json", science)
            native_seal = read(cold / "seal.json")
            summary.update(
                science=science,
                bytes=native_seal["bytes"],
                compressed=native_seal["compressed"],
                seal=digest(cold / "seal.json"),
            )
            disposition = "sealed"
        with reg.db:
            reg.db.execute(
                "update jobs set state=?,summary=? where tag=?",
                (disposition, json.dumps(summary), tag),
            )
        save_db(reg, archive)


def recorder(root, cfg):
    archive = Path(cfg["archive"])
    volume(cfg)
    archive.mkdir(exist_ok=True, parents=True)
    copy_verified(root / "config.json", archive / "config.json")
    if (root / "ready.json").exists():
        copy_verified(root / "ready.json", archive / "ready.json")
    reg = Registry(root / "registry.sqlite3", cfg)
    recover(root, cfg, reg, archive)
    last_review = 0
    while (spec := reg.next_job()) is not None:
        volume(cfg)
        if (
            shutil.disk_usage(root).free < cfg["floor"] + 128 * 1024**2
            or shutil.disk_usage(archive).free < 128 * 1024**2
        ):
            raise OSError("capacity reserve reached at a closed-world boundary")
        while not all(owned(root, r) for r in ROLES[:2]):
            time.sleep(0.25)
        tag = spec["tag"]
        run = root / "sessions" / tag
        with reg.transaction():
            reg.db.execute("update jobs set state='active' where tag=?", (tag,))
        run.mkdir(parents=True, exist_ok=False)
        cold = archive / "worlds" / tag
        cold.mkdir(parents=True, exist_ok=False)
        save_db(reg, archive)
        atomic(root / "ticket.json", spec)
        try:
            started = await_spec(run, tag)
            d = run / "worlds" / tag
            atomic(d / "armed.json", {"disposable": cfg["disposable"]})
            exp = Succession(cfg, spec, d, cold, reg)
            exp.role_root = root
            exp.socket_dir = Path(started["socket_dir"])
            result = exp.run16()
            atomic(d / "recorded.json", result)
            await_end(root, run, d)
            closed = seal(d, cold)
            from empirical_lawhood.adapters.quake.succession_readout import assess_world

            science = assess_world(cold, spec)
            atomic(cold / "science.json", science)
            result.update(
                science=science, bytes=closed["bytes"], compressed=closed["compressed"]
            )
            result["seal"] = digest(cold / "seal.json")
            with reg.db:
                reg.db.execute(
                    "update jobs set state='sealed',summary=? where tag=?",
                    (json.dumps(result), tag),
                )
            update_pairs(cfg, reg, spec, science)
            wait_roles(root, run)
            save_db(reg, archive)
            count = len(reg.rows("select root from draws where panel='primary'"))
            if count // 32 > last_review or spec["kind"] != "parent":
                last_review = count // 32
                from empirical_lawhood.adapters.quake.succession_assessment import review

                atomic(archive / "review.json", review(reg, final=False))
        except BaseException as e:
            atomic(run / "abort.json", {"role": "recorder", "error": repr(e)})
            raise
    from empirical_lawhood.adapters.quake.succession_assessment import review

    result = review(reg, final=True)
    atomic(archive / "readout.json", result)
    save_db(reg, archive)
    atomic(
        archive / "series-seal.json",
        {
            "binding": cfg["release_sha256"],
            "config": digest(root / "config.json"),
            "registry": digest(archive / "registry.sqlite3"),
            "readout": digest(archive / "readout.json"),
            "worlds": {
                p.parent.name: digest(p)
                for p in sorted((archive / "worlds").glob("*/seal.json"))
            },
        },
    )
    atomic(
        root / "complete.json",
        {"seal": digest(archive / "series-seal.json"), "archive": str(archive)},
    )
    print("Sealed", archive / "readout.json", flush=True)


def update_pairs(cfg, reg, spec, science):
    if spec["kind"] != "parent" or not science.get("convention"):
        return
    candidates = reg.rows(
        "select * from jobs where kind='parent' and state='sealed' order by rowid"
    )
    local = science["convention"]
    for row in candidates:
        if row["root"] == spec["root"] or reg.rows(
            "select root from claims where panel='exchange-member' and root in (?,?)",
            row["root"],
            spec["root"],
        ):
            continue
        other = json.loads(row["summary"]).get("science", {}).get("convention")
        if not other or local["code"] != other["code"][::-1]:
            continue
        if not reg.claim("exchange", spec["root"]):
            break
        from empirical_lawhood.adapters.quake.succession_custody import restore

        with reg.transaction():
            reg.db.executemany(
                "insert into claims values('exchange-member',?)",
                [(row["root"],), (spec["root"],)],
            )
            current = reg.rows("select summary from jobs where tag=?", spec["tag"])[0]
            ref = json.loads(current["summary"])["provenance"]["post-primary"]
            for arm in ("incumbent", "opposite"):
                reg.job(
                    {
                        **spec,
                        "tag": spec["root"] + "-" + arm,
                        "kind": "exchange",
                        "ref": ref,
                        "keep": "AB",
                        "initial": restore(ref)["initial"],
                        "donor_root": row["root"],
                        "donor": json.loads(row["summary"])["provenance"][
                            "post-primary"
                        ]
                        if arm == "opposite"
                        else None,
                    }
                )
        break


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("config", type=Path)
    parser.add_argument("role", choices=ROLES)
    args = parser.parse_args()
    return run_role(args.config, args.role)


def run_role(config_path, role):
    cfg = read(config_path)
    root = config_path.resolve().parent
    os.umask(0o077)
    if (root / "complete.json").exists():
        print("Already sealed", read(root / "complete.json"))
        return
    if cfg.get("fixture") and not cfg["disposable"]:
        raise ValueError("commissioning profile in production")
    if cfg["release_sha256"] != "development":
        binding = Path(cfg["binding"])
        if digest(binding) != cfg["release_sha256"]:
            raise ValueError("release binding changed")
        if not cfg["disposable"]:
            ready = read(root / "ready.json")
            if (
                ready["config"] != digest(config_path)
                or ready["binding"] != digest(binding)
                or not ready["passed"]
            ):
                raise ValueError("production commissioning differs")
        for file, expected in read(binding)["files"].items():
            if digest(Path(file)) != expected:
                raise ValueError(f"changed frozen input {file}")
    elif not cfg["disposable"]:
        raise ValueError("unfrozen production profile")
    lock = (root / (role + ".lock")).open("a")
    fcntl.flock(lock, fcntl.LOCK_EX | fcntl.LOCK_NB)
    instance = secrets.token_hex(12)
    atomic(root / (role + "-instance.json"), {"instance": instance})

    def interrupted(*_):
        raise KeyboardInterrupt

    signal.signal(signal.SIGTERM, interrupted)
    try:
        if role == "recorder":
            if (root / "suspended.json").exists():
                (root / "suspended.json").rename(
                    root / f"suspension-{time.time_ns()}.json"
                )
            recorder(root, cfg)
        else:
            # Same three commands can be launched in any order after a suspension.
            while (root / "suspended.json").exists() and not owned(root, "recorder"):
                time.sleep(0.2)
            workers(root, cfg, role, instance)
    except BaseException as exc:
        print(f"{role} suspended: {exc!r}", flush=True)
        if role == "recorder":
            atomic(root / "suspended.json", {"reason": repr(exc), "role": role})
        raise


if __name__ == "__main__":
    main()
