# SPDX-License-Identifier: MPL-2.0
"""Record an original, continuing native session through succession and intervention."""

from collections import Counter
import json
import random
import shutil
import socket
import time

from empirical_lawhood.adapters.quake.practice_custody import (
    Backup,
    Journal,
    atomic,
    packed,
)
from empirical_lawhood.adapters.quake.practice_port import OrdinaryWindow, Yoke, request
from empirical_lawhood.adapters.quake.practice_world import (
    STAGES,
    Ticks,
    convention,
    instruction,
    measured_report,
    reply_tape,
)
from empirical_lawhood.methods.practice_igus import LETTERS, PracticeIGUS


class Station:
    def __init__(self, exp, role, person, memory):
        self.exp, self.role, self.person = exp, role, person
        self.gen = exp.generation[role] = exp.generation.get(role, 0) + 1
        self.path = exp.socket_dir / f"{exp.tag}-{role}{self.gen}.sock"
        self.sock = None
        self.window = OrdinaryWindow(role)
        self.actor = PracticeIGUS(exp.rng.getrandbits(62), memory)
        self.token = f"h{exp.rng.getrandbits(104):026x}"
        self.seq = 0
        self.last_wire = None
        self.greeted = False
        self.terminal = {}
        self.origin = None
        self.pending = None
        self.start = 0.0
        self.ready_at = 0.0
        self.offset = float("inf")
        self.age = 0.0
        self.userid = None
        self.body_since = 0.0
        self.body = None
        self.seen_scene = set()
        self.healthy = 0
        self.raw = getattr(exp, "journal_type", Journal)(exp.dir, f"raw-{role}{self.gen}")
        atomic(
            exp.dir / f"want-{role}.json",
            {"generation": self.gen, "socket": str(self.path), "person": person},
        )

    def connect(self):
        if self.sock is None and self.path.is_socket():
            self.sock = socket.socket(socket.AF_UNIX, socket.SOCK_SEQPACKET)
            self.sock.connect(str(self.path))
            self.sock.setblocking(False)

    def poll(self):
        self.connect()
        if not self.sock:
            return
        for _ in range(512):
            try:
                raw, _, flags, _ = self.sock.recvmsg(262144)
            except BlockingIOError:
                return
            ns = time.monotonic_ns()
            if flags & socket.MSG_TRUNC or not raw:
                raise ConnectionError(
                    f"native {self.person} stream closed or truncated"
                )
            # Native JSON bytes are retained verbatim after the decimal socket-read timestamp.
            self.raw.add(str(ns).encode() + b" " + raw)
            m = json.loads(raw)
            n = m["sequence"]
            if self.last_wire is not None and n != self.last_wire + 1:
                raise ValueError(
                    f"{self.person} native sequence gap {self.last_wire} -> {n}"
                )
            self.last_wire = n
            if m["type"] == "hello":
                if (
                    self.greeted
                    or m.get("dropped_records")
                    or m.get("last_request_sequence")
                ):
                    raise ValueError("new inhabitant inherited a used bridge")
                self.greeted = True
            if not self.greeted:
                raise ValueError("first native record is not a greeting")
            if m["type"] == "receipt" and m.get("terminal"):
                self.terminal[m["request_sequence"]] = m
            self.window.feed(m)
            if m.get("channel") == "ordinary_server_packet" and hasattr(self, "public_packet"):
                self.public_packet(m, ns)
            if m.get("ordinary_own_userid", 0) > 0:
                self.userid = m["ordinary_own_userid"]
            if m.get("channel") == "client_state" and self.window.state is m:
                scope = (
                    m["world_instance"],
                    m["connection_generation"],
                    m["body_generation"],
                )
                if scope != self.body:
                    if self.body and self.seq:
                        if getattr(self, "scope_change", None):
                            self.scope_change(scope)
                        else:
                            raise ConnectionError(
                                f"unassigned change of embodiment for {self.person}"
                            )
                    self.body_since = ns / 1e9
                    self.window.reset()
                    self.window.feed(m)
                self.body = scope
                lag = ns / 1e9 - m["client_time"]
                self.offset = min(self.offset, lag)
                self.age = max(0.0, lag - self.offset)
                self.ready_at = ns / 1e9
                scene = m.get("ordinary_scene") or {}
                self.seen_scene.update(r[0] for r in (scene.get("entities") or []))
            if self.role == "A" and m.get("channel") == "ordinary_server_packet":
                for letter, seq, server in self.window.marks:
                    if seq == n:
                        self.exp.presentation(letter, server, seq, ns)

    def close_contact(self):
        if not self.pending or not self.window.state:
            return
        m = self.window.state
        uid = f"{self.token}.{self.seq + 1}"
        obs = self.window.view(uid)
        receipt = self.terminal.pop(self.seq, {})
        dose = receipt.get("server_applied_ms", 0)
        positive = (
            receipt.get("ordinary_command_dispatched", False)
            if self.pending["act"] in LETTERS
            else dose > 0
        )
        result = self.actor.finish(obs, {"ok": positive, "ms": dose})
        if result:
            result = {
                **result,
                "applied": receipt.get("first_integration_server_time"),
                "end_server": m["server_time"],
            }
            self.exp.outcomes[result["id"]] = result
            self.healthy += int(result["ok"])
        self.exp.log(
            "outcome",
            person=self.person,
            role=self.role,
            choice=self.pending["id"],
            obs=obs,
            receipt=receipt,
            result=result,
        )
        self.pending = None

    def decide(self, now):
        if not self.body or now - self.start < self.exp.interval:
            return
        if self.age + now - self.ready_at > 0.20:
            return
        m = self.window.state
        if m["health"] <= 0:
            return
        self.close_contact()
        uid = f"{self.token}.{self.seq + 1}"
        obs = self.window.view(uid)
        d = self.actor.choose(obs)
        if self.exp.fixture:
            # Only the separately bound commissioning config can install this operator.
            op = (
                ("u0", "u1", "u0", "u1", "u0", "u1", "x", "q")
                if self.role == "A"
                else ("u0", "x", "u1", "q", "u1", "x", "u0", "q")
            )[self.seq % 8]
            if self.seq == 0:
                op = "u2" if self.role == "A" else "u3"
            d.update(act=op, mode="commissioning", question=None)
            self.actor.last = dict(d)
        self.seq += 1
        self.pending = d
        issued = d["act"]
        if (
            self.role == "A"
            and issued in ("u0", "u1")
            and d["act"] != d["without_mark"]
        ):
            source = next(
                (
                    r
                    for r in reversed(self.exp.assigned.values())
                    if r.get("received") and r["print_seq"] == d["mark_origin"]
                ),
                None,
            )
            if source:
                source["used_by"] = uid
        assignment = None
        if self.role == "B" and issued in LETTERS and self.exp.phase == "communication":
            self.exp.log(
                "comparison-withheld",
                person=self.person,
                decision=d,
                obs=obs,
                server=m["server_time"],
            )
            self.start = now
            self.window.reset()
            return
        if self.role == "B" and issued in LETTERS:
            assignment = self.exp.yoke.assign(
                issued,
                m["server_time"],
                self.exp.ticks.row["seed"],
                live=self.exp.phase in ("founders", "strangers"),
            )
            assignment["measured"] = measured_report(
                d, self.exp.outcomes, self.exp.ticks.events
            )
            assignment["choice"] = d["id"]
            assignment["learned"] = bool(
                d.get("witnesses")
                and d["act"] != d["without_binding"]
                and d["act"] != d["without_probe"]
            )
            self.exp.assigned[assignment["n"]] = assignment
            issued = assignment["letter"]
        dose = d["question"]["dose"] if d["mode"] == "release" else 160
        req = request(issued, m, self.seq, dose)
        ns = time.monotonic_ns()
        self.exp.log(
            "choice",
            role=self.role,
            person=self.person,
            n=self.seq,
            decision=d,
            obs=obs,
            assignment=assignment,
            request=req,
            server=m["server_time"],
            state_seq=m["sequence"],
            frontier_age=self.age + now - self.ready_at,
            commit_ns=ns,
        )
        packet = packed({"type": "request", "schema": "el.quake.client.v1", **req})
        if self.sock.send(packet) != len(packet):
            raise OSError("partial native request")
        self.exp.log("wire", id=uid, sent_ns=time.monotonic_ns())
        self.start = now
        self.window.reset()

    def close(self):
        if self.sock:
            self.sock.close()
        self.raw.close()


