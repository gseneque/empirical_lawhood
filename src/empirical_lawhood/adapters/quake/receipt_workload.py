# SPDX-License-Identifier: MPL-2.0
"""Disposable round-trip load standard drawn from two authenticated mature decisions."""

import json
from pathlib import Path
from time import monotonic_ns

from empirical_lawhood.adapters.quake import gallery_world
from empirical_lawhood.adapters.quake.observations import (
    contact_profile,
    control_menu,
    native_operands,
)
from empirical_lawhood.adapters.quake.public_marks import connect, digest, encoded
from empirical_lawhood.adapters.quake.rolling_blocks import file_hash
from empirical_lawhood.methods.receipt_igus import ReceiptIGUS
from empirical_lawhood.methods.transfer_design import CELLS


# Both selected checkpoints immediately precede E13's failed late protected exchange.
ORIGINAL = {
    "sender": (
        "B",
        122114,
        8,
        "caf37a9967929145318e486300459dad9261a021278457376d179cf8402adacd",
    ),
    "recipient": (
        "A",
        122094,
        55,
        "2320e9996d466afeb5ad3604c879ff490679e569497a56039fc32cdc0cf47c5b",
    ),
}


def prepare(original, work, database, key, *, load, storage, project):

    pair = load(original / "pair.json")
    seal = load(original / "transfer-seal.json")
    archive = original / "transfer-ledger.sqlite3"
    if seal["world"] != pair["world"] or seal["ledger"] != file_hash(archive):
        raise ValueError("load standard requires the original sealed ledger")
    result = {}
    db = gallery_world.sealed_database(archive)
    try:
        for function, (role, cut, number, expected) in ORIGINAL.items():
            cfg = load(pair["observers"][role])
            store = storage(cfg)[3]
            cp = store.read(f"epochs/00000045/checkpoints/{number:06}.json")
            issue = next(
                e
                for e in cp["inquiry_evidence"]
                if e["kind"] == "decision-opportunity" and e["cutoff"] == cut
            )
            ref = issue["predecision"]
            if ref["sha256"] != expected:
                raise ValueError("different populated input checkpoint")
            saved = store.read_ref(ref)["actor"]
            clock = next(
                e["clock_ns"]
                for e in cp["inquiry_evidence"]
                if e["kind"] == "public-mark-peer-decision-clock" and e["cutoff"] == cut
            )
            times = {
                r["issue"]: r["start"]["time"]
                for (raw,) in db.execute(
                    "SELECT row FROM evidence WHERE role=? AND kind='public-mark-transfer-effect-seed-start'",
                    (role,),
                )
                if (r := json.loads(raw))
            }
            payload = {
                "actor": saved,
                "seed_times": times,
                "historical_clock": clock,
                "tie_seed": cfg["transfer_tie_seed"],
            }
            path = work / ("workload-" + function + ".json")
            project(path, payload)
            result[function] = {
                "file": str(path),
                "sha256": file_hash(path),
                "world": pair["world"],
                "role": role,
                "cutoff": cut,
                "checkpoint": ref,
                "actor_bytes": len(encoded(saved).encode()),
            }
    finally:
        db.close()
    with connect(database) as db:
        db.execute("CREATE TABLE workload_ready(role PRIMARY KEY)")
        db.execute("""CREATE TABLE workload_cells(id INTEGER PRIMARY KEY, sender, original, presented,
                   status, start_ns, sender_request, recipient_request, delivery)""")
        cells = []
        for repeat in range(2):
            deck = [(role, x, y) for role in ("A", "B") for x, y in CELLS]
            deck.sort(key=lambda cell: digest([key, repeat, cell]))
            cells.extend(deck)
        db.executemany(
            "INSERT INTO workload_cells VALUES(?,?,?,?,'planned',0,NULL,NULL,NULL)",
            [(i, *cell) for i, cell in enumerate(cells, 1)],
        )
    return result


