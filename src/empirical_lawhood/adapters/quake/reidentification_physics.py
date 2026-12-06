# SPDX-License-Identifier: MPL-2.0
"""Observer-only physical attribution of an acquired look, pointer and carried body."""

from math import dist, sqrt

from empirical_lawhood.methods.online_receivers import evaluate


def gallery_route(ticks, side, send, receipt, motors, common_end):
    """Trace one acquired native response. Stop at the selected common frontier."""
    role, peer = send["sender"], send["recipient"]
    request = send["recipient_request"]
    row = {"sender": role, "recipient": peer, "send": send["send"], "request": request,
           "status": "no-signed-look", "body_carried": False}
    step = send["step"]["controls"]
    if not (float(step["a3"]) or float(step["a4"])):
        return row
    first, last = (float(receipt[k]) for k in ("first_integration_server_time", "last_integration_server_time"))
    series = [r for r in ticks.interval(first - .30, min(last + 2.1, common_end)) if r["time"] <= common_end]
    pairs = list(zip(series, series[1:]))
    changes = [(a, b) for a, b in pairs if a["time"] <= last and b["time"] >= first
               and dist(a[peer]["bearing"], b[peer]["bearing"]) > 1e-5]
    row.update(integration=[first, last], dose_ms=receipt["applied_duration_ms"],
               world=receipt["request_world_instance"], status="ambiguous-bearing")
    if len(changes) != 1:
        return row
    before, turned = changes[0]
    for axis, control in enumerate(("a3", "a4")):
        angle = (turned[peer]["angles"][axis] - before[peer]["angles"][axis] + 180) % 360 - 180
        requested = float(step[control])
        if (not requested and abs(angle) > .01) or (requested and angle * requested <= 0):
            row["status"] = "bearing-differs-from-request"
            return row
    pointer = next((r for r in series if r["tick"] == turned["tick"] + 1), None)
    if pointer is None:
        row["status"] = "pointer-outside-cut"
        return row
    u, v = before[peer]["bearing"], turned[peer]["bearing"]
    expected = [32 * (b-a) for a, b in zip(u, v)]
    observed = [b-a for a, b in zip(turned[peer]["tip"], pointer[peer]["tip"])]
    if max(abs(a-b) for a, b in zip(expected, observed)) > .001:
        row["status"] = "pointer-unresolved"
        return row
    def continuous(span):
        return (all(t["mode"] == 0 and all(t[r]["player"] == turned[r]["player"] != 0
                    and t[r]["body"] == turned[r]["body"] for r in (role, peer)) for t in span)
                and all(b["tick"] == a["tick"]+1 and 0 < b["time"]-a["time"] <= .20
                        for a, b in zip(span, span[1:]))
                and all(dist(t[peer]["bearing"], v) < 1e-5 for t in span if t["tick"] >= turned["tick"])
                and not any(req != request and lo <= span[-1]["time"] and hi >= before["time"]-.05
                            for req, lo, hi in motors))
    pointers = [before, turned, pointer]
    if not continuous(pointers):
        row["status"] = "source-coverage-or-competition"
        return row
    row.update(status="pointer-only", source_body=turned[peer]["body"], own_body=turned[role]["body"],
               own_entity=turned[role]["player"], pointer_entity=turned[peer]["pointer"],
               pointer_step=[turned["tick"], pointer["tick"]], bearing_tick=turned["tick"],
               pointer_delta=observed)
    lane = side if peer == "A" else 1-side
    def target(bearing):
        return 48/sqrt(3)*((1 if lane == 0 else -1)*(bearing[0]+bearing[1])+bearing[2])
    old, new = target(u), target(v)
    switch = next((b for a, b in pairs if a["time"] < turned["time"]+.751 and
                   b["time"] >= turned["time"]+.749 and abs(a[role]["target"]-old) < .001
                   and abs(b[role]["target"]-new) < .001 and abs(new-old) > .01), None)
    if switch is None:
        return row
    drive = [switch]
    for item in series[series.index(switch)+1:]:
        if abs(item[role]["target"] - new) > .001:
            break
        drive.append(item)
        if abs(item[role]["height"] - new) < .01:
            break
    end = drive[-1]
    span = [r for r in series if before["tick"] <= r["tick"] <= end["tick"]]
    pre = next((r for r in span if r["tick"] == switch["tick"] - 1), None)
    settled = (pre is not None and abs(pre[role]["target"]-old) <= .025
               and all(abs(r[role]["height"]-old) <= .025 for r in (pre, switch)))
    height = [r[role]["height"] for r in (switch, end)]
    delta = height[1]-height[0]
    if (not continuous(span) or not settled or abs(delta) <= .01 or (new-old)*delta <= 0
            or switch[role]["command"]*delta <= 0 or any(
                t[role]["obstruction_count"] != switch[role]["obstruction_count"] for t in drive)):
        row["floor_status"] = "incomplete-or-competing-drive"
        return row
    body = [r[role]["position"][2] for r in (switch, end)]
    carried = all(r[role]["onground"] and r[role]["ground"] == r[role]["brush"]
                  and abs((r[role]["position"][2]-body[0])-(r[role]["height"]-height[0])) <= .025
                  for r in drive)
    row.update(status="body-carried" if carried else "platform-moved", body_carried=carried,
               floor_ticks=[switch["tick"], end["tick"]], floor_times=[switch["time"], end["time"]],
               target=[old, new], height=height, body_height=body, floor_delta=delta)
    return row


