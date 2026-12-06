# SPDX-License-Identifier: MPL-2.0
"""Investigator-only randomization, native tick access and pusher control."""

from bisect import bisect_left
from hashlib import sha256
import hmac
import json
import os
from pathlib import Path
import secrets
import struct
import time

from empirical_lawhood.adapters.quake.practice_custody import sealed_database as sealed_database
from empirical_lawhood.adapters.quake.public_marks import connect, digest, encoded

HEADER = struct.Struct("<4I2d")
LEGACY_LANE = struct.Struct("<6i16f")
LANE = struct.Struct("<6i19f2I")
SIZE = HEADER.size + 2 * LANE.size
ROLES = ("A", "B")
OPS = ("q", "x", "quiet")
LENGTHS = (108, 120, 132)


def launch_binding(pair, root):
    from empirical_lawhood.storage.numerical_provenance import implementation_binding
    from empirical_lawhood.adapters.quake.installation import digest_file

    from empirical_lawhood.adapters.quake.build_inputs import pair_operator_sources

    code = implementation_binding(root)
    return {
        "schema": "el.quake.gallery-launch.v1",
        "world": pair["world"],
        "git": code.observed_git_head,
        "source_sha256": code.code_sources_sha256,
        "dependencies_sha256": code.dependency_lock_sha256,
        "operator_programs": {name: digest_file(path) for name, path in pair_operator_sources(root).items()},
        "native_manifest": digest_file(Path(pair["native"])),
        "commitments": pair["gallery"]["commitments"],
        "pair": digest_file(Path(pair["work"]) / "pair.json"),
        "observers": {r: digest_file(Path(p)) for r, p in pair["observers"].items()},
    }


def draw(keys, stream, label, size):
    key = bytes.fromhex(keys[stream])
    limit = (1 << 256) // size * size
    for attempt in range(1000):
        n = int.from_bytes(
            hmac.digest(key, f"{label}/{attempt}".encode(), "sha256"), "big"
        )
        if n < limit:
            return n % size
    raise RuntimeError("uniform draw exhausted")


def schedule(keys):
    sham = draw(keys, "phase", "sham", 3)
    return {
        "side": draw(keys, "side", "A", 2),
        "lengths": [LENGTHS[draw(keys, "phase", f"length/{i}", 3)] for i in range(4)],
        "toggle": [i != sham for i in range(3)],
    }


def allocation(keys, stage, period, index):
    if stage == "boundary":
        order = ["q", "q", "x", "x"]
        for i in (3, 2, 1):
            j = draw(keys, "action", f"boundary/{period}/{i}", i + 1)
            order[i], order[j] = order[j], order[i]
        return ("probe", order[index], "held") if index < 4 else ("free", None, "held")
    label = f"{stage}/{period}"
    probe = index % 2 == draw(keys, "order", f"{label}/{index // 2}", 2)
    if not probe:
        return "free", None, "live"
    op = OPS[draw(keys, "action", f"{label}/{index}", 3)]
    drive = (
        "yoked"
        if stage == "regular" and draw(keys, "drive", f"{label}/{index}", 2)
        else "live"
    )
    return "probe", op, drive


