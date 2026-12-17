# SPDX-License-Identifier: MPL-2.0
"""A second physical reduction and time-gated external observations, never policy input."""

import json
from collections import Counter, defaultdict
from itertools import combinations
from math import cos, radians, sin

import numpy as np

from empirical_lawhood.adapters.quake.inquiry_readout import (
    events,
    integration,
    logs,
    native,
    verify,
)
from empirical_lawhood.adapters.quake.relay_live import PULSES
from empirical_lawhood.methods import relay_igus as m

from .design import identity, require

FORBIDDEN = set(
    "first second later coupled arm repeat next_gain mobility assignment prefix_block context calibration_drive response_label".split()
)


def inspect(packet):
    if isinstance(packet, dict):
        require(
            not FORBIDDEN.intersection(packet), "assignment field in ordinary packet"
        )
        for i in packet.values():
            inspect(i)
    elif isinstance(packet, list):
        for i in packet:
            inspect(i)


def physical(r, q, ticks, trace, links, user, client, model):
    """Read commands, integrated doses, observed motion and classifications a second time."""
    world, _, body = q["body"]

    def one(event, key):
        (x,) = [e for e in trace if e["event"] == event and e["index"] == key]
        return x

    dock = [int(e["ns"]) for e in ticks if e["event"] == "dock"]
    require(len(dock) == int(r["docked"]), "dock mismatch")
    result = {}
    for part, key in enumerate(("probe", "drive", "load"), 1):
        obs = one("observation", key)
        issues = [e for e in trace if e["event"] == "issue" and e["kind"] == key]
        steps = [x for x in ticks if x["event"] == "drive" and int(x["link"]) == part]
        value = None
        covered = False
        item = r[key]
        require(
            len(issues) == int("commit" in item)
            and len(steps) == int(item["delivered"]),
            "physical count mismatch",
        )
        if issues:
            (cmd,) = issues
            a, start = client[cmd["origin"]]
            b, end = client[obs["sequence"]]
            require(
                a <= cmd["commit"] == item["commit"] < b <= obs["ns"]
                and all(
                    x["world_instance"] == world and x["body_generation"] == body
                    for x in (start, end)
                ),
                "sample timing or identity",
            )
            if abs(end["client_time"] - start["client_time"] - PULSES[key][2]) < 0.065:
                value = end["position"][2] - start["position"][2]
            if steps:
                (step,) = steps
                at = int(step["ns"])
                effort = 1 if part != 2 else r["choice"]["drive"]
                amount = (
                    sum(
                        int(x["value"])
                        for x in ticks
                        if x["event"] == "effort_micro" and int(x["link"]) == part
                    )
                    * 1e-6
                )
                last = [
                    int(x["ns"])
                    for x in ticks
                    if x["event"] == "drive_end" and int(x["link"]) == part
                ]
                require(
                    amount == item["amount"]
                    and effort == int(step["value"])
                    and cmd["commit"] <= at == item["at"],
                    "wrong physical effort",
                )
                joined = links.get((world, user, body, cmd["seq"]))
                if not joined or abs(joined[0][0] - at) > 5000000:
                    covered = None
                else:
                    covered = bool(
                        last
                        and at < last[0] <= b
                        and step["bground"] == "1"
                        and abs(effort - amount) < 0.001
                        and value is not None
                    )
                if key == "load" and dock:
                    require(dock[0] < at, "late dock")
                if key == "drive" and dock:
                    z = [
                        (int(x["ns"]), x["bground"], float(x["bz"]))
                        for x in ticks
                        if x["event"] == "tick"
                        and 0 <= dock[0] - int(x["ns"]) <= 130000000
                    ]
                    require(
                        len(z) >= 2
                        and max(z)[0] - min(z)[0] >= 90000000
                        and np.ptp([v for _, _, v in z]) < 0.1
                        and all(
                            g == "1" and 7 <= v - start["position"][2] <= 9
                            for _, g, v in z
                        ),
                        "dock dwell",
                    )
        require(
            item["covered"] is covered and value == item["value"] == obs["value"],
            "coverage mismatch",
        )
        result[key] = covered
    for i, name, key in [(1, "first", "probe"), (2, "second", "load")]:
        required = (
            r["powered"] and r["rider"] and (i == 1 or bool(dock) and result["drive"])
        )
        y = None if required is None else result[key] if required else False
        require(y == r[f"Y{i}"], "independent access mismatch")
        if model and y is not None:
            p = m.posterior(r[key]["value"], model[name])
            d = int(y and p["mode"] == r[name])
            gain = 0.25 - (p["probability"] - r[name]) ** 2 if y else 0
            require(
                d == r[f"D{i}"] and gain == r[f"gain{i}"],
                "identification or gain mismatch",
            )


def value(v):
    if v is None:
        return None
    return "qx".index(v) if type(v) == str else float(v)


