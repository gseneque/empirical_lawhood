# SPDX-License-Identifier: MPL-2.0
"""Verify the E18 choices and scores against their sealed native records."""

import gzip
import json
import tempfile
from collections import defaultdict
from pathlib import Path

from empirical_lawhood.adapters.quake.practice_custody import digest, packed, read
from empirical_lawhood.adapters.quake.stock_live import sample
from empirical_lawhood.adapters.quake.stock_readout import assess, events
from empirical_lawhood.api.quake_stock_reel import unpack
from empirical_lawhood.methods.stock_igus import Inquirer


def decisions(rows, mode):
    actors, pending, sources = {}, {}, defaultdict(dict)
    count = 0
    for row in rows:
        kind = row["kind"]
        if kind == "entry":
            actors[row["person"]] = Inquirer(row["seed"])
        elif kind == "successor-ties":
            actors["D" if "D" in actors else "B"].rng.seed(row["seed"])
        elif kind == "body-boundary":
            actors[row["person"]].boundary()
        elif kind == "choice":
            person, c = row["person"], dict(row["row"], role=row["role"])
            actor = actors[person]
            word = c["word"]
            replay = actor.choose(
                c["id"], c["sample"], [word] if word else [], mode in ("coop", "tdm")
            )
            if any(c[k] != v for k, v in replay.items()):
                raise ValueError(f"Choice differs at {c['id']}")
            stream = (c["role"], int(c["id"].split(".")[1]))
            sources[stream][c["sample"]["seq"]] = (
                "sample",
                c["sample"],
                c["commit_ns"],
            )
            if word:
                sources[stream][word["seq"]] = ("word", word, c["commit_ns"])
            pending[c["id"]] = c
            count += 1
        elif kind == "outcome":
            c = pending.pop(row["id"])
            actor = actors[row["person"]]
            if (
                actor.finish(c, row["end"], row["receipt"], row["result"]["covered"])
                != row["result"]
            ):
                raise ValueError(f"Ordinary return differs at {c['id']}")
            if row["result"]["covered"]:
                stream = (c["role"], int(c["id"].split(".")[1]))
                sources[stream][row["end"]["seq"]] = ("end", row["end"], row["mono_ns"])
    if pending:
        raise ValueError("Closed world has open choices")
    return count, sources


def raw_inputs(room, manifest, work, sources):
    verified = 0
    for (role, gen), refs in sources.items():
        for name in sorted(manifest["files"]):
            if not (name.startswith(f"raw-{role}{gen}.") and name.endswith(".gz")):
                continue
            p = work / "stream.gz"
            unpack(room, name, p)
            with gzip.open(p, "rb") as stream:
                for line in stream:
                    ns, raw = line.split(b" ", 1)
                    m = json.loads(raw)
                    ref = refs.pop(m["sequence"], None)
                    if not ref:
                        continue
                    kind, value, cutoff = ref
                    if kind == "word":
                        import hashlib

                        datagram = bytes.fromhex(m["packet_hex"])
                        if (
                            hashlib.sha256(datagram).hexdigest()
                            != value["packet_sha256"]
                            or chr(datagram[value["offset"]]) != value["letter"]
                            or int(ns) != value["ns"]
                            or not any(
                                x["sender"] == value["sender"]
                                and x["channel"] == value["channel"]
                                and x["offset"] == value["offset"]
                                for x in m["public_marks"]
                            )
                        ):
                            raise ValueError("Ordinary message differs")
                    else:
                        if not int(ns) <= value["ns"] <= cutoff:
                            raise ValueError(
                                "State lies outside its receipt and commitment bracket"
                            )
                        m["_stock_receive_ns"] = value["ns"]
                        current = sample(m)
                        if any(current[k] != v for k, v in value.items()):
                            raise ValueError(
                                "Projected sample differs from raw ordinary state"
                            )
                    verified += 1
        if refs:
            raise ValueError("Missing ordinary sequences")
    return verified


def verify(archive):
    import empirical_lawhood

    cfg = read(archive / "config.json")
    binding = Path(cfg["binding"])
    if digest(binding) != cfg["binding_sha256"]:
        raise ValueError("Changed release binding")
    src = Path(empirical_lawhood.__file__).resolve().parent
    bound = read(binding)["files"]
    for filename in (
        "methods/stock_igus.py",
        "adapters/quake/stock_live.py",
        "adapters/quake/stock_readout.py",
    ):
        if (
            digest(src / filename)
            != bound[str(binding.parent / "src/empirical_lawhood" / filename)]
        ):
            raise ValueError(f"Verifier must use the bound {filename}")
    series = read(archive / "series-seal.json")
    if (
        digest(archive / "schedule.json") != series["schedule"]
        or digest(archive / "readout.json") != series["readout"]
    ):
        raise ValueError("Series summary differs")
    counts = {}
    for spec in read(archive / "schedule.json"):
        tag = spec["tag"]
        room = archive / "worlds" / tag
        if digest(room / "seal.json") != series["worlds"][tag]:
            raise ValueError(f"Changed world seal {tag}")
        manifest = read(room / "seal.json")
        if manifest["interrupted"]:
            counts[tag] = {"status": "interrupted"}
            continue
        with tempfile.TemporaryDirectory(prefix="stock-audit-") as tmp:
            work = Path(tmp)
            for name in manifest["files"]:
                if (
                    name in ("recorded.json", "clocks.txt", "apparatus.tsv")
                    or name.startswith("events.")
                    and name.endswith(".gz")
                ):
                    unpack(room, name, work / name)
            original = read(work / "recorded.json")
            raw = {k: original[k] for k in ("phases", "cutoff_ns")}
            if packed(assess(spec, raw, work)) != packed(original):
                raise ValueError(f"Native scoring differs for {tag}")
            number, sources = decisions(events(work), spec["mode"])
            counts[tag] = dict(
                status="closed",
                choices=number,
                ordinary_records=raw_inputs(room, manifest, work, sources),
            )
    return counts
