# SPDX-License-Identifier: MPL-2.0
"""Check the delivered marks, lagged register and overlapping E20 contacts."""

from collections import deque
import json

from empirical_lawhood.methods.continued_igus import mask
from .inquiry_readout import events, integration, logs, native, ordinary, verify
from .practice_custody import read


def registers(trace, messages, arm):
    memory = deque(maxlen=4)
    seen = set()
    pending = []
    held = False
    opened = None
    lag = None
    reads = 0
    payload = None
    for e in trace:
        if e["event"] == "mark":
            ids = [tuple(i) for i in e["packets"]]
            if len(ids) != 4 or len(set(ids)) != 4 or seen.intersection(ids):
                raise ValueError("duplicate or incomplete mark")
            seen.update(ids)
            code = sum(
                (messages[i]["letter"] == "q") * (4 >> j) for j, i in enumerate(ids[1:])
            )
            kind = ("offer", "advance", "cue", "value")[code // 2]
            if kind == "offer":
                held = bool(code % 2)
                opened = e["ct"]
            bit = mask(kind, code % 2, arm, held)
            if kind != e["kind"] or bit != e["visible"]:
                raise ValueError("hidden bit escaped the mask")
            pending.append([kind, bit, e["ct"], ids[-1][0]])
        if e["event"] == "register":
            memory.append((e["tick"], pending))
            older = (
                memory[0][1]
                if len(memory) == 4 and memory[0][0] == e["tick"] - 3
                else []
            )
            if e["marks"] != pending or e["older"] != older:
                raise ValueError("copied bit or misaligned register")
            if held:
                for k, b, _, _ in pending:
                    if k == "cue":
                        lag = next(
                            (
                                v
                                for name, v, t, _ in older
                                if name == "advance" and t >= opened
                            ),
                            None,
                        )
                    if k == "value":
                        payload = b
            pending = []
        if e["event"] == "issue" and e["slot"] == 13:
            if e["kind"] == "read":
                reads += 1
                if reads > 1 or not held or e["detail"]["older"] != lag:
                    raise ValueError("duplicate or invalid sampling opportunity")
            if e["kind"] == "route" and e["detail"]["value"] != payload:
                raise ValueError("substituted route input")
    return dict(reads=reads, marks=len(seen) // 4, older=lag, value=payload)


def route(folder, trace):
    def get(kind):
        found = [
            e
            for e in trace
            if e["event"] == "issue" and e["kind"] == kind and e["slot"] == 13
        ]
        if len(found) > 1:
            raise ValueError("duplicate held issue")
        return found[0] if found else None

    request = get("route")
    release = get("release")
    if not request:
        return dict(status="not issued")
    world, connection, body = request["body"]
    seq = request["seq"]
    impulse = request["request"]["impulse"]
    user = next(e["userid"] for e in trace if e["event"] == "initial")
    linked = integration(folder).get((world, user, body, seq), [])
    strokes = [
        e for e in native(folder) if e["event"] == "stroke" and int(e["offer"]) == 13
    ]
    if not linked or not strokes:
        return dict(status="incomplete physical evidence")
    if (
        len(strokes) != 1
        or int(strokes[0]["value"]) + 252 != impulse
        or abs(linked[0][0] - int(strokes[0]["mono_ns"])) > 5_000_000
    ):
        raise ValueError("foreign route or clock")
    partial = []
    end = None
    for line in logs(folder, "raw-A1"):
        if b'"receipt"' not in line:
            continue
        ns, raw = line.split(b" ", 1)
        msg = json.loads(raw)
        if (
            msg.get("type") != "receipt"
            or msg["request_sequence"] != seq
            or msg.get("server_received_impulse") is None
        ):
            continue
        if (
            msg["world_instance"],
            msg["connection_generation"],
            msg["body_generation"],
            msg["server_received_impulse"],
        ) != (world, connection, body, impulse):
            raise ValueError("foreign receipt")
        if end is not None or int(ns) < request["commit"]:
            raise ValueError("out of order receipt")
        if msg["terminal"]:
            end = int(ns)
        else:
            partial.append((int(ns), msg["server_applied_ms"]))
    if partial and partial[-1][1] != linked[-1][1]:
        raise ValueError("inconsistent last partial application")
    return dict(
        status="linked",
        sequence=seq,
        impulse=impulse,
        interim=len(partial),
        terminal=end,
        native_ms=linked[-1][1],
        release_before_terminal=bool(
            release and (end is None or release["commit"] < end)
        ),
    )


def audit(root):
    cfg = read(root / "allocation.json")
    if cfg["study"] != "continued" or cfg["mode"] != "rehearsal":
        raise ValueError("requires an exposed E20 block")
    out = []
    for job in cfg["jobs"]:
        d = verify(root, job["tag"])
        trace = events(d)
        out.append(
            dict(
                tag=job["tag"],
                register=registers(trace, ordinary(d, "A")[2], job["arm"]),
                route=route(d, trace),
            )
        )
    return out
