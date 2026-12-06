# SPDX-License-Identifier: MPL-2.0
"""Index sealed evidence and its original locators for read-only investigation."""

from collections import Counter
from functools import lru_cache
from hashlib import sha256
import json
import sqlite3
import zlib

from empirical_lawhood.execution.operational_encounter import terminal_native_receipt
from empirical_lawhood.storage.operational_encounter import ExternalEncounterStore

from .encounter_prefix import coordinates


def encoded(value):
    return json.dumps(value, separators=(",", ":"), allow_nan=False, sort_keys=True)


def selected(value, keys):
    return {k: value[k] for k in keys if k in value}


SCHEMA = """
CREATE TABLE checkpoints(path TEXT PRIMARY KEY, digest TEXT, seq INTEGER, primary_path TEXT, primary_digest TEXT,
 utc TEXT, state TEXT);
CREATE TABLE inputs(seq INTEGER PRIMARY KEY, native_seq INTEGER, kind TEXT, context INTEGER, body INTEGER,
 t REAL, server_time REAL, arrival_ns INTEGER, available_ns INTEGER, assisted INTEGER, digest TEXT, segment TEXT,
 host_clock TEXT, arrived_utc TEXT, availability_clock TEXT, available_utc TEXT, continuity INTEGER);
CREATE INDEX pose_scope ON inputs(context,body) WHERE kind='client_state';
CREATE TABLE poses(seq INTEGER PRIMARY KEY, x REAL,y REAL,z REAL,vx REAL,vy REAL,vz REAL,
 pitch REAL,yaw REAL,roll REAL,health REAL);
CREATE TABLE receipts(seq INTEGER PRIMARY KEY, request TEXT, request_sequence INTEGER, status TEXT,
 terminal INTEGER, dose INTEGER, record TEXT);
CREATE INDEX receipt_request ON receipts(request,seq);
CREATE TABLE decisions(ordinal INTEGER PRIMARY KEY, cutoff INTEGER, disposition TEXT, proposal_hash TEXT,
 checkpoint TEXT, record TEXT);
CREATE TABLE changes(id INTEGER PRIMARY KEY, kind TEXT, cutoff INTEGER, checkpoint TEXT, record TEXT);
CREATE INDEX change_kind ON changes(kind);
CREATE TABLE questions(id INTEGER PRIMARY KEY, question TEXT, status TEXT, cutoff INTEGER, checkpoint TEXT, record TEXT);
CREATE TABLE requests(id TEXT PRIMARY KEY, ordinal INTEGER, origin TEXT, cutoff INTEGER, checkpoint TEXT,
 token TEXT UNIQUE, proposal_hash TEXT, record TEXT, path TEXT, digest TEXT);
CREATE UNIQUE INDEX request_ordinal ON requests(ordinal);
CREATE TABLE proposals(token TEXT PRIMARY KEY, id TEXT, cutoff INTEGER, checkpoint TEXT, hash TEXT,
 record TEXT, path TEXT, digest TEXT);
CREATE TABLE trials(id TEXT PRIMARY KEY, mode TEXT, question TEXT, cutoff INTEGER, checkpoint TEXT,
 plan TEXT, path TEXT, digest TEXT);
CREATE TABLE outcome_links(checkpoint TEXT, category TEXT, id TEXT, owner TEXT, path TEXT, digest TEXT);
CREATE INDEX linked_checkpoint ON outcome_links(checkpoint,category,id);
CREATE TABLE outcomes(category TEXT, id TEXT, checkpoint TEXT, record TEXT, PRIMARY KEY(category,id,checkpoint));
CREATE TABLE gaps(id INTEGER PRIMARY KEY, after_sequence INTEGER, kind TEXT, detail TEXT, segment TEXT);
CREATE TABLE forecasts(request TEXT PRIMARY KEY, receiver INTEGER, status TEXT, result TEXT);
CREATE TABLE scenes(trial TEXT PRIMARY KEY, result TEXT);
CREATE TABLE motion(start INTEGER PRIMARY KEY, end INTEGER, status TEXT, result TEXT);
CREATE TABLE uses(trial TEXT PRIMARY KEY, result TEXT);
CREATE TABLE demo_events(offset INTEGER, milliseconds INTEGER, kind TEXT, result TEXT);
CREATE TABLE scratch.states(path TEXT PRIMARY KEY, data BLOB);
CREATE TABLE scratch.refs(path TEXT, target TEXT, digest TEXT);
CREATE TABLE scratch.deliveries(seq INTEGER PRIMARY KEY, digest TEXT, ns INTEGER, clock TEXT, utc TEXT);
CREATE VIEW request_ledger AS SELECT r.id,r.ordinal,r.origin,r.cutoff,r.checkpoint,r.path,r.digest,
 p.id AS proposal,p.hash AS decision_hash,json_extract(r.record,'$.duration_ms') AS requested_ms,
 (SELECT status FROM receipts WHERE request=r.id ORDER BY seq LIMIT 1) AS first_ordered_status,
 t.seq AS terminal_sequence,t.status AS terminal_status,t.dose AS server_applied_ms
 FROM requests r LEFT JOIN proposals p USING(token) LEFT JOIN receipts t ON t.seq=
 (SELECT seq FROM receipts WHERE request=r.id AND terminal=1 ORDER BY seq LIMIT 1);
CREATE VIEW opportunity_ledger AS SELECT d.*,p.id AS proposal,r.id AS request
 FROM decisions d LEFT JOIN proposals p ON p.hash=d.proposal_hash LEFT JOIN requests r ON r.token=p.token;
CREATE INDEX proposal_digest ON proposals(hash);
CREATE VIEW worldline AS SELECT i.*,p.x,p.y,p.z,p.vx,p.vy,p.vz,p.pitch,p.yaw,p.roll,p.health
 FROM inputs i JOIN poses p USING(seq) WHERE i.kind='client_state';
"""


