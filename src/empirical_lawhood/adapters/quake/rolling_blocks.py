# SPDX-License-Identifier: MPL-2.0
"""Durable Quake journal frames and independently verifiable five-minute XZ blocks."""

from __future__ import annotations

import base64
from copy import deepcopy
from hashlib import sha256
from io import BytesIO
import json
import lzma
import os
from pathlib import Path
import struct
import shutil
import sys
import tempfile
import zlib

from empirical_lawhood.science.records.serialization import validate_relative_locator
from empirical_lawhood.storage.file_locks import exclusive_file_lock

from .rolling_codec import Lanes, MAX_RECORD, digest, document, exact_read, get, put

JOURNAL = b"ELQ-JOURNAL-1\n"
PACK = b"ELQ-XZ6-1\n"
FRAME = struct.Struct("<4I")
HOT_LIMIT = 384 << 20
DEMO_LIMIT = 32 << 20
META_LIMIT = 65536
HEADER_LIMIT = 8 << 20
DECODE_LIMIT = 1536 << 20
FRAME_LIMIT = MAX_RECORD + 2 * META_LIMIT + 4096


def sync_directory(path):
    fd = os.open(path, os.O_RDONLY | os.O_DIRECTORY)
    try:
        os.fsync(fd)
    finally:
        os.close(fd)


def immutable(path, raw):
    """Publish one complete local byte string, including concurrent exact retries."""
    with tempfile.NamedTemporaryFile(
        dir=path.parent, prefix=".write-", delete=False
    ) as tmp:
        temp = Path(tmp.name)
        try:
            tmp.write(raw)
            tmp.flush()
            os.fsync(tmp.fileno())
            try:
                os.link(temp, path)
            except FileExistsError:
                if path.is_symlink() or path.read_bytes() != raw:
                    raise ValueError(f"conflicting Quake publication {path.name}")
            sync_directory(path.parent)
        finally:
            temp.unlink(missing_ok=True)


def frame(row):
    name, raw, side, marker = row
    fields = (name.encode(), raw, side, marker)
    header = FRAME.pack(*(len(field) for field in fields))
    data = b"".join((header, *fields))
    return data + sha256(data).digest()


def scan(source):
    """Yield complete frames. Preserve a torn final append as a separate literal."""
    if exact_read(source, len(JOURNAL)) != JOURNAL:
        raise ValueError("invalid Quake journal header")
    while True:
        offset = source.tell()
        header = source.read(FRAME.size)
        if not header:
            return
        if len(header) != FRAME.size:
            yield offset, None, header
            return
        n, r, s, m = FRAME.unpack(header)
        if not 0 < n <= 4096 or not 0 < r <= MAX_RECORD or max(s, m) > META_LIMIT:
            raise ValueError("invalid Quake journal frame sizes")
        body = source.read(n + r + s + m + 32)
        if len(body) < n + r + s + m + 32:
            yield offset, None, header + body
            return
        if sha256(header + body[:-32]).digest() != body[-32:]:
            raise ValueError("Quake journal frame digest mismatch")
        name = body[:n].decode()
        validate_relative_locator(name)
        yield (
            offset,
            (name, body[n : n + r], body[n + r : n + r + s], body[n + r + s : -32]),
            None,
        )


def journal_row(source, offset):
    source.seek(offset)
    header = exact_read(source, FRAME.size)
    n, r, s, m = FRAME.unpack(header)
    if not 0 < n <= 4096 or not 0 < r <= MAX_RECORD or max(s, m) > META_LIMIT:
        raise ValueError("invalid Quake journal record")
    data = exact_read(source, n + r + s + m)
    if exact_read(source, 32) != sha256(header + data).digest():
        raise ValueError("changed Quake journal record")
    return (
        data[:n].decode(),
        data[n : n + r],
        data[n + r : n + r + s],
        data[n + r + s :],
    )


def metadata(template, relative, raw):
    """Reconstruct the two original transport documents captured by the Quake writer."""
    side, commit = deepcopy(template)
    sv, cv = side["value"], commit["value"]
    scope = sv["publication_scope"]
    path = scope["value"]["relative_root"] + "/" + relative
    logical_id = "encounter." + digest(path.encode())
    content = digest(raw)
    mid = (
        logical_id
        + "."
        + digest((logical_id + "\0" + path + "\0" + content).encode())[:24]
    )
    logical = sv["logical"]
    logical["value"].update(content_sha256=content, logical_artifact_id=logical_id)
    sv["materialization"]["value"].update(
        logical_artifact_id=logical_id,
        materialization_id=mid,
        physical_sha256=content,
        relative_path=path,
        size_bytes=len(raw),
    )
    (member,) = cv["members"]
    member["value"].update(
        logical_artifact_id=logical_id,
        logical_identity_sha256=digest(document(logical)),
        materialization_id=mid,
        physical_sha256=content,
        relative_path=path,
        size_bytes=len(raw),
    )
    batch = "artifact-publication." + digest(
        document({"publication_scope": scope, "members": [member]})
    )
    cv.update(publication_batch_id=batch, publication_scope=scope)
    marker = document(commit)
    sv.update(
        publication_batch_id=batch,
        commit_marker_sha256=digest(marker),
        commit_marker_size_bytes=len(marker),
        commit_marker_relative_path=scope["value"]["relative_root"]
        + "/.publication-batches/"
        + digest(document(scope))[:24]
        + "/"
        + batch
        + ".commit.json",
    )
    return document(side), marker


