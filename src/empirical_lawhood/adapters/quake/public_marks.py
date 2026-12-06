# SPDX-License-Identifier: MPL-2.0
"""Present ordinary public prints and index source-bound evidence for the investigator."""

from collections import OrderedDict
from hashlib import sha256
import json
from pathlib import Path
import secrets
import sqlite3
import time

from empirical_lawhood.adapters.quake.observations import _record_scope, native_operands, situated_records


def encoded(obj):
    return json.dumps(obj, sort_keys=True, separators=(",", ":"), allow_nan=False)


def digest(obj):
    return sha256(encoded(obj).encode()).hexdigest()


def initialize(path, world, *, gallery=False):
    path = Path(path)
    path.touch(mode=0o600, exist_ok=False)
    db = sqlite3.connect(path)
    try:
        db.executescript("""
            PRAGMA journal_mode=WAL;
            CREATE TABLE experiment(world TEXT PRIMARY KEY, schedule TEXT NOT NULL);
            CREATE TABLE users(role TEXT PRIMARY KEY, identity TEXT NOT NULL);
            CREATE TABLE challenge(mark TEXT PRIMARY KEY, evidence TEXT NOT NULL);
            CREATE TABLE assignments(bridge TEXT, native INTEGER, offset INTEGER, arm INTEGER UNIQUE,
                                     original TEXT, presented TEXT, PRIMARY KEY(bridge,native,offset));
            CREATE TABLE evidence(role TEXT, checkpoint TEXT, idx INTEGER, cut INTEGER, kind TEXT, row TEXT,
                                  PRIMARY KEY(role,checkpoint,idx));
            CREATE INDEX evidence_kind ON evidence(kind,role);
        """)
        schedule = [] if gallery else [False] * 6 + [True] * 6
        secrets.SystemRandom().shuffle(schedule)
        with db:
            db.execute("INSERT INTO experiment VALUES(?,?)", (world, encoded(schedule)))
        return digest(schedule)
    finally:
        db.close()


def connect(path):
    db = sqlite3.connect(Path(path).resolve().as_uri() + "?mode=rw", uri=True, timeout=10)
    db.row_factory = sqlite3.Row
    return db


