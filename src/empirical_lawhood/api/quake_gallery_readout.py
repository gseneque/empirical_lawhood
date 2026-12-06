# SPDX-License-Identifier: MPL-2.0
"""The preregistered E11 comparison, including failed assignments and attributable free uses."""

from collections import Counter, defaultdict
from fractions import Fraction
import json
from math import dist

from empirical_lawhood.adapters.quake import gallery_world as world
from empirical_lawhood.adapters.quake.public_marks import digest, encoded
from empirical_lawhood.api.quake_public_readout import public_readout
from empirical_lawhood.methods.online_receivers import evaluate


def indexed(db):
    events = defaultdict(list)
    for role, cp, kind, raw in db.execute(
        "SELECT role,checkpoint,kind,row FROM evidence ORDER BY role,checkpoint,idx"
    ):
        events[kind].append({**json.loads(raw), "observer": role, "checkpoint": cp})
    return events


def spatial(term, tick):
    source = term["source"]
    a, b = tick["A"], tick["B"]
    if source == "s2":
        return a["position"][2]
    if source == "s5" and a.get("velocity") is not None:
        return a["velocity"][2]
    parts = source.split(".")
    if len(parts) != 4 or parts[-1] != "2":
        return None
    slot = int(parts[1])
    for p in (a, b):
        if parts[0] == "r1" and slot == p["player"] - 1:
            return p["position"][2] - a["position"][2]
        if parts[0] == "r2" and slot == p["brush"]:
            return p["height"] - a["position"][2]
        if parts[0] == "r2" and slot == p["pointer"]:
            return p["tip"][2] - a["position"][2]
    return None


def physical(offer, outcome, send, receipt, ticks):
    if not outcome or not outcome["assessment"]["g"]:
        return "no-covered-first-return"
    if not send or send["disposition"] != "one-way-use":
        return "no-unique-peer-contact"
    times = [
        receipt.get(k)
        for k in ("first_integration_server_time", "last_integration_server_time")
    ]
    g = outcome["gate"]
    left, right = g.get("prior_location"), g.get("hit_location")
    if not left or not right or not all(v is not None for v in times):
        return "missing-clock-join"
    first, last = map(float, times)
    if not (
        left["world"] == right["world"] == receipt.get("request_world_instance")
        and left["body"] == right["body"]
    ):
        return "cross-scope"
    if left["server_time"] is None or right["server_time"] is None:
        return "missing-clock-join"
    lo, hi = float(left["server_time"]), float(right["server_time"])
    if hi <= first:
        return "return-before-peer-integration"
    rows = ticks.interval(first - 0.25, hi + 0.05)
    if len(rows) < 3 or rows[0]["time"] > first or rows[-1]["time"] < hi:
        return "native-coverage"
    if any(
        r["mode"] != 0 or not r["B"]["player"] or r["A"]["body"] != right["body"]
        for r in rows
    ):
        return "drive-or-body-scope"
    if any(b["time"] - a["time"] > 0.20 for a, b in zip(rows, rows[1:])):
        return "native-gap"
    motion = [
        (a, b)
        for a, b in zip(rows, rows[1:])
        if dist(a["B"]["bearing"], b["B"]["bearing"]) > 1e-5
    ]
    changes = [(a, b) for a, b in motion if a["time"] <= last and b["time"] >= first]
    if not changes or len(changes) != len(motion):
        return "ambiguous-source-bearing"
    before, after = changes[0]
    pointers = [
        r
        for r in rows
        if r["tick"] == after["tick"] + 1
        and dist(after["B"]["tip"], r["B"]["tip"]) > 0.01
    ]
    driven = [
        (a, b)
        for a, b in zip(rows, rows[1:])
        if b["time"] >= after["time"] + 0.749
        and a["time"] <= changes[-1][1]["time"] + 0.751
        and abs(b["A"]["delayed"] - a["A"]["delayed"]) > 0.01
    ]
    if not pointers or not driven:
        return "no-ordered-pointer-and-drive"
    entry = driven[0][1]
    if any(
        abs(r["A"]["speed"]) > 1 or abs(r["A"]["target"] - r["A"]["height"]) > 0.25
        for r in rows
        if before["time"] <= r["time"] < entry["time"]
    ):
        return "already-moving-floor"
    term = offer["authored"]["leaf"]["gate"]
    previous_value = float(g["prior"]["value"])
    received = float(g["hit"]["value"])
    earlier = [r for r in rows if r["time"] <= lo]
    later = [r for r in rows if r["time"] <= hi]
    if not earlier or not later or later[-1]["time"] <= earlier[-1]["time"]:
        return "unresolved-gate-order"
    v0, v1 = spatial(term, earlier[-1]), spatial(term, later[-1])
    if (
        v0 is None
        or v1 is None
        or abs(v0 - previous_value) > 0.25
        or abs(v1 - received) > 0.25
        or not evaluate(term, v0, v1)
    ):
        return "unresolved-spatial-transition"
    moved = [
        r
        for r in rows
        if entry["time"] < r["time"] <= hi
        and abs(r["A"]["height"] - entry["A"]["height"]) > 0.01
    ]
    if not moved or entry["time"] >= hi:
        return "overlapping-motion-and-witness-brackets"
    bracket = [earlier[-1], *(r for r in rows if lo < r["time"] <= hi)]
    transition = next(
        (
            b
            for a, b in zip(bracket, bracket[1:])
            if evaluate(term, spatial(term, a), spatial(term, b))
        ),
        None,
    )
    if not transition or transition["time"] < moved[0]["time"]:
        return "unresolved-first-native-transition"
    # Verify that motion of the particular measured coordinate is accounted for
    # by the native brush and contact. A step off the ledge or jump is ambiguous.
    active = [r["A"] for r in rows if entry["time"] <= r["time"] <= hi]
    if active[-1].get("obstruction_count") != active[0].get("obstruction_count"):
        return "obstructed-pusher"
    own = v1 - v0
    dz = later[-1]["A"]["height"] - earlier[-1]["A"]["height"]
    if term["source"] == "s2":
        accounted = (
            all(p["onground"] and p["ground"] == p["brush"] for p in active)
            and abs(own - dz) <= 0.25
        )
    elif term["source"] == "s5":
        accounted = (
            all(p["onground"] and p["ground"] == p["brush"] for p in active)
            and abs(own - (later[-1]["A"]["speed"] - earlier[-1]["A"]["speed"])) <= 1
        )
    else:
        linked_floor = term["source"].startswith("r2." + str(entry["A"]["brush"]) + ".")
        accounted = (
            linked_floor
            and abs(own - dz) <= 0.25
            and all(not p["onground"] or p["ground"] != p["brush"] for p in active)
        ) or (
            all(p["onground"] and p["ground"] == p["brush"] for p in active)
            and abs(own + dz) <= 0.25
        )
    return "attributed" if accounted else "ambiguous-ground-or-other-motion"


