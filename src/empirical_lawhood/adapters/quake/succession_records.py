# SPDX-License-Identifier: MPL-2.0
"""Decode original E16 publications, receipt clocks and native movement records."""

import csv
import hashlib
import io
import json
import subprocess
from collections import defaultdict
from contextlib import contextmanager

from empirical_lawhood.adapters.quake.transfer_motion import HEADER, MOVE


@contextmanager
def opened(path):
    with subprocess.Popen(["zstd", "-qdc", path], stdout=subprocess.PIPE) as p:
        try:
            yield p.stdout
        finally:
            p.stdout.close()
            if p.wait() not in (0, -13):
                raise OSError(f"reading {path}")


def decoded(d, name, default=None):
    p = d / (name + ".zst")
    if not p.is_file():
        return default
    with opened(p) as stream:
        return json.load(stream)


def journals(d, prefix="events"):
    for p in sorted(d.glob(prefix + ".*.chunk.zst")):
        with opened(p) as stream:
            for line in stream:
                yield json.loads(line)


def physics(d):
    with opened(d / "apparatus.tsv.zst") as f:
        ticks = [
            {
                k: float(v)
                if k in ("time", "age", "az", "bz", "plate", "needle", "mono")
                else int(v)
                for k, v in r.items()
            }
            for r in csv.DictReader(io.TextIOWrapper(f), delimiter="\t")
        ]
    if any(i != r["frame"] for i, r in enumerate(ticks, 1)):
        raise ValueError("native frame discontinuity")
    return ticks


def carriage(ticks, source, integrations):
    if not integrations or not source:
        return None
    first, last = min(integrations), max(integrations)
    options = [
        r
        for r in ticks
        if first - 0.045 <= r["time"] <= last + 0.08 and r["choice"] >= 0
    ]
    if len(options) != 1:
        return None
    r = options[0]
    during = []
    for v in ticks[r["frame"] :]:
        if v["choice"] >= 0 or v["time"] > r["time"] + 1:
            break
        during.append(v)
    travel = max(
        (
            min(v["az"] - r["az"], v["plate"] - r["plate"])
            for v in during
            if v["aground"]
        ),
        default=0,
    )
    return dict(
        frame=r["frame"],
        grounded=bool(r["aground"]),
        trigger=r["trigger"],
        power=r["powered"],
        pulse=r["pulse"] if r["mode"] in (1, 2) else r["stroke"],
        source=source["stroke"],
        common_travel=travel,
        verified=bool(
            r["aground"]
            and r["powered"]
            and r["trigger"]
            and (r["pulse"] if r["mode"] in (1, 2) else r["stroke"]) == source["stroke"]
            and travel >= 4
        ),
    )


def verify_receipts(d, events):
    lookup = defaultdict(list)
    for r in events:
        if r["kind"] == "received-print":
            lookup[r["read_ns"]].append(r)
    verified = set()
    slots = {}
    for p in sorted(d.glob("raw-*.chunk.zst")):
        with opened(p) as stream:
            for line in stream:
                ns, raw = line.split(b" ", 1)
                at = int(ns)
                if at not in lookup and b'"ordinary_own_userid"' not in raw:
                    continue
                m = json.loads(raw)
                if (
                    m.get("ordinary_own_userid")
                    and m.get("ordinary_player_slot") is not None
                ):
                    slots[m["ordinary_own_userid"]] = m["ordinary_player_slot"]
                for r in lookup.get(at, ()):
                    packet = bytes.fromhex(m["packet_hex"])
                    if (
                        m["sequence"] == r["packet"]
                        and hashlib.sha256(packet).hexdigest() == r["packet_sha256"]
                        and any(
                            mark["sender"] == r["sender"]
                            and mark["offset"] == r["offset"]
                            and chr(packet[r["offset"]]) == r["letter"]
                            for mark in m.get("public_marks", ())
                        )
                    ):
                        verified.add((r["token"], r["packet"], r["offset"]))
    return verified


def native_moves(d):
    runs = defaultdict(list)
    with opened(d / "moves.bin.zst") as f:
        if f.read(len(HEADER)) != HEADER:
            raise ValueError("unknown original native move layout")
        n = 0
        while data := f.read(1024 * MOVE.size):
            for v in MOVE.iter_unpack(data):
                n += 1
                if v[1] != n:
                    raise ValueError("native movement sequence gap")
                if v[6] > 0 and v[8] > 0 and not v[13]:
                    runs[(v[0].decode(), v[3], v[5], v[6])].append(v[7])
    return runs
