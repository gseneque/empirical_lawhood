# SPDX-License-Identifier: MPL-2.0
"""Quake-only durable hot publications and read-through of sealed native encounter blocks."""

from __future__ import annotations

from collections import defaultdict
from concurrent.futures import ThreadPoolExecutor
from contextlib import contextmanager
from functools import lru_cache
import json
import shutil
import subprocess
import sys
import os
from pathlib import Path
import re
import time

from empirical_lawhood.science.evidence.evidence import OutcomeAccess, VisibilityCeiling
from empirical_lawhood.science.records.serialization import validate_relative_locator
from empirical_lawhood.storage.artifact_sidecars import (
    encode_artifact_manifest_reference,
)
from empirical_lawhood.storage.contracts.artifacts import (
    ArtifactProfile,
    ArtifactWriteRequest,
    ArtifactWriteResult,
)
from empirical_lawhood.storage.operational_encounter import (
    ExternalEncounterStore,
    SCHEMA,
    atomic_projection,
    document_bytes,
)

from . import rolling_blocks as blocks

CHECKPOINT = re.compile(r"^epochs/(\d{8})/checkpoints/(\d{6})\.json$")


def group(name):
    return "/".join(name.split("/")[:2])


def request_sequence(name, raw):
    if name.startswith("operations/") and name.endswith("/request.json"):
        return json.loads(json.loads(raw)["value"]["request_json"])["request_sequence"]
    return 0


class PublicationJournal:
    """Use the selected plane's validation, canonical identities, sidecar and commit codec."""

    def __init__(self, plane, store):
        self.plane = plane
        self.root = plane.root
        self.store = store

    def documents(self, request):
        selection = self.plane._preflight_publication((request,))
        ((logical, materialization),) = selection.identities
        side = encode_artifact_manifest_reference(
            logical, materialization, selection.publication
        )
        meta = self.plane._manifest_materialization(
            logical_artifact_id=logical.logical_artifact_id,
            relative_path=request.relative_path + ".manifest.json",
            payload=side,
        )
        return logical, materialization, meta, side, selection.commit_payload

    def write(self, request):
        prefix = self.store.relative_root + "/"
        if not request.relative_path.startswith(prefix):
            raise ValueError("journal request is outside its selected encounter")
        name = request.relative_path[len(prefix) :]
        if name == "manifest.json":
            return self.plane.write(request)
        self.plane.validators.validate(
            request, custody_limits=self.plane.custody_limits
        )
        logical, materialization, meta, side, mark = self.documents(request)
        created = self.store.append((name, request.payload, side, mark))
        return ArtifactWriteResult(logical, materialization, meta, created)


class Block:
    def __init__(self, hot, archive):
        self.hot = hot
        base = archive / hot.name
        self.receipt = base.with_suffix(".receipt")
        self.packed = base.with_suffix(".qxz")
        self.offsets = {}
        self.groups = set()
        self.maximum_request = 0
        self.packed_identity = None

    def note(self, name, offset, raw):
        if name in self.offsets:
            raise ValueError("duplicate primary name in hot Quake block")
        self.offsets[name] = offset
        self.groups.add(group(name))
        self.maximum_request = max(self.maximum_request, request_sequence(name, raw))

    def load(self):
        if self.receipt.exists():
            self.admit_pack()
        else:
            try:
                with self.hot.open("rb") as f:
                    for offset, row, _ in blocks.scan(f):
                        if row is not None:
                            self.note(row[0], offset, row[1])
            except FileNotFoundError:
                self.admit_pack()  # A worker committed and retired this hot file.

    def admit_pack(self):
        receipt = json.loads(self.receipt.read_bytes())
        if (
            receipt["block"] != self.hot.stem
            or self.packed.stat().st_size != receipt["bytes"]
            or json.loads(self.receipt.with_suffix(".cut").read_bytes())
            != receipt["cut"]
        ):
            raise ValueError("packed Quake publication differs from its receipt or cut")
        self.packed_identity = receipt
        with self.packed.open("rb") as f:
            head = blocks.header(f)
        if (
            head["cut"] != receipt["cut"]
            or blocks.digest(blocks.document(head)) != receipt["header_sha256"]
        ):
            raise ValueError("packed Quake recording cut differs")
        self.groups = {group(row[0]) for row in head["records"]}
        self.maximum_request = head["maximum_request"]
        self.offsets.clear()

    def hot_bytes(self):
        try:
            return self.hot.stat().st_size
        except FileNotFoundError:
            return 0

    def names(self):
        return (
            self.offsets
            if self.packed_identity is None
            else packed_names(self.packed, self.packed_identity["sha256"])
        )

    def original(self, name):
        if self.packed_identity is None:
            try:
                with self.hot.open("rb") as f:
                    row = blocks.journal_row(f, self.offsets[name])
            except FileNotFoundError:
                self.admit_pack()
            else:
                if row[0] != name:
                    raise ValueError("wrong Quake journal index")
                return row
        return packed_records(
            self.packed,
            self.packed_identity["sha256"],
            self.packed_identity["journal_sha256"],
        )[name]


