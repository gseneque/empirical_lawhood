# SPDX-License-Identifier: MPL-2.0
"""Prospective allocation, native controls and private apparatus evidence for E15."""

from collections import Counter
import random


STAGES = {
    "founders": (120, 16, 600),
    "first_successor": (72, 8, 300),
    "successors": (88, 10, 330),
    "challenge": (112, 12, 420),
    "newcomer": (64, 8, 240),
    "strangers": (72, 8, 300),
}


def schedule(seed, count=6):
    rng = random.Random(seed)
    # Start with two unlinked candidate donor lineages. Two allocations per arm.
    first = ["sham", "physical"]
    rng.shuffle(first)
    rest = ["physical", "partner", "partner", "sham"]
    rng.shuffle(rest)
    result = []
    for i, arm in enumerate((first + rest)[:count]):
        init = {
            "active": rng.randrange(2),
            "seed": rng.getrandbits(32),
            "contacts": 0,
            "threshold": 4,
            "age": 0.0,
            "pin0": 0,
            "pin1": 0,
        }
        forks = ["preserved", "shuffled"]
        rng.shuffle(forks)
        result.append(
            {
                "lineage": i + 1,
                "challenge": arm,
                "side": rng.randrange(2),
                "initial": init,
                "forks": forks,
                "actor_seed": rng.getrandbits(62),
                "allocation_seed": rng.getrandbits(62),
            }
        )
    return result


def arrangement(snapshot, arm):
    x = dict(snapshot)
    if arm == "shuffled":
        x["pin0"], x["pin1"] = x["pin1"], x["pin0"]
    return x


def instruction(path, seq, run, reverse, state):
    fields = [
        seq,
        int(run),
        int(reverse),
        state["active"],
        state["seed"],
        state["contacts"],
        state["threshold"],
        state["age"],
        state["pin0"],
        state["pin1"],
    ]
    temp = path.with_suffix(".next")
    temp.write_text(" ".join(map(str, fields)) + "\n")
    temp.replace(path)


class Ticks:
    def __init__(self, path):
        self.file = path.open()
        self.fields = self.file.readline().rstrip().split("\t")
        self.row = None
        self.first_by_seq = {}
        self.events = []
        self.powered = 0
        self.seen = set()

    def update(self):
        while True:
            pos = self.file.tell()
            line = self.file.readline()
            if not line.endswith("\n"):
                self.file.seek(pos)
                break
            fields = line.split()
            if len(fields) != len(self.fields):
                raise ValueError("invalid native tick width")
            row = {
                k: (
                    float(v)
                    if k in ("time", "mono", "age", "plate", "az", "bz", "needle")
                    else int(v)
                )
                for k, v in zip(self.fields, fields)
            }
            if self.row and row["frame"] != self.row["frame"] + 1:
                raise ValueError("native tick gap")
            self.row = row
            self.first_by_seq.setdefault(row["seq"], row)
            if row["probe"] >= 0 or row["choice"] >= 0:
                self.events.append(row)
                if row["powered"] and row["stroke"] not in self.seen:
                    self.seen.add(row["stroke"])
                    self.powered += 1
        self.events = self.events[-512:]

    def snapshot(self):
        r = self.row
        if r["run"] or r["latched"] or abs(r["plate"]) > 0.001 or r["needle"] != 112:
            raise ValueError("founder material boundary has residual motion or power")
        return {
            k: r[k]
            for k in ("active", "seed", "contacts", "threshold", "age", "pin0", "pin1")
        }


def measured_report(d, outcomes, ticks):
    row = outcomes.get(d.get("probe_origin"))
    if not row or not row.get("ok") or not row.get("motion") or not row.get("applied"):
        return None
    lo, hi = row["applied"], row["end_server"]
    candidates = [r for r in ticks if lo - 0.045 <= r["time"] <= hi and r["probe"] >= 0]
    if len(candidates) != 1:
        return None
    r = candidates[0]
    if row["motion"][:2] != [str(r["needle_id"]), 2] or row["motion"][2] != r["read"]:
        return None
    return {
        "active": r["active"],
        "stroke": r["stroke"],
        "frame": r["frame"],
        "time": r["time"],
        "source": row["id"],
        "read": r["read"],
        "probe": r["probe"],
    }


def convention(rows):
    # One measured occasion supplies at most one vote for a letter.
    seen = set()
    bins = [Counter(), Counter()]
    acquired = [[], []]
    used = [[], []]
    for row in rows:
        if not row.get("measured") or row["arm"] != "live" or not row.get("received"):
            continue
        r = row["measured"]
        if r["stroke"] in seen:
            continue
        seen.add(r["stroke"])
        bins[r["active"]][row["original"]] += 1
        if row.get("learned"):
            acquired[r["active"]].append((row["original"], row["choice"]))
        if row.get("used_by"):
            used[r["active"]].append((row["original"], row["used_by"]))
    values = []
    for counts in bins:
        if sum(counts.values()) < 3:
            return None
        best, n = counts.most_common(1)[0]
        if 4 * n < 3 * sum(counts.values()):
            return None
        values.append(best)
    if (
        len(set(values)) != 2
        or not all(any(l == values[i] for l, _ in acquired[i]) for i in (0, 1))
        or not any(l == values[i] for i in (0, 1) for l, _ in used[i])
    ):
        return None
    return {
        "code": values,
        "counts": [dict(v) for v in bins],
        "learned_reports": acquired,
        "recipient_uses": used,
    }


def reply_tape(received, seed):
    """A permutation of genuine receipt bytes, issued at their original offsets.

    Rotating sorted period groups by the largest group length deranges periods
    whenever a complete derangement exists. Surplus same-period matches remain
    listed as uninformative. No response is fabricated or dropped.
    """
    if not received:
        return []
    rng = random.Random(seed)
    groups = {}
    for i, r in enumerate(received):
        groups.setdefault(r["period"], []).append(i)
    pools = list(groups.values())
    rng.shuffle(pools)
    for g in pools:
        rng.shuffle(g)
    order = [n for g in pools for n in g]
    offset = max(map(len, pools)) % len(order) or (1 if len(order) > 1 else 0)
    pairing = {idx: order[(n + offset) % len(order)] for n, idx in enumerate(order)}
    return [
        {
            "offset": r["offset"],
            "slot_seq": r["seq"],
            "donor": received[pairing[i]],
            "slot_period": r["period"],
            "other_period": r["period"] != received[pairing[i]]["period"],
            "different_occasion": i != pairing[i],
        }
        for i, r in enumerate(received)
    ]