def initialize(database, world, private):
    private.mkdir(mode=0o700)
    keys = {
        k: secrets.token_hex(32)
        for k in ("side", "phase", "order", "action", "drive", "donor")
    }
    commitments = {
        name: sha256(bytes.fromhex(key)).hexdigest() for name, key in keys.items()
    }
    db = connect(database)
    try:
        db.executescript("""
            CREATE TABLE gallery_plan(world PRIMARY KEY, keys TEXT, commitments TEXT);
            CREATE TABLE gallery_state(id INTEGER PRIMARY KEY CHECK(id=1), value TEXT);
            CREATE TABLE gallery_offers(issue INTEGER PRIMARY KEY, row TEXT NOT NULL);
            CREATE TABLE gallery_donors(first INTEGER PRIMARY KEY, row TEXT NOT NULL);
            CREATE TABLE gallery_journal(ordinal INTEGER PRIMARY KEY, kind TEXT, native REAL, row TEXT);
        """)
        state = {
            "stage": "discovery",
            "period": 0,
            "index": 0,
            "flipped": False,
            "lock": None,
            "extended": 0,
            "busy_until": 0,
            "turns": 0,
            "donor_cursor": 0,
            "instruction": 0,
            "boundary_at": None,
            "frozen": None,
        }
        with db:
            db.execute(
                "INSERT INTO gallery_plan VALUES(?,?,?)",
                (world, encoded(keys), encoded(commitments)),
            )
            put_state(db, state)
    finally:
        db.close()
    return commitments


def get_plan(db, world, commitments):
    row = db.execute("SELECT world,keys,commitments FROM gallery_plan").fetchone()
    keys = json.loads(row[1])
    if (
        row[0] != world
        or json.loads(row[2]) != commitments
        or {k: sha256(bytes.fromhex(v)).hexdigest() for k, v in keys.items()}
        != commitments
    ):
        raise ValueError("gallery commitment differs from selected world")
    return keys


def get_state(db):
    return json.loads(
        db.execute("SELECT value FROM gallery_state WHERE id=1").fetchone()[0]
    )


def put_state(db, state):
    db.execute("INSERT OR REPLACE INTO gallery_state VALUES(1,?)", (encoded(state),))


def journal(db, kind, now, **fields):
    db.execute(
        "INSERT INTO gallery_journal(kind,native,row) VALUES(?,?,?)",
        (kind, now, encoded(fields)),
    )


def decode(data):
    tick, instruction, mode, side, seconds, arrival = HEADER.unpack_from(data)
    lanes = []
    layout = LANE if len(data) == SIZE else LEGACY_LANE
    for i in range(2):
        v = layout.unpack_from(data, HEADER.size + i * layout.size)
        lanes.append(
            dict(
                player=v[0],
                ground=v[1],
                pointer=v[2],
                brush=v[3],
                body=v[4],
                onground=bool(v[5]),
                angles=v[6:8],
                position=v[8:11],
                bearing=v[11:14],
                tip=v[14:17],
                delayed=v[17],
                target=v[18],
                height=v[19],
                speed=v[20],
                command=v[21],
                velocity=v[22:25] if layout is LANE else None,
                obstruction=v[25] if layout is LANE else None,
                obstruction_count=v[26] if layout is LANE else None,
            )
        )
    return {
        "tick": tick,
        "time": seconds,
        "arrival": arrival,
        "instruction": instruction,
        "mode": mode,
        "A": lanes[side],
        "B": lanes[1 - side],
    }


class Ticks:
    def __init__(self, private):
        self.path = Path(private) / "ticks.bin"
        self._size = None

    @property
    def size(self):
        if self._size is None and self.path.exists() and self.path.stat().st_size:
            fmt = self.path.with_name("tick-format")
            if fmt.is_file() and fmt.read_text() != "gallery-le-248-v1\n":
                raise ValueError("unknown gallery tick format")
            self._size = SIZE if fmt.is_file() else HEADER.size + 2 * LEGACY_LANE.size
        return self._size or SIZE

    def count(self):
        return self.path.stat().st_size // self.size if self.path.exists() else 0

    def rows(self, first, last):
        if first < 1 or last < first:
            return []
        with self.path.open("rb") as f:
            f.seek((first - 1) * self.size)
            data = f.read((last - first + 1) * self.size)
        return [
            decode(data[i : i + self.size])
            for i in range(0, len(data) - self.size + 1, self.size)
        ]

    def tail(self):
        n = self.count()
        return self.rows(max(1, n - 1), n)

    def interval(self, start, end):
        n = self.count()
        if not n:
            return []
        with self.path.open("rb") as f:

            def stamp(index):
                f.seek(index * self.size)
                return HEADER.unpack(f.read(HEADER.size))[4]

            a = bisect_left(range(n), start, key=stamp)
            b = bisect_left(range(n), end, key=stamp)
        return self.rows(max(1, a), min(n, b + 1))


