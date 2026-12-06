# SPDX-License-Identifier: MPL-2.0
"""Verify sealed E15 native events and replay the assigned lineage comparisons."""

import csv
import gzip
import json
from bisect import bisect_left, bisect_right
from collections import Counter, defaultdict
from copy import copy
from fractions import Fraction

from empirical_lawhood.adapters.quake.practice_custody import digest, read
from empirical_lawhood.adapters.quake.practice_world import arrangement
from empirical_lawhood.adapters.quake.transfer_motion import HEADER, MOVE
from empirical_lawhood.methods.practice_igus import PracticeIGUS


def events(d):
    for p in sorted(d.glob("events.*.gz")):
        with gzip.open(p, "rb") as f:
            for line in f:
                yield json.loads(line)


def seal_ok(d):
    seal = read(d / "seal.json")
    for name, row in seal["files"].items():
        file = d / name
        if file.stat().st_size != row["bytes"] or digest(file) != row["sha256"]:
            raise ValueError(f"changed original {file}")


def native_rows(d):
    with (d / "apparatus.tsv").open() as f:
        rows = [
            {
                k: (
                    float(v)
                    if k in ("time", "mono", "age", "plate", "az", "bz", "needle")
                    else int(v)
                )
                for k, v in row.items()
            }
            for row in csv.DictReader(f, delimiter="\t")
        ]
    if any(r["frame"] != i for i, r in enumerate(rows, 1)):
        raise ValueError("native tick discontinuity")
    return rows


def move_keys(d):
    keys = defaultdict(list)
    with (d / "moves.bin").open("rb") as f:
        if f.read(len(HEADER)) != HEADER:
            raise ValueError("unknown native movement layout")
        i = 0
        while data := f.read(MOVE.size):
            v = MOVE.unpack(data)
            i += 1
            if v[1] != i:
                raise ValueError("native move discontinuity")
            if v[6] > 0 and v[8] > 0 and not v[13]:
                keys[(v[0].decode(), v[5], v[6], v[4])].append(v[7])
    return keys


def raw_census(d):
    raw = {}
    for p in sorted(d.glob("raw-*.gz")):
        key = p.name.split(".")[0][4:]
        rec = raw.setdefault(
            key,
            {
                "count": 0,
                "last": 0,
                "prints": [],
                "own_slot": None,
                "world": None,
                "max_queue": 0,
            },
        )
        with gzip.open(p, "rb") as f:
            for line in f:
                ns, data = line.split(b" ", 1)
                m = json.loads(data)
                if m["sequence"] != rec["last"] + 1:
                    raise ValueError(f"raw prefix gap {p}")
                rec["last"] = m["sequence"]
                rec["count"] += 1
                if m.get("world_instance"):
                    rec["world"] = m["world_instance"]
                if m.get("ordinary_own_slot") is not None:
                    rec["own_slot"] = m["ordinary_own_slot"]
                q = m.get("transfer_native_queue", {})
                rec["max_queue"] = max(rec["max_queue"], q.get("peak_records", 0))
                for mark in m.get("public_marks", []):
                    lit = chr(bytes.fromhex(m["packet_hex"])[mark["offset"]])
                    rec["prints"].append([m["sequence"], mark["sender"], lit, int(ns)])
    return raw


