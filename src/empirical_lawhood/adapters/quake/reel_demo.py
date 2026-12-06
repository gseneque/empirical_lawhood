# SPDX-License-Identifier: MPL-2.0
"""Bounded QuakeWorld demo framing and identity-qualified native clock witnesses."""

from __future__ import annotations

from bisect import bisect_left, bisect_right
from dataclasses import dataclass
from decimal import Decimal
import re
import struct

from . import rolling_blocks as blocks

MARKER = re.compile(rb"\x09//el_native ([a-f0-9]{32} [^\\\x00\n]{1,440})\n\x00")
# The time borrowed from an adjacent guard remains explicitly bounded.
MAX_INTERVAL_MS = 120


def _exact(stream, count):
    data = stream.read(count)
    if len(data) != count:
        raise EOFError
    return data


def frames(stream, *, sealed_prefix=False):
    """Yield complete records, retaining each original byte offset and accumulated MVD clock."""
    ms = 0
    while header := stream.read(2):
        pos = stream.tell() - len(header)
        if len(header) != 2:
            if sealed_prefix:
                return
            raise ValueError("partial native demo header")
        ms += header[0]
        kind = header[1] & 7
        if kind not in (1, 2, 3, 4, 5, 6):
            raise ValueError("unrecognised native MVD framing")
        try:
            if kind == 2:
                payload = _exact(stream, 8)
            else:
                if kind == 3:
                    _exact(stream, 4)
                (size,) = struct.unpack("<I", _exact(stream, 4))
                if size > blocks.DEMO_LIMIT:
                    raise ValueError("oversized native demo message")
                payload = _exact(stream, size)
        except EOFError as exc:
            if sealed_prefix:
                return
            raise ValueError("partial native demo payload") from exc
        yield pos, ms, kind, payload


def signon_origin(payload):
    """Read the native MVD serverdata grammar through its initial floating-point clock."""
    if not payload.startswith(b"\x0b"):
        raise ValueError("missing MVD sign-on serverdata")
    i = 1
    while payload[i : i + 4] in (b"FTEX", b"FTE2", b"MVD1"):
        i += 8
    if payload[i : i + 4] != struct.pack("<I", 28):
        raise ValueError("unsupported QuakeWorld serverdata protocol")
    i = payload.index(b"\0", i + 8, i + 8 + 256) + 1
    (origin,) = struct.unpack_from("<f", payload, i)
    if not 0 <= origin < 2**40:
        raise ValueError("invalid MVD sign-on time")
    return origin


@dataclass(frozen=True)
class Guard:
    world: str
    generation: int
    user: int
    body: int
    server: Decimal
    request: int
    ms: int
    byte: int

    @property
    def identity(self):
        return self.world, self.generation, self.user

    def record(self):
        return {**vars(self), "server": str(self.server)}


def guards(payload, ms, pos):
    for match in MARKER.finditer(payload):
        parts = match[1].decode("ascii").split()
        if len(parts) != 14:
            raise ValueError("unsupported native guard")
        yield Guard(
            parts[0],
            int(parts[1]),
            int(parts[2]),
            int(parts[3]),
            Decimal(parts[4]),
            int(parts[5]),
            ms,
            pos,
        )


def scan(path, witnesses, windows=(), *, prefix=False):
    """Keep only bracketing guards for requested scientific times and requested film windows."""
    by_actor = {}
    for key, witness in witnesses.items():
        identity = tuple(witness["identity"])
        by_actor.setdefault(identity, []).append((Decimal(witness["server"]), key))
    for targets in by_actor.values():
        targets.sort()
    mapped, prior, selected = {}, {}, {}
    ambiguous = set()
    for i, (start, stop) in enumerate(windows):
        selected[i] = []
    last_ms = 0
    origin = None
    with path.open("rb") as stream:
        for pos, ms, kind, payload in frames(stream, sealed_prefix=prefix):
            last_ms = ms
            if origin is None:
                origin = signon_origin(payload)
            if kind == 2 or b"//el_native " not in payload:
                continue
            for g in guards(payload, ms, pos):
                for i, (start, stop) in enumerate(windows):
                    if start <= ms <= stop:
                        selected[i].append(g)
                prev = prior.get(g.identity)
                targets = by_actor.get(g.identity, ())
                if prev is None or g.server < prev.server:
                    prev = g
                begin = bisect_left(targets, (prev.server,))
                end = bisect_right(targets, (g.server, chr(0x10FFFF)))
                for sv, key in targets[begin:end]:
                    if key in ambiguous or witnesses[key]["body"] != g.body:
                        continue
                    if sv == g.server:
                        a = g
                    elif sv == prev.server:
                        continue  # The previous guard was already considered as an exact match.
                    elif (
                        prev.body == g.body
                        and g.ms - prev.ms <= MAX_INTERVAL_MS
                        and (g.server - prev.server <= Decimal(MAX_INTERVAL_MS) / 1000)
                    ):
                        a = prev
                    else:
                        continue
                    t = (
                        Decimal(g.ms)
                        if g.server == a.server
                        else (
                            a.ms
                            + (g.ms - a.ms) * (sv - a.server) / (g.server - a.server)
                        )
                    )
                    if key in mapped and Decimal(mapped[key]["demo_ms"]) != t:
                        ambiguous.add(key)
                        del mapped[key]
                        continue
                    mapped[key] = {
                        "demo_ms": str(t),
                        "bounds_ms": [a.ms, g.ms],
                        "guards": [a.record(), g.record()],
                    }
                prior[g.identity] = g
    if origin is None:
        raise ValueError("empty native recording")
    return origin, last_ms, mapped, selected


def interval_coverage(guards, identity, start, end):
    """Describe the consecutive guards spanning the first and last presented frames."""
    # Two cameras can publish at the same MVD clock. A peer's marker neither
    # interrupts this camera nor supplies a missing sample for it.
    world, generation, user = identity
    guards = [
        g for g in guards
        if g.user == user or (g.world, g.generation) != (world, generation)
    ]
    if not guards:
        return None
    times = [g.ms for g in guards]
    left, right = bisect_right(times, start) - 1, bisect_left(times, end)
    if left < 0 or right >= len(guards):
        return None
    selected = guards[left : right + 1]
    if any(g.identity != tuple(identity) for g in selected):
        return None
    gaps = [b.ms - a.ms for a, b in zip(selected, selected[1:])]
    if max(gaps, default=0) > MAX_INTERVAL_MS or any(
        b.server < a.server or b.server - a.server > Decimal(MAX_INTERVAL_MS) / 1000
        for a, b in zip(selected, selected[1:])
    ):
        return None
    return {
        "first_byte": selected[0].byte,
        "last_byte": selected[-1].byte,
        "first_ms": selected[0].ms,
        "last_ms": selected[-1].ms,
        "max_interval_ms": max(gaps, default=0),
    }
