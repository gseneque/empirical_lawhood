# SPDX-License-Identifier: MPL-2.0
"""Declare the stream, sign the local roster and check logged prerequisites."""

import os
import secrets
import subprocess
import sys
import time
from pathlib import Path

from empirical_lawhood.adapters.quake.practice_custody import (
    copy_verified,
    digest,
    read,
)
from empirical_lawhood.api.quake_series import followon, retention

from .design import (
    BUDGET,
    LABEL,
    STUDIES,
    VERSION,
    files,
    identity,
    issue,
    persist,
    require,
    roster,
    sign,
    summary_stream,
    verify_roster,
)
from .operate import environment
from .replay import reconstruct


def project():
    return Path(__file__).resolve().parents[5]


def checkout():
    here = project()
    require(
        not subprocess.check_output(["git", "status", "--porcelain"], cwd=here),
        "freeze a clean checkout",
    )
    return subprocess.check_output(
        ["git", "rev-parse", "HEAD"], cwd=here, text=True
    ).strip()


def commit(root, spec):
    p = root / "ledger"
    selection = read(spec)
    require(digest(p / "protocol.md") == selection["protocol"], "protocol mismatch")
    require(
        selection["label"] == LABEL and (p / "qualified.log").stat().st_size > 0,
        "wrong authority or missing calibration",
    )
    master = secrets.token_hex(32)
    persist(p / "selection.json", selection)
    persist(
        p / "commitment.json",
        dict(
            stream_commitment=identity(master),
            selection=digest(p / "selection.json"),
            head=checkout(),
            created=time.time_ns(),
            label=LABEL,
        ),
    )
    persist(p / "stream.json", dict(key=master))


def bind(root, auth):
    p = root / "ledger"
    stamp = read(p / "commitment.json")
    sel = read(p / "selection.json")
    master = read(p / "stream.json")["key"]
    require(
        stamp["head"] == checkout()
        and stamp["selection"] == digest(p / "selection.json")
        and stamp["stream_commitment"] == identity(master),
        "changed commitment",
    )
    require(
        digest(auth / "profile.json") == sel["author"]
        and digest(p / "protocol.md") == sel["protocol"],
        "profile or protocol drift",
    )
    copy_verified(auth / "profile.json", p / "public.json")
    sources = {}
    old = set()
    for a in sel["exposures"]:
        cfg = read(Path(a))
        old.add(cfg["seed"])
        sources[a] = digest(Path(a))
    prior = set()
    releases = {}
    for study in STUDIES:
        ref = sel["qualified"][study]
        path = Path(ref["root"])
        calibration = Path(ref["calibration"])
        cfg = followon.validate_stage(path)
        release = Path(read(path / "stage.json")["release"])
        info = read(path / "stage.json")
        require(
            cfg["study"] == study
            and info["binding"] == ref["binding"]
            and digest(path / "summary.json") == ref["summary"]
            and digest(calibration / "summary.json")
            == info["calibration"]
            == ref["calibration_sha"]
            and not followon.status(path)["next_tag"],
            "missing release or calibration",
        )
        tags = [j["tag"] for j in cfg["jobs"]]
        result = reconstruct(
            path, Path(cfg.get("qualification", {}).get("parent", path)), tags
        )
        require(
            result["rows"] == read(path / "summary.json")["rows"], "qualification drift"
        )
        releases[study] = dict(
            path=str(release),
            binding=ref["binding"],
            calibration=info["calibration"],
            head=cfg["head"],
            native=cfg["native_sha"],
        )
        prior.update(result.get("seals", {}).values())
        if study == "relay":
            from empirical_lawhood.api.quake_series.relay import require_crossed

            require_crossed(cfg["qualification"], calibration)
    for a in sel["exposures"]:
        prior.update(read(Path(a)).get("qualification", {}).get("seals", {}).values())
    persist(p / "prior.json", sources)
    targets = [retention.storage(Path(a), sel["namespace"]) for a in sel["profiles"]]
    retention.confirm(targets, BUDGET["archive"] - retention.FLOOR)
    require(
        all(not Path(t["path"]).exists() for t in targets), "namespace already used"
    )
    for name in ("series", "receipts", "software"):
        (root / name).mkdir(mode=0o700)
    src = Path(__file__).resolve().parent
    for name in files(src):
        copy_verified(src / name, root / "software/fixed" / name)
    copy_verified(
        project() / "scripts/operate_fixed_relay.py",
        root / "software/operate_fixed_relay.py",
    )
    commit = checkout()
    for filename in ("pyproject.toml", "uv.lock"):
        copy_verified(project() / filename, p / filename)
    persist(
        p / "runtime.json",
        dict(
            python=sys.version,
            interpreter=digest(Path(sys.executable)),
            entry=digest(root / "software/operate_fixed_relay.py"),
            head=commit,
        ),
    )
    binding = dict(
        version=VERSION,
        label=LABEL,
        budget=BUDGET,
        operator=files(src),
        root=str(root),
        targets=targets,
        release=releases,
        inputs=files(p),
        master=master,
        stream_commitment=stamp["stream_commitment"],
        analysis=summary_stream(master),
        excluded=sorted(old),
        excluded_seals=sorted(prior),
        base_port=sel["base_port"],
        units=roster(master, old, sel["base_port"]),
    )
    verify_roster(binding)
    sign(root, auth, "issue", binding)
    require(issue(root, launched=False) == binding, "nonidentical signed roster")