def read_demo(path, cut):
    length = cut["end"] - cut["start"]
    if not 0 <= length <= DEMO_LIMIT:
        raise ValueError("Quake demo slice exceeds block limit")
    if not length:
        return b""
    fd = os.open(path, os.O_RDONLY | os.O_NOFOLLOW)
    with os.fdopen(fd, "rb") as f:
        st = os.fstat(fd)
        if [st.st_dev, st.st_ino] != cut["identity"] or st.st_size < cut["end"]:
            raise ValueError("native demo was replaced or shortened")
        f.seek(cut["start"])
        return exact_read(f, length)


def write_pack(target, hot, cut, demo):
    lanes = Lanes()
    # The shared dictionary only admits byte-identical native marker spans.
    lanes.write_fragments("demo", demo)
    rows = []
    template = None
    census = set()
    maximum_request = 0
    suffix = b""
    with hot.open("rb") as f:
        for _, row, tail in scan(f):
            if row is None:
                suffix = tail
                break
            name, raw, side, marker = row
            if name in census:
                raise ValueError("duplicate immutable record in block")
            census.add(name)
            if name.startswith("operations/") and name.endswith("/request.json"):
                maximum_request = max(
                    maximum_request,
                    json.loads(json.loads(raw)["value"]["request_json"])[
                        "request_sequence"
                    ],
                )
            if template is None:
                template = [json.loads(side), json.loads(marker)]
            try:
                matched = metadata(template, name, raw) == (side, marker)
            except (KeyError, TypeError, ValueError):
                matched = False
            if not matched:
                put(lanes.streams["side"], side)
                put(lanes.streams["marker"], marker)
            rows.append([name, lanes.put_primary(name, raw), matched])
    lengths = {k: v.tell() for k, v in lanes.streams.items()}
    if sum(lengths.values()) > DECODE_LIMIT:
        raise ValueError("expanded Quake block exceeds the decoder bound")
    head = {
        "schema": 1,
        "cut": cut,
        "records": rows,
        "maximum_request": maximum_request,
        "template": template,
        "bytes": lengths,
        "tail": base64.b64encode(suffix).decode(),
        "demo_sha256": digest(demo),
        "zlib": zlib.ZLIB_RUNTIME_VERSION,
    }
    with target.open("wb") as out:
        out.write(PACK)
        put(out, lzma.compress(document(head), preset=6))
        for key in sorted(lengths):
            encoded = lzma.compress(lanes.streams.pop(key).getbuffer(), preset=6)
            if (
                shutil.disk_usage(target.parent).free
                < cut.get("minimum_free_bytes", 0) + len(encoded) + 4096
            ):
                raise OSError("selected volume reached its Quake archive reserve")
            put(out, encoded)
        out.flush()
        os.fsync(out.fileno())


def xz(blob, limit):
    decoder = lzma.LZMADecompressor(memlimit=128 << 20)
    result = decoder.decompress(blob, max_length=limit + 1)
    if not decoder.eof or decoder.unused_data or len(result) > limit:
        raise ValueError("invalid or oversized Quake XZ stream")
    return result


def header(source):
    if exact_read(source, len(PACK)) != PACK:
        raise ValueError("unknown packed Quake block")
    head = json.loads(xz(get(source, HEADER_LIMIT), 32 << 20))
    sizes = head["bytes"]
    if (
        head["schema"] != 1
        or len(sizes) > 256
        or any(type(n) is not int or n < 0 for n in sizes.values())
        or sum(sizes.values()) > DECODE_LIMIT
        or len(head["records"]) > 100000
    ):
        raise ValueError("invalid packed Quake block bounds")
    return head


