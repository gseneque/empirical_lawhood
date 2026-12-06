# SPDX-License-Identifier: MPL-2.0
"""Prepare and verify the E16 succession encounter using its registered inputs."""

import os
import secrets
import shutil
import subprocess
import sys
from collections import Counter
from pathlib import Path

from empirical_lawhood.adapters.quake.build_inputs import (
    native_directory,
    practice_parent,
    series_directory,
    source_checkout,
)
from empirical_lawhood.adapters.quake.practice_custody import atomic, digest, read
from empirical_lawhood.adapters.quake.succession_custody import volume
from empirical_lawhood.adapters.quake.succession_design import BUDGET, LIMITS, Registry
from empirical_lawhood.adapters.quake.succession_records import (
    decoded,
    journals,
    opened,
    physics,
    verify_receipts,
)
from empirical_lawhood.api.quake_series_inputs import (
    archive_location,
    freeze_package,
    write_role_launcher,
)

PLAN = Path(
    "programmes/interactive/quake/workflows/encounter/protocols/encounter-16-inheritance-and-rediscovery.md"
)


def freeze(dest):
    project_root = source_checkout()
    series_root = series_directory(project_root, 16)
    native_root = native_directory(project_root, 16)
    dest.mkdir(parents=True, exist_ok=False)
    freeze_package(project_root, dest, PLAN, "configs/quake/native/el_practice.c", "configs/quake/native/el_x11_start.c",
                   "configs/quake/native/el16*", "tests/test_quake_succession*.py")
    previous, _ = practice_parent(project_root)
    sources = {str(p): digest(p) for p in dest.rglob("*") if p.is_file()}
    original = read(native_root / "manifest.json")
    for name, h in original["files"].items():
        p = native_root / name
        if digest(p) != h:
            raise ValueError(p)
        sources[str(p)] = h
    sources[str(native_root / "manifest.json")] = digest(native_root / "manifest.json")
    for name in ("typed-history.json", "historical-split.json"):
        source = series_root / name
        if not source.is_file():
            raise FileNotFoundError(source)
        dst = dest / "commissioning" / name
        dst.parent.mkdir(exist_ok=True)
        shutil.copy2(source, dst)
        sources[str(dst)] = digest(dst)
    atomic(
        dest / "binding.json",
        dict(
            files=sources,
            parent=digest(previous / "binding.json"),
            plan=digest(project_root / PLAN),
            git=subprocess.check_output(
                ["git", "rev-parse", "HEAD"], cwd=project_root, text=True
            ).strip(),
            python=sys.version,
        ),
    )


def configure(root, release, mode, port, usb):
    project_root = source_checkout()
    native_root = native_directory(project_root, 16)
    root.mkdir(parents=True, exist_ok=False)
    binding = release / "binding.json"
    production = mode == "production"
    mount, top = archive_location(project_root, 16) if production or usb else (None, None)
    if production and (not binding.is_file() or not mount.is_mount()):
        raise ValueError("production needs frozen inputs and mounted EL")
    cfg = dict(
        succession=True,
        prefix="e16",
        id=secrets.token_hex(4),
        native=str(native_root),
        binding=str(binding),
        release_sha256=digest(binding) if binding.exists() else "development",
        seed=str(secrets.randbits(126)),
        port=port,
        floor=2 * 1024**3,
        interval=0.92,
        limits=LIMITS.copy(),
        budget=BUDGET.copy(),
        disposable=not production,
        fixture=mode == "fixture",
        mount=str(mount) if production or usb else None,
    )
    cfg["volume_id"] = os.statvfs(mount).f_fsid if cfg["mount"] else None
    cfg["archive"] = str(
        top / "encounter-16"
        if production
        else top / "commissioning" / cfg["id"]
        if usb
        else root / "archive"
    )
    if Path(cfg["archive"]).exists():
        raise FileExistsError(cfg["archive"])
    if not production:
        cfg["limits"] = {
            k: (
                1
                if k
                in (
                    "primary_roots",
                    "primary",
                    "benchmark",
                    "stock",
                    "material",
                    "source",
                )
                and mode == "autonomous"
                else 0
            )
            for k in LIMITS
        }
        cfg["budget"] = {
            k: (8 if k in ("founders", "screen", "baseline", "diagnostic") else 4)
            for k in BUDGET
        }
        if mode == "autonomous" and binding.is_file():
            from empirical_lawhood.adapters.quake.succession_custody import pack

            original = release / "commissioning/historical-split.json"
            bin_dir = root / "historical-fixture"
            bin_dir.mkdir()
            record = pack(original, bin_dir)
            ref = dict(path=str(bin_dir / record["stored"]), sha256=record["sha256"])
            state = read(original)
            reg = Registry(root / "registry.sqlite3", cfg)
            for i, v in enumerate((1, 0, 1)):
                reg.job(
                    dict(
                        root="historical",
                        tag=f"history-split{i}",
                        kind="split",
                        ref=ref,
                        version=v,
                        duplicate=i == 2,
                        number=0,
                        actor_seed=907,
                        allocation_seed=896,
                        initial=state["initial"],
                        side=state["side"],
                    )
                )
            reg.db.close()
        if mode == "fixture":
            reg = Registry(root / "registry.sqlite3", cfg)
            reg.job(
                dict(
                    tag="fixture",
                    root="fixture",
                    kind="fixture",
                    number=0,
                    actor_seed=11,
                    allocation_seed=777,
                    side=0,
                    initial=dict(
                        active=0,
                        seed=192,
                        contacts=0,
                        threshold=4,
                        age=0,
                        pin0=0,
                        pin1=0,
                    ),
                    display="3 1\n-2 0\n0 2\n2 -2\n",
                )
            )
            reg.db.close()
    atomic(root / "config.json", cfg)
    write_role_launcher(project_root, root, release or project_root, 16)


