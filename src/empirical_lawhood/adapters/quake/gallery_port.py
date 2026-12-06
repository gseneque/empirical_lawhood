# SPDX-License-Identifier: MPL-2.0
"""Record the author's fixed proposal before assigning an original public operation."""

import json

from empirical_lawhood.adapters.quake import gallery_world as world
from empirical_lawhood.adapters.quake.public_marks import (
    PublicMarkPort,
    digest,
    encoded,
)
from empirical_lawhood.methods.online_el import _canonical
from empirical_lawhood.methods.peer_forecasts import exchanged, forecast


class GalleryPort(PublicMarkPort):
    def __init__(self, config):
        super().__init__(config)
        g = config["gallery"]
        self.private = g["private"]
        self.fixture = config.get("commissioning_config") is None
        self.ticks = world.Ticks(self.private)
        self.keys = world.get_plan(self.db, config["world_id"], g["commitments"])
        self._evidence = None

    def assignment(self, native, offset, mark):
        if self.role != "B" or self.fixture:
            return None, mark
        key = (native["bridge_instance"], native["sequence"], offset)
        with self.db:
            self.db.execute("BEGIN IMMEDIATE")
            old = self.db.execute(
                "SELECT arm,presented FROM assignments WHERE bridge=? AND native=? AND offset=?",
                key,
            ).fetchone()
            if old:
                return tuple(old)
            state = world.get_state(self.db)
            shown = {"q": "x", "x": "q"}[mark] if state["flipped"] else mark
            index = self.db.execute(
                "SELECT coalesce(max(arm),0)+1 FROM assignments"
            ).fetchone()[0]
            self.db.execute(
                "INSERT INTO assignments VALUES(?,?,?,?,?,?)",
                (*key, index, mark, shown),
            )
            return index, shown

    def assignment_note(self, mark):
        return {}

    def present(self, event, native, evidence):
        location = self.locations.get(event["sequence"])
        if location is not None:
            location["available_ns"] = event.get("available_monotonic_ns")
        return super().present(event, native, evidence)

    def calibration(self):
        # Disposable mark commissioning always runs with the identity presentation.
        rows = self.db.execute(
            "SELECT checkpoint,row FROM evidence WHERE role=? AND kind='public-mark-delivery'",
            (self.role,),
        )
        result = {}
        for cp, raw in rows:
            r = json.loads(raw)
            o = r["observation"]
            if (
                not r["assisted"]
                and r["location"]["identity"]
                and r["original"] == o["mark"]
            ):
                result[o["sender"] + "/" + r["original"]] = {
                    "checkpoint": {"path": cp, "sha256": r["checkpoint_sha256"]},
                    "sequence": o["sequence"],
                    "offset": o["offset"],
                }
        return result

    def offer(self, authored, attempts):
        issue = authored["issue"]
        tail = self.ticks.tail()
        now = tail[-1]["time"] if tail else 0
        with self.db:
            self.db.execute("BEGIN IMMEDIATE")
            previous = self.db.execute(
                "SELECT row FROM gallery_offers WHERE issue=?", (issue,)
            ).fetchone()
            if previous:
                row = json.loads(previous[0])
                if row["authored"] != authored:
                    raise ValueError("same issue cutoff has different authorship")
                return row["assigned"]
            state = world.get_state(self.db)
            stage, idx, period = state["stage"], state["index"], state["period"]
            row = {
                "authored": authored,
                "attempts": attempts,
                "stage": stage,
                "period": period,
                "index": idx,
                "flipped": state["flipped"],
                "tick": tail[-1]["tick"] if tail else None,
                "native": now,
                "lock": state["lock"],
                "eligible": False,
                "assigned": None,
            }
            reason = None
            if stage not in ("discovery", "regular", "boundary"):
                reason = "between-periods-or-ended"
            elif (
                (
                    stage == "regular"
                    and idx >= world.schedule(self.keys)["lengths"][period]
                )
                or (stage == "boundary" and idx >= 5)
                or (stage == "discovery" and state["turns"] >= 256)
            ):
                reason = "period-fully-assigned"
            elif state["lock"] and state["lock"]["case"] != authored["case"]:
                reason = "different-local-inquiry"
            elif now < state["busy_until"]:
                reason = "prior-eight-second-window"
            elif state["busy_until"] and any(
                float((self.locations.get(r["seq"]) or {}).get("server_time") or 0)
                < state["busy_until"]
                for r in authored["false_start"][-2:]
            ):
                reason = "awaiting-two-post-window-frontiers"
            elif not world.settled(tail):
                reason = "unsettled-or-peer-unavailable"
            elif stage == "boundary" and (
                state["boundary_at"] is None
                or now - state["boundary_at"] >= 120
                or tail[-1]["mode"] != 2
            ):
                reason = "held-period-unavailable"
            donor = None
            if not reason and stage == "regular":
                donor = world.choose_donor(self.db, self.keys, issue, tail[-1])
                if not donor:
                    reason = "no-supported-discovery-donor"
            row["donor"] = donor
            if reason:
                row["reason"] = reason
            else:
                # The sequence-indexed choice is immutable even after an interrupted
                # dispatch. Keep the pre-draw seal and selected donor in the ledger.
                seal = digest([authored, attempts, donor, stage, period, idx])
                world.journal(
                    self.db, "offer-sealed", now, issue=issue, sha256=seal, donor=donor
                )
                kind, op, drive = world.allocation(self.keys, stage, period, idx)
                row.update(
                    eligible=True,
                    seal=seal,
                    kind=kind,
                    assigned=op,
                    drive=drive,
                    observed_mapping=state["flipped"],
                    ack_tick=tail[-1]["tick"],
                )
                state["index"] += 1
                if state["lock"] and stage == "discovery":
                    state["extended"] += 1
                state["busy_until"] = now + 8
                if stage == "boundary":
                    if idx == 4:
                        issues = [
                            json.loads(v[0])["authored"]["issue"]
                            for v in self.db.execute(
                                "SELECT row FROM gallery_offers ORDER BY issue"
                            )
                            if json.loads(v[0]).get("eligible")
                            and json.loads(v[0])["stage"] == "boundary"
                            and json.loads(v[0])["period"] == period
                        ]
                        w = authored["forecasts"]["w"]
                        row["exchanged"] = exchanged(attempts, w, issues) if w else None
                if state["frozen"] and state["frozen"]["case"] == authored["case"]:
                    row["frozen"] = forecast(
                        attempts,
                        authored["forecasts"]["w"],
                        outgoing=state["frozen"]["attempts"],
                    )
                if drive == "yoked":
                    # An assignment survives a process loss between durable intent
                    # and native acknowledgement, exactly as a refused mark does.
                    row["ack_tick"] = None
                    self.db.execute(
                        "INSERT INTO gallery_offers VALUES(?,?)", (issue, encoded(row))
                    )
                    world.put_state(self.db, state)
                    self.db.commit()
                    self.db.execute("BEGIN IMMEDIATE")
                    state = world.get_state(self.db)
                    ack = world.command(
                        self.db, self.private, self.ticks, state, "yoked", donor
                    )
                    row["ack_tick"] = ack["tick"] if ack else None
                    if ack:
                        state["busy_until"] = ack["time"] + 8
                world.put_state(self.db, state)
            self.db.execute(
                "INSERT OR REPLACE INTO gallery_offers VALUES(?,?)",
                (issue, encoded(row)),
            )
        self._evidence.append(
            _canonical(
                {"kind": "public-mark-peer-assignment", "cutoff": issue, "offer": row}
            )
        )
        return row["assigned"]

    def propose(self, actor, context, evidence, native):
        self._evidence = evidence
        actor.offer_port = self.offer if self.role == "A" else None
        try:
            return super().propose(actor, context, evidence, native)
        finally:
            self._evidence = None
            actor.offer_port = None

    def anchor(self, evidence):
        super().anchor(evidence)
        if self.locations:
            last = next(reversed(self.locations))
            evidence.append(
                {
                    "kind": "public-mark-peer-frontier",
                    "cutoff": last,
                    "location": self.locations[last],
                }
            )
        for e in evidence:
            if e["kind"] == "public-mark-peer-outcome":
                for w in [e["gate"], *e["ordinary_events"].values()]:
                    for key in ("hit", "prior"):
                        w[key + "_location"] = (
                            self.locations.get(w[key]["seq"]) if w[key] else None
                        )
