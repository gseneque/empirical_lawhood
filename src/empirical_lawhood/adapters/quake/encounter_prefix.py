# SPDX-License-Identifier: MPL-2.0
"""Read original Quake publications up to an explicitly selected seal."""

from hashlib import sha256
import json
import re

from empirical_lawhood.storage.operational_encounter import SCHEMA, document_bytes

from . import rolling_blocks as blocks

CHECKPOINT = re.compile(r"epochs/(\d{8})/checkpoints/(\d{6})\.json")
PRIMARY = re.compile(r"epochs/\d{8}/(?:checkpoints|segments)/\d{6}\.json")
AUXILIARY = re.compile(
    r"(operations|inquiries)/[0-9a-f]{64}/(?:request|scientific-proposal|selection|outcomes-\d{8}-\d{6})\.json"
)


def coordinates(name):
    match = CHECKPOINT.fullmatch(name)
    if match is None:
        raise ValueError(f"invalid checkpoint locator {name}")
    return tuple(map(int, match.groups()))


def rolling_prefix(store, count, visit, demo):
    store.select_sealed_prefix(count)
    receipts = []
    end = 0
    identity = None
    for part in store.parts:
        ref = part.packed_identity
        cut = ref["cut"]
        if (
            cut["scope"] != store.relative_root
            or cut["start"] != end
            or (identity is not None and cut["identity"] != identity)
        ):
            raise ValueError("discontinuous selected demo or encounter identity")

        def accept(row):
            name, raw, _, _ = row
            if PRIMARY.fullmatch(name) or AUXILIARY.fullmatch(name):
                doc = json.loads(raw)
                if doc.get("schema") != SCHEMA or doc.get("version") != "1.0.0":
                    raise ValueError(f"unsupported encounter record {name}")
                visit(name, doc["value"], blocks.digest(raw))

        if blocks.file_hash(part.packed) != ref["sha256"]:
            raise ValueError("selected block differs from its publication receipt")
        with part.packed.open("rb") as stream:
            journal, data, head = blocks.decode(stream, accept)
        if (
            journal != ref["journal_sha256"]
            or blocks.digest(data) != ref["demo_sha256"]
            or blocks.digest(blocks.document(head)) != ref["header_sha256"]
        ):
            raise ValueError("decoded block differs from its publication receipt")
        demo.write(data)
        receipts.append(
            {
                k: ref[k]
                for k in (
                    "block",
                    "sha256",
                    "header_sha256",
                    "journal_sha256",
                    "demo_sha256",
                    "cut",
                )
            }
        )
        end, identity = cut["end"], cut["identity"]
    return {"format": "sealed-rolling", "through_block": count, "blocks": receipts}


def loose_prefix(store, last, visit):
    epoch, segment = last
    final_name = f"epochs/{epoch:08}/checkpoints/{segment:06}.json"
    if not store.exists(final_name):
        raise ValueError("selected loose checkpoint is unavailable")
    root = store.path("epochs").parent
    file_count = 0
    inventory = sha256()

    def read(name, value=None):
        nonlocal file_count
        if value is None:
            value = store._read_record(name, None)
        digest = sha256(document_bytes(value)).hexdigest()
        inventory.update(f"{name}\0{digest}\n".encode())
        file_count += 1
        visit(name, value, digest)
        return value

    for path in sorted((root / "epochs").glob("*/checkpoints/??????.json")):
        checkpoint = path.relative_to(root).as_posix()
        if coordinates(checkpoint) > last:
            break
        read(checkpoint.replace("/checkpoints/", "/segments/"))
        read(checkpoint)
    for directory in ("inquiries", "operations"):
        for path in sorted((root / directory).glob("*/*.json")):
            name = path.relative_to(root).as_posix()
            if not AUXILIARY.fullmatch(name):
                continue
            if path.name.startswith("outcomes-"):
                e, s = path.stem.split("-")[1:]
                if (int(e), int(s)) > last:
                    continue
                value = read(name)
            else:
                # Loose assignments have hashed filenames. Their authenticated reference dates the issue.
                assignment = store._read_record(name, None)
                if coordinates(assignment["actor_checkpoint"]["path"]) >= last:
                    continue
                value = read(name, assignment)
            ref = value.get("actor_checkpoint") or value["checkpoint"]
            if coordinates(ref["path"]) > last or (
                value.get("actor_checkpoint") and coordinates(ref["path"]) == last
            ):
                raise ValueError("loose selection changed across readback")
    return {
        "format": "loose-publications",
        "through_checkpoint": final_name,
        "selected_files": file_count,
        "ordered_name_and_digest_sha256": inventory.hexdigest(),
    }
