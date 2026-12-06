# SPDX-License-Identifier: MPL-2.0
"""Close, audit and restore Quake archives without issuing any native input."""

from contextlib import contextmanager
from hashlib import sha256
import os
import tempfile
import json
from pathlib import Path
import shutil

from empirical_lawhood.science.records.serialization import validate_relative_locator
from empirical_lawhood.storage.file_locks import exclusive_file_lock

from . import rolling_blocks as blocks


def series(store):
    store.catalogue()
    end, identity = 0, None
    for part in store.parts:
        receipt = json.loads(part.receipt.read_bytes())
        cut = receipt["cut"]
        if (
            cut["scope"] != store.relative_root
            or cut["start"] != end
            or (identity and cut["identity"] != identity)
        ):
            raise ValueError("discontinuous Quake server demo slices")
        identity, end = cut["identity"], cut["end"]
        yield part, receipt


def finalize_demo(store, *, retain_native=False):
    """Run after server exit. Keep the raw demo until the complete independent restore agrees."""
    record = store.path("demo-closure.json", write=True)
    with (
        exclusive_file_lock(store.work / "server.lock", blocking=False),
        store.owner_lock(),
    ):
        if not store.exists("manifest.json"):
            raise ValueError("no encounter was recorded")
        if record.exists():
            final = json.loads(record.read_bytes())
            if not store.demo.exists() or (retain_native and blocks.file_hash(store.demo) == final["sha256"]):
                return final
        store.check_jobs()
        for job in list(store.jobs.values()):
            job.result()
        store.check_jobs()
        size = store.demo.stat().st_size
        if not size:
            raise ValueError("native demo is empty")
        end = 0 if not store.parts else store.cut(store.parts[-1])["end"]
        while end < size:
            store.new_hot()
            part = store.active
            store.rotate()
            store.jobs[part].result()
            store.check_jobs()
            end = store.cut(part)["end"]
        check = sha256()
        for part, receipt in series(store):
            check.update(blocks.demo_only(part.packed, receipt))
        observed = blocks.file_hash(store.demo)
        if store.demo.stat().st_size != end or check.hexdigest() != observed:
            raise ValueError("full native Quake replay differs; raw demo retained")
        companion = store.demo.with_suffix(".txt")
        final = {
            "schema": "el.quake.demo-closure.v1",
            "demo": store.demo.name,
            "bytes": size,
            "sha256": observed,
            "blocks": len(store.parts),
            "companion_sha256": blocks.file_hash(companion)
            if companion.is_file()
            else None,
        }
        if companion.is_file():
            blocks.immutable(
                store.path("demo-companion.txt", write=True), companion.read_bytes()
            )
        blocks.immutable(record, blocks.document(final))
        if not retain_native:
            store.demo.unlink()
        blocks.sync_directory(store.demo.parent)
        return final


def publication_files(row, scope, original_artifacts):
    name, raw, side, mark = row
    path = Path(scope) / name
    link = json.loads(side)["value"]["commit_marker_relative_path"]
    validate_relative_locator(link)
    marker = Path(link)
    if not marker.is_relative_to(Path(scope) / ".publication-batches"):
        raise ValueError("Quake marker outside original scope")
    pair_token = blocks.digest(
        (path.name + "\0" + path.name + ".manifest.json").encode()
    )[:24]
    marker_token = blocks.digest(str(original_artifacts / marker).encode())[:24]
    return (
        (str(path), raw),
        (str(path) + ".manifest.json", side),
        (str(marker), mark),
        (str(path.parent / (".artifact-pair." + pair_token + ".lock")), b""),
        (str(marker.parent / (".publication-batch." + marker_token + ".lock")), b""),
    )


@contextmanager
def fresh_output(destination, source):
    destination = Path(destination).absolute()
    if (
        destination.exists()
        or destination.is_relative_to(source)
        or ".." in destination.parts
        or any(p.is_symlink() for p in (destination, *destination.parents))
    ):
        raise ValueError("archive operation requires a fresh separate destination")
    with tempfile.TemporaryDirectory(
        dir=destination.parent, prefix=".quake-export-"
    ) as tmp:
        stage = Path(tmp) / "output"
        stage.mkdir(mode=0o700)
        yield stage
        stage.rename(destination)
        blocks.sync_directory(destination.parent)