def session(d):
    seal_ok(d)
    log = list(events(d))
    ticks = native_rows(d)
    times = [r["time"] for r in ticks]
    monotimes = [r["mono"] for r in ticks]

    def native(lo, hi):
        return ticks[bisect_left(times, lo) : bisect_right(times, hi)]

    moves = move_keys(d)
    raw = raw_census(d)
    choices = {r["decision"]["id"]: r for r in log if r["kind"] == "choice"}
    outcomes = {r["choice"]: r for r in log if r["kind"] == "outcome"}
    joins = {}
    releases = {}
    gen = Counter()
    sources = {}
    physical = []
    tests = []
    repairs = []
    attempts = []
    dispositions = Counter()
    for r in log:
        if r["kind"] == "entry":
            gen[r["role"]] += 1
            sources[r["person"]] = r["role"] + str(gen[r["role"]])
        if r["kind"] == "presentation" and r["assignment"]:
            n = r["assignment"]["n"]
            matching = [
                s
                for s in choices.values()
                if s.get("assignment")
                and s["assignment"]["n"] == n
                and s["assignment"]["send"] == r["assignment"]["send"]
            ]
            if len(matching) == 1:
                joins[
                    (
                        sources[
                            next(
                                p
                                for p in reversed(sources)
                                if sources[p].startswith("A")
                            )
                        ],
                        r["print_seq"],
                    )
                ] = matching[0]
    for cid, o in outcomes.items():
        d0 = choices.get(cid, {}).get("decision", {})
        if d0.get("mode") == "release":
            releases[d0["supplier"]] = o
    for cid, c in choices.items():
        d0 = c["decision"]
        o = outcomes.get(cid, {})
        effect = o.get("result") or {}
        receipt = o.get("receipt") or {}
        dispositions[receipt.get("status", "unresolved")] += 1
        if d0["mode"] == "contrast":
            tests.append(
                {
                    "choice": cid,
                    "phase": c["phase"],
                    "failure": d0["failed"],
                    "rivals": d0["rivals"],
                    "paths": d0.get("rival_paths"),
                    "result": effect.get("forecast_pass"),
                }
            )
        if d0.get("repair"):
            repairs.append(
                {
                    "choice": cid,
                    "phase": c["phase"],
                    "test": d0["repair"],
                    "question": (d0["question"] or {}).get("id"),
                    "changed": d0["act"] != d0.get("without_repair"),
                    "act": d0["act"],
                    "mode": d0["mode"],
                }
            )
        if c["role"] != "A" or d0["mode"] != "prepare" or d0["act"] not in ("u0", "u1"):
            continue
        q = d0["question"]
        if q["gate"] != 1:
            continue
        score = d0.get("direct_contacts", {})
        direct = d0.get("direct")
        acts = ("u0", "u1")
        prior = (
            direct in acts
            and all(a in score and score[a][1] >= 2 for a in acts)
            and Fraction(score[direct][0])
            > Fraction(score[acts[1 - acts.index(direct)]][0])
        )
        rank = bisect_right(monotimes, c["commit_ns"] / 1e9) - 1
        issued = ticks[rank] if rank >= 0 else None
        outcome = {
            "choice": cid,
            "phase": c["phase"],
            "person": c["person"],
            "question": q["id"],
            "prior": bool(prior),
            "mark_changed": d0.get("without_mark") != d0["act"],
            "direct": direct,
            "act": d0["act"],
        }
        attempts.append(outcome)
        src = joins.get((sources[c["person"]], d0["mark_origin"]))
        if not src or not issued:
            continue
        ass = src["assignment"]
        measured = ass.get("measured")
        outcome.update(
            arm=ass["arm"],
            supplier=src["decision"]["id"],
            delivered=True,
            measured=bool(measured),
        )
        if not measured:
            continue
        b = src["decision"]
        origin = next(
            (
                r
                for r in ticks[max(0, measured["frame"] - 1) : measured["frame"]]
                if r["frame"] == measured["frame"]
            ),
            None,
        )
        if not origin:
            continue
        first, last = (
            receipt.get("first_integration_server_time"),
            receipt.get("last_integration_server_time"),
        )
        slot = raw[sources[c["person"]]]["own_slot"]
        req = c["request"]
        movement = moves.get(
            (
                req["world_instance"],
                req["body_generation"],
                req["request_sequence"],
                slot,
            ),
            [],
        )
        available = any(
            z[0] == d0["mark_origin"] and z[1] == "EL-B" and z[3] < c["commit_ns"]
            for z in raw[sources[c["person"]]]["prints"]
        )
        # The first diagnostic contact of this hidden period excludes even an
        # earlier failed contact from which the recipient could infer the setting.
        period_start = rank
        while period_start > 0 and ticks[period_start - 1]["seed"] == issued["seed"]:
            period_start -= 1
        earlier = any(
            r["choice"] >= 0 and r["powered"] for r in ticks[period_start : rank + 1]
        )
        pre = native(issued["time"] - 0.5, issued["time"])
        stationary = bool(
            pre
            and max(r["az"] for r in pre) - min(r["az"] for r in pre) < 1
            and issued["aground"]
        )
        clean = (
            stationary
            and not earlier
            and issued["seed"] == origin["seed"]
            and issued["stroke"] == origin["stroke"]
        )
        response = (
            native(first - 0.05, last + 0.08)
            if first is not None and last is not None and movement
            else []
        )
        switches = [
            r
            for r in response
            if r["choice"] == acts.index(d0["act"])
            and r["trigger"]
            and r["stroke"] == origin["stroke"]
        ]
        carried = False
        for sw in switches:
            for t in native(sw["time"], sw["time"] + 1):
                if t["frame"] > sw["frame"] and t["choice"] >= 0:
                    break
                if (
                    sw["aground"]
                    and t["aground"]
                    and min(t["az"] - sw["az"], t["plate"] - sw["plate"]) >= 4
                ):
                    carried = True
                    break
        rel = (releases.get(cid) or {}).get("result") or {}
        outcome.update(
            before_feedback=clean and available,
            choice_integrated=bool(movement),
            measured_side=origin["active"] ^ issued["reverse"],
            opposed=bool(
                prior
                and direct != d0["act"]
                and acts.index(d0["act"]) == (origin["active"] ^ issued["reverse"])
            ),
            reporter_changed=b["act"] != b["without_probe"],
            learned_reporting=b["act"] != b.get("without_binding")
            and bool(b.get("witnesses")),
            carried=carried,
            ordinary_rise=bool(effect.get("ok") and effect["gate"] == 1),
            release=rel.get("id"),
            dose_matched=rel.get("dose_match", False),
            downstream=rel.get("receiver"),
        )
        if (
            all(
                outcome.get(k)
                for k in (
                    "opposed",
                    "mark_changed",
                    "reporter_changed",
                    "learned_reporting",
                    "before_feedback",
                    "carried",
                    "ordinary_rise",
                    "dose_matched",
                )
            )
            and outcome["downstream"] is not None
            and ass["arm"] == "live"
        ):
            physical.append(outcome)
    report = {
        "tag": d.name,
        "stages": read(d / "recorded.json")["stages"],
        "choices": len(choices),
        "outcomes": len(outcomes),
        "dispositions": dict(dispositions),
        "assignments": sum(bool(r["assignment"]) for r in choices.values()),
        "arms": dict(
            Counter(r["assignment"]["arm"] for r in choices.values() if r["assignment"])
        ),
        "received_assignments": len(joins),
        "native_triggers": sum(r["trigger"] for r in ticks),
        "presentations": sum(r["kind"] == "presentation" for r in log),
        "physically_measured_reports": sum(
            bool((r["assignment"] or {}).get("measured")) for r in choices.values()
        ),
        "tape_withheld": sum(r["kind"] == "comparison-withheld" for r in log),
        "total_decisions": len(choices)
        + sum(r["kind"] == "comparison-withheld" for r in log),
        "conventions": [r for r in log if r["kind"] == "convention-review"],
        "missing_or_unconfirmed": sum(
            not ((r.get("result") or {}).get("ok")) for r in outcomes.values()
        ),
        "attempts": attempts,
        "complete_disagreements": physical,
        "tests": tests,
        "repairs": repairs,
        "fresh_entries": [
            {
                "role": r["role"],
                "person": r["person"],
                "imported": r["imported"],
                "rows": len(r["initial"]["rows"]),
            }
            for r in log
            if r["kind"] == "entry"
        ],
        "challenges": [r for r in log if r["kind"] == "challenge-allocation"],
        "raw": {
            k: {i: j for i, j in v.items() if i != "prints"} for k, v in raw.items()
        },
    }
    if d.name.endswith("communication"):
        tape = read(d / "reply-tape.json")["rows"]
        start = next(r for r in log if r["kind"] == "native-phase-start")
        t0 = next(r["mono"] for r in ticks if r["seq"] == start["seq"])
        prints = [r for r in log if r["kind"] == "presentation"]
        aligned = len(tape) == len(prints) and all(
            s["donor"]["letter"] == p["letter"] for s, p in zip(tape, prints)
        )
        errors = (
            [p["received_ns"] / 1e9 - t0 - s["offset"] for s, p in zip(tape, prints)]
            if aligned
            else []
        )
        report["reply_control"] = {
            "scheduled": len(tape),
            "received": len(prints),
            "ordered_bytes_equal": aligned,
            "other_occasions": sum(s["different_occasion"] for s in tape),
            "other_periods": sum(s["other_period"] for s in tape),
            "within_250ms": sum(abs(e) <= 0.25 for e in errors),
            "maximum_abs_error_s": max(map(abs, errors), default=None),
        }
    if d.name.endswith(("preserved", "shuffled")):
        spec = read(d / "spec.json")
        expected = arrangement(spec["entry"]["founder"], spec["arm"])
        material = ticks[next(i for i, r in enumerate(ticks) if r["seq"] == 1)]
        report["material"] = {
            "restored": all(material[k] == v for k, v in expected.items()),
            "founder": spec["entry"]["founder"],
            "actual": {k: material[k] for k in expected},
            "changed": expected != spec["entry"]["founder"],
            "object_dependent_choices": [
                k
                for k, v in choices.items()
                if v["decision"]["act"] != v["decision"]["without_objects"]
            ],
        }
    return report


