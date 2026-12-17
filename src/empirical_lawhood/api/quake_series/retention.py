# SPDX-License-Identifier: MPL-2.0
"""Check actual storage volumes and recover complete and partial native evidence."""

from pathlib import Path
import shutil
import subprocess
from empirical_lawhood.adapters.quake.practice_custody import (
    digest,
    read,
    copy_verified,
)
from empirical_lawhood.adapters.quake.inquiry_readout import verify
from empirical_lawhood.api.inquiry_guard import identity, persist

FLOOR = 4 * 1024**3


def volume(path):
    return subprocess.check_output(
        ["findmnt", "-nro", "UUID", "-T", str(path)], text=True
    ).strip()


def storage(profile, namespace, *, required=0):
    from empirical_lawhood.science.records.serialization import validate_stable_id

    validate_stable_id(namespace)
    if namespace in (".", "..") or "/" in namespace:
        raise ValueError("unsafe namespace")
    meta = read(profile)["value"]
    mount = Path(meta["required_mount_path"])
    base = Path(meta["external_root_locator"])
    dest = base / namespace
    if (
        not mount.is_mount()
        or not dest.is_relative_to(mount)
        or dest != dest.resolve()
        or base.stat().st_dev != mount.stat().st_dev
    ):
        raise ValueError("wrong or redirected mount")
    uid = volume(base)
    if (
        not uid
        or meta["expected_volume_identity"] not in (None, uid)
        or meta["access_mode"] != "READ_WRITE"
    ):
        raise ValueError("ineligible archive volume")
    floor = max(FLOOR, meta["minimum_free_bytes"])
    if required < 0 or shutil.disk_usage(base).free <= floor + required:
        raise OSError("archive reserve")
    return dict(
        profile=str(profile),
        digest=digest(profile),
        path=str(dest),
        uuid=uid,
        device=mount.stat().st_dev,
        floor=floor,
    )


def confirm(targets, required):
    if (
        len(targets) != 2
        or len({t["uuid"] for t in targets}) != 2
        or len({t["device"] for t in targets}) != 2
    ):
        raise ValueError("two independent devices required")
    for t in targets:
        if storage(Path(t["profile"]), Path(t["path"]).name, required=required) != t:
            raise ValueError("archive identity changed")


def streams(d, both):
    names = read(d / "manifest.json")
    need = {
        "client-ended.json",
        "server-ended.json",
        "recorded.json",
        "clocks.txt",
        "apparatus.tsv",
        "original.mvd",
        "spec.json",
        "armed.json",
    }
    if both:
        need.add("prints.tsv")
    for key in ["events", "raw-A1"] + (["raw-B1"] if both else []):
        files = sorted(
            k for k in names if k.startswith(key + ".") and k.endswith(".gz")
        )
        if not files or files != [f"{key}.{i:05}.gz" for i in range(1, len(files) + 1)]:
            raise ValueError("missing native chunks")
    if not need <= names.keys() or any(
        Path(k).name != k or (d / k).is_symlink() for k in names
    ):
        raise ValueError("incomplete original")
    return names


def original_files(root, tag):
    d = verify(root, tag)
    cfg = read(root / "allocation.json")
    paths = [d / k for k in streams(d, cfg["study"] != "continued")]
    paths.extend([d / "manifest.json", root / "worlds" / tag / "sealed.json"])
    return paths


def snapshot(root, tags):
    paths = [root / "allocation.json", root / "stage.json", root / "launch"]
    for tag in tags:
        paths.extend(original_files(root, tag))
    paths.extend(
        p
        for p in [root / "donors.json", root / "admission.json", root / "abort.json"]
        if p.exists()
    )
    return {str(p.relative_to(root)): digest(p) for p in paths}


