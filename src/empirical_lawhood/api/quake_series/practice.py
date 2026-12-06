# SPDX-License-Identifier: MPL-2.0
"""Prepare and verify the E15 practice encounter using its registered inputs."""

import os
import secrets
import subprocess
import sys
from pathlib import Path

from empirical_lawhood.adapters.quake.build_inputs import (
    native_directory,
    source_checkout,
)
from empirical_lawhood.adapters.quake.practice_custody import atomic, digest, read
from empirical_lawhood.adapters.quake.practice_readout import (
    events,
    native_rows,
    series,
)
from empirical_lawhood.adapters.quake.practice_world import schedule
from empirical_lawhood.api.quake_series_inputs import (
    archive_location,
    freeze_package,
    write_role_launcher,
)

PLAN = Path("programmes/interactive/quake/workflows/encounter/protocols/encounter-15-experimental-inheritance.md")


def freeze(dest):
    project_root = source_checkout()
    native_root = native_directory(project_root, 15)
    dest.mkdir(parents=True, exist_ok=False)
    freeze_package(project_root, dest, PLAN, "configs/quake/native/el_practice.c", "configs/quake/native/el_x11_start.c",
                   "tests/test_quake_experimental_inheritance.py")
    native = read(native_root / "manifest.json")
    files = {str(p): digest(p) for p in dest.rglob("*") if p.is_file()}
    for rel, h in native["files"].items():
        path = native_root / rel
        if digest(path) != h:
            raise ValueError(f"native binding differs at {path}")
        files[str(path)] = h
    files[str(native_root / "manifest.json")] = digest(native_root / "manifest.json")
    atomic(
        dest / "binding.json",
        {
            "schema": "el.quake.practice-release.v1",
            "files": files,
            "revision": subprocess.check_output(
                ["git", "-C", project_root, "rev-parse", "HEAD"], text=True
            ).strip(),
            "python": sys.version,
            "versioned_content": "Selected committed EL package, encounter inputs and authenticated native installation",
        },
    )


def configure(
    folder,
    release,
    *,
    disposable=False,
    fixture=False,
    seconds=None,
    port=29075,
    seed=None,
    usb_rehearsal=False,
):
    project_root = source_checkout()
    native_root = native_directory(project_root, 15)
    mount, archive_root = archive_location(project_root, 15) if not disposable or usb_rehearsal else (None, None)
    root = folder.resolve()
    root.mkdir(mode=0o700, parents=True, exist_ok=False)
    if not disposable and (fixture or seconds is not None):
        raise ValueError("production cannot use the rehearsal overrides")
    binding = release / "binding.json"
    seed = secrets.randbits(126) if seed is None else seed
    cfg = {
        "schema": "el.quake.experimental-inheritance.v1",
        "id": secrets.token_hex(5),
        "port": port,
        "native": str(native_root),
        "binding": str(binding),
        "release_sha256": digest(binding),
        "disposable": disposable,
        "fixture": fixture,
        "floor": 2 * 1024**3,
        "schedule": schedule(seed, 1 if disposable else 6),
        "seed": str(seed),
        "archive": str(root / "archive" if disposable else archive_root / "encounter-15"),
        "mount": None if disposable else str(mount),
        "volume_id": None if disposable else os.statvfs(mount).f_fsid,
        "interval": 0.92,
        "test_seconds": seconds,
    }
    if usb_rehearsal:
        if not disposable or not os.path.ismount(mount):
            raise ValueError(
                "USB rehearsal requires a disposable identity on mounted EL"
            )
        cfg.update(
            archive=str(archive_root / "commissioning" / cfg["id"]),
            mount=str(mount),
            volume_id=os.statvfs(mount).f_fsid,
        )
    if disposable and fixture:
        cfg["schedule"][0]["challenge"] = "physical"
    if not disposable and Path(cfg["archive"]).exists():
        raise FileExistsError("production archive identity exists")
    atomic(root / "config.json", cfg)
    write_role_launcher(project_root, root, release or project_root, 15)
    return root