def no_route(r, trace, end):
    """An observed decision can precede a command that never made physical contact."""

    def one(name):
        (e,) = [e for e in trace if e["event"] == name]
        return e

    choice = one("route_choice")
    (command,) = [e for e in trace if e["event"] == "issue" and e["kind"] == "route"]
    require(
        r["route_ns"] is None
        and r["contact"] is False
        and not r["lift"]
        and not r["powered"]
        and r["setting"] is None
        and one("close")["contact"] is False
        and r["selected"] == choice["choice"]
        and r["reset_ns"]
        < r["comparison_ns"]
        < choice["ns"]
        <= command["commit"]
        <= command["ns"]
        < end
        and one("checked")["ns"] < end
        and r["power_ns"] < end,
        "unverified route absence or late choice",
    )


def window(r, start, end, states, packets):
    require(start < end, "invalid external window")
    cut = [(t, x) for t, x in states if start + 1700000000 <= t < end]
    if not cut:
        return None
    ns, x = cut[-1]
    require(
        (x["world_instance"], x["body_generation"]) == (r["body"][0], r["body"][2]),
        "foreign packet",
    )
    intervals = np.diff([t for t, _ in cut]) * 1e-6
    traffic = [(s, n) for t, s, n in packets if start + 1700000000 <= t < end]
    clocks = [r[k] for k in ("comparison_ns", "report_ns", "power_ns")]
    require(
        all(t is None or start < t < end for t in clocks)
        and (
            r["route_ns"] < end
            if r["route_ns"] is not None
            else not r["contact"] and not r["lift"]
        ),
        "future input",
    )
    times = [None if t is None else (t - start) * 1e-6 for t in clocks]
    inputs = [
        *times,
        r["report"],
        r["delivered"],
        r["decision"]["level"],
        r["decision"]["expected"],
        r["reply"],
        r["check"],
        r["selected"],
        r["procedure"],
        r["power"],
        r["source_age"],
        r["local_age"],
        r["letter_age"],
        len(cut),
        len(traffic),
        sum(s for s, n in traffic),
        sum(n for s, n in traffic),
        *[f(intervals) if len(intervals) else None for f in (np.mean, np.std, np.max)],
        (end - ns) * 1e-6,
        x["sequence"],
        x["client_time"],
        x.get("command_msec"),
        x.get("server_applied_ms"),
        x["health"],
        len(x.get("ordinary_scene", {}).get("entities", [])),
        len(x.get("ordinary_scene", {}).get("players", [])),
        *x["position"],
        *x["velocity"],
        *x["view_angles"],
    ]
    return dict(
        row=list(map(value, inputs)), ns=ns, cutoff=end, yaw=x["view_angles"][1]
    )


