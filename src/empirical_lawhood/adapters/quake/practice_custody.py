# SPDX-License-Identifier: MPL-2.0
"""Local hot journals and verified, immutable cold copies."""

import gzip
import hashlib
import json
import os
import shutil
import sqlite3
from pathlib import Path
import threading
import time


def packed(obj):
    return json.dumps(
        obj, sort_keys=True, separators=(",", ":"), allow_nan=False
    ).encode()


def read(path):
    return json.loads(path.read_bytes())


def digest(p):
    with p.open("rb") as f:
        return hashlib.file_digest(f, "sha256").hexdigest()


def synced_dir(directory):
    fd = os.open(directory, os.O_RDONLY | os.O_DIRECTORY)
    try:
        os.fsync(fd)
    finally:
        os.close(fd)


def atomic(path, obj):
    tmp = path.with_name(path.name + f".{os.getpid()}.tmp")
    with tmp.open("wb") as f:
        f.write(packed(obj) + b"\n")
        f.flush()
        os.fsync(f.fileno())
    os.replace(tmp, path)
    synced_dir(path.parent)


def copy_verified(src, dst):
    dst.parent.mkdir(parents=True, exist_ok=True)
    expected = digest(src)
    if dst.exists():
        if digest(dst) != expected:
            raise ValueError(f"conflicting archived original {dst}")
        return expected
    tmp = dst.with_name(dst.name + f".{os.getpid()}.partial")
    with src.open("rb") as source, tmp.open("wb") as out:
        shutil.copyfileobj(source, out, 1024 * 1024)
        out.flush()
        os.fsync(out.fileno())
    if digest(tmp) != expected:
        raise OSError(f"backup verification failed for {src}")
    os.link(tmp, dst)
    tmp.unlink()
    synced_dir(dst.parent)
    return expected


class Journal:
    """One writer for original bridge datagrams and for scientific decision records."""

    def __init__(self, root, name):
        self.root = root
        self.name = name
        self.number = 0
        self.stream = None
        self.file = None
        self.last = 0

    def add(self, data):
        if self.stream is None:
            self.number += 1
            self.path = self.root / f"{self.name}.{self.number:05}.gz.open"
            self.file = self.path.open("xb")
            self.stream = gzip.GzipFile(
                filename="", mode="wb", compresslevel=1, fileobj=self.file, mtime=0
            )
            self.last = time.monotonic()
        self.stream.write(data + b"\n")
        if self.file.tell() >= 2 * 1024**2 or time.monotonic() - self.last >= 25:
            self.close()

    def close(self):
        if self.stream is not None:
            self.stream.close()
            self.file.flush()
            os.fsync(self.file.fileno())
            self.file.close()
            self.path.rename(self.path.with_suffix(""))
            synced_dir(self.root)
            self.stream = None


class Backup(threading.Thread):
    def __init__(self, hot, cold, mount):
        super().__init__(daemon=True)
        self.hot, self.cold, self.mount = hot, cold, mount
        self.volume = os.statvfs(mount).f_fsid if mount else None
        self.stop_event = threading.Event()
        self.error = None

    def scan(self):
        if self.mount and (
            not os.path.ismount(self.mount)
            or os.statvfs(self.mount).f_fsid != self.volume
        ):
            raise OSError("EL backup volume is absent")
        for p in sorted(self.hot.glob("*.gz")):
            h = copy_verified(p, self.cold / p.name)
            with (self.hot / "backup.jsonl").open("ab") as f:
                f.write(
                    packed({"file": p.name, "sha256": h, "bytes": p.stat().st_size})
                    + b"\n"
                )
                f.flush()
                os.fsync(f.fileno())
            p.unlink()

    def run(self):
        try:
            while not self.stop_event.wait(1):
                self.scan()
            self.scan()
        except Exception as e:
            self.error = e

    def finish(self):
        self.stop_event.set()
        self.join()
        if self.error:
            raise self.error


def sealed_database(path):
    """Open the original SQLite bytes after all writers have checkpointed."""
    if Path(str(path) + "-wal").exists() and Path(str(path) + "-wal").stat().st_size:
        raise ValueError("the sealed database still has uncheckpointed rows")
    db = sqlite3.connect(
        Path(path).resolve().as_uri() + "?mode=ro&immutable=1", uri=True
    )
    db.row_factory = sqlite3.Row
    return db
