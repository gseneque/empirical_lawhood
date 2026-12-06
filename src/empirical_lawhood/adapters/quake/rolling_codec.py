# SPDX-License-Identifier: MPL-2.0
"""Reversible byte streams for one bounded Quake recording interval."""

from __future__ import annotations

import base64
from collections import defaultdict
from hashlib import sha256
from io import BytesIO
import json
import re
import struct
import zlib


def document(value):
    return (
        json.dumps(value, sort_keys=True, separators=(",", ":"), allow_nan=False) + "\n"
    ).encode()


def digest(data):
    return sha256(data).hexdigest()


U32 = struct.Struct("<I")
MAX_RECORD = 8 << 20
ARCHIVE = re.compile(rb'"zlib_base64":"([A-Za-z0-9+/=]+)"')
HASH = re.compile(rb"[a-f0-9]{64}")
REF = re.compile(rb"\x00(.{4})", re.DOTALL)
PACKET = re.compile(rb'"packet_hex":"([0-9a-f]*)"')
GUARD = re.compile(rb"\x09//el_native ([a-f0-9]{32}(?: [-+.0-9eE]+){13})\n\x00")
FIELDS = b"|".join(
    b"sequence client_time server_time represented_client_prediction_time client_realtime incoming_sequence incoming_acknowledged outgoing_sequence player_packet entity_packet server_last_request_sequence last_contact_server_time first_contact_server_time first_integration_server_time last_integration_server_time".split()
)
NUM = re.compile(rb'"(' + FIELDS + rb')":(-?[0-9]+(?:\.[0-9]+)?(?:[eE][+-]?[0-9]+)?)')
PLACE = re.compile(rb'"(' + FIELDS + rb')":~')
ZERO = b'"zlib_base64":""'


def exact_read(f, count):
    data = f.read(count)
    if len(data) != count:
        raise ValueError("truncated Quake block field")
    return data


def put(f, value):
    f.write(U32.pack(len(value)))
    f.write(value)


def get(f, limit=MAX_RECORD):
    (length,) = U32.unpack(exact_read(f, 4))
    if length > limit:
        raise ValueError("Quake block field exceeds its limit")
    return exact_read(f, length)


def write_uint(f, value):
    while value >= 128:
        f.write(bytes([(value & 127) | 128]))
        value >>= 7
    f.write(bytes([value]))


def read_uint(f):
    value = 0
    for shift in range(0, 70, 7):
        byte = exact_read(f, 1)[0]
        value |= (byte & 127) << shift
        if byte < 128:
            return value
    raise ValueError("oversized Quake block integer")


def inflate_archive(encoded):
    """Only replace nested zlib streams whose exact encoding is reproducible."""
    if len(encoded) > MAX_RECORD:
        return None
    try:
        compressed = base64.b64decode(encoded, validate=True)
        decoder = zlib.decompressobj()
        raw = decoder.decompress(compressed, MAX_RECORD + 1)
        if (
            decoder.eof
            and not decoder.unused_data
            and len(raw) <= MAX_RECORD
            and zlib.compress(raw, 1) == compressed
        ):
            return raw
    except (ValueError, zlib.error):
        pass
    return None