def series(path):
    header = read(path / "series-seal.json")
    if digest(path / "config.json") != header["config_sha256"]:
        raise ValueError("series configuration differs")
    cfg = read(path / "config.json")
    worlds = {}
    for tag, h in header["seals"].items():
        d = path / "worlds" / tag
        if digest(d / "seal.json") != h:
            raise ValueError(f"seal differs for {tag}")
        worlds[tag] = session(d)
    return {
        "units": len(cfg["schedule"]),
        "disposable": cfg["disposable"],
        "worlds": worlds,
    }


def replay(directory):
    """Use precisely the delivered actor port, including peer turnover and withholding."""
    actors = {}
    choices = {}
    checked = 0
    corrections = []
    for r in events(directory):
        kind = r["kind"]
        if kind == "entry":
            for a in actors.values():
                a.waiting = None
                a.recent_mark = None
            actors[r["person"]] = PracticeIGUS(r["initial"]["seed"], r["initial"])
        if kind in ("choice", "comparison-withheld"):
            a = actors[r["person"]]
            d = r["decision"]
            if d["mode"] == "commissioning":
                return {"fixture": True}
            v = r["obs"]
            if (
                d.get("repair")
                or r["person"] in ("E", "U", "V")
                and d["act"] != d["without_objects"]
            ):
                specific = []
                for k in v["objects"]:
                    alt = copy(a).choose(
                        {
                            **v,
                            "objects": {
                                key: z for key, z in v["objects"].items() if key != k
                            },
                        }
                    )
                    if alt["act"] != d["act"]:
                        specific.append(k)
                corrections.append(
                    {
                        "choice": d["id"],
                        "person": r["person"],
                        "phase": r["phase"],
                        "act": d["act"],
                        "question": (d["question"] or {}).get("id"),
                        "repair": d.get("repair"),
                        "changed_without_repair": d["act"] != d["without_repair"],
                        "specific_scene_coordinates": specific,
                    }
                )
            actual = a.choose(v)
            if actual != d:
                raise ValueError(
                    f"decision replay differs at {directory.name}/{d['id']}"
                )
            choices[d["id"]] = d
            checked += 1
        if kind == "outcome" and r.get("result") is not None:
            a = actors[r["person"]]
            d = choices[r["choice"]]
            rc = r["receipt"]
            ms = rc.get("server_applied_ms", 0)
            ok = (
                rc.get("ordinary_command_dispatched", False)
                if d["act"] in ("x", "q")
                else ms > 0
            )
            row = a.finish(r["obs"], {"ok": ok, "ms": ms})
            if {
                k: v
                for k, v in r["result"].items()
                if k not in ("applied", "end_server")
            } != row:
                raise ValueError(
                    f"outcome replay differs at {directory.name}/{d['id']}"
                )
    return {
        "replayed_decisions": checked,
        "correction_and_material_witnesses": corrections,
    }