def decode(source, accept):
    head = header(source)
    streams = {}
    for key, length in sorted(head["bytes"].items()):
        body = xz(get(source, HOT_LIMIT), length)
        if len(body) != length:
            raise ValueError("Quake XZ stream size differs")
        streams[key] = BytesIO(body)
    if source.read(1):
        raise ValueError("trailing packed Quake bytes")
    lanes = Lanes(streams)
    demo = lanes.read_fragments("demo", DEMO_LIMIT)
    if (
        digest(demo) != head["demo_sha256"]
        or len(demo) != head["cut"]["end"] - head["cut"]["start"]
    ):
        raise ValueError("original native demo slice differs")
    hashes, known, seen = [], set(), set()
    original = sha256(JOURNAL)
    for name, kind, matched in head["records"]:
        validate_relative_locator(name)
        if name in seen:
            raise ValueError("duplicate Quake block path")
        seen.add(name)
        raw = lanes.primary(kind, hashes, known)
        side, mark = (
            metadata(head["template"], name, raw)
            if matched
            else (get(streams["side"]), get(streams["marker"]))
        )
        row = (name, raw, side, mark)
        original.update(frame(row))
        accept(row)
    original.update(base64.b64decode(head["tail"], validate=True))
    if any(s.read(1) for s in streams.values()):
        raise ValueError("unconsumed packed Quake data")
    return original.hexdigest(), demo, head


def demo_only(path, receipt):
    """Read a native time slice without expanding scientific checkpoint streams."""
    if file_hash(path) != receipt["sha256"]:
        raise ValueError("packed Quake demo source changed")
    with path.open("rb") as source:
        head = header(source)
        streams = {}
        for key, length in sorted(head["bytes"].items()):
            if key.startswith(("demo.", "guard.", "num.guard.")):
                streams[key] = BytesIO(xz(get(source, HOT_LIMIT), length))
            else:
                (size,) = struct.unpack("<I", exact_read(source, 4))
                if size > HOT_LIMIT:
                    raise ValueError("invalid compressed Quake stream size")
                source.seek(size, os.SEEK_CUR)
        data = Lanes(streams).read_fragments("demo", DEMO_LIMIT)
    if (
        head["cut"] != receipt["cut"]
        or digest(data) != receipt["demo_sha256"]
        or len(data) != receipt["cut"]["end"] - receipt["cut"]["start"]
    ):
        raise ValueError("native Quake slice verification failed")
    return data


def file_hash(path):
    value = sha256()
    with path.open("rb") as f:
        for chunk in iter(lambda: f.read(1 << 20), b""):
            value.update(chunk)
    return value.hexdigest()


def seal_block(hot, demo_path, archive=None):
    hot = Path(hot)
    archive = hot.parent if archive is None else Path(archive)
    base = archive / hot.name
    with exclusive_file_lock(base.with_suffix(".seal-lock")):
        return _seal_locked(hot, demo_path, base)


def _seal_locked(hot, demo_path, base):
    """Worker entry. Retire inputs only after independent on-disk decode and durable receipt."""
    hot = Path(hot)
    cut = json.loads(hot.with_suffix(".cut").read_bytes())
    path = base.with_suffix(".qxz")
    receipt = base.with_suffix(".receipt")
    if cut["identity"][0] != base.parent.stat().st_dev:
        raise OSError(
            "Quake block and selected native evidence are on different volumes"
        )
    if base != hot:
        immutable(base.with_suffix(".cut"), document(cut))
    if not hot.exists() and receipt.is_file():
        saved = json.loads(receipt.read_bytes())
        if saved["cut"] != cut or file_hash(path) != saved["sha256"]:
            raise ValueError("conflicting completed Quake block")
        return saved
    original = file_hash(hot)
    demo = read_demo(demo_path, cut)
    with tempfile.NamedTemporaryFile(
        dir=base.parent, prefix=".packing-", delete=False
    ) as f:
        candidate = Path(f.name)
    try:
        if not path.exists():
            write_pack(candidate, hot, cut, demo)
            with candidate.open("rb") as f:
                restored, restored_demo, head = decode(f, lambda row: None)
            if restored != original or restored_demo != demo:
                raise ValueError(
                    "Quake archive verification differs from original recording"
                )
            os.link(candidate, path)
            sync_directory(path.parent)
        else:
            with path.open("rb") as f:
                restored, restored_demo, head = decode(f, lambda row: None)
            if restored != original or restored_demo != demo:
                raise ValueError(
                    "existing Quake block conflicts with its original journal"
                )
        data = {
            "schema": 1,
            "block": hot.stem,
            "bytes": path.stat().st_size,
            "sha256": file_hash(path),
            "header_sha256": digest(document(head)),
            "journal_bytes": hot.stat().st_size,
            "journal_sha256": original,
            "demo_sha256": digest(demo),
            "cut": cut,
        }
        immutable(receipt, document(data))
        if file_hash(hot) != original:
            raise ValueError("sealed Quake journal changed during verification")
        hot.unlink()
        sync_directory(path.parent)
        return data
    finally:
        candidate.unlink(missing_ok=True)


if __name__ == "__main__":
    seal_block(*map(Path, sys.argv[1:]))