def restore_demo(store, destination):
    destination = Path(destination).absolute()
    if (
        destination.exists()
        or ".." in destination.parts
        or destination.is_relative_to(store.work)
        or any(p.is_symlink() for p in (destination, *destination.parents))
    ):
        raise ValueError("select a fresh separate movie destination")
    final = json.loads(store.path("demo-closure.json").read_bytes())
    if shutil.disk_usage(destination.parent).free < final["bytes"]:
        raise OSError("insufficient space for the original native demo")
    full = sha256()
    with tempfile.NamedTemporaryFile(dir=destination.parent) as movie:
        for part, receipt in series(store):
            data = blocks.demo_only(part.packed, receipt)
            movie.write(data)
            full.update(data)
        if (
            movie.tell() != final["bytes"]
            or full.hexdigest() != final["sha256"]
            or len(store.parts) != final["blocks"]
        ):
            raise ValueError("native demo export differs from original closure")
        movie.flush()
        os.fsync(movie.fileno())
        os.link(movie.name, destination)
        blocks.sync_directory(destination.parent)
    return {
        "file": str(destination),
        "bytes": final["bytes"],
        "sha256": final["sha256"],
    }


def restore(store, destination):
    """Publish the complete, verified restoration into a new operator-selected directory."""
    with fresh_output(destination, store.work) as temp:
        result = _restore_into(store, temp)
    return {**result, "directory": str(destination)}


def _restore_into(store, destination):
    final = json.loads(store.path("demo-closure.json").read_bytes())
    store.catalogue()
    needed = (
        sum(p.packed_identity["journal_bytes"] for p in store.parts) + final["bytes"]
    )
    if shutil.disk_usage(destination.parent).free < needed:
        raise OSError("insufficient destination space for the original loose recording")
    root = destination / "artifacts"
    root.mkdir()
    primary_root = root / store.relative_root
    source = store.path("manifest.json").parent

    def write(name, data):
        validate_relative_locator(name)
        path = root / name
        path.parent.mkdir(mode=0o700, parents=True, exist_ok=True)
        with path.open("xb") as f:
            f.write(data)
        path.chmod(0o600)

    def publication(row):
        for name, data in publication_files(row, store.relative_root, source.parent):
            write(name, data)

    side = (source / "manifest.json.manifest.json").read_bytes()
    marker = json.loads(side)["value"]["commit_marker_relative_path"]
    validate_relative_locator(marker)
    store.read("manifest.json")
    publication(
        (
            "manifest.json",
            (source / "manifest.json").read_bytes(),
            side,
            (source.parent / marker).read_bytes(),
        )
    )
    demos = destination / "demos"
    demos.mkdir(mode=0o700)
    copied = 1
    full = sha256()
    with (demos / store.demo.name).open("xb") as movie:
        for part, receipt in series(store):
            if blocks.file_hash(part.packed) != receipt["sha256"]:
                raise ValueError("Quake archive changed during export")
            with part.packed.open("rb") as f:
                journal, data, head = blocks.decode(f, publication)
            if journal != receipt["journal_sha256"]:
                raise ValueError("original Quake journal differs during export")
            if head["tail"]:
                import base64

                write(
                    str(
                        Path(store.relative_root)
                        / "interrupted-journals"
                        / (part.hot.stem + ".tail")
                    ),
                    base64.b64decode(head["tail"], validate=True),
                )
            copied += len(head["records"])
            movie.write(data)
            full.update(data)
    if full.hexdigest() != final["sha256"] or len(store.parts) != final["blocks"]:
        raise ValueError("exported native Quake demo differs from closure")
    if final["companion_sha256"]:
        companion = source / "demo-companion.txt"
        if blocks.file_hash(companion) != final["companion_sha256"]:
            raise ValueError("native Quake demo companion differs")
        shutil.copyfile(companion, demos / store.demo.with_suffix(".txt").name)
    for p in [
        source / "cursor.json",
        source / "owner.lock",
        *source.glob("run-report-*.json"),
    ]:
        if p.is_file():
            shutil.copy2(p, primary_root / p.name)
    for p in [
        store.work / "quake.json",
        store.work / "operator-storage.json",
        *store.work.glob("*.log"),
    ]:
        if p.is_file():
            shutil.copy2(p, destination / p.name)
    if (store.work / "released").is_dir():
        shutil.copytree(store.work / "released", destination / "released")
    return {"publications": copied, "demo": final, "directory": str(destination)}


def report(store):
    store.catalogue()
    receipts = [p.packed_identity for p in store.parts if p.packed_identity is not None]
    return {
        "format": "quake-xz6-v1",
        "block_seconds": store.seconds,
        "sealed_blocks": len(receipts),
        "packed_bytes": sum(r["bytes"] for r in receipts),
        "sealed_journal_bytes": sum(r["journal_bytes"] for r in receipts),
        "native_bytes_in_blocks": sum(
            r["cut"]["end"] - r["cut"]["start"] for r in receipts
        ),
        "hot_bytes": sum(p.hot_bytes() for p in store.parts),
        "free_bytes": shutil.disk_usage(store.work).free,
        "demo_finalized": store.path("demo-closure.json").is_file(),
    }
