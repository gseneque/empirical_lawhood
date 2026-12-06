# SPDX-License-Identifier: MPL-2.0
"""Stock worlds, ordinary local sockets, private memory and sealed native evidence."""

from collections import deque
import hashlib
import math
from pathlib import Path
import random
import shutil
import time

from .observations import native_operands
from .practice_custody import Journal, atomic, packed
from .practice_live import Station
from .practice_port import OrdinaryWindow, request
from empirical_lawhood.domains.quake.native_contracts import (
    ORDINARY_COMMANDS,
    validate_request,
)
from empirical_lawhood.methods.stock_igus import Inquirer, WORDS

VECTORS = {
    "forward": {"a0": 1},
    "left": {"a1": -1},
    "right": {"a1": 1},
    "veer-left": {"a0": 0.6, "a4": 1},
    "veer-right": {"a0": 0.6, "a4": -1},
    "jump": {"a0": 0.8, "a7": 1},
    "back": {"a0": -1},
    "still": {},
    "contact": {"a6": 1},
}
COMMANDS = sorted(ORDINARY_COMMANDS)


def operands(act, m, seq, dose, channel):
    # The bound envelope/expiry and all eleven controls use the existing ordinary port.
    req = request("u6", m, seq, 64)
    cs = {f"a{i}": 0 for i in range(11)}
    cmd = None
    if act in WORDS:
        cmd = {"id": f"c{COMMANDS.index(channel)}", "argument": act}
    else:
        cs.update(VECTORS[act])
    wire = native_operands(
        dict(
            controls=cs,
            scientific={"schema": "el.online-inquiry-proposal.v12"},
            duration_ms=0 if cmd else dose,
            command=cmd,
        ),
        m,
    )
    return validate_request({**req, **wire})


def sample(m):
    scene = m.get("ordinary_scene") or {}
    pos = m["position"]
    objects = {}
    for ent in scene.get("entities") or ():
        if math.dist(pos, ent[1:4]) <= 320:
            key = ".".join(
                map(str, (ent[0], ent[7], *(round(x / 16) for x in ent[1:4])))
            )
            objects[key] = ent[1:4]
    return dict(
        t=m["client_time"],
        sv=m["server_time"],
        ns=m["_stock_receive_ns"],
        seq=m["sequence"],
        pos=pos,
        yaw=m["view_angles"][1] % 360,
        armor=m["armor"],
        hp=m["health"],
        complete=bool(scene.get("entities_complete")),
        objects=objects,
        peers=[r[:4] for r in scene.get("players", [])],
        packet=scene.get("entity_packet"),
    )


class Receiver(OrdinaryWindow):
    def __init__(self, station):
        super().__init__(station.role)
        self.station = station

    def feed(self, m):
        if m.get("channel") == "client_state":
            m.setdefault("_stock_receive_ns", time.monotonic_ns())
        super().feed(m)
        p = self.station
        if m is self.state and p.pending and not p.returned:
            if (
                m["client_time"]
                >= p.pending["sample"]["t"] + p.exp.cfg["params"]["inquiry_horizon"]
            ):
                p.returned = m


