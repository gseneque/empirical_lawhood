# SPDX-License-Identifier: MPL-2.0
"""Serial, restart-safe supervision. Results are not displayed by this command."""

import fcntl
import os
import shlex
import shutil
import socket
import subprocess
import sys
import time
from pathlib import Path

from empirical_lawhood.adapters.quake.practice_custody import digest, read
from empirical_lawhood.api.quake_series import continued, followon, retention

from .design import (
    BUDGET,
    GIB,
    LABEL,
    STUDIES,
    allocation,
    files,
    identity,
    issue,
    persist,
    require,
    stage_path,
    validate,
)
from .replay import from_copy, manifest, reconstruct, restore
from .worker import budget


def ports_free(ports):
    for port in ports:
        for i in range(5):
            with socket.socket(socket.AF_INET, socket.SOCK_DGRAM) as s:
                s.bind(("0.0.0.0", port + i))


def environment(root, b):
    retention.confirm(b["targets"], BUDGET["archive"] - 4 * GIB)
    require(shutil.disk_usage(root).free >= BUDGET["local"], "staging reserve lost")
    require(files(root / "software/fixed") == b["operator"], "bad frozen coordinator")
    for study, r in b["release"].items():
        release = Path(r["path"])
        native = followon.validate(release, study)
        require(
            digest(release / "binding.json") == r["binding"]
            and all(os.access(native / name, os.X_OK) for name in ["ezquake", "mvdsv"]),
            "ineligible client or binding",
        )
    for clock in ("monotonic", "time"):
        require(
            time.get_clock_info(clock).resolution <= 0.001,
            "insufficient clock resolution",
        )
    subprocess.run(["xdpyinfo"], stdout=subprocess.DEVNULL, check=True, timeout=12)
    ports_free([u["ports"][s] for u in b["units"] for s in STUDIES])


def prepare(root, b, u, study):
    p = stage_path(root, u, study)
    cfg = allocation(b, u, study)
    r = b["release"][study]
    followon.validate(Path(r["path"]), study)
    p.mkdir(parents=True, mode=0o700, exist_ok=False)
    persist(p / "allocation.json", cfg)
    launch = p / "launch"
    env = os.pathsep.join([str(Path(r["path"]) / "src"), str(root / "software")])
    command = shlex.join([sys.executable, "-B", "-u", "-m", "fixed.worker", str(p)])
    launch.write_text(
        "#!/bin/sh\nset -eu\numask 077\nexport PYTHONPATH="
        + shlex.quote(env)
        + "\ncd "
        + shlex.quote(str(p))
        + "\nexec "
        + command
        + ' "$1"\n'
    )
    launch.chmod(0o700)
    persist(
        p / "stage.json",
        dict(
            label=LABEL,
            allocation=digest(p / "allocation.json"),
            release=r["path"],
            binding=r["binding"],
            device=p.stat().st_dev,
            calibration=r["calibration"],
            admission=None,
            launcher=digest(launch),
        ),
    )
    validate(p, b, u, study)
    return p


def path_info(root, u, study):
    return root / "receipts" / f"{u['index']:02d}-{study}.json"


def records(root, b, u, study):
    info = read(path_info(root, u, study))
    require(
        info["founder"] == u["founder"]
        and info["study"] == study
        and info["protocol"] == identity(b)
        and info["label"] == LABEL,
        "foreign receipt",
    )
    path = stage_path(root, u, study)
    if info["state"] == "blocked":
        require(
            study == "relay"
            and read(path_info(root, u, "exchange"))["state"] != "complete"
            and not path.exists(),
            "false parent failure",
        )
    else:
        validate(path, b, u, study)
        require(
            identity(manifest(path, info["closed"])) == info["manifest"],
            "altered staging",
        )
        for t in b["targets"]:
            restore(Path(t["path"]) / "series" / u["founder"] / study, info)
    return info


def acquire(root, b, u, study, spent, used, remaining):
    path = stage_path(root, u, study)
    if not path.exists():
        prepare(root, b, u, study)
    cfg = validate(path, b, u, study)
    require(
        not (path / "worlds").exists()
        and not (path / "start.json").exists()
        and not list(path.glob("*.owner")),
        "contact already recorded",
    )
    ports_free([cfg["port"]])
    budget(spent, used, remaining)
    retention.confirm(b["targets"], BUDGET["originals"] - used)
    require(shutil.disk_usage(path).free > 5 * GIB, "insufficient staging")
    start = dict(
        label=LABEL,
        protocol=identity(b),
        stage=digest(path / "stage.json"),
        spent=spent,
        used=used,
        remaining=remaining,
        wall=time.time_ns(),
        start=time.monotonic_ns(),
    )
    persist(path / "start.json", start)
    error = None
    try:
        continued.supervise(path)
    except Exception as exc:
        error = repr(exc)
    finally:
        persist(
            path / "finish.json",
            dict(
                label=LABEL,
                wall=time.time_ns(),
                elapsed=(time.monotonic_ns() - start["start"]) / 1e9,
                error=error,
            ),
        )


