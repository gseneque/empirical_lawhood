# SPDX-License-Identifier: MPL-2.0
from pathlib import Path
from cryptography.hazmat.primitives.asymmetric.ed25519 import Ed25519PrivateKey
import pytest
from empirical_lawhood.api.inquiry_guard import canonical, require_signatures, persist
from empirical_lawhood.api.quake_series.production import ROLES, SCOPE
from empirical_lawhood.api.quake_series import retention as store
from empirical_lawhood.api.quake_series.continued import jobs_for


def test_approval_scope():
    keys = {k: Ed25519PrivateKey.generate() for k in ROLES}
    public = {k: v.public_key().public_bytes_raw().hex() for k, v in keys.items()}
    permit = dict(scope=SCOPE, binding=dict(study="exchange"), start=1, until=9)
    doc = dict(
        permit=permit,
        signatures={k: v.sign(canonical(permit)).hex() for k, v in keys.items()},
    )
    assert require_signatures(doc, public, ROLES, SCOPE, now=2) == permit["binding"]
    for now in (0, 9):
        with pytest.raises(PermissionError):
            require_signatures(doc, public, ROLES, SCOPE, now=now)
    for wrong in ({}, dict(public, operator=public["custodian"])):
        with pytest.raises(PermissionError):
            require_signatures(doc, wrong, ROLES, SCOPE, now=2)
    permit["binding"]["study"] = "continued"
    with pytest.raises(PermissionError):
        require_signatures(doc, public, ROLES, SCOPE, now=2)


def test_reconcile_disconnect_and_stale_owner(tmp_path):
    cfg = dict(study="exchange", jobs=[dict(tag=t) for t in ("learn", "verify")])
    persist(tmp_path / "allocation.json", cfg)
    d = tmp_path / "worlds/learn"
    d.mkdir(parents=True)
    (d / "clock").write_bytes(b"partial")
    info = dict(closed=[], owners=dict(server=dict(active=True)), interrupted=True)
    with pytest.raises(ValueError):
        store.interrupted(tmp_path, info)
    info["owners"]["server"]["active"] = False
    first = store.interrupted(tmp_path, info)
    assert first["dependent_unavailable"] == ["verify"] and len(first["partial"]) == 1
    assert store.interrupted(tmp_path, info) == first
    (d / "clock").write_bytes(b"changed")
    with pytest.raises(ValueError):
        store.interrupted(tmp_path, info)


def test_mount_floor_and_drift(tmp_path, monkeypatch):
    meta = dict(
        required_mount_path=str(tmp_path),
        external_root_locator=str(tmp_path),
        expected_volume_identity="a",
        access_mode="READ_WRITE",
        minimum_free_bytes=1,
    )
    path = tmp_path / "profile"
    persist(path, {"value": meta})
    monkeypatch.setattr(Path, "is_mount", lambda p: True)
    monkeypatch.setattr(store, "volume", lambda p: "a")
    with pytest.raises(OSError):
        store.storage(path, "demo", required=2**62)
    monkeypatch.setattr(store, "volume", lambda p: "b")
    with pytest.raises(ValueError):
        store.storage(path, "demo")


def test_partial_seal_and_lost_copy(tmp_path):
    source = tmp_path / "raw"
    source.mkdir()
    (source / "file").write_bytes(b"ok")
    manifest = {"file": store.digest(source / "file")}
    dest = tmp_path / "cold"
    dest.mkdir()
    (dest / "file.older.partial").write_bytes(b"unfinished")
    receipt = store.copy_snapshot(source, dest, manifest)
    assert store.copy_snapshot(source, dest, manifest) == receipt
    (dest / "file").write_bytes(b"bad")
    with pytest.raises(ValueError):
        store.copy_snapshot(source, dest, manifest)
    with pytest.raises(ValueError):
        store.copy_snapshot(source, dest, {"../other": "unbound"})


def test_deterministic_held_redraw():
    jobs = jobs_for("exchange", "admit", 32, None)
    held = [s for job in jobs for s in job["slots"] if s["phase"] == "held"]
    assert len(held) == 128 and sum(s["b"] != s["z"] for s in held) == 64


def test_world_archive_transactions_are_isolated(monkeypatch, tmp_path):
    source = tmp_path / "source"
    source.mkdir()
    for k in ("one", "two", "allocation.json", "launch"):
        (source / k).write_text(k)
    persist(source / "stage.json", {"head": "test"})
    monkeypatch.setattr(store, "original_files", lambda root, tag: [root / tag])
    monkeypatch.setattr(store, "confirm", lambda targets, size: None)
    targets = [dict(path=str(tmp_path / f"volume{i}"), uuid=str(i)) for i in range(2)]
    first = store.retain(source, targets, ["one"])
    persist(source / "donors.json", ["late"])
    later = store.retain(source, targets, ["two"])
    store.check_archive(source, "one", first, targets)
    store.check_archive(source, "two", later, targets)
    with pytest.raises(ValueError):
        store.check_archive(source, "one", later, targets)
    with pytest.raises(ValueError):
        store.check_archive(source, "one", first, targets[::-1])
    (Path(first["copies"][1]["path"]) / "one").write_text("changed")
    with pytest.raises(ValueError):
        store.check_archive(source, "one", first, targets)
    (source / "two").write_text("changed")
    with pytest.raises(ValueError):
        store.check_archive(source, "two", later, targets)


def test_source_revision_and_frozen_bytes(monkeypatch, tmp_path):
    from empirical_lawhood.api.quake_series.continued import launch
    from empirical_lawhood.adapters.quake.practice_custody import read

    p = tmp_path / "release"
    native = tmp_path / "native"
    p.mkdir()
    native.mkdir()
    source = Path("configs/quake/native/el_continued.c")
    persist(
        native / "manifest.json",
        dict(study="continued", instrument=store.digest(source), files={}),
    )
    files = {"src/empirical_lawhood/foo.py": "abc"}
    persist(
        p / "binding.json",
        dict(
            study="continued",
            head="base",
            manifest=store.digest(native / "manifest.json"),
            files=files,
        ),
    )
    launch(
        "continued",
        "calibration",
        tmp_path / "run",
        native,
        25888,
        prepare_only=True,
        release=p,
    )
    cfg = read(tmp_path / "run" / "allocation.json")
    assert cfg["head"] == "base" and cfg["source"] == files