def copy_snapshot(root, dest, manifest):
    if dest != dest.resolve() or root.resolve() == dest:
        raise ValueError("unsafe destination")
    dest.mkdir(mode=0o700, parents=True, exist_ok=True)
    for name, sha in manifest.items():
        p = dest / name
        if (
            not name
            or Path(name).is_absolute()
            or ".." in Path(name).parts
            or not p.is_relative_to(dest)
            or p != p.resolve()
            or (root / name).resolve() != root / name
        ):
            raise ValueError("unsafe snapshot member")
        if copy_verified(root / name, p) != sha:
            raise ValueError("snapshot changed during copy")
    marker = dest / ("receipt-" + identity(manifest) + ".json")
    if marker.is_symlink():
        raise ValueError("redirected receipt")
    if marker.exists():
        if read(marker) != manifest:
            raise ValueError("conflicting receipt")
    else:
        persist(marker, manifest)
    return digest(marker)


def retain(root, targets, tags):
    manifest = snapshot(root, tags)
    size = sum((root / n).stat().st_size for n in manifest)
    confirm(targets, size)
    # Donors become available after training. Keep each archive transaction
    # separate so a later donor file cannot alter an earlier world snapshot.
    token = identity(read(root / "stage.json"))
    receipts = []
    for target in targets:
        dest = Path(target["path"]) / token / identity(list(tags))
        receipt = copy_snapshot(root, dest, manifest)
        receipts.append(
            dict(path=str(dest), bytes=size, receipt=receipt, uuid=target["uuid"])
        )
    return dict(files=len(manifest), manifest=identity(manifest), copies=receipts)


def interrupted(root, info):
    if any(o["active"] for o in info["owners"].values()):
        raise ValueError("live role still owns the stage")
    cfg = read(root / "allocation.json")
    incomplete = []
    untouched = []
    for job in cfg["jobs"]:
        tag = job["tag"]
        if tag in info["closed"]:
            continue
        d = root / "worlds" / tag
        if not d.exists():
            untouched.append(tag)
            continue
        files = {
            str(p.relative_to(root)): digest(p)
            for folder in (d, root / "originals" / tag)
            for p in sorted(folder.glob("*"))
            if p.is_file() and not p.is_symlink()
        }
        incomplete.append(dict(tag=tag, files=files, disposition="interrupted"))
    # A new independent assignment may start under its own sealed order.
    # No child of a partial or unverified acquisition can resume here.
    report = dict(
        allocation=digest(root / "allocation.json"),
        closed=info["closed"],
        partial=incomplete,
        untouched=untouched,
        next_independent_boundary=bool(untouched or incomplete),
        dependent_unavailable=untouched
        if (incomplete or info["closed"]) and cfg["study"] != "continued"
        else [],
    )
    if incomplete or info["interrupted"]:
        marker = root / "recovery.json"
        if marker.is_symlink():
            raise ValueError("redirected receipt")
        if marker.exists():
            if read(marker) != report:
                raise ValueError("recovery evidence changed")
        else:
            persist(marker, report)
    return report


def check_archive(root, tag, record, targets):
    """Read the original transaction on the signed volume and check the local bytes."""
    if len(record["copies"]) != len(targets) or len(targets) != 2:
        raise ValueError("missing archive")
    token = identity(read(root / "stage.json"))
    for receipt, target in zip(record["copies"], targets, strict=True):
        folder = Path(target["path"]) / token / identity([tag])
        if (
            folder != folder.resolve()
            or str(folder) != receipt["path"]
            or target["uuid"] != receipt["uuid"]
        ):
            raise ValueError("foreign archive")
        actual = snapshot(folder, [tag])
        marker = folder / ("receipt-" + identity(actual) + ".json")
        if (
            marker.is_symlink()
            or identity(actual) != record["manifest"]
            or read(marker) != actual
            or digest(marker) != receipt["receipt"]
            or len(actual) != record["files"]
            or any(digest(root / name) != sha for name, sha in actual.items())
        ):
            raise ValueError("changed archive or assignment")