class PopulatedExchange:
    def __init__(self, port, spec):
        self.port, self.role, self.db = port, port.role, port.db
        self.spec, self.actors, self.prepared = spec, {}, {}
        self.next_poll = 0
        self.ready = False
        for name, ref in spec.items():
            path = Path(ref["file"])
            if file_hash(path) != ref["sha256"]:
                raise ValueError("populated commissioning workload changed")
            self.actors[name] = json.loads(path.read_bytes())
            self.restore(name)
        self.heard = {}

    def restore(self, name):
        sample = self.actors[name]
        actor = ReceiptIGUS({**sample["actor"], "schema": ReceiptIGUS.schema})
        for s in actor.transfer["suppliers"]:
            for e in s["examples"]:
                e["issue_time"] = sample["seed_times"][str(e["issue"])]
        self.prepared[name] = actor

    def presentation(self, native, offset, mark):
        row = self.db.execute(
            """SELECT id,presented FROM workload_cells WHERE sender<>? AND original=?
                             AND status='sending' ORDER BY id LIMIT 1""",
            (self.role, mark),
        ).fetchone()
        if row:
            return -row[0], row[1]
        return None, mark

    def delivered(self, event, records):
        for r in records:
            if r["kind"] == "public-mark-delivery" and (r.get("assigned_arm") or 0) < 0:
                idx = -r["assigned_arm"]
                o = r["observation"]
                self.heard[idx] = (
                    o["mark"],
                    event["sequence"],
                    event["available_monotonic_ns"],
                )
                with self.db:
                    self.db.execute(
                        "UPDATE workload_cells SET delivery=? WHERE id=?",
                        (encoded(self.heard[idx]), idx),
                    )

    def advance(self, message, hello, encounter, *, context_ready, operational_request):
        if not self.ready:
            with self.db:
                self.db.execute(
                    "INSERT OR IGNORE INTO workload_ready VALUES(?)", (self.role,)
                )
            self.ready = True
        if (
            not context_ready(message, hello)
            or message.get("channel") != "client_state"
            or encounter.pending
        ):
            return
        now = monotonic_ns()
        if (
            now < self.next_poll
            or message.get("health", (message.get("own_state") or {}).get("health", 0))
            <= 0
        ):
            return
        self.next_poll = now + 40_000_000
        if self.db.execute("SELECT COUNT(*) FROM workload_ready").fetchone()[0] != 2:
            return
        row = self.db.execute("""SELECT id,sender,original,presented,status,start_ns FROM workload_cells
                            WHERE status NOT IN ('done','quiet','timeout') ORDER BY id LIMIT 1""").fetchone()
        if not row:
            return
        idx, sender, original, presented, status, start = row
        if start and now - start > 4_000_000_000:
            with self.db:
                self.db.execute(
                    "UPDATE workload_cells SET status='timeout' WHERE id=? AND status=?",
                    (idx, status),
                )
            return
        sending = self.role == sender
        if (
            sending
            and status != "planned"
            or not sending
            and (status != "sending" or idx not in self.heard)
        ):
            return
        name = "sender" if sending else "recipient"
        if name not in self.prepared:
            self.restore(name)
            return
        encounter.flush()
        live = encounter.latest_context
        if (
            not live
            or live["sequence"] != message["sequence"]
            or monotonic_ns() - encounter.latest_context_arrival_ns > 200_000_000
        ):
            return
        begin = monotonic_ns()
        actor = self.prepared.pop(name)
        sample = self.actors[name]
        heard = None if sending else self.heard.pop(idx)
        assigned = []

        def reserve(authored, _):
            before = monotonic_ns()
            with self.db:
                self.db.execute(
                    "UPDATE workload_cells SET status='sending',start_ns=? WHERE id=? AND status='planned'",
                    (before, idx),
                )
            assigned.append([before, monotonic_ns(), digest(authored)])
            return original

        if sending:
            actor.offer_port = reserve
        else:
            # Substitute only the letter in the archived recipient's actual acquired association query.
            # The live ordinary packet's sender, body, cutoff and availability are preserved separately.
            actor.marks["heard"]["mark"] = heard[0]
        ctx = {
            "controls": control_menu(),
            "contact_profile": contact_profile(),
            "duration_ms": 64,
            "contact_available": True,
            "peer_issue_monotonic_ns": sample["historical_clock"],
            "transfer_tie_seed": sample["tie_seed"],
        }
        proposal = actor.propose(ctx)
        clock = monotonic_ns()
        if sending and (
            len(assigned) != 1
            or original in ("x", "q")
            and proposal["command"]["argument"] != original
        ):
            raise ValueError("mature sender did not select the assigned operation")
        if not sending and (
            (proposal["scientific"]["trial"].get("public_mark") or {}).get("role")
            != "recipient"
        ):
            raise ValueError("mature recipient did not select its acquired response")
        quiet = sending and original == "quiet"
        if quiet and proposal["kind"] != "observation-window":
            raise ValueError("mature quiet workload selected a native contact")
        request = (
            None
            if quiet
            else operational_request(
                live,
                hello,
                encounter.next_request_sequence,
                native_operands(proposal, live),
                prefix="workload",
            )
        )
        cutoff = encounter.authenticated_cutoff
        evidence = {
            "kind": "public-mark-workload",
            "cutoff": cutoff,
            "cell": idx,
            "function": name,
            "request": request and request["request_id"],
            "source": self.spec[name]["checkpoint"],
            "actor_bytes": self.spec[name]["actor_bytes"],
            "context_read_ns": encounter.latest_context_arrival_ns,
            "begin_ns": begin,
            "end_ns": clock,
            "reservation": assigned,
            "heard": heard,
            "original": original if sending else None,
            "presented": None if sending else heard[0],
            "proposal": proposal,
            "operands": None if quiet else native_operands(proposal, live),
        }
        encounter.inquiry_evidence.append(evidence)
        if quiet:
            encounter.flush(force=True)
            with self.db:
                self.db.execute(
                    "UPDATE workload_cells SET status='quiet' WHERE id=?", (idx,)
                )
            return
        # Publish the mature post-choice organization and prospective operands on the real request path.
        # The disposable recorder's own current input checkpoint still identifies the living body.
        field = "sender_request" if sending else "recipient_request"
        with self.db:
            self.db.execute(
                f"UPDATE workload_cells SET {field}=? WHERE id=?",
                (request["request_id"], idx),
            )
        encounter.commissioning_load_state = actor.checkpoint_fields()
        encounter.submit(request, origin="engineering-commissioning")
        if not sending:
            with self.db:
                self.db.execute(
                    "UPDATE workload_cells SET status='done' WHERE id=?", (idx,)
                )
