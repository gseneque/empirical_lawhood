# SPDX-License-Identifier: MPL-2.0
"""Contained stage storage, immutable issues, signatures and process cost meters."""

from contextlib import contextmanager
from dataclasses import dataclass
from functools import lru_cache

from empirical_lawhood.science.records.decoding import decode_canonical_bytes
from empirical_lawhood.storage.artifacts import GuardedExternalRoot
from empirical_lawhood.storage.contracts.artifacts import ExternalRootContract
from datetime import datetime, timezone
from hashlib import sha256
import json
import os
from pathlib import Path
import resource
import subprocess
import tempfile
import time

from cryptography.hazmat.primitives.asymmetric.ed25519 import (
    Ed25519PrivateKey,
    Ed25519PublicKey,
)

SELECTION_ENV = "EL_RUBISCO_COMPARISON_WORKSPACE"


@dataclass(frozen=True)
class ComparisonWorkspace:
    root: Path
    project: Path
    history: Path
    revision: str
    contract: ExternalRootContract

    def environment(self):
        return json.dumps({"root": str(self.root), "project": str(self.project),
                           "history": str(self.history), "revision": self.revision,
                           "contract": self.contract.canonical_bytes().decode()})


@lru_cache(maxsize=1)
def _decode_workspace(payload):
    data = json.loads(payload)
    contract = decode_canonical_bytes(data["contract"].encode(), ExternalRootContract, maximum_bytes=65536)
    return ComparisonWorkspace(Path(data["root"]), Path(data["project"]), Path(data["history"]),
                               data["revision"], contract)


def selected_workspace():
    payload = os.environ.get(SELECTION_ENV)
    if not payload:
        raise ValueError("Select the Rubisco comparison workspace through its study specification")
    return _decode_workspace(payload)


HISTORICAL_MANIFEST = "6039b88607fd4a58da8fe4c63a1d635689991cc8ff788279e47d214f3b77a3d0"


def digest(data):
    return sha256(data).hexdigest()


def file_digest(path):
    with path.open("rb") as stream:
        h = sha256()
        for chunk in iter(lambda: stream.read(1024 * 1024), b""):
            h.update(chunk)
    return h.hexdigest()


def encode(value):
    return (
        json.dumps(value, sort_keys=True, separators=(",", ":"), allow_nan=False) + "\n"
    ).encode()


def read(path):
    return json.loads(path.read_bytes())


def command(*args):
    return subprocess.check_output(args, text=True).strip()


def guard(root):
    location = selected_workspace()
    parent = GuardedExternalRoot(location.contract).verify(for_write=True, operation_minimum_free_bytes=4 * 1024**3)
    if (Path(root) != location.root or location.root.resolve(strict=True) != location.root
            or not location.root.is_relative_to(parent)):
        raise PermissionError("Comparison workspace lies outside the selected storage profile")
    if command("git", "-C", str(location.project), "rev-parse", "HEAD") != location.revision:
        raise PermissionError("Comparison checkout differs from the selected revision")
    return location.root


def put(path, data, *, mode=0o644):
    workspace = selected_workspace()
    if path.resolve() != path or not path.is_relative_to(workspace.root):
        raise PermissionError("run product escapes the selected EL workspace")
    path.parent.mkdir(parents=True, exist_ok=True)
    with tempfile.NamedTemporaryFile(dir=path.parent) as temp:
        os.fchmod(temp.fileno(), mode)
        temp.write(data)
        temp.flush()
        os.fsync(temp.fileno())
        try:
            os.link(temp.name, path)
        except FileExistsError:
            if path.read_bytes() != data:
                raise PermissionError(f"immutable product differs at {path}")


def save(path, value):
    put(path, encode(value))


def sign(path):
    workspace = selected_workspace()
    private = workspace.root / "keys/issuer"
    if not private.exists():
        key = Ed25519PrivateKey.generate()
        put(private, key.private_bytes_raw(), mode=0o600)
    key = Ed25519PrivateKey.from_private_bytes(private.read_bytes())
    put(workspace.root / "keys/issuer.pub", key.public_key().public_bytes_raw())
    put(path.with_suffix(path.suffix + ".sig"), key.sign(path.read_bytes()))


def verified(path):
    workspace = selected_workspace()
    raw = path.read_bytes()
    Ed25519PublicKey.from_public_bytes((workspace.root / "keys/issuer.pub").read_bytes()).verify(
        path.with_suffix(path.suffix + ".sig").read_bytes(), raw
    )
    return json.loads(raw)


def space():
    workspace = selected_workspace()
    return {
        "available_bytes": os.statvfs(workspace.root).f_bavail * os.statvfs(workspace.root).f_frsize,
        "allocated_bytes": int(command("du", "-sx", "-B1", str(workspace.root)).split()[0]),
    }


@contextmanager
def meter(name):
    workspace = selected_workspace()
    before = resource.getrusage(resource.RUSAGE_SELF)
    start = time.monotonic()
    timestamp = datetime.now(timezone.utc).isoformat()
    row = {
        "service": name,
        "start_utc": timestamp,
        "before": space(),
        "actual_gpu_usd": 0,
        "new_physical_experiment_usd": 0,
        "historical_spend_usd": None,
    }
    try:
        yield row
    except BaseException as e:
        row["failure"] = type(e).__name__ + " " + str(e)
        raise
    finally:
        after = resource.getrusage(resource.RUSAGE_SELF)
        row.update(
            cpu_seconds=after.ru_utime
            + after.ru_stime
            - before.ru_utime
            - before.ru_stime,
            elapsed_seconds=time.monotonic() - start,
            peak_process_rss_kib=after.ru_maxrss,
            after=space(),
        )
        save(
            workspace.root / "reports/meters" / (name + "-" + str(time.time_ns()) + ".json"), row
        )