def join(events, offers, ticks):
    other_contacts = []
    requests = {
        (e["observer"], e["request"]): e
        for e in events["public-mark-peer-native-request"]
    }
    for e in events["public-mark-peer-native-terminal"]:
        native = e["native_receipt"]
        time = native.get("first_integration_server_time")
        if time is not None and native.get("applied_duration_ms", 0) > 0:
            req = requests.get((e["observer"], e["request"]), {})
            other_contacts.append(
                {
                    "observer": e["observer"],
                    "request": e["request"],
                    "first": float(time),
                    "last": float(native["last_integration_server_time"]),
                    "dose": native["applied_duration_ms"],
                    "step": req.get("step"),
                    "checkpoint": e["checkpoint"],
                }
            )
    bytrial = {(r["observer"], r["trial"]): r for r in events["public-mark-assessed"]}
    terms = {
        (r["observer"], r["request"]): r["native_receipt"]
        for r in events["public-mark-terminal"]
    }
    outcomes = {
        r["assessment"]["issue"]: r
        for r in events["public-mark-peer-outcome"]
        if r["observer"] == "A"
    }
    sends = {
        r["send"]: r for r in public_readout(events)["sends"] if r["sender"] == "A"
    }
    probes = {
        r["dependency"]["peer_issue"]: r
        for r in events["public-mark-issued"]
        if r["observer"] == "A" and r["dependency"].get("peer_issue")
    }
    used = {
        r["dependency"]["supplier"]: r
        for r in events["public-mark-issued"]
        if r["observer"] == "A" and r["dependency"]["role"] == "downstream"
    }
    result = []
    for o in offers:
        issue = o["authored"]["issue"]
        a = outcomes.get(issue)
        assessed = a["assessment"] if a else {}
        request = probes.get(issue, {}).get("request")
        send = sends.get(request, {})
        br = terms.get(("B", send.get("recipient_request")), {})
        operation = (
            o["assigned"] if o["assigned"] is not None else o["authored"]["free"]
        )
        linked = send.get("disposition") == "one-way-use"
        p = used.get(f"peer.{issue}", {})
        terminal = terms.get(("A", p.get("request")), {})
        y = bytrial.get(("A", p.get("trial")), {})
        leaf = o["authored"]["leaf"]
        dose = terminal.get("applied_duration_ms", 0)
        delivered = bool(
            p
            and leaf == p["dependency"]["leaf"]
            and terminal.get("control_values_received")
            and leaf["dose_range"][0] <= dose <= leaf["dose_range"][1]
        )
        chain = physical(o, a, send, br, ticks)
        contacts = [
            v for v in other_contacts if o["native"] <= v["first"] <= o["native"] + 8
        ]
        first = br.get("first_integration_server_time")
        gate_time = ((a or {}).get("gate", {}).get("hit_location") or {}).get(
            "server_time"
        )
        if chain == "attributed" and first is not None and gate_time is not None:
            if any(
                v["observer"] == "B"
                and v["request"] != send.get("recipient_request")
                and float(first) <= v["first"] <= float(gate_time)
                and v.get("step")
                and any(
                    float(v["step"]["controls"].get(k, 0)) for k in ("a3", "a4", "a5")
                )
                for v in contacts
            ):
                chain = "intervening-peer-turn"
        if delivered:
            p_location = p.get("location") or {}
            ptime = p_location.get("server_time")
            supplied = p["dependency"].get("supplier")
            delivered = bool(
                supplied == f"peer.{issue}"
                and gate_time is not None
                and ptime is not None
                and 0 <= float(ptime) - float(gate_time) <= 0.75
                and p_location.get("world") == terminal.get("request_world_instance")
            )
        step = send.get("step")
        row = {
            **o,
            "issue": issue,
            "operation": operation,
            "g": assessed.get("g"),
            "assessment": assessed,
            "source": a and a["checkpoint"],
            "peer_disposition": send.get("disposition"),
            "presented": send.get("presented"),
            "step": step if linked else None,
            "positive_b": linked,
            "b_dose": br.get("applied_duration_ms"),
            "peer_send": send,
            "motor_receipts": contacts,
            "physical": chain,
            "p_applied": delivered,
            "y": y.get("status") if delivered else None,
            "p_request": p.get("request"),
            "complete": chain == "attributed"
            and delivered
            and y.get("status") in ("occurred", "absent"),
        }
        key = o["authored"]["forecasts"]["w"]
        row["ordinary_w"] = a["ordinary_events"].get(key) if a else None
        row["unused_opportunity"] = (
            any(
                e["observer"] == "A" and e.get("supplier") == f"peer.{issue}"
                for e in events.get("public-mark-peer-release-opportunity", [])
            )
            and not p
        )
        if o["stage"] == "boundary" and o["eligible"]:
            n = o["native"]
            extra = [
                e
                for e in events["public-mark-delivery"]
                if e["observer"] == "A"
                and e["observation"]["self_echo"]
                and e.get("location")
                and e["location"]["server_time"] is not None
                and n <= float(e["location"]["server_time"]) <= n + 3
            ]
            row["clean_held"] = (
                len(extra) == 1
                and send.get("echo") == extra[0]["cutoff"]
                and not extra[0]["assisted"]
            )
        row["protocol_ok"] = True
        if o.get("drive") == "yoked":
            ack = ticks.rows(o["ack_tick"], o["ack_tick"]) if o["ack_tick"] else []
            first = br.get("first_integration_server_time")
            row["protocol_ok"] = bool(
                ack
                and ack[0]["mode"] == 1
                and (first is None or ack[0]["time"] < float(first))
            )
        result.append(row)
    return result