class Player(Station):
    def __init__(self, world, role, person, seed):
        super().__init__(world, role, person, None)
        self.actor = Inquirer(seed)
        self.returned = None
        self.window = Receiver(self)
        self.inbox = []
        self.slot = None
        self.ordered = 0
        self.dead_at = 0
        self.closed = 0
        self.seed = seed

    def scope_change(self, scope):
        self.finish(force=True)
        self.actor.boundary()
        self.inbox.clear()
        self.exp.event("body-boundary", person=self.person, old=self.body, new=scope)

    def public_packet(self, m, ns):
        self.slot = m.get("ordinary_own_slot", self.slot)
        for mark in m.get("public_marks", []):
            if mark["sender"] != "EL-" + ("B" if self.role == "A" else "A"):
                continue
            raw = bytes.fromhex(m["packet_hex"])
            off = mark["offset"]
            letter = chr(raw[off])
            team = mark.get("channel") == "team"
            literal = (
                ("(" + mark["sender"] + "): ") if team else (mark["sender"] + ": ")
            ).encode()
            if (
                letter not in WORDS
                or raw[off - len(literal) : off] != literal
                or raw[off + 1 : off + 3] != b"\n\0"
            ):
                raise ValueError("team/public print does not match ordinary datagram")
            other = "B" if self.role == "A" else "A"
            match = next(
                (
                    r
                    for r in self.exp.sent[other]
                    if not r.get("receipt")
                    and r["wire"] == letter
                    and r["team"] == team
                    and 0 < ns - r["ns"] < 2_000_000_000
                ),
                None,
            )
            data = dict(
                letter=letter,
                channel="team" if team else "public",
                sender=mark["sender"],
                seq=m["sequence"],
                at=m["client_time"],
                sv=m["server_time"],
                ns=ns,
                offset=off,
                packet_sha256=hashlib.sha256(raw).hexdigest(),
                assignment=match["id"] if match else None,
            )
            if match:
                match["receipt"] = data
                if match["arm"] in ("live", "warmup"):
                    self.exp.donors[other].append(
                        dict(id=match["id"], letter=letter, receiver_seq=data["seq"])
                    )
            self.inbox.append(data)
            self.exp.event("received", person=self.person, data=data)

    def send(self, req):
        wire = packed(dict(type="request", schema="el.quake.client.v1", **req))
        if self.sock.send(wire) != len(wire):
            raise OSError("incomplete ordinary request")

    def finish(self, force=False):
        if not self.pending:
            return
        c = self.pending
        m = self.returned
        receipt = self.terminal.pop(c["request"], {})
        end = sample(m) if m else c["sample"]
        h = self.exp.cfg["params"]["inquiry_horizon"]
        covered = bool(
            not force
            and m
            and tuple(c["identity"])
            == (m["world_instance"], m["world_generation"], m["connection_generation"])
            and c["body"] == m["body_generation"]
            and end["hp"] > 0
            and receipt.get("terminal")
            and h - 1e-8 <= end["t"] - c["sample"]["t"] <= h + 0.055
            and self.window.max_gap <= 0.15
            and (
                not receipt.get("server_applied_ms")
                or 0
                < (receipt.get("last_integration_server_time") or 0)
                <= end["sv"] + 1e-6
            )
        )
        result = self.actor.finish(c, end, receipt, covered)
        self.exp.event(
            "outcome",
            id=c["id"],
            person=self.person,
            request=c["request"],
            result=result,
            end={
                k: end[k] for k in ("seq", "sv", "ns", "t", "pos", "yaw", "armor", "hp")
            },
            receipt=receipt,
        )
        self.pending = self.returned = None
        self.closed += 1

    def decide(self, now):
        if (
            not self.body
            or not self.window.state
            or now - self.start < self.exp.cfg["params"]["cadence"]
            or self.age + now - self.ready_at > 0.18
        ):
            return False
        m = self.window.state
        if self.pending and self.seq not in self.terminal and now - self.start < 1.35:
            return False
        self.finish()
        self.start = now
        if m["health"] <= 0:
            if now - self.dead_at >= 1.0:
                self.seq += 1
                self.send(operands("contact", m, self.seq, 80, "say"))
                self.exp.event(
                    "respawn-contact",
                    person=self.person,
                    request=self.seq,
                    seq=m["sequence"],
                )
                self.dead_at = now
            self.terminal = {
                k: v for k, v in self.terminal.items() if k >= self.seq - 2
            }
            return False
        s = sample(m)
        self.seq += 1
        self.ordered += 1
        ident = f"{self.person}.{self.gen}.{self.seq}"
        words = [w for w in self.inbox if 0 <= s["t"] - w["at"] <= 1.25]
        self.inbox.clear()
        team = self.exp.spec["mode"] == "tdm"
        c = self.actor.choose(ident, s, words, team or self.exp.spec["mode"] == "coop")
        wire = c["act"]
        if wire in WORDS:
            r = self.exp.assign(self.role, c, team)
            wire = r["wire"]
        req = operands(wire, m, self.seq, c["dose"], "say_team" if team else "say")
        c.update(
            request=self.seq,
            issued=wire,
            identity=[
                m["world_instance"],
                m["world_generation"],
                m["connection_generation"],
            ],
            body=m["body_generation"],
            slot=self.slot,
            userid=self.userid,
            commit_ns=time.monotonic_ns(),
        )
        self.send(req)
        self.exp.event(
            "choice",
            person=self.person,
            role=self.role,
            row=c,
            operands=req,
            sent_ns=time.monotonic_ns(),
        )
        self.pending = c
        self.returned = None
        self.window.reset()
        return True