def archive(root, b, u, study, used):
    path = stage_path(root, u, study)
    cfg = validate(path, b, u, study)
    require((path / "start.json").exists(), "no attempted contact")
    status = followon.status(path)
    require(
        not any(z["active"] for z in status["owners"].values()), "stage still owned"
    )
    tags = status["closed"]
    if status["next_tag"] or status["interrupted"]:
        retention.interrupted(path, status)
    if not (path / "finish.json").exists():
        # Include the entire uncertain interval, even the time spent recovering.
        persist(
            path / "finish.json",
            dict(
                label=LABEL,
                wall=time.time_ns(),
                elapsed=max(
                    0, (time.time_ns() - read(path / "start.json")["wall"]) / 1e9
                ),
                error="unobserved command exit",
            ),
        )
    finish = read(path / "finish.json")
    state = "complete" if len(tags) == 6 else "interrupted"
    if (path / "fit-failure.json").exists():
        state = "failed_fit"
    m = manifest(path, tags)
    size = sum((path / n).stat().st_size for n in m)
    require(used + size <= BUDGET["originals"], "originals cap")
    retention.confirm(b["targets"], size)
    t = time.monotonic()
    hashes = []
    for target in b["targets"]:
        folder = Path(target["path"]) / "series" / u["founder"] / study
        hashes.append(retention.copy_snapshot(path, folder, m))
    require(len(set(hashes)) == 1, "receipt mismatch")
    info = dict(
        protocol=identity(b),
        label=LABEL,
        founder=u["founder"],
        study=study,
        closed=tags,
        state=state,
        bytes=size,
        manifest=identity(m),
        receipt=hashes[0],
        elapsed=finish["elapsed"],
        copy_s=time.monotonic() - t,
        slots=sum(len(j["slots"]) for j in cfg["jobs"] if j["tag"] in tags),
        error=finish["error"],
    )
    # The analysis stage consumes these original records again, only after closure.
    start = time.monotonic()
    result = reconstruct(path, path.parent / "exchange", tags)
    info["readout"] = identity(result)
    for i in range(2):
        from_copy(b, u, study, info, i)
    info["verify_s"] = time.monotonic() - start
    if state == "failed_fit":
        require(result["fit_failure"] is not None, "instrument failure not reproduced")
    persist(path_info(root, u, study), info)
    return info


def run(root, batch, *, resume=False):
    with (root / "controller.lock").open("a") as lock:
        fcntl.flock(lock, fcntl.LOCK_EX | fcntl.LOCK_NB)
        b = issue(root)
        require(batch in (1, 2), "wrong batch")
        require(not (root / "ledger/close.json").exists(), "study closed")
        retention.confirm(b["targets"], 0)
        spent = used = 0
        rows = []
        for unit in b["units"]:
            if unit["batch"] > batch:
                break
            if unit["index"] in (0, 8) and unit["batch"] == batch and not resume:
                environment(root, b)
            for s in STUDIES:
                path = stage_path(root, unit, s)
                receipt = path_info(root, unit, s)
                if receipt.exists():
                    info = records(root, b, unit, s)
                else:
                    require(
                        unit["batch"] == batch and (not path.exists() or resume),
                        "unreconciled boundary",
                    )
                    if s == "relay" and rows[-1]["state"] != "complete":
                        info = dict(
                            label=LABEL,
                            protocol=identity(b),
                            state="blocked",
                            study=s,
                            founder=unit["founder"],
                            elapsed=0,
                            bytes=0,
                            slots=0,
                            closed=[],
                        )
                        persist(receipt, info)
                    else:
                        if not (path / "start.json").exists():
                            print(
                                time.time(), "open", batch, unit["index"], s, flush=True
                            )
                            acquire(
                                root,
                                b,
                                unit,
                                s,
                                spent,
                                used,
                                4992
                                - unit["index"] * 312
                                - (176 if s == "relay" else 0),
                            )
                        info = archive(root, b, unit, s, used)
                        print(
                            time.time(),
                            "retained",
                            batch,
                            unit["index"],
                            s,
                            info["state"],
                            info["slots"],
                            info["bytes"],
                            info["elapsed"],
                            flush=True,
                        )
                        if info["state"] == "interrupted":
                            raise RuntimeError(
                                "interrupted stage needs reconciliation before further assignment"
                            )
                rows.append(info)
                spent += info["elapsed"]
                used += info["bytes"]
                require(
                    spent <= BUDGET["live"] and used <= BUDGET["originals"],
                    "no remaining budget",
                )
        marker = root / "ledger" / f"batch-{batch}.json"
        record = dict(
            label=LABEL,
            protocol=identity(b),
            batch=batch,
            receipts=identity(rows),
            spent=spent,
            used=used,
            stages=len(rows),
        )
        if marker.exists():
            require(read(marker) == record, "batch receipts changed")
        else:
            persist(marker, record)
        print(time.time(), "closed", batch, spent, used, flush=True)