def slots(directory, stage):
    rows = list(events(directory))
    ticks = native_rows(directory)
    times = [r["mono"] for r in ticks]
    use = [
        r
        for r in rows
        if r["kind"] == "choice" and r["role"] == "A" and r["phase"] == stage
    ]
    closes = {r["choice"]: r for r in rows if r["kind"] == "outcome"}
    released = {
        r["decision"]["supplier"]: closes.get(r["decision"]["id"], {})
        for r in use
        if r["decision"]["mode"] == "release"
    }
    start = next(
        r for r in rows if r["kind"] == "native-phase-start" and r["phase"] == stage
    )
    t0 = next(v["mono"] for v in ticks if v["seq"] == start["seq"])
    prints = [r for r in rows if r["kind"] == "presentation" and r["phase"] == stage]
    out = {}
    for p in prints:
        seq = p["print_seq"]
        v = {
            "seq": seq,
            "letter": p["letter"],
            "offset": p["received_ns"] / 1e9 - t0,
            "decision": None,
        }
        out[seq] = v
        # One pre-specified first decision for a receipt; a later promising
        # re-use of the letter cannot replace an early failure or ineligible use.
        row = next(
            (
                r
                for r in use
                if r["commit_ns"] > p["received_ns"]
                and r["commit_ns"] - p["received_ns"] <= 4e9
            ),
            None,
        )
        if not row:
            continue
        d = row["decision"]
        tick = ticks[bisect_right(times, row["commit_ns"] / 1e9) - 1]
        result = closes.get(d["id"], {}).get("result") or {}
        rel = released.get(d["id"], {}).get("result") or {}
        counts = d.get("direct_contacts", {})
        prior = d.get("direct")
        from fractions import Fraction

        direct = (
            prior in ("u0", "u1")
            and all(counts.get(a, [0, 0])[1] >= 2 for a in ("u0", "u1"))
            and (
                Fraction(counts[prior][0])
                > Fraction(counts["u1" if prior == "u0" else "u0"][0])
            )
        )
        v.update(
            decision=d["id"],
            mark_used=d["mark_origin"] == seq and d["act"] != d["without_mark"],
            question=(d["question"] or {}).get("id"),
            preparation=d["mode"] == "prepare" and d["question"]["gate"] == 1,
            supported_direct=direct,
            opposed=bool(direct and int(prior[1]) != tick["active"] ^ tick["reverse"]),
            current_contact=tick["active"] ^ tick["reverse"],
            selected=d["act"],
            selected_current=d["act"] == f"u{tick['active'] ^ tick['reverse']}",
            exposed=result.get("ok", False),
            received_rise=result.get("gate") == 1,
            release=rel.get("id"),
            downstream=rel.get("receiver"),
            dose_matched=rel.get("dose_match", False),
        )
    return out


