# SPDX-License-Identifier: MPL-2.0
"""Lossless, one-base checkpoint differences over canonical JSON bytes."""
from hashlib import sha256

from empirical_lawhood.science.records.serialization import canonical_json_document_bytes
from empirical_lawhood.storage.contracts.canonical_record_archive import CanonicalRecordArchive

ACTOR_SCHEMA = 'empirical-lawhood/operational-encounter/actor-state'
PATCH_SCHEMA = 'empirical-lawhood/operational-encounter/actor-byte-ranges'
SEPARATOR = b'},'
BASE_INTERVAL = 32
MAX_PARTS = 65536


class ActorCheckpointBase:
    """The preceding full checkpoint supplies individually equal byte ranges."""

    def __init__(self, reference, raw):
        self.reference = reference
        self.parts = raw.split(SEPARATOR)
        self.positions = {part: index for index, part in enumerate(self.parts)}

    def difference(self, raw):
        if raw.count(SEPARATOR) >= MAX_PARTS:
            return None
        ranges = []
        next_part = None
        for part in raw.split(SEPARATOR):
            if next_part is not None and next_part < len(self.parts) and self.parts[next_part] == part:
                ranges[-1][1] += 1
                next_part += 1
                continue
            index = self.positions.get(part)
            if index is None:
                ranges.append(part.decode('ascii'))
                next_part = None
            else:
                ranges.append([index, 1])
                next_part = index + 1
        encoded = canonical_json_document_bytes(ranges)
        if len(encoded) >= len(raw):
            return None
        patch = CanonicalRecordArchive.pack_bytes('actor-ranges', PATCH_SCHEMA, '1.0.0', encoded, level=1)
        return {'base': self.reference, 'decoded_bytes': len(raw),
                'sha256': sha256(raw).hexdigest(), 'ranges': patch.to_document()}


def restore_ranges(base_raw, ranges, size, digest, maximum):
    if (type(size) is not int or not 0 < size <= maximum or not isinstance(ranges, list)
            or len(ranges) > MAX_PARTS or base_raw.count(SEPARATOR) >= MAX_PARTS):
        raise ValueError('invalid actor checkpoint reconstruction bound')
    base = base_raw.split(SEPARATOR)
    result = bytearray()
    count = 0
    for item in ranges:
        if isinstance(item, str):
            parts = (item.encode('ascii'),)
        elif (isinstance(item, list) and len(item) == 2 and all(type(i) is int for i in item)
                and item[0] >= 0 and item[1] > 0 and item[0] + item[1] <= len(base)):
            parts = (base[i] for i in range(item[0], item[0] + item[1]))
        else:
            raise ValueError('invalid actor checkpoint byte range')
        for part in parts:
            if count >= MAX_PARTS or len(result) + len(part) + (len(SEPARATOR) if count else 0) > size:
                raise ValueError('actor checkpoint exceeds its declared length')
            if count:
                result.extend(SEPARATOR)
            result.extend(part)
            count += 1
    if len(result) != size or sha256(result).hexdigest() != digest:
        raise ValueError('reconstructed actor checkpoint differs from original bytes')
    return bytes(result)