def preflight(root, auth):
    b = issue(root, launched=False)
    require(
        not list((root / "series").iterdir())
        and not list((root / "receipts").iterdir()),
        "already contacted",
    )
    environment(root, b)
    for a, h in read(root / "ledger/prior.json").items():
        require(digest(Path(a)) == h, "exposure drift")
    tests = {}
    for s in STUDIES:
        release = Path(b["release"][s]["path"])
        native = followon.validate(release, s)
        probe = 'from fixed.design import issue; from fixed.worker import continued; from pathlib import Path; import sys; b=issue(Path(sys.argv[1]),launched=False); print(continued.sources()=={k:v for k,v in __import__("json").loads((Path(sys.argv[2])/"binding.json").read_bytes())["files"].items() if k.startswith("src/empirical_lawhood/") and k.endswith(".py")})'
        res = subprocess.check_output(
            [sys.executable, "-B", "-c", probe, str(root), str(release)],
            cwd=root,
            text=True,
            env=dict(
                os.environ,
                PYTHONPATH=os.pathsep.join(
                    [str(release / "src"), str(root / "software")]
                ),
            ),
        )
        require(res.strip() == "True", "wrong native role sources")
        tests[s] = dict(native=digest(native / "manifest.json"), source=True)
    for t in b["targets"]:
        base = Path(t["path"]) / "preflight"
        manifest = {
            "ledger/issue.json": digest(root / "ledger/issue.json"),
            "ledger/protocol.md": digest(root / "ledger/protocol.md"),
        }
        receipt = retention.copy_snapshot(root, base, manifest)
        require(
            retention.copy_snapshot(base, root / "probe" / t["uuid"], manifest)
            == receipt,
            "restore failed",
        )
    persist(
        root / "ledger/preflight.json",
        dict(
            label=LABEL,
            release=tests,
            binding=identity(b),
            verified=time.time_ns(),
            devices=[t["uuid"] for t in b["targets"]],
            checks=[
                "display",
                "clock",
                "ports",
                "dual restore",
                "qualified sources",
                "reserves",
            ],
        ),
    )
    sign(
        root,
        auth,
        "launch",
        dict(
            label=LABEL,
            issue=identity(b),
            checks=digest(root / "ledger/preflight.json"),
            approved=True,
        ),
    )
    issue(root)
