# SPDX-License-Identifier: MPL-2.0
"""Bind announced clocks and costly reassessment to the same open yaw question."""

from .inquiry_readout import (
    verify,
    events,
    native,
    ordinary,
    integration,
    join_question,
)
from .practice_custody import read, atomic
from .exchange_live import seal
from .expiry_design import design
from empirical_lawhood.methods.expiry_igus import fit, intervene


def audit(root, job, model):
    tag = job["tag"]
    d = verify(root, tag)
    client = ordinary(d, "B")
    log = events(d)
    clock = native(d)
    links = integration(d)
    uid = next(e["userid"] for e in log if e["event"] == "initial" and e["role"] == "B")
    rows = []
    experience = []
    for i, c in enumerate(job["slots"], 1):
        trace = [e for e in log if e["slot"] == i]
        mech = [e for e in clock if int(e["epoch"]) == i and e["event"] != "tick"]

        def get(name):
            items = [e for e in mech if e["event"] == name]
            if len(items) > 1:
                raise ValueError("duplicate physical event")
            return items[0] if items else None

        reset = get("reset")
        route = get("route")
        lift = get("lift")
        rider = get("rider")
        power = get("power")
        refresh = get("refresh")
        if (
            not get("end")
            or int(get("announce")["value"]) != c["delay"]
            or int(get("change")["value"]) != c["a"]
            or int(refresh["value"]) != (c["z"] if c["delay"] and c["old"] else c["a"])
        ):
            raise ValueError("unassigned clock or refresh")
        message = {}
        last = at = None
        for x in trace:
            if x["event"] == "sample" and x["value"] is not None:
                m = client[0][x["scene"]["seq"]]
                if m["ct"] != x["scene"]["ct"]:
                    raise ValueError("unbound scene time")
                if last is not None and x["value"] != last:
                    at = m["ct"]
                last = x["value"]
            if x["event"] == "receipt" and x["role"] == "B":
                raw = client[2][x["seq"], x["offset"]]
                if (
                    raw["ns"] != x["arrival"]
                    or raw["letter"] != x["letter"]
                    or raw["sender"] != "EL-" + x["source"]
                ):
                    raise ValueError("changed timing cue")
                message[x["source"]] = raw["letter"]
            if x["event"] == "risk":
                risk = x
                break
        age = None if at is None else client[0][risk["sample"]]["ct"] - at
        delay = {"q": 1, "x": 0}.get(message.get("B"))
        choice = intervene(
            model, delay, age, last, message.get("A"), c["arm"], c["matched"]
        )
        if choice != risk["choice"] or risk["model"] != seal(model):
            raise ValueError("changed forecast")
        used = next((x for x in trace if x["event"] == "checked"), {})
        if route:
            issued = next(
                x for x in trace if x["event"] == "issue" and x["kind"] == "route"
            )
            selected = used.get("level")
            if selected is None:
                selected = choice["initial"]
            if (
                int(route["value"]) != selected
                or issued["request"]["impulse"] != 183 + selected
                or issued["commit"] < risk["ns"]
            ):
                raise ValueError("wrong physical route")
        r = join_question(
            trace,
            uid,
            client,
            links,
            role="B",
            powered=bool(
                lift
                and power
                and route
                and lift["link"] == route["link"] == power["link"]
            ),
            rider=bool(
                rider
                and lift
                and rider["bground"] == "1"
                and rider["bbody"] == lift["bbody"]
            ),
            lift_ns=int(lift["ns"]) if lift else None,
        )
        height = next(e for e in trace if e["event"] == "height")
        raised = int(client[0][height["seq"]]["z"] >= height["rest"] + 8)
        if raised != height["reached"]:
            raise ValueError("incorrect participant feedback")
        experience.append([delay, age, choice["check"], raised])
        rows.append(
            dict(
                c,
                tag=tag,
                slot=i,
                announced=delay,
                age=age,
                choice=choice,
                checked=bool(get("check")),
                reobserved=used.get("level"),
                scheduled=float(reset["time"]) + 2 + (2.8 if c["delay"] else 2.08),
                issued=risk["ns"],
                contact=int(route["ns"]) if route else None,
                elapsed=float(route["time"]) - float(reset["time"]) - 2
                if route
                else None,
                route=int(route["value"]) if route else None,
                setting=int(route["setting"]) if route else None,
                unpowered=bool(get("unpowered")),
                lift=bool(lift),
                **r,
            )
        )
    if experience != read(d / "recorded.json")["experience"]:
        raise ValueError("changed exposure")
    return rows, experience


def summary(root):
    cfg = read(root / "allocation.json")
    if cfg["jobs"] != design(cfg["seed"], cfg["mode"] == "calibration"):
        raise ValueError("changed assignment")
    rows = []
    model = fit([])
    for job in cfg["jobs"]:
        sample, feedback = audit(root, job, model)
        if job["tag"] == "experience":
            model = fit(feedback)
        rows.extend(sample)
    result = dict(scope="EXPOSED", production=False, founders=1, model=model, rows=rows)
    atomic(root / "summary.json", result)
    return result