def received_witness(ticks, route, watch):
    """Match the actual two received ordinates to one unique native moving tick pair."""
    if not watch or not watch.get("hit") or watch.get("before_hit_missing") or not route:
        return None
    term = watch["term"]
    if term.get("test") not in ("increases", "decreases"):
        return None
    role, peer = route["sender"], route["recipient"]
    parts = term["source"].split(".")
    if term["source"] == "s2" and route.get("body_carried"):
        limits = route["floor_ticks"]
        def coordinate(t):
            return t[role]["position"][2]
        mechanism = "native-look-delayed-brush-carries-observer"
    elif ("pointer_step" in route and len(parts) == 4 and parts[0] == "r2"
          and parts[1] == str(route["pointer_entity"]) and parts[-1] in ("0", "1", "2")):
        limits = route["pointer_step"]
        axis = int(parts[-1])
        def coordinate(t):
            return t[peer]["tip"][axis] - t[role]["position"][axis]
        mechanism = "native-look-changes-observed-pointer"
    else:
        return None
    left, right = watch.get("prior_location") or {}, watch.get("hit_location") or {}
    if (left.get("world") != route["world"] or right.get("world") != route["world"]
            or any(p.get("body") != route["own_body"] or not p.get("identity")
                   or p["identity"][0] != route["world"] or int(p["identity"][1])+1 != route["own_entity"]
                   for p in (left, right))
            or not left.get("arrival") or not right.get("arrival") or not right.get("available_ns")):
        return None
    a, b = float(watch["prior"]["value"]), float(watch["hit"]["value"])
    lo, hi = float(left["server_time"]), float(right["server_time"])
    rows = ticks.interval(lo-.06, hi+.06)
    matches = []
    for x, y in zip(rows, rows[1:]):
        if not (limits[0] <= x["tick"] < y["tick"] <= limits[1] and y["tick"] == x["tick"]+1
                and abs(x["time"]-lo) <= .05 and abs(y["time"]-hi) <= .05
                and x["arrival"]*1e9 <= left["arrival"] and y["arrival"]*1e9 <= right["arrival"]):
            continue
        v0, v1 = coordinate(x), coordinate(y)
        if max(abs(v0-a), abs(v1-b)) > .25 or not evaluate(term, v0, v1):
            continue
        if mechanism == "native-look-changes-observed-pointer":
            delta = y[peer]["tip"][axis]-x[peer]["tip"][axis]
            if abs(delta) <= .01 or evaluate(term, v0, v1-delta):
                continue
        matches.append([x["tick"], y["tick"], v0, v1, y["arrival"]])
    if len(matches) != 1:
        return None
    return {"status": "attributed", "mechanism": mechanism, "request": route["request"],
            "integration": route["integration"], "dose_ms": route["dose_ms"], "term": term,
            "source_body": route["source_body"], "native_pair": matches[0], "ordinary_operands": [a, b],
            "received": [watch["prior"]["seq"], watch["hit"]["seq"]], "available_ns": right["available_ns"]}
