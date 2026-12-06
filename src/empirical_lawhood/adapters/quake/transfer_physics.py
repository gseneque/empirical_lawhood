# SPDX-License-Identifier: MPL-2.0
"""Attribute an ordinary transition using exact peer integration and native operands."""

from math import dist

from empirical_lawhood.methods.online_receivers import evaluate


class RelativeTicks:
    """Present physical lanes in sender/recipient order to symmetric measurements."""

    def __init__(self, ticks, sender):
        self.ticks, self.sender = ticks, sender

    def interval(self, start, end):
        rows = self.ticks.interval(start, end)
        if self.sender == "B":
            return [{**r, "A": r["B"], "B": r["A"]} for r in rows]
        return rows


def witness(
    watch, send, terminal, others, ticks, sender, gallery_measure=None, moves=None
):
    if not watch or not watch.get("hit") or watch["before_hit_missing"]:
        return {"status": "no-covered-transition"}
    if not send or send["disposition"] not in ("one-way-use", "joint-use-candidate"):
        return {"status": "no-isolated-acquired-response"}
    first, last = (
        terminal.get(k)
        for k in ("first_integration_server_time", "last_integration_server_time")
    )
    left, right = (watch.get(k + "_location") or {} for k in ("prior", "hit"))
    if (
        None in (first, last, left.get("server_time"), right.get("server_time"))
        or left.get("world") != terminal.get("request_world_instance")
        or left.get("body") != right.get("body")
    ):
        return {"status": "unresolved-native-bracket"}
    t0, t1, lo, hi = map(
        float, (first, last, left["server_time"], right["server_time"])
    )
    proof = {
        "request": send["recipient_request"],
        "dose_ms": terminal["applied_duration_ms"],
        "integration": [first, last],
        "witness_bracket": [left["server_time"], right["server_time"]],
        "received": [watch["prior"]["seq"], watch["hit"]["seq"]],
        "term": watch["term"],
        "ordinary_operands": [watch["prior"]["value"], watch["hit"]["value"]],
    }
    if hi <= t0:
        return {**proof, "status": "return-before-peer-integration"}
    if any(
        request != proof["request"] and start <= hi and end >= t0
        for request, start, end in others
    ):
        return {**proof, "status": "overlapping-peer-input"}
    if moves is not None and terminal.get("request_sequence") is not None:
        native = moves.relative_change(watch, terminal["request_sequence"], t0, t1)
        if native:
            return {**proof, **native}
    if ticks is None:
        return {**proof, "status": "individual-native-source-unresolved"}
    relative = RelativeTicks(ticks, sender)
    rows = relative.interval(t0 - 0.20, hi + 0.05)
    if (
        len(rows) < 3
        or rows[0]["time"] > t0
        or rows[-1]["time"] < hi
        or any(
            r["mode"]
            or r["A"]["body"] != left["body"]
            or not r["B"]["player"]
            or r["B"]["body"] != rows[0]["B"]["body"]
            for r in rows
        )
        or any(b["time"] - a["time"] > 0.2 for a, b in zip(rows, rows[1:]))
    ):
        return {**proof, "status": "native-coverage-or-scope"}
    term = watch["term"]
    parts = term["source"].split(".")
    if len(parts) == 4 and parts[-1] in ("0", "1", "2") and parts[0] in ("r1", "r2"):
        axis = int(parts[-1])
        peer = rows[0]["B"]
        pointer = parts[0] == "r2" and parts[1] == str(peer["pointer"])
        body = parts[0] == "r1" and parts[1] == str(peer["player"] - 1)
        if body or pointer:
            field = "position" if body else "tip"

            def at(r):
                return r["B"][field][axis] - r["A"]["position"][axis]

            before = next((r for r in reversed(rows) if r["time"] <= lo), None)
            after = next((r for r in reversed(rows) if r["time"] <= hi), None)
            if before and after and before["tick"] < after["tick"]:
                delta = after["B"][field][axis] - before["B"][field][axis]
                matched = (
                    abs(float(watch["prior"]["value"]) - at(before)) <= 0.25
                    and abs(float(watch["hit"]["value"]) - at(after)) <= 0.25
                    and abs(delta) > 0.125
                    and evaluate(term, at(before), at(after))
                    and not evaluate(term, at(before), at(after) - delta)
                )
                bracket = [
                    r for r in rows if before["tick"] <= r["tick"] <= after["tick"]
                ]
                change = next(
                    (
                        b
                        for a, b in zip(bracket, bracket[1:])
                        if evaluate(term, at(a), at(b))
                    ),
                    None,
                )
                motion = [
                    (a, b)
                    for a, b in zip(rows, rows[1:])
                    if dist(a["B"]["bearing"], b["B"]["bearing"]) > 1e-5
                ]
                # The pointer is a fixed geometric function of received signed look.
                # Free body motion can also contain gravity, inertia or a collision.
                if (
                    pointer
                    and matched
                    and change
                    and motion
                    and all(a["time"] <= t1 and b["time"] >= t0 for a, b in motion)
                ):
                    drive = [b for a, b in motion if b["tick"] + 1 == change["tick"]]
                    if drive:
                        return {
                            **proof,
                            "status": "attributed",
                            "mechanism": "native-bearing-to-observed-pointer",
                            "source_body": peer["body"],
                            "entity": peer["pointer"],
                            "units": "Quake units",
                            "ticks": [drive[0]["tick"], change["tick"]],
                            "native_operands": [at(before), at(after)],
                        }
                if body and matched:
                    proof["observed_peer_displacement"] = delta
    if gallery_measure and (
        term["source"] in ("s2", "s5")
        or (
            len(parts) == 4
            and parts[0] in ("r1", "r2")
            and parts[-1] == "2"
            and parts[1].isdigit()
        )
    ):
        grade = gallery_measure(
            {"authored": {"leaf": {"gate": term}}},
            {"assessment": {"g": True}, "gate": watch},
            {**send, "disposition": "one-way-use"},
            terminal,
            relative,
        )
        if grade == "attributed":
            return {
                **proof,
                "status": grade,
                "mechanism": "native-bearing-to-brush",
                "source_body": rows[0]["B"]["body"],
                "entity": rows[-1]["A"]["brush"],
                "units": "Quake units",
                "ticks": [rows[0]["tick"], rows[-1]["tick"]],
            }
        proof["venue_assessment"] = grade
    return {**proof, "status": "individual-native-source-unresolved"}
