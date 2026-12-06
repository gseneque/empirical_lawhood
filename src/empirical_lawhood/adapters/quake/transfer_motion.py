# SPDX-License-Identifier: MPL-2.0
"""Read observer-only pre/post player-physics operands at native precision."""

from bisect import bisect_left
from pathlib import Path
from struct import Struct

from empirical_lawhood.methods.online_receivers import evaluate

HEADER = b"ELMOVE1\n" + bytes.fromhex("78563412")
MOVE = Struct("<32s6id10i12f")


class NativeMoves:
    def __init__(self, path):
        self.path = Path(path)
        with self.path.open("rb") as f:
            if f.read(len(HEADER)) != HEADER:
                raise ValueError("unknown native move encoding or endianness")
        self.count, self.trailing = divmod(
            self.path.stat().st_size - len(HEADER), MOVE.size
        )

    def interval(self, lo, hi):
        with self.path.open("rb") as stream:

            def row(i):
                stream.seek(len(HEADER) + i * MOVE.size)
                v = MOVE.unpack(stream.read(MOVE.size))
                if v[1] != i + 1:
                    raise ValueError("native move ordinal discontinuity")
                return v

            first = bisect_left(range(self.count), lo, key=lambda i: row(i)[7])
            last = bisect_left(range(self.count), hi + 1e-9, key=lambda i: row(i)[7])
            return [row(i) for i in range(first, last)]

    def relative_change(self, watch, request, first, last):
        term = watch["term"]
        parts = term["source"].split(".")
        if (
            len(parts) != 4
            or parts[0] != "r1"
            or parts[-1] not in ("0", "1")
            or not parts[1].isdigit()
        ):
            return None
        left, right = watch["prior_location"], watch["hit_location"]
        world = left["world"].encode()
        own = left["identity"]
        if not own:
            return None
        axis = int(parts[-1])
        slot = int(parts[1])
        lo, hi = map(float, (left["server_time"], right["server_time"]))
        rows = self.interval(min(first, lo) - 0.20, hi)
        other = [v for v in rows if v[0] == world and v[4] == slot]
        observer = [
            v for v in rows if v[0] == world and v[3] == own[2] and v[5] == left["body"]
        ]
        if (
            not observer
            or not other
            or own[1] == slot
            or len({(v[2], v[3], v[5]) for v in other}) != 1
        ):
            return None
        if max(v[21 + axis] for v in observer) - min(
            v[18 + axis] for v in observer
        ) > 0.125 or any(
            abs(v[21 + axis] - observer[0][18 + axis]) > 0.125 for v in observer
        ):
            return None
        if any(
            b[7] - a[7] > 0.20
            for actor in (other, observer)
            for a, b in zip(actor, actor[1:])
        ):
            return None
        before = next((v for v in reversed(other) if v[7] <= lo), None)
        if (
            before is None
            or hi - other[-1][7] > 0.20
            or hi - observer[-1][7] > 0.20
            or lo - before[7] > 0.20
        ):
            return None
        inputs = [
            v for v in other if first <= v[7] <= last and v[6] == request and v[8] > 0
        ]
        if not inputs or abs(inputs[0][24]) > 0.125 or abs(inputs[0][25]) > 0.125:
            return None
        key = inputs[0][1]
        start = observer[0][18 + axis]
        a, b = before[21 + axis] - start, other[-1][21 + axis] - start
        if (
            abs(a - float(watch["prior"]["value"])) > 0.25
            or abs(b - float(watch["hit"]["value"])) > 0.25
            or not evaluate(term, a, b)
            or evaluate(term, a, a)
        ):
            return None
        relevant = [v for v in other if lo < v[7] <= hi]
        if not relevant or any(
            v[13] or not v[14] or not v[15] or v[16] or v[17] for v in relevant
        ):
            return None
        for v in relevant:
            old, new = v[18 + axis] - start, v[21 + axis] - start
            if evaluate(term, old, new):
                if (
                    v[1] < key
                    or v[6] != request
                    or not (v[9] or v[10])
                    or not first <= v[7] <= last
                    or abs(new - old) <= 0.125
                ):
                    return None
                return {
                    "status": "attributed",
                    "mechanism": "native-player-input-from-rest",
                    "source_body": v[5],
                    "source_user": v[3],
                    "source_slot": v[4],
                    "native_request": request,
                    "native_ordinals": [key, v[1]],
                    "native_time": v[7],
                    "native_operands": [old, new],
                    "units": "Quake units",
                    "signed_input": list(v[9:13]),
                    "observer_coordinate": start,
                }
        return None