class Ledger:
    def __init__(self, dest, scratch, motion, manifest):
        self.db = sqlite3.connect(dest)
        self.db.execute("ATTACH DATABASE ? AS scratch", (str(scratch),))
        self.db.executescript(SCHEMA)
        self.motion, self.manifest = motion, manifest
        self.sequence = self.ordinal = self.epochs = self.segments = 0
        self.previous = self.primary = None
        self.pending_motion = []
        self.last_native = None
        self.native_jumps = []
        self.native_worlds = set()
        self.channels = Counter()
        self.seen_gaps = set()
        self.feature_checkpoints = 0
        self.clocks = {}
        self.source_clocks = {}
        self.actor = lru_cache(maxsize=2)(self._actor)

    def clock_id(self, native):
        key = tuple(
            native.get(k)
            for k in (
                "world_instance",
                "world_generation",
                "bridge_instance",
                "connection_generation",
            )
        )
        return self.source_clocks.setdefault(key, len(self.source_clocks) + 1)

    def visit(self, name, v, digest):
        if (
            v.get("encounter_id", self.manifest["encounter_id"])
            != self.manifest["encounter_id"]
        ):
            raise ValueError("encounter identity changed in selected publication")
        if "/segments/" in name:
            self.segment(name, v, digest)
        elif "/checkpoints/" in name:
            self.checkpoint(name, v, digest)
        else:
            self.auxiliary(name, v, digest)

    def segment(self, name, v, digest):
        if self.primary or v["previous_checkpoint"] != self.previous:
            raise ValueError(f"broken primary/checkpoint chain at {name}")
        self.primary = {"path": name, "sha256": digest}
        self.segments += 1
        inputs, receipts, poses = [], [], []
        for gap in v.get("gaps", ()):
            identity = encoded(gap)
            if identity not in self.seen_gaps:
                self.seen_gaps.add(identity)
                self.db.execute(
                    "INSERT INTO gaps VALUES(NULL,?,?,?,?)",
                    (gap["after_sequence"], gap["kind"], gap.get("detail"), name),
                )
        for e in v["events"]:
            seq, raw = e["sequence"], e["raw_json"]
            if (
                seq != self.sequence + 1
                or sha256(raw.encode()).hexdigest() != e["payload_sha256"]
            ):
                raise ValueError(
                    f"primary sequence or original payload digest differs at {seq}"
                )
            self.sequence = seq
            n = json.loads(raw)
            if n.get("sequence") != e.get("native_sequence"):
                raise ValueError("native sequence differs from the original payload")
            kind = n.get("channel") or n["type"]
            self.channels[kind] += 1
            ns = n.get("sequence")
            if (
                ns is not None
                and self.last_native is not None
                and ns != self.last_native + 1
            ):
                self.native_jumps.append(
                    {"primary": seq, "previous": self.last_native, "next": ns}
                )
                self.pending_motion.append(("native sequence gap", None, None))
            self.last_native = ns
            if n.get("world_instance"):
                self.native_worlds.add(n["world_instance"])
            if n["type"] in ("hello", "gap"):
                self.pending_motion.append(("native handshake or gap", None, None))
            if kind == "client_state":
                self.pending_motion.append((None, e, n))
                poses.append(
                    (
                        seq,
                        *(n.get("position") or (None,) * 3),
                        *(n.get("velocity") or (None,) * 3),
                        *(n.get("view_angles") or (None,) * 3),
                        n.get("health"),
                    )
                )
            if n["type"] == "receipt" and n.get("request_id"):
                receipts.append(
                    (
                        seq,
                        n["request_id"],
                        n.get("request_sequence"),
                        n.get("status"),
                        terminal_native_receipt(n),
                        n.get("server_applied_ms"),
                        encoded(
                            selected(
                                n,
                                (
                                    "body_generation",
                                    "world_instance",
                                    "requested_ms",
                                    "server_time",
                                    "first_contact_server_time",
                                    "last_contact_server_time",
                                    "first_integration_server_time",
                                    "last_integration_server_time",
                                    "server_prethink_contacts",
                                    "control_values_received",
                                    "command_dispatched",
                                    "reannouncement",
                                    "effect_replayed",
                                ),
                            )
                        ),
                    )
                )
            inputs.append(
                (
                    seq,
                    ns,
                    kind,
                    self.clock_id(n),
                    n.get("body_generation"),
                    n.get("represented_client_prediction_time"),
                    n.get("server_time"),
                    e.get("channel_arrival_monotonic_ns"),
                    None,
                    e.get("infrastructure_exposure"),
                    e["payload_sha256"],
                    name,
                    e.get("channel_arrival_clock_id"),
                    e.get("channel_arrival_at_utc"),
                    None,
                    None,
                    e.get("continuity_generation"),
                )
            )
        self.db.executemany(
            "INSERT INTO inputs VALUES(?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?)", inputs
        )
        self.db.executemany("INSERT INTO poses VALUES(?,?,?,?,?,?,?,?,?,?,?)", poses)
        self.db.executemany("INSERT INTO receipts VALUES(?,?,?,?,?,?,?)", receipts)

    def checkpoint(self, name, v, digest):
        if (
            v["previous_checkpoint"] != self.previous
            or self.primary != v["primary_segment"]
            or name.replace("/checkpoints/", "/segments/") != self.primary["path"]
            or coordinates(name) != (v["epoch"], v["segment"])
            or v["sequence"] != self.sequence
        ):
            raise ValueError(
                f"checkpoint does not authenticate its primary frontier at {name}"
            )
        self.epochs = v["epoch"]
        self.db.execute(
            "INSERT INTO checkpoints VALUES(?,?,?,?,?,?,?)",
            (
                name,
                digest,
                self.sequence,
                self.primary["path"],
                self.primary["sha256"],
                v["checkpoint_at_utc"],
                encoded(
                    selected(
                        v,
                        (
                            "gap_count",
                            "status",
                            "next_request_sequence",
                            "scientific_contact_count",
                            "infrastructure_contact_count",
                            "opportunity_ordinal",
                            "pending_effects",
                        ),
                    )
                ),
            ),
        )
        self.primary = None
        self.previous = {"path": name, "sha256": digest}
        state = selected(
            v, ("actor", "actor_archive", "actor_delta", "kind", "epoch", "segment")
        )
        self.db.execute(
            "INSERT INTO scratch.states VALUES(?,?)",
            (name, zlib.compress(encoded(state).encode(), 1)),
        )
        delivered = {e["sequence"] for e in v.get("actor_deliveries", ())}
        for gap, event, native in self.pending_motion:
            if gap:
                self.motion.interrupt(gap)
            elif event["sequence"] in delivered:
                self.motion.observe(event, native)
            else:
                self.motion.interrupt("ordinary delivery unavailable")
        self.pending_motion.clear()
        self.db.executemany(
            "INSERT INTO scratch.deliveries VALUES(?,?,?,?,?)",
            (
                (
                    e["sequence"],
                    e["payload_sha256"],
                    e["available_monotonic_ns"],
                    e.get("available_clock_id"),
                    e.get("available_at_utc"),
                )
                for e in v.get("actor_deliveries", ())
            ),
        )
        for e in v.get("actor_deliveries", ()):
            self.clocks.setdefault(e.get("available_clock_id"), True)
        if "inquiry_evidence" in v:
            self.feature_checkpoints += 1
        for e in v.get("inquiry_evidence", ()):
            if e["cutoff"] > self.sequence:
                raise ValueError("inquiry event after its checkpoint")
            if e["kind"] == "decision-opportunity":
                self.ordinal += 1
                if e["ordinal"] != self.ordinal:
                    raise ValueError("decision opportunity ordinal is discontinuous")
                self.db.execute(
                    "INSERT INTO decisions VALUES(?,?,?,?,?,?)",
                    (
                        self.ordinal,
                        e["cutoff"],
                        e["disposition"],
                        e.get("proposal_sha256"),
                        name,
                        encoded(e),
                    ),
                )
            else:
                self.db.execute(
                    "INSERT INTO changes VALUES(NULL,?,?,?,?)",
                    (e["kind"], e["cutoff"], name, encoded(e)),
                )
        for e in v.get("question_activity", ()):
            self.db.execute(
                "INSERT INTO questions VALUES(NULL,?,?,?,?,?)",
                (
                    e["id"],
                    e["status"],
                    e.get("source_input_sequence"),
                    name,
                    encoded(e),
                ),
            )

    def auxiliary(self, name, v, digest):
        directory, token, leaf = name.split("/")
        ref = v.get("actor_checkpoint") or v["checkpoint"]
        cp = ref["path"]
        self.db.execute(
            "INSERT INTO scratch.refs VALUES(?,?,?)", (name, cp, ref["sha256"])
        )
        if leaf == "selection.json":
            p = json.loads(v["plan_json"])
            identity = p["id"]
            if v["trial_id"] != identity:
                raise ValueError("inquiry identity differs from its sealed selection")
            self.db.execute(
                "INSERT INTO trials VALUES(?,?,?,?,?,?,?,?)",
                (
                    identity,
                    p["mode"],
                    p["question_id"],
                    p["cutoff_sequence"],
                    cp,
                    encoded(p),
                    name,
                    digest,
                ),
            )
        elif leaf == "request.json":
            n = json.loads(v["request_json"])
            identity = n["request_id"]
            proposal = v.get("scientific_proposal")
            if (
                proposal
                and proposal["path"] != f"operations/{token}/scientific-proposal.json"
            ):
                raise ValueError(
                    "request references a different scientific publication"
                )
            self.db.execute(
                "INSERT INTO requests VALUES(?,?,?,?,?,?,?,?,?,?)",
                (
                    identity,
                    n["request_sequence"],
                    v["origin"],
                    v["information_cutoff_sequence"],
                    cp,
                    token,
                    proposal["sha256"] if proposal else None,
                    encoded(n),
                    name,
                    digest,
                ),
            )
        elif leaf == "scientific-proposal.json":
            p = json.loads(v["proposal_json"])
            self.db.execute(
                "INSERT INTO proposals VALUES(?,?,?,?,?,?,?,?)",
                (
                    token,
                    p["proposal_id"],
                    v["information_cutoff_sequence"],
                    cp,
                    sha256(v["proposal_json"].encode()).hexdigest(),
                    v["proposal_json"],
                    name,
                    digest,
                ),
            )
            return
        else:
            identity = v["request_id"] if directory == "operations" else v["trial_id"]
            self.db.executemany(
                "INSERT INTO outcome_links VALUES(?,?,?,?,?,?)",
                (
                    (cp, group, key, identity, name, digest)
                    for group, key in v["records"]
                ),
            )
        if sha256(identity.encode()).hexdigest() != token:
            raise ValueError("record identity and original locator differ")

    def _read_record(self, name, expected_sha256):
        row = self.db.execute(
            "SELECT c.digest,s.data FROM checkpoints c JOIN scratch.states s USING(path) WHERE path=?",
            (name,),
        ).fetchone()
        if row is None or (expected_sha256 and expected_sha256 != row[0]):
            raise ValueError("checkpoint operand missing or digest mismatch")
        return json.loads(zlib.decompress(row[1]))

    def _actor(self, name):
        return ExternalEncounterStore.read(self, name)["actor"]

    def finish(self):
        if not self.previous:
            raise ValueError("selected prefix contains no checkpoint")
        count, highest = self.db.execute(
            "SELECT count(*),coalesce(max(ordinal),0) FROM requests"
        ).fetchone()
        (next_request,) = self.db.execute(
            "SELECT json_extract(state,'$.next_request_sequence') FROM checkpoints WHERE path=?",
            (self.previous["path"],),
        ).fetchone()
        if highest != count or (next_request is not None and count < next_request - 1):
            raise ValueError(
                "selected requests do not cover the recorded assignment frontier"
            )
        if self.db.execute(
            "SELECT 1 FROM scratch.refs r LEFT JOIN checkpoints c ON r.target=c.path WHERE c.digest IS NULL OR r.digest != c.digest LIMIT 1"
        ).fetchone():
            raise ValueError("unresolved source checkpoint or digest")
        if self.db.execute("""SELECT 1 FROM requests r LEFT JOIN proposals p USING(token)
            WHERE (r.origin='online-el' AND (p.digest IS NULL OR p.digest IS NOT r.proposal_hash
            OR r.checkpoint!=p.checkpoint OR r.cutoff!=p.cutoff)) OR (r.origin!='online-el' AND p.digest IS NOT NULL) LIMIT 1""").fetchone():
            raise ValueError("request and sealed scientific proposal differ")
        if self.db.execute("""SELECT 1 FROM requests r JOIN checkpoints c ON c.path=r.checkpoint
             WHERE r.cutoff>c.seq UNION ALL SELECT 1 FROM trials t JOIN checkpoints c ON c.path=t.checkpoint
             WHERE t.cutoff>c.seq LIMIT 1""").fetchone():
            raise ValueError("assignment refers to information above its checkpoint")
        if self.db.execute("""SELECT 1 FROM receipts t JOIN requests r ON r.id=t.request
            WHERE t.request_sequence!=r.ordinal OR (t.dose>0 AND
            json_extract(t.record,'$.requested_ms')!=json_extract(r.record,'$.duration_ms')) LIMIT 1""").fetchone():
            raise ValueError(
                "native receipt differs from the original request sequence or dose assignment"
            )
        if self.db.execute("""SELECT 1 FROM scratch.deliveries d LEFT JOIN inputs i USING(seq)
                WHERE i.digest IS NULL OR d.digest!=i.digest LIMIT 1""").fetchone():
            raise ValueError("actor delivery has no matching primary payload")
        self.db.execute("""UPDATE inputs SET (available_ns,availability_clock,available_utc)=
                           (SELECT ns,clock,utc FROM scratch.deliveries d WHERE d.seq=inputs.seq)
                           WHERE seq IN (SELECT seq FROM scratch.deliveries)""")
        frontier = self.db.execute(
            "SELECT DISTINCT checkpoint FROM outcome_links ORDER BY checkpoint"
        )
        for (cp,) in frontier:
            actor = self.actor(cp)
            by_id = {
                (group, r["id"]): r
                for group in ("questions", "assessments", "prerequisites")
                for r in actor.get(group, ())
            }
            for group, key, owner, path in self.db.execute(
                "SELECT category,id,owner,path FROM outcome_links WHERE checkpoint=?",
                (cp,),
            ):
                record = by_id[(group, key)]
                allowed = (
                    (record.get("trial_id"),)
                    if path.startswith("inquiries/")
                    else (
                        record.get("request_id"),
                        record.get("supplier_request_id"),
                        *record.get("related_requests", ()),
                    )
                )
                if owner not in allowed:
                    raise ValueError(
                        "outcome index names a different original assignment"
                    )
                self.db.execute(
                    "INSERT OR IGNORE INTO outcomes VALUES(?,?,?,?)",
                    (group, key, cp, encoded(record)),
                )
        self.motion.interrupt("open at cutoff")