class World:
    def __init__(self, cfg, spec, d, socket_dir):
        self.cfg, self.spec, self.dir, self.tag = cfg, spec, d, spec["tag"]
        self.socket_dir = Path(socket_dir)
        self.rng = random.Random(spec["tie"])
        self.alloc = random.Random(spec["allocation"])
        self.generation = {}
        self.players = {}
        self.donors = {r: deque(maxlen=96) for r in "AB"}
        self.sent = {r: deque(maxlen=80) for r in "AB"}
        self.arms = {r: [] for r in "AB"}
        self.journal = Journal(d, "events")
        self.phase = "entry"
        self.next_check = 0
        self.events_count = 0
        self.phase_rows = []

    def presentation(self, *_):
        pass  # Each actual packet is admitted in Player.public_packet.

    def event(self, kind, **data):
        self.journal.add(
            packed(
                dict(kind=kind, phase=self.phase, mono_ns=time.monotonic_ns(), **data)
            )
        )
        self.events_count += 1

    def assign(self, role, c, team):
        arm = "public" if not team else "warmup"
        wire = c["act"]
        donor = None
        if team and self.donors[role]:
            if not self.arms[role]:
                self.arms[role] = ["live", "other"]
                self.alloc.shuffle(self.arms[role])
            arm = self.arms[role].pop()
            if arm == "other":
                donor = self.alloc.choice(self.donors[role])
                wire = donor["letter"]
        r = dict(
            id=c["id"],
            role=role,
            chosen=c["act"],
            wire=wire,
            team=team,
            arm=arm,
            donor=donor,
            ns=time.monotonic_ns(),
            source=c["report"],
        )
        self.sent[role].append(r)
        self.event("assignment", row=r)
        return r

    def poll(self):
        for s in self.players.values():
            s.poll()
        now = time.monotonic()
        if now >= self.next_check:
            self.next_check = now + 1
            if shutil.disk_usage(self.dir).free < self.cfg["floor"]:
                raise OSError("local reserve reached; preserving prefix")
            if (self.dir.parents[1] / "abort.json").exists():
                raise InterruptedError("native terminal interrupted")
        time.sleep(0.003)

    def roster(self):
        with (self.dir / "apparatus.tsv").open("rb") as f:
            f.seek(-min(f.seek(0, 2), 16384), 2)
            rows = [r.split(b"\t") for r in f.read().splitlines()]
        return next(
            (r for r in reversed(rows) if len(r) == 11 and r[3] == b"roster"), []
        )

    def compatible(self, r):
        if not r or int(r[4]) != 2:
            return False
        mode = self.spec["mode"]
        dm, coop, name = r[10].decode().split(",")
        if name != self.spec["map"] or int(r[6]) != 2:
            return False
        if mode == "coop":
            return (dm, coop, int(r[5])) == ("0", "1", 0)
        if (dm, coop, int(r[5])) != ("3", "0", 2):
            return False
        return (
            int(r[9]) == 0
            if mode == "ffa"
            else (int(r[7]), int(r[8]), int(r[9])) == (2, 2, 2)
        )

    def enter(self, changes):
        for role, (person, seed) in changes.items():
            old = self.players.get(role)
            if old:
                old.finish(force=True)
                atomic(
                    self.dir / f"retire-{role}{old.gen}.json",
                    dict(userid=old.userid, role=role, gen=old.gen),
                )
                old.close()
            self.players[role] = Player(self, role, person, seed)
            self.event("entry", role=role, person=person, seed=seed, memory_entries=0)
        for s in self.players.values():
            s.inbox.clear()
        self.sent = {r: deque(maxlen=80) for r in "AB"}
        self.donors = {r: deque(maxlen=96) for r in "AB"}
        until = time.monotonic() + 65
        while time.monotonic() < until:
            self.poll()
            if all(
                s.body
                and s.slot is not None
                and s.userid
                and s.window.state
                and time.monotonic() - s.body_since >= 1
                for s in self.players.values()
            ) and self.compatible(self.roster()):
                return
        raise RuntimeError(
            f"stock roster, body or match admission failed: {self.roster()}"
        )

    def block(self, name, n):
        self.phase = name
        counts = {r: 0 for r in self.players}
        begin = time.monotonic()
        until = begin + max(25, n * self.cfg["params"]["decision_seconds"])
        next_roster = 0
        valid = False
        while min(counts.values()) < n and time.monotonic() < until:
            self.poll()
            now = time.monotonic()
            if now >= next_roster:
                valid = self.compatible(self.roster())
                next_roster = now + 0.5
            if valid:
                for role, s in self.players.items():
                    if counts[role] < n:
                        counts[role] += int(s.decide(now))
        until = time.monotonic() + 1.40
        while time.monotonic() < until:
            self.poll()
        for s in self.players.values():
            s.finish()
        summary = dict(
            phase=name, assigned=n, choices=counts, elapsed=time.monotonic() - begin
        )
        self.phase_rows.append(summary)
        self.event("boundary", **{"disposition": summary})

    def run(self):
        p = self.cfg["params"]
        t = self.spec["tie"]
        try:
            self.enter({"A": ("A", t + 1), "B": ("B", t + 2)})
            if self.spec["mode"] == "coop":
                self.block("founders", p["founders"])
                self.phase = "exchange"
                changes = {"A": ("C", t + 3)}
                if self.spec["arm"] == "fresh":
                    changes["B"] = ("D", t + 4)
                self.enter(changes)
                self.players["B"].actor.rng.seed(t + 4)
                self.event("successor-ties", role="B", seed=t + 4)
                self.block("successors", p["newcomers"])
            else:
                self.block("encounter", p["competitive"])
            return dict(phases=self.phase_rows, cutoff_ns=time.monotonic_ns())
        finally:
            for s in self.players.values():
                s.close()
            self.journal.close()
