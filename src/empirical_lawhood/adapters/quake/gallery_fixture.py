# SPDX-License-Identifier: MPL-2.0
"""Disposable native excitation, independently identifiable in the two original histories."""

import json
from pathlib import Path

from empirical_lawhood.adapters.quake import gallery_world as w
from empirical_lawhood.adapters.quake.public_marks import encoded
from empirical_lawhood.storage.operational_encounter import atomic_projection


def contact(port, message, hello, encounter, *, context_ready, operational_request):
    if message.get("terminal") and message.get("request_id") == getattr(
        port, "fixture_request", None
    ):
        if not message.get("control_values_received") or not message.get(
            "server_applied_ms"
        ):
            port.fixture_index -= 1
        port.fixture_request = None
        return
    if (
        message.get("channel") != "client_state"
        or not context_ready(message, hello)
        or encounter.pending
    ):
        return
    if encounter.clock_ns() - message["received_monotonic_ns"] > 100_000_000:
        return
    if not getattr(port, "fixture_ready", False):
        with port.db:
            w.journal(port.db, "fixture-ready", message["server_time"], role=port.role)
        port.fixture_ready = True
    path = Path(port.private) / ("fixture-" + port.role)
    if not path.exists():
        return
    command = json.loads(path.read_bytes())
    if command["index"] <= getattr(port, "fixture_index", 0):
        return
    port.fixture_index = command["index"]
    operands = {
        "duration_ms": 192,
        "angles": command["angles"],
        "forwardmove": 0,
        "sidemove": 0,
        "upmove": 0,
        "buttons": 0,
        "impulse": 0,
    }
    request = operational_request(
        message,
        hello,
        encounter.next_request_sequence,
        operands,
        prefix="apparatus",
        lifetime=0.9,
    )
    port.fixture_request = request["request_id"]
    receipt = encounter.submit(request, origin="engineering-commissioning")
    if receipt.get("terminal") and not receipt.get("server_applied_ms"):
        port.fixture_index -= 1
    with port.db:
        w.journal(
            port.db,
            "fixture-request",
            message["server_time"],
            role=port.role,
            request=request,
        )


def advance(db, pair):
    private = Path(pair["gallery"]["private"])
    ticks = w.Ticks(private)
    tail = ticks.tail()
    if not w.settled(tail):
        return
    now = tail[-1]["time"]
    with db:
        db.execute("BEGIN IMMEDIATE")
        s = w.get_state(db)
        if "fixture_start" not in s:
            ready = {
                json.loads(r[0])["role"]
                for r in db.execute(
                    "SELECT row FROM gallery_journal WHERE kind='fixture-ready'"
                )
            }
            if ready != {"A", "B"}:
                return
            s.update(
                fixture_start=now,
                fixture_tick=tail[-1]["tick"],
                fixture_stage=0,
                bearings={k: list(tail[-1][k]["angles"]) + [0] for k in ("A", "B")},
            )
            w.journal(db, "fixture-start", now, tick=s["fixture_tick"])
        elapsed = now - s["fixture_start"]
        i = s["fixture_stage"]
        if i < 7 and elapsed >= (1, 4, 10, 11, 14, 17, 20)[i]:
            if i in (0, 1, 3, 4):
                for role in ("A", "B") if i < 2 else ("B",):
                    angles = s["bearings"][role][:]
                    if i in (0, 3):
                        angles[0] = 45
                        angles[1] = (angles[1] + 100) % 360
                    atomic_projection(
                        private / ("fixture-" + role),
                        {"index": i + 1, "angles": angles},
                    )
            elif i == 2:
                w.command(db, private, ticks, s, "held")
            elif i == 5:
                w.command(db, private, ticks, s, "live")
            elif i == 6:
                start = s["fixture_tick"]
                rows = ticks.interval(s["fixture_start"], s["fixture_start"] + 8)
                rows = [r for r in rows if r["tick"] >= start]
                d = {
                    "first": start,
                    "last": rows[-1]["tick"],
                    "height": rows[0]["A"]["height"],
                    "target": rows[0]["A"]["target"],
                    "speed": rows[0]["A"]["speed"],
                    "sha256": w.digest([(r["time"], r["A"]["target"]) for r in rows]),
                }
                db.execute(
                    "INSERT OR IGNORE INTO gallery_donors VALUES(?,?)",
                    (start, encoded(d)),
                )
                keys = w.get_plan(db, pair["world"], pair["gallery"]["commitments"])
                donor = w.choose_donor(db, keys, 0, tail[-1])
                if donor:
                    w.command(db, private, ticks, s, "yoked", donor)
                w.journal(db, "fixture-donor", now, matched=bool(donor))
            s["fixture_stage"] += 1
        w.put_state(db, s)