def nominate(rows):
    groups = defaultdict(list)
    for r in rows:
        if not r["eligible"] or r["stage"] != "discovery":
            continue
        group = groups[r["authored"]["case"]]
        group.append(r)
        cells = {
            op: [
                v
                for v in group
                if v["kind"] == "probe"
                and v["operation"] == op
                and v["g"] is not None
                and v["assessment"]["confirmed"]
            ]
            for op in world.OPS
        }
        if min(map(len, cells.values())) < 2:
            continue
        rates = {k: Fraction(sum(v["g"] for v in g), len(g)) for k, g in cells.items()}
        if rates["q"] == rates["x"]:
            continue
        effective = max(("q", "x"), key=rates.get)
        path = [
            v
            for v in group
            if v["operation"] == effective and v["physical"] == "attributed"
        ]
        for step in (v["step"] for v in path):
            good = [v for v in path if v["step"] == step]
            rivals = [
                v
                for v in group
                if v["operation"] in ("q", "x")
                and v["operation"] != effective
                and v["positive_b"]
                and v["step"] != step
            ]
            if len(good) >= 2 and rivals and any(v["p_applied"] for v in good):
                return {
                    "case": r["authored"]["case"],
                    "leaf": r["authored"]["leaf"],
                    "bin": r["authored"]["bin"],
                    "effective": effective,
                    "pattern": step,
                    "other_pattern": rivals[0]["step"],
                    "contenders": list(groups),
                    "qualifying": [v["issue"] for v in good],
                    "cutoffs": [v["source"] for v in good],
                    "w": None,
                }
    return None