def assess(path):
    # The original reader verifies every raw, decision, native and MVD byte.
    base = series(path)
    results = []
    for tag, ref in base["worlds"].items():
        if not tag.endswith("-parent"):
            continue
        prefix = tag.split("-")[0]
        dirs = {
            s: path / "worlds" / (prefix + "-" + s)
            for s in ("parent", "communication", "preserved", "shuffled")
        }
        parent = slots(dirs["parent"], "founders")
        comp = slots(dirs["communication"], "communication")
        tape = read(dirs["communication"] / "reply-tape.json")["rows"]
        recs = list(comp.values())
        equal = len(recs) == len(tape) and all(
            c["letter"] == s["donor"]["letter"] for c, s in zip(recs, tape)
        )
        pairs = []
        for i, t in enumerate(tape):
            f = parent[t["slot_seq"]]
            c = recs[i] if equal else None
            timed = c is not None and abs(c["offset"] - f["offset"]) <= 0.25
            pairs.append(
                {
                    "founder": f,
                    "control": c,
                    "donor_seq": t["donor"]["seq"],
                    "other_period": t["other_period"],
                    "timed": timed,
                    "comparable": bool(
                        timed
                        and t["other_period"]
                        and f.get("preparation")
                        and c.get("preparation")
                        and f.get("opposed")
                        and c.get("opposed")
                    ),
                }
            )
        results.append(
            {
                "lineage": prefix,
                "matched_receipts": pairs,
                "native_chains": ref["complete_disagreements"],
                "allocated_challenge": ref["challenges"],
                "rival_tests": ref["tests"],
                "later_repairs": ref["repairs"],
                "personal_replays": {s: replay(d) for s, d in dirs.items()},
            }
        )
    return {
        "series_seal": digest(path / "series-seal.json"),
        "founder_units": base["units"],
        "disposable": base["disposable"],
        "lineages": results,
    }