def verify(root, fixture):
    cfg = read(root / "config.json")
    if not cfg["disposable"] or cfg["fixture"] != fixture:
        raise ValueError("incorrect commissioning profile")
    archive = Path(cfg["archive"])
    data = series(archive)["worlds"]
    if set(data) != {
        "L01-parent",
        "L01-communication",
        "L01-preserved",
        "L01-shuffled",
    }:
        raise ValueError("incomplete family of native rehearsals")
    parent = data["L01-parent"]
    counts = {k: sum(s["covered"][k] for s in parent["stages"]) for k in "AB"}
    raw = parent["raw"]
    if (
        len(parent["stages"]) != 5
        or min(counts.values()) < 10
        or len(raw) < 6
        or any(r["count"] < 20 for r in raw.values())
    ):
        raise ValueError("incomplete ordinary histories or succession")
    if not all(r["rows"] == 0 for r in parent["fresh_entries"] if not r["imported"]):
        raise ValueError("fresh participant inherited memory")
    if not all(
        data["L01-" + a]["material"]["restored"] for a in ("preserved", "shuffled")
    ):
        raise ValueError("material reconstruction differs")
    tape = data["L01-communication"]["reply_control"]
    if (
        not tape["ordered_bytes_equal"]
        or tape["within_250ms"] != tape["scheduled"]
        or tape["scheduled"] < 1
    ):
        raise ValueError(f"unverified public control {tape}")
    d = archive / "worlds/L01-parent"
    rows = native_rows(d)
    probes = {r["probe"] for r in rows if r["probe"] >= 0}
    choices = {r["choice"] for r in rows if r["choice"] >= 0}
    carries = 0
    for j, r in enumerate(rows):
        if r["trigger"] and r["aground"]:
            carries += any(
                s["aground"] and min(s["plate"] - r["plate"], s["az"] - r["az"]) >= 4
                for s in rows[j + 1 : j + 30]
            )
    if fixture and (
        probes != {0, 1}
        or choices != {0, 1}
        or not carries
        or not any(r["reverse"] for r in rows)
        or not data["L01-shuffled"]["material"]["changed"]
    ):
        raise ValueError(
            "physical carriage, intervention or different markers unavailable in fixture"
        )
    decisions = [r for r in events(d) if r["kind"] == "choice"]
    if not fixture and (
        any(r["decision"]["mode"] == "commissioning" for r in decisions)
        or len({r["decision"]["mode"] for r in decisions}) < 3
    ):
        raise ValueError("autonomous route did not exercise its free selector")
    # Recover the actual local receipt census; the live gate also stops if
    # the remote meter is seen in A or its own observer never receives it.
    return {
        "profile": "operator" if fixture else "autonomous",
        "root": str(root),
        "binding": cfg["release_sha256"],
        "series_seal_sha256": digest(archive / "series-seal.json"),
        "verified_native_sessions": len(data),
        "founder_lineages": 1,
        "covered_parent_contacts": counts,
        "parent_inhabitants": len(raw),
        "native_probe_signs": sorted(probes),
        "native_choice_signs": sorted(choices),
        "grounded_carriages": carries,
        "native_reply_control": tape,
        "both_material_reconstructions_verified": True,
        "changed_material_in_shuffle": data["L01-shuffled"]["material"]["changed"],
        "autonomous_modes": sorted({r["decision"]["mode"] for r in decisions}),
    }


def bind(root, fixture, autonomous):
    cfg = read(root / "config.json")
    if (
        cfg["disposable"]
        or len(cfg["schedule"]) != 6
        or (root / "server.started").exists()
    ):
        raise ValueError("not an unused six-lineage production installation")
    checks = [verify(fixture, True), verify(autonomous, False)]
    if any(v["binding"] != cfg["release_sha256"] for v in checks):
        raise ValueError("commissioning source differs from production")
    proof = {
        "passed": True,
        "config": digest(root / "config.json"),
        "release": cfg["release_sha256"],
        "checks": checks,
    }
    atomic(root / "ready.json", proof)
    return proof