def settled(rows):
    return len(rows) >= 2 and all(
        abs(r["A"]["height"] - r["A"]["target"]) <= 0.25
        and abs(r["A"]["speed"]) <= 1
        and r["A"]["player"]
        and r["B"]["player"]
        for r in rows[-2:]
    )


def donors(db, ticks, state):
    first = state["donor_cursor"] + 1
    n = ticks.count()
    while n - first >= 2:
        rows = ticks.rows(first, min(n, first + 2048))
        if rows[-1]["time"] - rows[0]["time"] < 8:
            break
        end = bisect_left([r["time"] for r in rows], rows[0]["time"] + 8)
        rows = rows[: end + 1]
        state["donor_cursor"] = rows[-1]["tick"]
        first = state["donor_cursor"] + 1
        if not all(
            r["mode"] == 0
            and r["A"]["player"]
            and r["B"]["player"]
            and r["A"]["body"] == rows[0]["A"]["body"]
            and r["B"]["body"] == rows[0]["B"]["body"]
            for r in rows
        ):
            continue
        a = rows[0]["A"]
        row = {
            "first": rows[0]["tick"],
            "last": rows[-1]["tick"],
            "height": a["height"],
            "target": a["target"],
            "speed": a["speed"],
            "sha256": digest([(r["time"], r["A"]["target"]) for r in rows]),
        }
        db.execute(
            "INSERT OR IGNORE INTO gallery_donors VALUES(?,?)",
            (row["first"], encoded(row)),
        )


def choose_donor(db, keys, issue, tick):
    a = tick["A"]
    pool = [
        json.loads(r[0])
        for r in db.execute(
            "SELECT row FROM gallery_donors WHERE first<? ORDER BY first",
            (tick["tick"],),
        )
    ]
    fits = [
        d
        for d in pool
        if d["last"] < tick["tick"]
        and abs(d["height"] - a["height"]) <= 2
        and abs(d["target"] - a["target"]) <= 2
        and abs(d["speed"] - a["speed"]) <= 8
    ]
    if not fits:
        return None
    return fits[draw(keys, "donor", str(issue), len(fits))]


def command(db, private, ticks, state, mode, donor=None):
    tail = ticks.tail()
    if not tail:
        raise ValueError("no native gallery clock")
    seq = state["instruction"] + 1
    points = []
    if mode == "yoked":
        rows = ticks.rows(donor["first"], donor["last"])
        if donor["sha256"] != digest([(r["time"], r["A"]["target"]) for r in rows]):
            raise ValueError("selected donor bytes differ")
        points = [
            (r["time"] - rows[0]["time"], r["A"]["target"] - rows[0]["A"]["target"])
            for r in rows
        ]
    private = Path(private)
    tmp = private / "drive.tmp"
    with tmp.open("w") as f:
        print(seq, {"live": 0, "yoked": 1, "held": 2}[mode], len(points), file=f)
        for t, d in points:
            print(t, d, file=f)
        f.flush()
        os.fsync(f.fileno())
    os.replace(tmp, private / "drive")
    state["instruction"] = seq
    deadline = time.monotonic() + 0.20
    while time.monotonic() < deadline:
        tail = ticks.tail()
        if tail and tail[-1]["instruction"] == seq:
            journal(
                db,
                "drive",
                tail[-1]["time"],
                seq=seq,
                mode=mode,
                tick=tail[-1]["tick"],
                donor=donor,
            )
            return tail[-1]
        time.sleep(0.002)
    journal(
        db, "drive-unacknowledged", tail[-1]["time"], seq=seq, mode=mode, donor=donor
    )
    return None
