# SPDX-License-Identifier: MPL-2.0
"""Read all assigned offers including no capture, no contact and covered misses."""

from .inquiry_readout import (
    events,
    verify,
    native,
    ordinary,
    integration,
    join_question,
)
from .practice_custody import read, atomic
from empirical_lawhood.methods.continued_igus import mask, select, table, timing


def world(root, spec, latency):
    d = verify(root, spec["tag"])
    trace = events(d)
    clock = native(d)
    client = ordinary(d, "A")
    integrated = integration(d)
    initial = next(x for x in trace if x["event"] == "initial")
    uid = initial["userid"]
    arm = spec["arm"]

    def records(name, slot):
        return [x for x in clock if x["event"] == name and int(x["offer"]) == slot]

    def issue(kind, slot):
        return next(
            (
                x
                for x in trace
                if x["event"] == "issue" and x["slot"] == slot and x["kind"] == kind
            ),
            None,
        )

    held = False
    for x in trace:
        if x["event"] != "mark":
            continue
        marks = [client[2][tuple(k)] for k in x["packets"]]
        code = sum((p["letter"] == "q") * (4 >> j) for j, p in enumerate(marks[1:]))
        name = ("offer", "advance", "cue", "value")[code // 2]
        if name == "offer":
            held = bool(code % 2)
        if name != x["kind"] or x["visible"] != mask(name, code % 2, arm, held):
            raise ValueError("unaudited mask")
    latencies = []
    routes = []
    for j in range(1, 14):
        r = issue("route", j)
        strokes = records("stroke", j)
        if not r or len(strokes) != 1:
            continue
        receipt = client[1].get(r["seq"])
        code = 252 + int(strokes[0]["value"])
        if code != r["request"]["impulse"] or (
            receipt and receipt.get("server_received_impulse") != code
        ):
            raise ValueError("route receipt mismatch")
        links = integrated.get((r["body"][0], uid, r["body"][2], r["seq"]), [])
        if not links or abs(links[0][0] - int(strokes[0]["mono_ns"])) > 5_000_000:
            raise ValueError("unlinked stroke")
        # Learning needs the ordinary terminal receipt. Physical adjudication can
        # use the independently joined stroke and motion clock. Keep both flags.
        if j <= 12 and not receipt:
            continue
        lag = (int(strokes[0]["mono_ns"]) - r["commit"]) / 1e6
        latencies.append(lag)
        if j <= 12:
            sample = next(
                (s for s in client[0].values() if s["ct"] >= r["ct"] + 0.4), None
            )
            if sample and sample["ct"] - r["ct"] <= 0.465:
                routes.append(
                    [
                        r["detail"]["value"],
                        r["detail"]["choice"],
                        sample["z"] >= r["z"] + 8,
                    ]
                )
    freeze = next(x for x in trace if x["event"] == "freeze")
    if (
        freeze["pairs"] != routes
        or table(routes) != freeze["ordinary"]
        or table(routes, True) != freeze["swapped"]
    ):
        raise ValueError("route history drift")
    readout = issue("read", 13)
    route = issue("route", 13)
    strokes = records("stroke", 13)
    lifts = records("lift", 13)
    lift = lifts[0] if lifts else None
    ns = int(lift["mono_ns"]) if lift else None
    rider = bool(
        lift
        and any(
            x["body"] == lift["body"]
            and x["rider"] == "1"
            and float(x["z"]) >= initial["z"] + 8
            and ns <= int(x["mono_ns"]) <= ns + 1150_000_000
            for x in records("tick", 13)
        )
    )
    powered = bool(
        lift
        and strokes
        and lift["frame"] == strokes[0]["frame"]
        and lift["value"] == strokes[0]["value"]
    )
    joined = join_question(
        trace,
        uid,
        client,
        integrated,
        role="A",
        powered=powered,
        rider=rider,
        lift_ns=ns,
    )
    cue = next(
        (
            x
            for x in trace
            if x["event"] == "mark" and x["kind"] == "cue" and x["slot"] == 13
        ),
        None,
    )
    if readout and cue:
        info = readout["detail"]
        if (
            timing(
                freeze["intervals"],
                info["older"],
                cue["visible"],
                info["age"],
                arm,
                latency,
                info["tie"],
            )
            != info["wait"]
        ):
            raise ValueError("wrong issued wait")
    if route:
        r = route["detail"]
        if select(routes, r["value"], arm, r["tie"]) != r["choice"]:
            raise ValueError("wrong issued route")
    admitted = records("admit", 13)
    if readout and admitted:
        latencies.append((int(admitted[0]["mono_ns"]) - readout["commit"]) / 1e6)
    native_cue = records("cue", 13)
    delay = (
        (float(strokes[0]["time"]) - float(native_cue[0]["time"])) * 1000
        if strokes and native_cue
        else None
    )
    return dict(
        tag=spec["tag"],
        arm=arm,
        rule=spec["rule"],
        intervals=freeze["intervals"],
        latencies=latencies,
        table=freeze["ordinary"],
        swapped=freeze["swapped"],
        offers=len([x for x in clock if x["event"] == "offer"]),
        read=readout["detail"] if readout else None,
        admitted=bool(admitted),
        captured=bool(records("sample_value", 13)),
        route=route["detail"] if route else None,
        contact=bool(strokes),
        terminal_route_receipt=bool(route and route["seq"] in client[1]),
        route_after_cue_ms=delay,
        lift=bool(lift),
        **joined,
    )


def summary(root):
    cfg = read(root / "allocation.json")
    rows = [world(root, s, cfg["latency"]) for s in cfg["jobs"]]
    result = dict(
        rows=rows,
        latencies=[x for r in rows for x in r["latencies"]],
        scope="EXPOSED_REHEARSAL",
        production=False,
    )
    atomic(root / "summary.json", result)
    return result