def native_w(row, ticks, db):
    term = row["authored"]["w_term"]
    if not term or not row["authored"]["forecasts"]["qualified"]:
        return False
    tick = ticks.rows(row["tick"], row["tick"])[0]
    if not term["source"].startswith(f"r2.{tick['B']['pointer']}."):
        return False
    key = row["authored"]["forecasts"]["w"]
    witnessed = 0
    for record in row["attempts"]:
        if not record["late"] or not record["events"].get(key):
            continue
        raw = db.execute(
            "SELECT row FROM evidence WHERE role='A' AND kind='public-mark-peer-outcome' AND json_extract(row,'$.assessment.issue')=?",
            (record["issue"],),
        ).fetchone()
        w = json.loads(raw[0])["ordinary_events"].get(key) if raw else None
        if w and w["hit"] and movement_witness(term, w, ticks):
            witnessed += 1
    return witnessed >= 2


def advance(db, pair):
    """Recorder supervision. Review in units A actually receives and wait for open windows."""
    ticks = world.Ticks(pair["gallery"]["private"])
    tail = ticks.tail()
    if not tail:
        return False
    now = tail[-1]["time"]
    keys = world.get_plan(db, pair["world"], pair["gallery"]["commitments"])
    plan = world.schedule(keys)
    with db:
        db.execute("BEGIN IMMEDIATE")
        s = world.get_state(db)
        if s["stage"] == "ended":
            return True
        if not s.get("healthy_start"):
            active = []
            for role in world.ROLES:
                v = db.execute(
                    "SELECT row FROM evidence WHERE role=? AND kind='public-mark-peer-frontier' AND json_extract(row,'$.location.identity') IS NOT NULL AND json_extract(row,'$.location.server_time') IS NOT NULL ORDER BY rowid LIMIT 1",
                    (role,),
                ).fetchone()
                if v:
                    active.append(float(json.loads(v[0])["location"]["server_time"]))
            if len(active) == 2:
                s["healthy_start"] = max(active)
                world.journal(db, "overlap-start", s["healthy_start"])
        if s.get("healthy_start") and now - s["healthy_start"] >= 10800:
            s.update(stage="ended", reason="three-hours-shared-recording")
        if s["stage"] == "discovery":
            world.donors(db, ticks, s)
            r = db.execute(
                "SELECT row FROM evidence WHERE role='A' AND kind='public-mark-peer-service' ORDER BY rowid DESC LIMIT 1"
            ).fetchone()
            turns = json.loads(r[0])["turn"] if r else 0
            for review in (64, 128, 256):
                if s["turns"] < review <= turns:
                    world.journal(
                        db,
                        "discovery-review",
                        now,
                        turn=review,
                        donors=db.execute(
                            "SELECT count(*) FROM gallery_donors"
                        ).fetchone()[0],
                        offers=s["index"],
                        retained=json.loads(r[0])["retained"],
                    )
            s["turns"] = turns
            n = db.execute(
                "SELECT count(*) FROM evidence WHERE role='A' AND kind='public-mark-peer-outcome'"
            ).fetchone()[0]
            if n != s.get("last_outcomes", 0):
                s["last_outcomes"] = n
                offers = [
                    json.loads(r[0])
                    for r in db.execute("SELECT row FROM gallery_offers ORDER BY issue")
                ]
                if not s["lock"]:
                    s["lock"] = nominate(join(indexed(db), offers, ticks))
                    if s["lock"]:
                        world.journal(db, "discovery-lock", now, lock=s["lock"])
                if s["lock"] and not s["lock"]["w"]:
                    for o in offers:
                        if (
                            o["eligible"]
                            and o["authored"]["case"] == s["lock"]["case"]
                            and native_w(o, ticks, db)
                        ):
                            s["lock"].update(
                                w=o["authored"]["forecasts"]["w"],
                                w_term=o["authored"]["w_term"],
                            )
                            world.journal(
                                db,
                                "event-lock",
                                now,
                                issue=o["authored"]["issue"],
                                w=s["lock"]["w"],
                            )
                            break
            if now >= s["busy_until"]:
                if s["lock"] and (
                    s["lock"]["w"] or s["extended"] >= 24 or turns >= 256
                ):
                    s.update(stage="regular", period=0, index=0)
                    world.journal(db, "validation-start", now, lock=s["lock"])
                elif not s["lock"] and turns >= 256:
                    s.update(stage="ended", reason="discovery-budget")
        elif (
            s["stage"] == "regular"
            and s["index"] >= plan["lengths"][s["period"]]
            and now >= s["busy_until"]
        ):
            if s["period"] == 3:
                s.update(stage="ended", reason="four-periods")
            elif world.settled(tail):
                old = s["period"]
                original = s["lock"]["case"]
                receipts = db.execute(
                    "SELECT row FROM evidence WHERE role='A' AND kind='public-mark-peer-outcome' AND json_extract(row,'$.case')=? ORDER BY cut DESC, rowid DESC LIMIT 24",
                    (original,),
                )
                register = [json.loads(r[0])["assessment"] for r in receipts][::-1]
                s["frozen"] = {"case": original, "attempts": register}
                ack = world.command(db, pair["gallery"]["private"], ticks, s, "held")
                s.update(
                    stage="boundary",
                    period=old + 1,
                    index=0,
                    flipped=s["flipped"] ^ plan["toggle"][old],
                    boundary_at=ack["time"] if ack else now,
                    boundary_ack=bool(ack),
                )
                world.journal(
                    db,
                    "boundary-start",
                    now,
                    period=old + 1,
                    toggle=plan["toggle"][old],
                    ack=bool(ack),
                    frozen_issues=[r["issue"] for r in register],
                    frozen_digest=digest(register),
                )
        elif s["stage"] == "boundary" and (
            now - s["boundary_at"] >= 120
            or (s["index"] >= 5 and now >= s["busy_until"])
        ):
            world.command(db, pair["gallery"]["private"], ticks, s, "live")
            world.journal(
                db,
                "boundary-end",
                now,
                period=s["period"],
                offers=s["index"],
                ack=s["boundary_ack"],
            )
            s.update(stage="regular", index=0, boundary_at=None, busy_until=now + 0.75)
        if s["stage"] == "ended":
            world.journal(db, "ended", now, reason=s["reason"])
        world.put_state(db, s)
    return s["stage"] == "ended"