class Lanes:
    def __init__(self, streams=None):
        self.streams = defaultdict(BytesIO) if streams is None else streams
        self.previous = defaultdict(int)
        self.witnesses = {}
        self.guard_index = {}
        self.guards = []

    def number(self, field, token=None):
        stream = self.streams["num." + field]
        last_int, last_float = (field, "integer"), (field, "float")
        if token is not None:
            if len(token) <= 19 and re.fullmatch(rb"-?(?:0|[1-9][0-9]*)", token):
                value = int(token)
                if str(value).encode() == token:
                    delta = value - self.previous[last_int]
                    self.previous[last_int] = value
                    stream.write(b"i")
                    write_uint(stream, 2 * delta if delta >= 0 else -2 * delta - 1)
                    return
            value = float(token)
            for tag, spelling in ((b"f", format(value, ".17g")), (b"r", repr(value))):
                if spelling.encode() == token:
                    (bits,) = struct.unpack("<Q", struct.pack("<d", value))
                    stream.write(tag)
                    write_uint(stream, bits ^ self.previous[last_float])
                    self.previous[last_float] = bits
                    return
            stream.write(b"L")
            put(stream, token)
            return
        tag = exact_read(stream, 1)
        if tag == b"i":
            delta = read_uint(stream)
            self.previous[last_int] += -(delta // 2) - 1 if delta & 1 else delta // 2
            return str(self.previous[last_int]).encode()
        if tag in (b"f", b"r"):
            self.previous[last_float] ^= read_uint(stream)
            (value,) = struct.unpack("<d", struct.pack("<Q", self.previous[last_float]))
            return (format(value, ".17g") if tag == b"f" else repr(value)).encode()
        if tag != b"L":
            raise ValueError("unknown numeric spelling in Quake block")
        return get(stream)

    def write_fragments(self, stream, data):
        matches = list(GUARD.finditer(data))
        write_uint(self.streams[stream + ".count"], len(matches))
        start = 0
        for match in matches:
            mark = match[0]
            index = self.guard_index.get(mark)
            if index is None:
                index = len(self.guard_index)
                self.guard_index[mark] = index
                world, *columns = match[1].split(b" ")
                put(self.streams["guard.world"], world)
                for i, col in enumerate(columns):
                    self.number("guard." + str(i), col)
            write_uint(self.streams[stream + ".refs"], index)
            put(self.streams[stream + ".frags"], data[start : match.start()])
            start = match.end()
        put(self.streams[stream + ".frags"], data[start:])

    def read_fragments(self, stream, limit):
        out = bytearray()
        count = read_uint(self.streams[stream + ".count"])
        if count > limit // 40:
            raise ValueError("oversized marker selection")
        for _ in range(count):
            out.extend(get(self.streams[stream + ".frags"], limit))
            index = read_uint(self.streams[stream + ".refs"])
            if index == len(self.guards):
                world = get(self.streams["guard.world"], 32)
                columns = [self.number("guard." + str(i)) for i in range(13)]
                self.guards.append(
                    b"\x09//el_native " + b" ".join([world, *columns]) + b"\n\x00"
                )
            if index >= len(self.guards):
                raise ValueError("invalid native marker index")
            out.extend(self.guards[index])
            if len(out) > limit:
                raise ValueError("oversized native marker reconstruction")
        out.extend(get(self.streams[stream + ".frags"], limit))
        if len(out) > limit:
            raise ValueError("oversized native packet reconstruction")
        return bytes(out)

    def put_wire(self, raw):
        packet = (
            list(PACKET.finditer(raw))
            if b'"channel":"ordinary_server_packet"' in raw
            else []
        )
        kind = (
            "packet"
            if len(packet) == 1 and len(packet[0][1]) % 2 == 0
            else ("state" if b'"channel":"client_state"' in raw else "other")
        )
        tag = kind[0].encode()
        if PLACE.search(raw):
            tag, kind = b"l", "literal"
        if kind == "packet":
            (match,) = packet
            self.write_fragments("packet", bytes.fromhex(match[1].decode()))
            raw = raw[: match.start(1)] + raw[match.end(1) :]

        def field(match):
            self.number(kind + "." + match[1].decode(), match[2])
            return b'"' + match[1] + b'":~'

        self.streams["wire.order"].write(tag)
        put(
            self.streams["wire." + kind],
            raw if kind == "literal" else NUM.sub(field, raw),
        )

    def get_wire(self):
        tag = exact_read(self.streams["wire.order"], 1)
        kind = {b"p": "packet", b"s": "state", b"o": "other", b"l": "literal"}[tag]
        raw = get(self.streams["wire." + kind])
        if kind == "literal":
            return raw
        raw = PLACE.sub(
            lambda m: b'"' + m[1] + b'":' + self.number(kind + "." + m[1].decode()), raw
        )
        if kind == "packet":
            packet = self.read_fragments("packet", MAX_RECORD)
            raw = PACKET.sub(
                lambda _: b'"packet_hex":"' + packet.hex().encode() + b'"', raw
            )
        return raw

    def tokenise(self, data):
        return HASH.sub(
            lambda m: (
                b"\x00" + U32.pack(self.witnesses[m[0]])
                if m[0] in self.witnesses
                else m[0]
            ),
            data,
        )

    @staticmethod
    def expand(data, hashes):
        return REF.sub(lambda m: hashes[U32.unpack(m[1])[0]], data)

    def put_primary(self, name, raw):
        kind = "literal"
        if b"\0" in raw:
            put(self.streams[kind], raw)
            return kind
        if "/segments/" in name:
            doc = json.loads(raw)
            events = doc.get("value", {}).get("events")
            if (
                isinstance(events, list)
                and document(doc) == raw
                and all(
                    isinstance(e, dict)
                    and isinstance(e.get("raw_json"), str)
                    and digest(e["raw_json"].encode()) == e.get("payload_sha256")
                    for e in events
                )
            ):
                for event in events:
                    wire = event.pop("raw_json").encode()
                    key = event.pop("payload_sha256").encode()
                    self.witnesses.setdefault(key, len(self.witnesses))
                    self.put_wire(wire)
                kind, raw = "segment", document(doc)
        elif "/checkpoints/" in name and ZERO not in raw:
            kind = "checkpoint"
            lane = "z.full" if b'"actor_archive":' in raw else "z.range"

            def nested(m):
                body = inflate_archive(m[1])
                if body is None or b"\0" in body:
                    return m[0]
                put(self.streams[lane], self.tokenise(body))
                return ZERO

            raw = ARCHIVE.sub(nested, raw)
        elif name.endswith("/epoch.json"):
            kind = "epoch"
        else:
            kind = "record"
        put(self.streams[kind], self.tokenise(raw))
        return kind

    def primary(self, kind, hashes, known):
        raw = get(self.streams[kind])
        if kind == "literal":
            return raw
        if kind == "segment":
            # Native digests are available before decoding references in the enclosing segment.
            # Only digest strings are substituted. A neutral digest lets us read the event count.
            events = json.loads(REF.sub(b"0" * 64, raw))["value"]["events"]
            wires = []
            for _ in events:
                wire = self.get_wire()
                key = digest(wire).encode()
                if key not in known:
                    hashes.append(key)
                    known.add(key)
                wires.append((wire, key))
            doc = json.loads(self.expand(raw, hashes))
            for event, (wire, key) in zip(doc["value"]["events"], wires, strict=True):
                event.update(raw_json=wire.decode(), payload_sha256=key.decode())
            return document(doc)
        raw = self.expand(raw, hashes)
        if kind == "checkpoint" and ZERO in raw:
            lane = "z.full" if b'"actor_archive":' in raw else "z.range"

            def nested(_):
                body = self.expand(get(self.streams[lane]), hashes)
                return (
                    b'"zlib_base64":"' + base64.b64encode(zlib.compress(body, 1)) + b'"'
                )

            raw = re.sub(ZERO, nested, raw)
        return raw