def annotate(path, rows, model):
    audit = {}
    for tag in sorted(set(x["tag"] for x in rows)):
        d = verify(path, tag)
        ticks = native(d)
        trace = events(d)
        (user,) = [
            x["userid"] for x in trace if x["event"] == "initial" and x["role"] == "B"
        ]
        links = integration(d)
        states = []
        packets = []
        names = Counter()
        for line in logs(d, "raw-B1"):
            ns, raw = line.split(b" ", 1)
            x = json.loads(raw)
            inspect(x)
            names.update(x.keys())
            if "position" in x:
                states.append((int(ns), x))
            if "packet_hex" in x:
                packets.append(
                    (int(ns), len(x["packet_hex"]) // 2, len(x.get("public_marks", [])))
                )
        require(
            all(a[0] <= b[0] for a, b in zip(states, states[1:])), "unordered samples"
        )
        client = {x["sequence"]: (t, x) for t, x in states}
        audit[tag] = dict(fields=dict(names), samples=len(states), packets=len(packets))
        for r in (x for x in rows if x["tag"] == tag):
            events_here = [e for e in trace if e["slot"] == r["slot"]]
            (q,) = [e for e in events_here if e["event"] == "questions"]
            (choice,) = [e for e in events_here if e["event"] == "consult"]
            start = q["ns"]
            decision = choice["ns"]
            times = {
                e["index"]: e["ns"] for e in events_here if e["event"] == "observation"
            }
            require(
                q["ids"] == choice["ids"] == r["ids"]
                and start
                < times["probe"]
                < decision
                < r["drive"].get("commit", times["drive"]),
                "invalid decision cutoff",
            )
            practice = r["arm"] == "practice"
            physical(
                r,
                q,
                [e for e in ticks if int(e["epoch"]) == r["slot"]],
                events_here,
                links,
                user,
                client,
                {} if practice else model,
            )
            r.update(
                opened=start,
                body=q["body"],
                consult_ns=decision,
                class1=m.classify(r["probe"]["value"], model.get("first")),
                supplied=m.classify(r["choice"].get("record"), model.get("first")),
                views={},
            )
            if r["route_ns"] is None:
                no_route(
                    r,
                    events_here,
                    min(
                        start + 7700000000, decision, r["probe"].get("commit", decision)
                    ),
                )
            if practice:
                continue
            r["views"]["permitted"] = [r["decision"]["tie"] % 2, r["supplied"]]
            for name, end, key in [
                ("early", start + 7700000000, "probe"),
                ("late", start + 9300000000, "load"),
                ("before", decision, "drive"),
            ]:
                screen = (
                    window(r, start, end, states, packets)
                    if end < r[key].get("commit", end + 1)
                    else None
                )
                r[name] = screen
                if screen is None:
                    continue
                features = screen["row"].copy()
                if name in ("before", "late"):
                    features.extend([r["probe"]["value"], r["class1"]])
                if name == "late":
                    if times["drive"] >= end or decision >= end:
                        continue
                    features.extend(
                        [
                            r["choice"]["drive"],
                            r["drive"]["value"],
                            (decision - start) * 1e-6,
                        ]
                    )
                if name == "early":
                    angle = radians(screen["yaw"])
                    s = r["slot"]
                    r["views"]["order"] = [
                        s,
                        s % 2,
                        int((s - 1) % 4 < 2),
                        cos(angle),
                        sin(angle),
                    ]
                r["views"][name] = features
    return audit


def consultation(rows, model):
    counts = Counter()
    actions = defaultdict(set)
    for r in rows:
        a = r["arm"]
        if a in ("L", "H"):
            require(
                r["choice"] == {"drive": 2 if a == "L" else 4}, "wrong fixed choice"
            )
            counts["fixed"] += 1
            continue
        tie = r["decision"]["tie"]
        real = r["probe"]["value"]
        expected = m.consult(m.intervention(real, model, a), model, tie)
        require(expected == r["choice"], "mismatched policy")
        counts["reconstructed"] += 1
        actions[(r["supplied"], tie)].add(
            identity({k: v for k, v in expected.items() if k != "record"})
        )
        for i, k in enumerate(("first", "second"), 1):
            if r["Y" + str(i)]:
                counts[k + "_" + str(r[k])] += 1
        invariant = {
            identity(m.consult(m.intervention(x, model, "M"), model, tie))
            for x in [*model["first"], None, real]
        }
        require(len(invariant) == 1, "masked reading changed decision")
        counts["masked_invariant"] += 1
        r["substituted_efforts"] = [
            m.consult(x, model, tie)["drive"] for x in [*model["first"], None]
        ]
    require(all(len(v) == 1 for v in actions.values()), "extra action input")
    return dict(
        policy=dict(counts),
        distinct_class_and_tie=len(actions),
        max_actions_per_class_tie=max(map(len, actions.values()), default=0),
    )


def crossing(rows):
    groups = []
    for arm, c in sorted({(x["arm"], x["context"]) for x in rows}):
        cases = [x for x in rows if x["arm"] == arm and x["context"] == c]

        def tests(x, assigned):
            a, b, z, f = (
                (x["a"], x["b"], x["z"], x["first"])
                if assigned
                else (
                    x["decision"]["expected"],
                    x["decision"]["level"],
                    x["check"],
                    x["class1"],
                )
            )
            return [
                None if None in (a, z) else x["first"] == (a == z),
                None if None in (b, z) else x["second"] == (b == z),
                None if None in (a, b, f) else x["second"] == (a ^ b ^ f),
            ]

        def count(truth):
            return [
                [sum(y is True for y in v), sum(y is not None for y in v)]
                for v in zip(*(tests(x, truth) for x in cases), strict=True)
            ]

        if len(cases) == (8 if arm in ("S′", "M′") else 4):
            require(
                all(s * 2 == n == len(cases) for s, n in count(True)),
                "unbalanced assignment",
            )
        groups.append(
            dict(
                arm=arm,
                context=c,
                n=len(cases),
                assigned=count(True),
                visible=count(False),
                even_first=sum((x["slot"] % 2 == 0) == x["first"] for x in cases),
                load_first_half=sum(
                    ((x["slot"] - 1) % 4 < 2) == x["second"] for x in cases
                ),
                distinct_views=len(
                    {
                        identity(
                            [
                                r[k]
                                for k in (
                                    "report",
                                    "delivered",
                                    "local_level",
                                    "check",
                                    "reading",
                                    "procedure",
                                    "received",
                                    "reply",
                                    "power",
                                    "selected",
                                    "prior",
                                )
                            ]
                            + [
                                r["decision"][k]
                                for k in ("letter", "expected", "level", "tie")
                            ]
                        )
                        for r in cases
                    }
                ),
            )
        )
    gaps = []
    for k in range(8):
        group = [
            x
            for x in rows
            if x["repeat"] == k
            and x["arm"] in ("S", "M", "R", "F", "O")
            and x["before"] is not None
        ]
        gaps.extend(
            abs((a["before"]["yaw"] - b["before"]["yaw"] + 180) % 360 - 180)
            for a, b in combinations(group, 2)
        )
    return dict(groups=groups, angles=gaps)