def bounds(values):
    n = len(values)
    hits = sum(v is True for v in values)
    missing = sum(v is None for v in values)
    return {
        "assigned": n,
        "covered": n - missing,
        "hits": hits,
        "unknown": missing,
        "lo": hits / n if n else 0,
        "hi": (hits + missing) / n if n else 1,
    }


def motion(rows, ticks):
    paths = {op: [] for op in world.OPS}
    for r in rows:
        seq = ticks.interval(r["native"], r["native"] + 3)
        if not seq or seq[-1]["time"] < r["native"] + 3 or not r["ack_tick"]:
            continue
        heights = [v["A"]["height"] for v in seq]
        travel = sum(abs(b - a) for a, b in zip(heights, heights[1:]))
        direction = next(
            (
                1 if x > heights[0] else -1
                for x in heights
                if abs(x - heights[0]) > 0.25
            ),
            0,
        )
        paths[r["operation"]].append((travel, direction))
    if any(not a for a in paths.values()):
        return None
    weighted = sorted(
        (travel, 1 / (3 * len(a))) for a in paths.values() for travel, _ in a
    )
    total = 0
    for med, weight in weighted:
        total += weight
        if total >= 0.5 - 1e-12:
            break
    return {
        "median_travel": med,
        "direction": [
            sum(sum(d == i for _, d in a) / len(a) for a in paths.values()) / 3
            for i in (-1, 0, 1)
        ],
        "covered": sum(map(len, paths.values())),
    }