class PublicMarkPort:
    def __init__(self, config):
        selection = config["public_mark_observer"]
        self.role = selection["role"]
        self.name = "EL-" + self.role
        if self.role not in ("A", "B"):
            raise ValueError("unknown ordinary observer")
        self.db = connect(selection["database"])
        world, schedule = self.db.execute("SELECT world,schedule FROM experiment").fetchone()
        self.schedule = json.loads(schedule)
        if world != config["world_id"] or digest(self.schedule) != selection["schedule_sha256"]:
            raise ValueError("public observer selected another world or challenge")
        self.locations = OrderedDict()
        self.identity = None
        self._ready = False
        self._next_ready_check = 0

    def ready(self):
        if self.identity and not self._ready and time.monotonic() >= self._next_ready_check:
            self._next_ready_check = time.monotonic() + 0.25
            identities = [json.loads(r[0]) for r in self.db.execute("SELECT identity FROM users")]
            self._ready = (len(identities) == 2 and identities[0][0] and identities[0][0] == identities[1][0]
                           and identities[0][1] != identities[1][1] and identities[0][2] != identities[1][2])
            if self._ready and self.role == "B":
                # Both clients keep observing. Only the disposable instrument
                # fixtures run in series, using the peer's actual printed marks.
                self._ready = {"EL-A/x", "EL-A/q"} <= self.calibration().keys()
        return self._ready

    def calibration(self):
        witnesses = {}
        for cp, raw in self.db.execute("SELECT checkpoint,row FROM evidence WHERE role=? AND kind='public-mark-delivery'",
                                      (self.role,)):
            e = json.loads(raw)
            o = e["observation"]
            if not e["assisted"] and e["assigned_arm"] is None and e["location"]["identity"]:
                witnesses[o["sender"] + "/" + e["original"]] = {
                    "checkpoint": {"path": cp, "sha256": e["checkpoint_sha256"]},
                    "sequence": o["sequence"], "offset": o["offset"]}
        return witnesses

    def close(self):
        self.db.close()

    def locate(self, event, native):
        user = native.get("ordinary_own_userid")
        if user and native.get("ordinary_own_name"):
            observed = [native["world_instance"], native["ordinary_own_slot"], user, native["ordinary_own_name"]]
            if observed[3] != self.name:
                raise ValueError(f"expected ordinary client {self.name}, received {observed[3]}")
            if self.identity != observed:
                with self.db:
                    self.db.execute("INSERT INTO users VALUES(?,?) ON CONFLICT(role) DO UPDATE SET identity=excluded.identity",
                                    (self.role, encoded(observed)))
                self.identity = observed
                self._ready = False
        self.locations[event["sequence"]] = {
            "arrival": event["channel_arrival_monotonic_ns"], "utc": event["channel_arrival_at_utc"],
            "world": native.get("world_instance"),
            "server_time": str(native["server_time"]) if native.get("server_time") is not None else None,
            "body": native.get("body_generation"), "identity": self.identity,
        }
        if len(self.locations) > 4096:
            self.locations.popitem(last=False)

    def assignment(self, native, offset, mark):
        if self.role != "B":
            return None, mark
        key = (native["bridge_instance"], native["sequence"], offset)
        with self.db:
            row = self.db.execute("SELECT arm,presented FROM assignments WHERE bridge=? AND native=? AND offset=?", key).fetchone()
            if row:
                return tuple(row)
            if not self.db.execute("SELECT 1 FROM challenge WHERE mark=?", (mark,)).fetchone():
                return None, mark
            n, = self.db.execute("SELECT count(*) FROM assignments").fetchone()
            if n >= len(self.schedule):
                return None, mark
            presented = ("q" if mark == "x" else "x") if self.schedule[n] else mark
            self.db.execute("INSERT INTO assignments VALUES(?,?,?,?,?,?)", (*key, n + 1, mark, presented))
            return n + 1, presented

    def assignment_note(self, mark):
        nomination, = self.db.execute("SELECT evidence FROM challenge WHERE mark=?", (mark,)).fetchone()
        return {"nomination": json.loads(nomination)}

    def present(self, event, native, evidence):
        delivered = dict(event)
        delivered.pop("raw_json")
        prints = native.get("public_marks", ())
        if not prints:
            return delivered
        packet = bytearray.fromhex(native["packet_hex"])
        last = -1
        observations = []
        coordinates = _record_scope(native)
        for entry in prints:
            sender, offset = entry["sender"], entry["offset"]
            if sender not in ("EL-A", "EL-B") or type(offset) is not int or not last < offset < len(packet):
                raise ValueError("invalid decoded public print location")
            prefix = b"\x08\x03" + sender.encode() + b": "
            if packet[max(0, offset-len(prefix)):offset] != prefix or packet[offset+1:offset+3] != b"\n\0":
                raise ValueError("decoded public print differs from its original packet")
            original = chr(packet[offset])
            if original not in ("x", "q"):
                raise ValueError("invalid public mark")
            last = offset
            assisted = event["infrastructure_exposure"]
            own = sender == self.name
            arm, shown = (None, original)
            if not own and not assisted and self.identity and coordinates["context_id"]:
                arm, shown = self.assignment(native, offset, original)
            packet[offset] = ord(shown)
            obs = {"sender": sender, "mark": shown, "self_echo": own, "sequence": event["sequence"],
                   "offset": offset, "scope": [coordinates["clock_id"], coordinates["context_id"]]}
            evidence.append({"kind": "public-mark-delivery", "cutoff": event["sequence"], "observation": obs,
                             "original": original, "assigned_arm": arm, "assisted": assisted,
                             "native_sequence": native["sequence"], "bridge": native["bridge_instance"],
                             "original_sha256": event["payload_sha256"]})
            if arm is not None:
                evidence[-1].update(self.assignment_note(original))
            if not assisted:
                observations.append(obs)
        if observations:
            presented = {**native, "packet_hex": packet.hex()}
            delivered["ordinary_records"] = [{**r, "source_input_sequence": event["sequence"]}
                                             for r in situated_records(presented)]
            delivered["public_marks"] = observations
            # No original mark, raw packet or assignment flag crosses into the actor.
            delivered["payload_sha256"] = digest(presented)
        return delivered

    @staticmethod
    def contact(proposal, native):
        if not proposal or proposal.get("kind") == "observation-window":
            return None
        return encoded(native_operands(proposal, native))

    def propose(self, actor, context, evidence, native):
        heard = actor.marks["heard"]
        inspect = (heard and not actor.trial and not actor.pending and actor.marks["responses"]
                   and any(r["sender"] == heard["sender"] and r["mark"] == heard["mark"] for r in actor.marks["responses"]))
        initial = actor.state if inspect else None
        choice = actor.propose(context)
        proof = ((choice or {}).get("scientific", {}).get("trial") or {}).get("public_mark", {})
        if initial and proof.get("role") == "recipient" and proof["heard"] == heard:
            factory = type(actor)
            factual = factory(initial).propose(context)
            other = factory(initial)
            other.allow_mark_associations = False
            alternative = other.propose(context)
            factual_contact = self.contact(choice, native)
            alternative_contact = self.contact(alternative, native)
            evidence.append({"kind": "public-mark-replay", "cutoff": actor.last_input_sequence,
                             "trial": choice["scientific"]["trial"]["id"], "heard": heard["sequence"],
                             "factual_reproduced": digest(factual) == digest(choice),
                             "factual_native_json": factual_contact, "ordinary_native_json": alternative_contact,
                             "contact_changed": factual_contact != alternative_contact})
        return choice

    def committed(self, checkpoint, evidence):
        rows = []
        for i, e in enumerate(evidence):
            if not e["kind"].startswith("public-mark-"):
                continue
            cut = e["cutoff"]
            rec = {**e, "checkpoint_sha256": checkpoint["sha256"]}
            rows.append((self.role, checkpoint["path"], i, cut, e["kind"], encoded(rec)))
        if rows:
            with self.db:
                self.db.executemany("INSERT OR IGNORE INTO evidence VALUES(?,?,?,?,?,?)", rows)

    def anchor(self, evidence):
        for e in evidence:
            if e["kind"].startswith("public-mark-"):
                witness = e.get("witness") or []
                e["location"] = self.locations.get(e.get("receipt_sequence", e["cutoff"]))
                e["witness_location"] = self.locations.get(witness[-1]["sequence"]) if witness else None