@lru_cache(maxsize=4)
def packed_names(path, fingerprint):
    with path.open("rb") as f:
        return frozenset(row[0] for row in blocks.header(f)["records"])


@lru_cache(maxsize=1)
def packed_records(path, fingerprint, journal_sha):
    rows = {}
    if blocks.file_hash(path) != fingerprint:
        raise ValueError("packed Quake file changed")
    with path.open("rb") as f:
        original, _, _ = blocks.decode(f, lambda row: rows.__setitem__(row[0], row))
    if original != journal_sha:
        raise ValueError("original Quake journal digest differs")
    return rows


class RollingQuakeStore(ExternalEncounterStore):
    def __init__(
        self,
        plane,
        relative_root,
        *,
        minimum_free_bytes,
        retention,
        work,
        native_demos=None,
    ):
        self.standard = plane
        super().__init__(
            PublicationJournal(plane, self),
            relative_root,
            minimum_free_bytes=minimum_free_bytes,
        )
        self.seconds = retention["block_seconds"]
        if (
            retention["format"] != "quake-xz6-v1"
            or type(self.seconds) is not int
            or not 1 <= self.seconds <= 300
        ):
            raise ValueError("select the supported Quake XZ-6 interval")
        self.work = Path(work)
        self.demo = Path(retention["demo"])
        if (
            not self.demo.is_absolute()
            or (
                not self.demo.is_relative_to(self.work)
                and self.demo.parent != native_demos
            )
            or ".." in self.demo.parts
            or self.demo.suffix != ".mvd"
            or any(p.is_symlink() for p in (self.demo, *self.demo.parents))
        ):
            raise ValueError(
                "select a native demo inside the selected work or installed game directory"
            )
        if self.demo.parent.stat().st_dev != self.work.stat().st_dev:
            raise ValueError("native demo and recording must share the selected volume")
        self.archive = self.path("quake-blocks")
        self.staging = self.archive
        if "staging_directory" in retention:
            self.staging = Path(retention["staging_directory"])
            if (
                not self.staging.is_absolute()
                or ".." in self.staging.parts
                or self.staging == self.work
                or any(p.is_symlink() for p in (self.staging, *self.staging.parents))
                or (
                    self.staging.exists()
                    and (
                        not self.staging.is_dir() or self.staging.stat().st_mode & 0o077
                    )
                )
            ):
                raise ValueError(
                    "Quake staging requires its selected private directory"
                )
            if not self.staging.exists():
                if not self.path("demo-closure.json").is_file():
                    raise FileNotFoundError(
                        "the selected durable Quake staging directory is unavailable"
                    )
                self.staging = self.archive
            elif (self.archive / "staging-binding.json").is_file():
                local = self.staging / "binding.json"
                if (
                    not local.is_file()
                    or local.read_bytes()
                    != (self.archive / "staging-binding.json").read_bytes()
                ):
                    raise ValueError("durable Quake staging binding differs")
        self.parts = []
        self.locations = defaultdict(list)
        self.loaded = False
        self.active = self.stream = self.pool = None
        self.jobs = {}
        self.next_check = 0.0
        self.write_timing = {"journal_writes": 0, "max_journal_write_sync_ns": 0,
                             "max_cursor_write_sync_ns": 0, "peak_staged_journal_bytes": 0}

    def catalogue(self):
        if self.loaded:
            return
        ids = set()
        for directory in {self.archive, self.staging}:
            if directory.exists():
                for path in directory.iterdir():
                    if re.fullmatch(r"\d{8}\.(?:hot|qxz|cut|receipt)", path.name):
                        if path.is_symlink() or not path.is_file():
                            raise ValueError("invalid Quake archive member")
                        ids.add(int(path.stem))
        if ids != set(range(1, len(ids) + 1)):
            raise ValueError("gap in physical Quake archive blocks")
        for n in sorted(ids):
            part = Block(self.staging / f"{n:08}.hot", self.archive)
            part.load()
            self.parts.append(part)
            for key in part.groups:
                self.locations[key].append(part)
        self.loaded = True

    def select_sealed_prefix(self, count):
        """Limit this read-only store and its outcome indexes to the named sealed prefix."""
        if self.loaded or self.active or count < 1:
            raise ValueError("select a fresh Quake store for prefix inspection")
        for n in range(1, count + 1):
            part = Block(self.staging / f"{n:08}.hot", self.archive)
            for member in (part.packed, part.receipt, part.receipt.with_suffix(".cut")):
                if member.is_symlink() or not member.is_file():
                    raise ValueError(f"missing or invalid sealed Quake member: {member.name}")
            part.admit_pack()
            self.parts.append(part)
            for key in part.groups:
                self.locations[key].append(part)
        self.loaded = True

    def find(self, name):
        self.catalogue()
        for part in reversed(self.locations.get(group(name), ())):
            if name in part.names():
                return part
        return None

    def exists(self, relative):
        validate_relative_locator(relative)
        if relative == "manifest.json":
            return super().exists(relative)
        return self.find(relative) is not None

    def matching(self, directory, pattern):
        from fnmatch import fnmatchcase

        self.catalogue()
        prefix = directory + "/"
        for part in self.locations.get(group(directory), ()):
            for path in part.names():
                if path.startswith(prefix):
                    name = path[len(prefix) :]
                    if "/" not in name and fnmatchcase(name, pattern):
                        yield name

    def _read_record(self, relative, expected_sha256):
        if relative == "manifest.json":
            return ExternalEncounterStore(
                self.standard, self.relative_root
            )._read_record(relative, expected_sha256)
        validate_relative_locator(relative)
        part = self.find(relative)
        if part is None:
            raise FileNotFoundError(relative)
        _, raw, side, marker = part.original(relative)
        locator = self.relative_root + "/" + relative
        req = ArtifactWriteRequest(
            logical_artifact_id="encounter." + blocks.digest(locator.encode()),
            relative_path=locator,
            payload_schema=SCHEMA,
            profile=ArtifactProfile.CANONICAL_JSON,
            media_type="application/json",
            publication_scope_id="encounter."
            + blocks.digest(self.relative_root.encode()),
            publication_scope_relative_root=self.relative_root,
            payload=raw,
            visibility_ceiling=VisibilityCeiling.DEVELOPMENT_ONLY,
            parent_visibility_ceilings=(),
            outcome_access=OutcomeAccess.DEVELOPMENT_VISIBLE,
        )
        logical, _, _, expected_side, expected_marker = self.plane.documents(req)
        if (
            expected_side != side
            or expected_marker != marker
            or (
                expected_sha256 is not None
                and logical.content_sha256 != expected_sha256
            )
        ):
            raise ValueError("Quake original differs from its selected publication")
        value = json.loads(raw)["value"]
        if document_bytes(value) != raw:
            raise ValueError("noncanonical Quake primary")
        return value

    def check_jobs(self):
        for part, job in list(self.jobs.items()):
            if job.done():
                job.result()
                part.admit_pack()
                del self.jobs[part]
        if len(self.jobs) > 3:
            raise OSError(
                "Quake sealer exceeded its three-block backlog; all original journals retained"
            )

    def new_hot(self):
        part = Block(self.staging / f"{len(self.parts) + 1:08}.hot", self.archive)
        blocks.immutable(part.hot, blocks.JOURNAL)
        self.stream = part.hot.open("ab", buffering=0)
        self.parts.append(part)
        self.active = part
        self.started = time.monotonic()

    def append(self, row):
        if not self._owned or self.pool is None:
            raise PermissionError("Quake journal requires its exclusive live owner")
        now = time.monotonic()
        if now >= self.next_check:
            self.check_jobs()
            self.path("quake-blocks", write=True)
            self.next_check = now + 1
        name, raw, _, _ = row
        previous = self.find(name)
        if previous:
            if previous.original(name) != row:
                raise ValueError("conflicting immutable Quake record")
            return False
        if self.active is None:
            self.new_hot()
        offset = self.stream.tell()
        data = blocks.frame(row)
        self.standard.root.resolve(
            self.relative_root + "/quake-blocks",
            for_write=True,
            operation_minimum_free_bytes=self.minimum_free_bytes + len(data),
        )
        if self.staging != self.archive:
            if shutil.disk_usage(self.staging).free < self.minimum_free_bytes + len(
                data
            ):
                raise OSError("Quake staging volume has reached its free-space floor")
            staged = offset + sum(p.hot_bytes() for p in self.jobs)
            self.write_timing["peak_staged_journal_bytes"] = max(self.write_timing["peak_staged_journal_bytes"], staged + len(data))
            if staged + len(data) > 2 << 30:
                raise OSError("Quake write-ahead journals reached their two-GiB limit")
        started = time.monotonic_ns()
        if self.stream.write(data) != len(data):
            raise OSError("short Quake journal write")
        os.fdatasync(self.stream.fileno())
        self.write_timing["journal_writes"] += 1
        self.write_timing["max_journal_write_sync_ns"] = max(self.write_timing["max_journal_write_sync_ns"], time.monotonic_ns() - started)
        key = group(name)
        if key not in self.active.groups:
            self.locations[key].append(self.active)
        self.active.note(name, offset, raw)
        return True

    def cut(self, part):
        path = part.hot.with_suffix(".cut")
        if path.exists():
            return json.loads(path.read_bytes())
        index = int(part.hot.stem)
        if not part.hot.exists() and part.receipt.exists():
            return json.loads(part.receipt.read_bytes())["cut"]
        prior = self.cut(self.parts[index - 2]) if index > 1 else None
        start = prior["end"] if prior else 0
        stat = self.demo.stat()
        identity = [stat.st_dev, stat.st_ino]
        if (
            not self.demo.is_file()
            or self.demo.is_symlink()
            or stat.st_size < start
            or (prior and identity != prior["identity"])
        ):
            raise ValueError("changed native demo identity at Quake block rotation")
        cut = {
            "scope": self.relative_root,
            "start": start,
            "end": min(start + blocks.DEMO_LIMIT, stat.st_size),
            "identity": identity,
            "minimum_free_bytes": self.minimum_free_bytes,
        }
        blocks.immutable(path, blocks.document(cut))
        return cut

    def submit_seal(self, part):
        self.cut(part)
        self.jobs[part] = self.pool.submit(
            subprocess.run,
            [
                sys.executable,
                "-m",
                "empirical_lawhood.adapters.quake.rolling_blocks",
                str(part.hot),
                str(self.demo),
                str(self.archive),
            ],
            check=True,
        )

    def rotate(self):
        if self.active is None:
            return
        self.stream.close()
        part, self.active, self.stream = self.active, None, None
        self.submit_seal(part)

    @contextmanager
    def owner_lock(self):
        with super().owner_lock():
            self.archive.mkdir(mode=0o700, exist_ok=True)
            blocks.sync_directory(self.archive.parent)
            if self.staging != self.archive:
                binding = blocks.document(
                    {
                        "format": "quake-xz6-v1",
                        "scope": self.relative_root,
                        "work": str(self.work),
                        "staging": str(self.staging),
                        "staging_inode": self.staging.stat().st_ino,
                    }
                )
                blocks.immutable(self.staging / "binding.json", binding)
                blocks.immutable(self.archive / "staging-binding.json", binding)
            self.catalogue()
            with ThreadPoolExecutor(
                max_workers=1, thread_name_prefix="quake-sealer"
            ) as self.pool:
                try:
                    for part in self.parts:
                        if part.hot.exists():
                            self.submit_seal(part)
                    yield self
                finally:
                    try:
                        self.rotate()
                        for job in self.jobs.values():
                            job.result()
                        if self.staging != self.archive:
                            hint = self.staging / "cursor.json"
                            view = self.staging / "released/public-view.json"
                            if hint.is_file():
                                atomic_projection(
                                    self.path("cursor.json", write=True),
                                    json.loads(hint.read_bytes()),
                                )
                            if view.is_file():
                                atomic_projection(
                                    self.work / "released/public-view.json",
                                    json.loads(view.read_bytes()),
                                )
                    finally:
                        self.pool = None
                        self.jobs.clear()

    def set_cursor(self, value):
        if not self._owned:
            raise PermissionError("cursor update requires the Quake encounter owner")
        started = time.monotonic_ns()
        if self.staging == self.archive:
            super().set_cursor(value)
        else:
            atomic_projection(self.staging / "cursor.json", value)
        self.write_timing["max_cursor_write_sync_ns"] = max(self.write_timing["max_cursor_write_sync_ns"], time.monotonic_ns() - started)
        if self.active and (
            time.monotonic() - self.started >= self.seconds
            or self.stream.tell() >= blocks.HOT_LIMIT
        ):
            self.rotate()

    def cursor(self):
        path = self.staging / "cursor.json"
        if self.staging == self.archive or not path.is_file():
            return super().cursor()
        hint = json.loads(path.read_bytes())
        checkpoint = self.read_ref(hint["checkpoint"])
        if (checkpoint["epoch"], checkpoint["segment"]) != (
            hint["epoch"],
            hint["segment"],
        ):
            raise ValueError("Quake staging cursor differs from original")
        return hint, checkpoint

    def rebuild_cursor(self):
        if not self._owned:
            raise PermissionError("cursor recovery requires ownership")
        self.catalogue()
        for part in reversed(self.parts):
            names = [n for n in part.names() if CHECKPOINT.fullmatch(n)]
            if names:
                name = max(names)
                checkpoint = self.read(name)
                self.read_ref(checkpoint["primary_segment"])
                hint = {
                    "epoch": checkpoint["epoch"],
                    "segment": checkpoint["segment"],
                    "checkpoint": {
                        "path": name,
                        "sha256": blocks.digest(part.original(name)[1]),
                    },
                }
                self.set_cursor(hint)
                return hint, checkpoint
        return None

    def uncheckpointed_requests(self, next_request_sequence):
        self.catalogue()
        requests = []
        for part in reversed(self.parts):
            if part.maximum_request < next_request_sequence:
                continue
            for name in part.names():
                if name.startswith("operations/") and name.endswith("/request.json"):
                    original = self.read(name)
                    if (
                        json.loads(original["request_json"])["request_sequence"]
                        >= next_request_sequence
                    ):
                        requests.append(original)
                        if len(requests) > 64:
                            raise ValueError(
                                "uncheckpointed Quake contact census exceeds recovery bound"
                            )
        return tuple(
            sorted(
                requests,
                key=lambda item: json.loads(item["request_json"])["request_sequence"],
            )
        )