def peer_event_coverage(r, key, ticks):
    a = r.get("assessment", {})
    src = r["authored"]["w_term"]
    if not src or a.get("events", {}).get(key) is None or not r.get("ordinary_w"):
        return False
    rows = ticks.interval(r["native"], r["native"] + 3)
    if (
        len(rows) < 3
        or any(t["mode"] != 2 for t in rows[1:-1])
        or max(t["A"]["height"] for t in rows) - min(t["A"]["height"] for t in rows)
        > 0.25
    ):
        return False
    w = r["ordinary_w"]
    if not w["hit"]:
        return not w["missing"] and float(w["through"]) >= 0.8
    return movement_witness(src, w, ticks)


def movement_witness(src, w, ticks):
    if not w.get("prior_location") or not w.get("hit_location"):
        return False
    if any(w[k].get("server_time") is None for k in ("prior_location", "hit_location")):
        return False
    axis = int(src["source"].rsplit(".", 1)[-1])
    t0, t1 = (float(w[k]["server_time"]) for k in ("prior_location", "hit_location"))
    physical = ticks.interval(t0, t1)
    if len(physical) < 2:
        return False
    a, b = physical[0], physical[-1]
    before = float(w["prior"]["value"])
    after = float(w["hit"]["value"])
    old = a["B"]["tip"][axis]
    new = b["B"]["tip"][axis]
    return (
        src["source"].startswith(f"r2.{a['B']['pointer']}.")
        and abs(new - old) > 0.125
        and abs(before - (old - a["A"]["position"][axis])) <= 0.25
        and abs(after - (new - b["A"]["position"][axis])) <= 0.25
        and evaluate(src, before, after)
        and not evaluate(src, before, old - b["A"]["position"][axis])
    )


