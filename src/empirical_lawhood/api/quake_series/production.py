# SPDX-License-Identifier: MPL-2.0
"""One preissued independent live unit. No implied approval from successful rehearsal."""

import os
import shutil
from pathlib import Path
from empirical_lawhood.api.inquiry_guard import identity, require_signatures
from empirical_lawhood.adapters.quake.practice_custody import digest, read
from .retention import confirm, FLOOR

ROLES = ("operator", "custodian")
CHECKS = (
    "recovery",
    "isolation",
    "clock",
    "precision",
    "analysis",
    "budget",
    "roster",
    "protocol",
)
SCOPE = "el.inquiry.live.v1"


def bind(
    root,
    release,
    cal,
    rehearsal,
    study,
    seed,
    port,
    assignment,
    targets,
    checks,
    needed,
):
    from .followon import status, validate_stage

    if type(seed) is not int or not 0 <= seed < 2**60 or not 1024 <= port <= 65525:
        raise ValueError("bad schedule")
    if set(checks) != set(CHECKS) or type(needed) is not int or needed <= 0:
        raise ValueError("missing admission evidence")
    if (
        root != root.resolve()
        or not root.is_absolute()
        or root.parent.resolve() != root.parent
    ):
        raise ValueError("unbound stage")
    if shutil.disk_usage(root.parent).free <= needed + FLOOR:
        raise OSError("staging reserve")
    confirm(targets, needed)
    previous = {}
    for mode, path in (("calibration", cal), ("rehearsal", rehearsal)):
        prior = validate_stage(path)
        state = status(path)
        if (
            state["interrupted"]
            or state["next_tag"]
            or prior["mode"] != mode
            or read(path / "stage.json")["binding"] != digest(release / "binding.json")
            or prior["head"] != read(release / "binding.json")["head"]
            or prior["study"] != study
            or prior["seed"] == seed
            or prior["native_sha"] != read(release / "binding.json")["manifest"]
            or any(v["active"] for v in state["owners"].values())
        ):
            raise ValueError("unqualified or overlapping predecessor")
        previous[mode] = dict(
            root=str(path),
            summary=digest(path / "summary.json"),
            stage=digest(path / "stage.json"),
        )
    if study == "relay":
        if (
            not assignment
            or assignment.get("practice_access") != "scheduled"
            or not read(cal / "summary.json").get("model")
        ):
            raise ValueError("missing scheduled instrument calibration")
        for path in (cal, rehearsal):
            if (
                read(path / "allocation.json")
                .get("qualification", {})
                .get("practice_access")
                != "scheduled"
            ):
                raise ValueError("different calibration design")
    if study in ("relay", "exchange") and assignment and "parent" in assignment:
        trained = Path(assignment["parent"])
        state = status(trained)
        parent = validate_stage(trained)
        if (
            parent["mode"] != "admit"
            or parent["study"] != "exchange"
            or state["next_tag"]
            or state["interrupted"]
            or any(o["active"] for o in state["owners"].values())
            or read(trained / "summary.json").get("scope") != "ADMITTED_LIVE_UNIT"
            or state["archived"] != state["closed"]
            or assignment["side"] != parent["jobs"][0]["side"]
        ):
            raise ValueError("exposed history cannot train a production participant")
    if study == "continued" and not assignment:
        raise ValueError("explicit balanced E17c cell required")
    if len(set(map(str, checks.values()))) != len(checks):
        raise ValueError("distinct admission evidence is required")
    pins = {k: dict(path=str(p), sha=digest(Path(p))) for k, p in checks.items()}
    return dict(
        root=str(root),
        study=study,
        seed=seed,
        port=port,
        release=str(release),
        binding=digest(release / "binding.json"),
        previous=previous,
        assignment=assignment,
        targets=targets,
        checks=pins,
        needed=needed,
    )


def authority(document):
    path = os.environ.get("EL_INQUIRY_TRUST")
    if not path or not Path(path).is_absolute():
        raise PermissionError("independent inquiry trust configuration required")
    return require_signatures(document, read(Path(path)), ROLES, SCOPE)


def preflight(document, root, study, release, cal, port, assignment):
    signed = authority(document)
    b = bind(
        root,
        release,
        cal,
        Path(signed["previous"]["rehearsal"]["root"]),
        study,
        signed["seed"],
        port,
        assignment,
        signed["targets"],
        {k: v["path"] for k, v in signed["checks"].items()},
        signed["needed"],
    )
    if b != signed:
        raise PermissionError("changed live approval")
    return signed


def authorize(root, cfg, stage):
    from .continued import jobs_for

    path = root / "admission.json"
    if digest(path) != stage["admission"]:
        raise PermissionError("substituted approval")
    document = read(path)
    b = authority(document)
    cal = Path(b["previous"]["calibration"]["root"])
    q = cfg.get("qualification")
    preflight(document, root, cfg["study"], Path(stage["release"]), cal, cfg["port"], q)
    if (
        cfg["seed"] != b["seed"]
        or cfg["floor"] < FLOOR
        or cfg["id"] != identity(b)[:16]
        or cfg["jobs"] != jobs_for(cfg["study"], "admit", b["seed"], q)
        or (
            cfg["study"] == "continued"
            and cfg["latency"] != read(cal / "summary.json")["latencies"]
        )
    ):
        raise PermissionError("unapproved jobs")
    return b


def reader_scope(root, result):
    """Only change a classification after authenticating the actual admission."""
    cfg = read(root / "allocation.json")
    if cfg["mode"] != "admit":
        return result
    from .retention import check_archive
    from empirical_lawhood.adapters.quake.practice_custody import atomic
    from .followon import validate_stage

    validate_stage(root)
    # Readout can occur after the contact window, but requires a current permit.
    b = authorize(root, cfg, read(root / "stage.json"))
    for job in cfg["jobs"]:
        tag = job["tag"]
        record = read(root / "worlds" / tag / "archived.json")
        check_archive(root, tag, record, b["targets"])
    result = dict(
        result, scope="ADMITTED_LIVE_UNIT", production=True, admission=identity(b)
    )
    atomic(root / "summary.json", result)
    return result