class Experiment:
    def __init__(self, cfg, entry, directory, archive, donors):
        self.cfg, self.entry, self.dir, self.cold, self.donors = (
            cfg,
            entry,
            directory,
            archive,
            donors,
        )
        self.tag = directory.name
        self.rng = random.Random(entry["actor_seed"])
        self.yoke_rng = random.Random(entry["allocation_seed"])
        self.fixture = cfg.get("fixture", False)
        self.interval = cfg.get("interval", 0.92)
        self.stations = {}
        self.generation = {}
        self.seq = 1
        self.reverse = False
        self.phase = "startup"
        self.journal = getattr(self, "journal_type", Journal)(directory, "events")
        self.yoke = Yoke(self.yoke_rng)
        self.assigned = {}
        self.founder_prints = []
        self.outcomes = {}
        self.phases = []
        self.cohorts = []
        self.candidates = []
        self.checks = Counter()
        self.ticks = Ticks(directory / "apparatus.tsv")
        self.backup = getattr(self, "backup_type", Backup)(directory, archive, cfg.get("mount"))
        self.backup.start()
        self.last_health = 0

    def log(self, kind, **fields):
        self.journal.add(
            packed(
                {
                    "kind": kind,
                    "phase": self.phase,
                    "mono_ns": time.monotonic_ns(),
                    **fields,
                }
            )
        )

    def presentation(self, letter, server, seq, ns):
        row = self.yoke.receive(letter, server, seq)
        if (
            self.phase == "founders"
            and hasattr(self, "phase_start")
            and self.ticks.row["run"]
        ):
            self.founder_prints.append(
                {
                    "letter": letter,
                    "seq": seq,
                    "period": self.ticks.row["seed"],
                    "offset": max(0.0, ns / 1e9 - self.phase_mono),
                    "socket_ns": ns,
                    "server": server,
                    "assignment": row["n"] if row else None,
                }
            )
        if row:
            a = self.assigned[row["n"]]
            a.update(received=True, print_seq=seq, receipt_server=server, receipt_ns=ns)
        self.log(
            "presentation",
            letter=letter,
            server=server,
            print_seq=seq,
            received_ns=ns,
            assignment=row,
        )

    def poll(self, act=False):
        self.ticks.update()
        for s in self.stations.values():
            s.poll()
        now = time.monotonic()
        if now - self.last_health > 1:
            self.last_health = now
            if self.backup.error:
                raise self.backup.error
            if shutil.disk_usage(self.dir).free < self.cfg["floor"]:
                raise OSError(
                    "local storage reserve reached; preserving original prefix"
                )
            if (self.dir.parent / "abort.json").exists():
                raise InterruptedError("peer terminal interrupted")
        if act:
            for s in self.stations.values():
                s.decide(now)
        time.sleep(0.003)

    def control(self, run):
        self.seq += 1
        instruction(
            self.dir / "control", self.seq, run, self.reverse, self.entry["initial"]
        )
        self.wait(lambda: self.ticks.row and self.ticks.row["seq"] == self.seq, 8)

    def wait(self, predicate, seconds):
        until = time.monotonic() + seconds
        while not predicate():
            if time.monotonic() > until:
                raise TimeoutError(
                    f"timed out awaiting native boundary in {self.tag}/{self.phase}"
                )
            self.poll()

    def exchange(self, who):
        # No pending operator assignment or delayed print is inherited by another dyad.
        for s in self.stations.values():
            s.close_contact()
            s.window.reset()
            s.actor.waiting = None
            s.actor.recent_mark = None
        self.yoke = Yoke(self.yoke_rng)
        self.assigned = {}
        for role, (person, memory) in who.items():
            if role in self.stations:
                old = self.stations[role]
                if not old.userid:
                    raise ValueError(
                        "retiring client has no ordinary Quake user identity"
                    )
                atomic(
                    self.dir / f"retire-{role}{old.gen}.json",
                    {"userid": old.userid, "role": role, "gen": old.gen},
                )
                old.close()
            s = getattr(self, "station_type", Station)(self, role, person, memory)
            self.stations[role] = s
            self.log(
                "entry",
                role=role,
                person=person,
                imported=memory is not None,
                initial=s.actor.memory(),
            )
        self.wait(
            lambda: len(self.stations) == 2
            and all(
                s.body
                and s.window.scene_frontiers
                and time.monotonic() - s.body_since >= 1.6
                for s in self.stations.values()
            ),
            60,
        )
        self.log("connected", scopes={r: s.body for r, s in self.stations.items()})

    def stage(self, name):
        self.phase = name
        self.log("start")
        self.control(True)
        started = time.monotonic()
        self.phase_start = self.ticks.first_by_seq[self.seq]["time"]
        self.phase_mono = self.ticks.first_by_seq[self.seq]["mono"]
        self.log("native-phase-start", server=self.phase_start, seq=self.seq)
        h0 = {r: s.healthy for r, s in self.stations.items()}
        n0 = self.ticks.powered
        start_assign = self.yoke.assignments
        for s in self.stations.values():
            s.window.reset()
        needed, pairs, cap = STAGES.get(name, STAGES["founders"])
        if self.cfg.get("test_seconds") is not None:
            cap = self.cfg["test_seconds"]
        if name == "communication":
            cap = self.entry["communication_seconds"] + 0.55
        next_review = 32
        while True:
            self.poll(True)
            elapsed = time.monotonic() - started
            healthy = min(s.healthy - h0[r] for r, s in self.stations.items())
            powered = self.ticks.powered - n0
            arms = Counter(
                r["arm"]
                for n, r in self.assigned.items()
                if n > start_assign and r.get("received") and r["eligible"]
            )
            if healthy >= next_review:
                self.log(
                    "review",
                    covered_each=healthy,
                    powered=powered,
                    delivered=dict(arms),
                )
                next_review += 32
            enough_letters = (
                arms["live"] >= 8
                if name in ("founders", "strangers")
                else min(arms["live"], arms["yoked"]) >= 4
            )
            if (
                elapsed >= cap
                or name != "communication"
                and healthy >= needed
                and powered >= pairs
                and enough_letters
            ):
                break
        self.control(False)
        self.phase_duration = (
            self.ticks.first_by_seq[self.seq]["time"] - self.phase_start
        )
        # Stop admitting choices, finish dispositions, and let the unpowered
        # mechanism come to rest. Remaining clients keep receiving ordinary data.
        end = time.monotonic() + 1.05
        self.wait(lambda: time.monotonic() >= end, 5)
        for s in self.stations.values():
            s.close_contact()
        last = self.ticks.row
        reader = self.stations["A"]
        meter = self.stations["B"]
        if (
            last["needle_id"] in reader.seen_scene
            or last["needle_id"] not in meter.seen_scene
        ):
            raise ValueError("local needle ordinary-client access boundary failed")
        record = {
            "phase": name,
            "covered": {r: s.healthy - h0[r] for r, s in self.stations.items()},
            "powered": powered,
            "delivered": dict(arms),
            "elapsed": elapsed,
            "stop": "cap" if elapsed >= cap else "opportunities",
            "persons": {r: s.person for r, s in self.stations.items()},
        }
        self.log("stage-end", **record)
        self.phases.append(record)
        print(
            self.tag,
            name,
            record["stop"],
            record["covered"],
            "powered",
            powered,
            "prints",
            dict(arms),
            flush=True,
        )
        return record

    def donor(self):
        code = convention(self.assigned.values())
        self.log(
            "convention-review",
            person=self.stations["B"].person,
            convention=code,
            assignments=list(self.assigned.values()),
        )
        if code:
            self.candidates.append(
                {
                    "lineage": self.entry["lineage"],
                    "person": self.stations["B"].person,
                    "convention": code,
                    "memory": self.stations["B"].actor.memory(),
                    "phase": self.phase,
                }
            )
        return code

    def run(self, arm):
        try:
            self.exchange(
                {
                    "A": ("A" if arm in ("parent", "communication") else "U", None),
                    "B": ("B" if arm in ("parent", "communication") else "V", None),
                }
            )
            if arm == "parent":
                self.stage("founders")
                self.donor()
                atomic(
                    self.dir / "reply-tape.json",
                    {
                        "duration": self.phase_duration,
                        "rows": reply_tape(
                            self.founder_prints, self.entry["allocation_seed"]
                        ),
                    },
                )
                self.wait(
                    lambda: self.ticks.row
                    and not self.ticks.row["latched"]
                    and self.ticks.row["plate"] == 0
                    and self.ticks.row["needle"] == 112,
                    12,
                )
                snapshot = self.ticks.snapshot()
                atomic(self.dir / "founder-state.json", snapshot)
                self.log("material-boundary", native=self.ticks.row, snapshot=snapshot)
                self.exchange({"A": ("C", None)})
                self.stage("first_successor")
                self.exchange({"B": ("D", None)})
                self.stage("successors")
                local = self.donor()
                intervention = self.entry["challenge"]
                other = None
                if intervention == "partner" and local:
                    other = next(
                        (
                            v
                            for v in self.donors
                            if v["lineage"] != self.entry["lineage"]
                            and v["convention"]["code"] == local["code"][::-1]
                        ),
                        None,
                    )
                self.log(
                    "challenge-allocation",
                    allocation=intervention,
                    incumbent=local,
                    donor={k: v for k, v in other.items() if k != "memory"}
                    if other
                    else None,
                    delivered=intervention != "partner" or other is not None,
                )
                incumbent = self.stations["B"].actor.memory()
                self.exchange(
                    {
                        "B": (
                            "M" if other else "D2",
                            other["memory"] if other else incumbent,
                        )
                    }
                )
                self.reverse = intervention == "physical"
                self.stage("challenge")
                self.exchange({"A": ("E", None)})
                self.stage("newcomer")
            elif arm == "communication":
                self.stage("communication")
            else:
                self.log(
                    "material-allocation",
                    arm=arm,
                    founder=self.entry["founder"],
                    initial=self.entry["initial"],
                )
                self.stage("strangers")
            return {
                "tag": self.tag,
                "arm": arm,
                "stages": self.phases,
                "candidates": self.candidates,
                "snapshot": snapshot if arm == "parent" else None,
            }
        finally:
            for s in self.stations.values():
                if s.pending:
                    self.log(
                        "censored",
                        person=s.person,
                        assignment=s.pending["id"],
                        reason="session-boundary",
                    )
                s.close()
            self.ticks.file.close()
            self.journal.close()
            self.backup.finish()