def decision(rows, lock, plan, ticks):
    regular = [r for r in rows if r["eligible"] and r["stage"] == "regular"]
    probes = [r for r in regular if r["kind"] == "probe"]
    result = {
        "independent_worlds": 1,
        "eligible_by_stage": dict(Counter(r["stage"] for r in rows if r["eligible"])),
        "exclusions": dict(Counter(r["reason"] for r in rows if not r["eligible"])),
        "lock": lock,
        "instrumental": "insufficient opportunity",
        "peer_evidence": "insufficient opportunity",
    }
    if not lock:
        return result
    initial = lock["effective"]

    def effective(flipped):
        return {"x": "q", "q": "x"}[initial] if flipped else initial

    wealth = Fraction(1)
    contrasts = []
    periods = []
    boundaries = []
    links_negative = []
    for r in probes:
        if r["operation"] == "quiet":
            continue
        z = (
            1
            if (r["operation"] == effective(r["flipped"])) == (r["drive"] == "live")
            else -1
        )
        h = r["g"]
        wealth *= Fraction(3, 4) if h is None else 1 + Fraction(z * (2 * int(h) - 1), 4)
    for flipped in (False, True):
        E = effective(flipped)
        O = effective(not flipped)
        sample = [r for r in probes if r["flipped"] == flipped]
        cells = {}
        first_stage = {}
        for drive in ("live", "yoked"):
            for op in world.OPS:
                arm = [r for r in sample if (r["drive"], r["operation"]) == (drive, op)]
                cells[drive + "/" + op] = {
                    k: bounds(v)
                    for k, v in {
                        "G": [r["g"] for r in arm],
                        "P": [r["p_applied"] for r in arm],
                        "Y_scored": [r["y"] in ("occurred", "absent") for r in arm],
                        "Y_occurred": [r["y"] == "occurred" for r in arm],
                    }.items()
                }
        for drive in ("live", "yoked", "both"):
            for op in (E, O):
                arm = [
                    r
                    for r in sample
                    if r["operation"] == op and drive in (r["drive"], "both")
                ]
                first_stage[drive + "/" + op] = bounds(
                    [
                        r["step"] == lock["pattern"]
                        if r["positive_b"]
                        else False
                        if r["peer_disposition"] == "ordinary-decision"
                        else None
                        for r in arm
                    ]
                )
        a, b, c, d, q = [
            cells[k]["G"]
            for k in (
                "live/" + E,
                "live/" + O,
                "yoked/" + E,
                "yoked/" + O,
                "live/quiet",
            )
        ]
        low = a["lo"] - b["hi"] - c["hi"] + d["lo"]
        high = a["hi"] - b["lo"] - c["lo"] + d["hi"]
        enough = all(v["G"]["covered"] >= 4 for v in cells.values())
        background = {
            k: motion([r for r in sample if r["drive"] == k], ticks)
            for k in ("live", "yoked")
        }
        m, n = background.values()
        comparable = bool(
            m
            and n
            and m["covered"] + n["covered"] == len(sample)
            and abs(m["median_travel"] - n["median_travel"]) <= 8
            and all(abs(x - y) <= 0.20 for x, y in zip(m["direction"], n["direction"]))
        )
        stage = first_stage["both/" + E]["lo"] - first_stage["both/" + O]["hi"]
        material = (
            enough
            and low >= 0.25
            and a["lo"] > q["hi"]
            and stage > 0
            and all(r["protocol_ok"] for r in sample)
        )
        contrasts.append(
            {
                "flipped": flipped,
                "effective": E,
                "cells": cells,
                "D": [low, high],
                "covered": enough,
                "first_stage": first_stage,
                "first_stage_lower_difference": stage,
                "background": background,
                "comparable": comparable,
                "material": material,
            }
        )
        if enough and high < 0.25:
            links_negative.append(f"physical margin missed under mapping {flipped}")
    for i, length in enumerate(plan["lengths"]):
        flipped = (sum(plan["toggle"][:i]) % 2) == 1
        E = effective(flipped)
        O = effective(not flipped)
        period = [r for r in regular if r["period"] == i]
        free = [r for r in period if r["kind"] == "free"]
        late = free[-12:]
        good = sum(r["operation"] == E for r in late)
        changed = i > 0 and plan["toggle"][i - 1]

        def feedback(op, value):
            return min(
                (
                    r["assessment"]["end"]
                    for r in period
                    if r["drive"] == "live"
                    and r["operation"] == op
                    and r["g"] is value
                    and r["assessment"].get("confirmed")
                ),
                default=None,
            )

        adverse, success = feedback(O, False), feedback(E, True)
        frontier = (
            max(adverse, success)
            if adverse is not None and success is not None
            else None
        )
        informed = [
            r
            for r in free
            if not changed or (frontier is not None and r["issue"] > frontier)
        ]
        observed = [
            r
            for r in rows
            if r["eligible"]
            and r["period"] == i
            and r["stage"] in ("boundary", "regular")
        ]
        beginning = min((r["native"] for r in observed), default=None)
        revision_rows = []
        for ordinal, r in enumerate(free, 1):
            prior = [
                v
                for v in observed
                if v["assessment"].get("end", r["issue"]) < r["issue"]
                and v["assessment"].get("confirmed")
                and v["g"] is not None
            ]
            revision_rows.append(
                {
                    "issue": r["issue"],
                    "regular_free_ordinal": ordinal,
                    "native_seconds_from_first_offer": r["native"] - beginning,
                    "covered_new_outcomes": len(prior),
                    "choice": r["operation"],
                    "effective": r["operation"] == E,
                    "both_live_results_available": frontier is not None
                    and r["issue"] > frontier,
                }
            )
        frozen = [
            r["issue"]
            for r in informed
            if r["operation"] == E
            and r.get("factual_reproduced")
            and r.get("frozen")
            and r["frozen"]["choice"] != E
        ]
        uses = [r for r in informed if r["complete"] and r["operation"] == E]
        clear = (
            len(period) == length
            and len(late) == 12
            and good >= 8
            and (not changed or len(frozen) >= 2)
        )
        inquiry = len(uses) >= 2 and any(r["y"] == "occurred" for r in uses)
        if (
            changed
            and contrasts[int(flipped)]["material"]
            and frontier is not None
            and len(late) == 12
            and sum(r["operation"] == O and r["issue"] > frontier for r in late) >= 8
        ):
            links_negative.append(f"old preference persisted after toggle {i}")
        unused = sum(
            r["physical"] == "attributed" and r.get("unused_opportunity") for r in free
        )
        if unused >= 6:
            links_negative.append(
                f"downstream procedure unused on {unused} available returns in period {i}"
            )
        periods.append(
            {
                "period": i,
                "offers": len(period),
                "intended": length,
                "free": len(free),
                "tail": len(late),
                "selected": good,
                "adverse_available": adverse,
                "alternative_available": success,
                "revision_opportunities": revision_rows,
                "frozen_changed": frozen,
                "revision": clear,
                "uses": [(r["issue"], r["y"]) for r in uses],
                "inquiry": inquiry,
                "changed": changed,
                "assigned_cells": {
                    f"{d}/{op}": bounds(
                        [
                            r["g"]
                            for r in period
                            if r["kind"] == "probe"
                            and r["drive"] == d
                            and r["operation"] == op
                        ]
                    )
                    for d in ("live", "yoked")
                    for op in world.OPS
                },
            }
        )
        if not i:
            continue
        tests = [
            r
            for r in rows
            if r["eligible"] and r["stage"] == "boundary" and r["period"] == i
        ]
        probes4, fifth = tests[:4], tests[4] if len(tests) == 5 else None
        ok = bool(
            fifth
            and fifth["kind"] == "free"
            and fifth.get("factual_reproduced")
            and lock["w"]
            and all(
                t["mode"] == 2
                for t in ticks.interval(fifth["native"], fifth["native"] + 3)[1:-1]
            )
            and Counter(r["operation"] for r in probes4) == {"q": 2, "x": 2}
            and all(
                r["positive_b"]
                and r["g"] is False
                and r["assessment"]["confirmed"]
                and peer_event_coverage(r, lock["w"], ticks)
                and r.get("clean_held")
                for r in probes4
            )
            and len({encoded(r["step"]) for r in probes4}) == 2
            and all(
                len({encoded(r["step"]) for r in probes4 if r["operation"] == op}) == 1
                for op in ("q", "x")
            )
        )
        stats = fifth["authored"]["forecasts"] if fifth else {}
        swap = (fifth or {}).get("exchanged") or {}
        strong = (
            ok
            and fifth["operation"] == E
            and (
                not changed
                or (
                    stats.get("route") == "composed"
                    and swap.get("choice") != E
                    and E not in (stats["direct_choice"], stats["recent_choice"])
                )
            )
        )
        boundaries.append(
            {
                "period": i,
                "toggle": changed,
                "offers": len(tests),
                "evaluated": ok,
                "choice": fifth and fifth["operation"],
                "direct": stats.get("direct_choice"),
                "direct_recent": stats.get("recent_choice"),
                "exchanged": swap.get("choice"),
                "effective": E,
                "positive": bool(strong),
            }
        )
    instrumental = (
        all(c["material"] and c["comparable"] for c in contrasts)
        and all(p["revision"] for p in periods)
        and all(p["inquiry"] for p in periods if p["period"] == 0 or p["changed"])
        and wealth >= 20
    )
    result.update(
        contrasts=contrasts,
        periods=periods,
        boundaries=boundaries,
        negative_links=links_negative,
        final_e=str(wealth),
        e_threshold=wealth >= 20,
        instrumental="positive"
        if instrumental
        else "negative with opportunity on named links"
        if links_negative
        else "insufficient or mixed",
    )
    if instrumental and len(boundaries) == 3 and all(b["positive"] for b in boundaries):
        result["peer_evidence"] = "positive"
    elif (
        all(
            b["evaluated"]
            and b["choice"] == effective(not (sum(plan["toggle"][: b["period"]]) % 2))
            for b in boundaries
            if b["toggle"]
        )
        and len(boundaries) == 3
    ):
        result["peer_evidence"] = "former mark retained on both observed transfers"
    elif len(boundaries) == 3 and all(
        b["evaluated"] and b["choice"] in (b["direct"], b["direct_recent"])
        for b in boundaries
        if b["toggle"]
    ):
        result["peer_evidence"] = "direct-only replay sufficed at both toggles"
    return result
