# SPDX-License-Identifier: MPL-2.0
"""Lossless E16 cold storage, retaining the exact active-stream byte sequences."""

import hashlib
import json
import os
import subprocess
import time

from .practice_custody import Backup, atomic, digest, packed, synced_dir


class Journal:
    def __init__(self, root, name):
        self.root, self.name, self.number, self.file = root, name, 0, None

    def add(self, data):
        if self.file is None:
            self.number += 1
            self.path = self.root / f"{self.name}.{self.number:05}.chunk.open"
            self.file = self.path.open("xb")
            self.started = time.monotonic()
        self.file.write(data + b"\n")
        if self.file.tell() >= 8 * 1024**2 or time.monotonic() - self.started >= 25:
            self.close()

    def close(self):
        if self.file is not None:
            self.file.flush()
            os.fsync(self.file.fileno())
            self.file.close()
            self.path.rename(self.path.with_suffix(""))
            synced_dir(self.root)
            self.file = None


def volume(cfg):
    p = cfg.get("mount")
    if p and (not os.path.ismount(p) or os.statvfs(p).f_fsid != cfg["volume_id"]):
        raise OSError("bound EL volume unavailable")


def pack(p, cold):
    target = cold / (p.name + ".zst")
    tmp = target.with_suffix(".partial")
    expected = digest(p)
    if not target.exists():
        with tmp.open("wb") as out:
            subprocess.run(["zstd", "-q", "-12", "-c", p], stdout=out, check=True)
            out.flush()
            os.fsync(out.fileno())
    stored = target if target.exists() else tmp
    with subprocess.Popen(["zstd", "-qdc", stored], stdout=subprocess.PIPE) as proc:
        actual = hashlib.file_digest(proc.stdout, "sha256").hexdigest()
        if proc.wait() or actual != expected:
            raise OSError(f"cold readback differs at {p.name}")
    if stored == tmp:
        os.link(tmp, target)
        tmp.unlink()
        synced_dir(cold)
    return dict(
        name=p.name,
        sha256=expected,
        bytes=p.stat().st_size,
        stored=target.name,
        compressed=target.stat().st_size,
        stored_sha256=digest(target),
    )


class Roller(Backup):
    def scan(self):
        if self.mount and (
            not os.path.ismount(self.mount)
            or os.statvfs(self.mount).f_fsid != self.volume
        ):
            raise OSError("EL volume disconnected")
        for p in sorted(self.hot.glob("*.chunk")):
            item = pack(p, self.cold)
            with (self.hot / "copies.jsonl").open("ab") as f:
                f.write(packed(item) + b"\n")
                f.flush()
                os.fsync(f.fileno())
            p.unlink()


def seal(d, cold, interrupted=False, required=None):
    entries = {}
    manifest = d / "copies.jsonl"
    if manifest.exists():
        for line in manifest.read_bytes().splitlines():
            r = json.loads(line)
            if digest(cold / r["stored"]) != r["stored_sha256"]:
                raise OSError(f"changed closed chunk {r['name']}")
            entries[r["name"]] = r
    for p in sorted(d.iterdir()):
        if p.is_file() and not p.is_symlink() and p.name != "sealed.json":
            entries[p.name] = pack(p, cold)
    if not interrupted:
        if required is None:
            required = (
                "original.mvd",
                "apparatus.tsv",
                "clocks.txt",
                "moves.bin",
                "recorded.json",
                "client-ended.json",
                "server-ended.json",
            )
        for name in required:
            if not entries.get(name, {}).get("bytes"):
                raise ValueError(f"incomplete original {name}")
    result = {
        "files": entries,
        "interrupted": interrupted,
        "bytes": sum(r["bytes"] for r in entries.values()),
        "compressed": sum(r["compressed"] for r in entries.values()),
    }
    atomic(cold / "seal.json", result)
    atomic(
        d / "sealed.json",
        {"seal": digest(cold / "seal.json"), "compressed": result["compressed"]},
    )
    # Every original removed from staging has just passed an independent USB decode/read.
    for name in entries:
        p = d / name
        if p.is_file():
            p.unlink()
    return result


def state_ref(d, cold, name, value):
    p = d / (name + ".json")
    atomic(p, value)
    row = pack(p, cold)
    return {"path": str(cold / row["stored"]), "sha256": row["sha256"]}


def restore(ref):
    b = subprocess.check_output(["zstd", "-qdc", ref["path"]])
    if hashlib.sha256(b).hexdigest() != ref["sha256"]:
        raise ValueError("settled-state custody mismatch")
    return json.loads(b)