def originals(root, binding):
    cfg = read(root / "config.json")
    if not cfg["disposable"] or cfg["release_sha256"] != binding:
        raise ValueError("rehearsal identity mismatch")
    archive = Path(cfg["archive"])
    complete = read(root / "complete.json")
    assert complete["seal"] == digest(archive / "series-seal.json")
    series = read(archive / "series-seal.json")
    assert series["config"] == digest(root / "config.json") and series[
        "registry"
    ] == digest(archive / "registry.sqlite3")
    for tag, h in series["worlds"].items():
        seal = archive / "worlds" / tag / "seal.json"
        assert digest(seal) == h and not read(seal)["interrupted"]
    return archive, series


def bind(production, fixture, autonomous):
    cfg = read(production / "config.json")
    h = cfg["release_sha256"]
    if cfg["disposable"] or (production / "ticket.json").exists():
        raise ValueError("expected unused production")
    volume(cfg)
    archive, series = originals(fixture, h)
    d = archive / "worlds/fixture"
    ev = list(journals(d))
    actual = verify_receipts(d, ev)
    rec = [
        r
        for r in ev
        if r["kind"] == "received-print"
        and (r["token"], r["packet"], r["offset"]) in actual
    ]
    intents = [
        r
        for r in ev
        if r["kind"] == "dispatch-intent"
        and r["phase"] == "route-fixture"
        and r["role"] == "B"
    ]
    pairs = Counter()
    for intent in intents:
        route = intent["route"]
        matching = [r for r in rec if r["choice"] == route["choice"]]
        echoes = [r for r in matching if r["native"]["echo"]]
        peers = [r for r in matching if not r["native"]["echo"]]
        assert (
            len(echoes) == len(peers) == 1
            and echoes[0]["letter"] == route["original"]
            and peers[0]["letter"] == route["presented"]
        )
        assert peers[0]["native"]["routed"] and peers[0]["strict"]
        pairs["intact" if route["original"] == route["presented"] else "changed"] += 1
    assert pairs["intact"] and pairs["changed"]
    late = [
        r
        for r in rec
        if r["phase"] == "late-route" and not r["native"]["echo"] and not r["strict"]
    ]
    assert late, "late receipt was not exercised"
    ticks = physics(d)
    pulse = {}
    for mode in (1, 2):
        frames = [r for r in ticks if r["mode"] == mode and r["run"]]
        probes = [r for r in frames if r["probe"] >= 0]
        assert (
            len(probes) >= 2
            and len({r["pulse"] for r in probes}) == 1
            and probes[0]["pulse"] > 0
        )
        assert len({r["active"] for r in frames}) == 1
        contacts = [r for r in frames if r["choice"] >= 0]
        assert contacts and all(not r["powered"] for r in contacts[1:])
        pulse[mode] = {
            "probes": len(probes),
            "pulse": probes[0]["pulse"],
            "contacts": len(contacts),
            "triggered": sum(r["trigger"] for r in frames),
            "travel": max(r["plate"] for r in frames),
        }
    assert pulse[1]["triggered"] == 1 and pulse[1]["travel"] >= 4
    assert not pulse[2]["triggered"] and pulse[2]["travel"] == 0
    assert any(r["reverse"] for r in ticks)
    assert any(r["mode"] == 3 and not r["reverse"] for r in ticks)
    assert len({(r["shown0"], r["shown1"]) for r in ticks if r["d00"]}) >= 3
    issued = {r["decision"]["id"]: r for r in ev if r["kind"] == "choice"}
    integrated = Counter()
    for r in ev:
        if r["kind"] != "outcome":
            continue
        c = issued[r["choice"]]
        if c["decision"]["act"] in ("x", "q"):
            continue

        dose = (130, 143, 144, 160)[c["n"] % 4]
        ms = r["receipt"].get("server_applied_ms", 0)
        assert ms <= dose
        integrated[(dose, ms)] += 1
    assert {dose for dose, ms in integrated if ms > 0} == {130, 143, 144, 160}
    auto, autoseal = originals(autonomous, h)
    counts = Counter()
    peak = 0
    projections = []
    samples = []
    for tag in autoseal["worlds"]:
        here = auto / "worlds" / tag
        result = decoded(here, "recorded.json")
        counts[result["kind"]] += 1
        peak = max(peak, result["hot_peak"])
        world = read(here / "seal.json")
        offers = sum(min(stage["eligible"].values()) for stage in result["phases"])
        samples.append([tag, offers, world["compressed"], result["hot_peak"]])
        if result["kind"] == "parent":
            assert not any(
                r["decision"]["mode"] == "commissioning"
                for r in journals(here)
                if r["kind"] == "choice"
            )
            scopes = [r for r in journals(here) if r["kind"] == "entry"]
            assert [r["person"] for r in scopes] == list("ABCDEF")
            assert all(not r["initial"]["rows"] for r in scopes)
            projections.append(world["compressed"] / offers)
        if result["kind"] == "split":
            imported = [
                r
                for r in journals(here)
                if r["kind"] == "calibration" and r["role"] == "A"
            ]
            assert len(imported) == 1 and imported[0]["initial"]["questions"]
        if result["kind"] == "stock":
            assert all(r["needle_id"] == 0 and r["pulse"] == 0 for r in physics(here))
    for k, n in dict(
        parent=1,
        split=3,
        benchmark=2,
        stock=2,
        static=2,
        playback=2,
        material=4,
        source=1,
    ).items():
        assert counts[k] >= n, (k, counts)
    history = read(Path(cfg["binding"]).parent / "commissioning/typed-history.json")
    assert history["decisions"] == history["typed"] == 9304
    ready = dict(
        passed=True,
        config=digest(production / "config.json"),
        binding=h,
        comparisons=dict(pairs),
        late_native_reads=len(late),
        single_pulse=pulse,
        integrated_ms=[[d, m, n] for (d, m), n in sorted(integrated.items())],
        typed_e15=history["typed"],
        autonomous_worlds=dict(counts),
        fixture_seal=digest(archive / "series-seal.json"),
        autonomous_seal=digest(auto / "series-seal.json"),
        staging_high_water=peak,
        available_hot=shutil.disk_usage(production).free,
        available_archive=shutil.disk_usage(cfg["mount"]).free,
        samples=samples,
        archive_bytes_per_bilateral_parent_opportunity=projections,
    )
    atomic(production / "ready.json", ready)
    print(
        "Commissioned",
        production,
        "binding",
        h,
        "native worlds",
        1 + sum(counts.values()),
    )


def read_archive(archive, *, verify=False):
    """Read the sealed registry and optionally re-hash every stored world record."""
    import hashlib

    from empirical_lawhood.adapters.quake.succession_assessment import review

    if verify:
        selection = read(archive / "series-seal.json")
        for tag, expected in selection["worlds"].items():
            directory = archive / "worlds" / tag
            seal = directory / "seal.json"
            if digest(seal) != expected:
                raise ValueError(f"World seal differs: {tag}")
            for name, record in read(seal)["files"].items():
                with opened(directory / record["stored"]) as stream:
                    if hashlib.file_digest(stream, "sha256").hexdigest() != record["sha256"]:
                        raise ValueError(f"Archived record differs: {tag}/{name}")
        for key, name in (("config", "config.json"), ("registry", "registry.sqlite3"), ("readout", "readout.json")):
            if digest(archive / name) != selection[key]:
                raise ValueError(f"Series seal differs: {name}")
    registry = Registry(archive / "registry.sqlite3", read(archive / "config.json"), read_only=True)
    try:
        return review(registry, True)
    finally:
        registry.db.close()
