# SPDX-License-Identifier: MPL-2.0
"""E19 ordinary ports, native acquisition and public-only predecessor exposures."""

from collections import deque
import hashlib
import math
import os
from pathlib import Path
import random
import shutil
import time

from .practice_custody import Journal, atomic, packed, read
from .practice_live import Station
from .practice_port import request
from .stock_live import World as StockWorld, operands
from empirical_lawhood.methods.present_igus import (
    Participant,
    DOSE,
    HORIZON,
    MOTORS,
    LETTERS,
    LOCOMOTION,
)

CONTACTS = {"check": 180, "brace": 181, "power": 182, "left": 183, "right": 184}


def plain(path, value):
    tmp = path.with_suffix(".writing")
    tmp.write_text(value)
    os.replace(tmp, path)


class Eye:
    def __init__(self):
        self.state = None
        self.marks = []
        self.reset()

    def reset(self):
        self.baseline = {}
        self.rest = None
        self.scene = None
        self.end = self.pending = None

    def feed(self, m):
        if (
            m.get("channel") != "client_state"
            or not m.get("world_instance")
            or not m.get("body_generation")
        ):
            return
        self.state = m
        now = time.monotonic_ns()
        if (
            self.pending
            and self.end is None
            and m["client_time"] >= self.pending["ct"] + HORIZON
        ):
            self.end = m
        scene = m.get("ordinary_scene") or {}
        if not scene.get("entities_complete"):
            self.scene = None
            return
        if (
            self.scene
            and scene.get("entity_packet") is not None
            and scene.get("entity_packet") == self.scene["packet"]
        ):
            return
        candidates = []
        pos = m["position"]
        for row in scene.get("entities", []):
            xyz = row[1:4]
            if math.dist(pos, xyz) > 114:
                continue
            old = self.baseline.setdefault(row[0], list(xyz))
            delta = xyz[2] - old[2]
            if (
                abs(delta) >= 7
                and abs(xyz[0] - old[0]) < 4
                and abs(xyz[1] - old[1]) < 4
            ):
                candidates.append((abs(delta), row[0], int(delta > 0)))
        winner = max(candidates, default=None)
        self.scene = dict(
            seq=m["sequence"],
            ct=m["client_time"],
            sv=m["server_time"],
            ns=now,
            level=winner[2] if winner else None,
            entity=winner[1] if winner else None,
            packet=scene.get("entity_packet"),
            pos=list(pos),
        )

    def raised(self):
        if self.rest is None or not self.state:
            return None
        return self.state["position"][2] >= self.rest + 8


class Player(Station):
    def __init__(self, world, role, person, org, seed, retained):
        super().__init__(world, role, person, None)
        self.actor = Participant(org, seed, retained)
        self.window = Eye()
        self.slot = None
        self.mark = None
        self.next = 0.0
        self.job = None
        self.missed = 0
        self.missed_total = 0
        self.respawn_at = 0

    def scope_change(self, scope):
        self.finish(force=True)
        if self.job:
            self.exp.event("cancelled", id=self.job[1]["id"], reason="body changed")
        self.job = self.mark = None
        self.actor.boundary()

    def public_packet(self, m, ns):
        self.slot = m.get("ordinary_own_slot", self.slot)
        for mark in m.get("public_marks", []):
            sender = mark["sender"]
            if sender not in ("EL-A", "EL-B"):
                continue
            data = bytes.fromhex(m["packet_hex"])
            off = mark["offset"]
            literal = (sender + ": ").encode()
            byte = data[off : off + 1].decode()
            if (
                byte not in LETTERS
                or data[off - len(literal) : off] != literal
                or data[off + 1 : off + 3] != b"\n\0"
            ):
                raise ValueError("ordinary print framing differs")
            s = self.window.scene
            own = (
                dict(s)
                if s
                and s["seq"] < m["sequence"]
                and 0 <= m["client_time"] - s["ct"] <= 0.100
                and 0 <= ns - s["ns"] <= 100_000_000
                else None
            )
            rec = dict(
                id=f"{self.person}/p{m['sequence']}.{off}",
                role=self.role,
                person=self.person,
                byte=byte,
                seq=m["sequence"],
                offset=off,
                ct=m["client_time"],
                sv=m["server_time"],
                ns=ns,
                scope=self.body,
                own=own,
                packet=hashlib.sha256(data).hexdigest(),
            )
            if sender == "EL-" + self.role:
                self.exp.echoes.append(rec)
                self.exp.event("echo", record=rec)
                continue
            self.mark = rec
            self.exp.received.append(rec)
            self.exp.event("print", record=rec)

    def sample(self):
        m = self.window.state
        s = self.window.scene
        recent = self.mark and 0 <= m["client_time"] - self.mark["ct"] < 2.6
        previous = self.actor.past or {}
        receipt = self.terminal.get(previous.get("request"), {})
        if previous.get("action") in LETTERS:
            applied = bool(receipt.get("ordinary_command_dispatched"))
        else:
            applied = bool(
                receipt.get("control_values_received")
                and receipt.get("server_applied_ms", 0) > 0
            )
        level = s["level"] if s and 0 <= m["client_time"] - s["ct"] <= 0.10 else None
        return dict(
            seq=m["sequence"],
            applied=applied,
            ack=receipt.get("sequence"),
            ct=m["client_time"],
            sv=m["server_time"],
            level=level,
            z=m["position"][2],
            entity=s["entity"] if s else None,
            scene=s["seq"] if s else None,
            scene_ns=s["ns"] if s else None,
            raised=self.window.raised(),
            letter=self.mark["byte"] if recent else None,
            mark=self.mark["id"] if recent else None,
            mark_age=m["client_time"] - self.mark["ct"] if recent else None,
        )

    def finish(self, force=False):
        e = self.window
        p = e.pending
        if not p:
            return
        ack = self.terminal.get(p["request"])
        if (
            not force
            and (not e.end or not ack)
            and time.monotonic_ns() - p["sent_ns"] < 1_050_000_000
        ):
            return
        end = e.end
        yaw = (end["view_angles"][1] - p["yaw"] + 180) % 360 - 180 if end else None
        dose = (ack or {}).get("server_applied_ms", 0)
        q = p["q"]
        covered = bool(
            not force
            and end
            and end["body_generation"] == p["body"]
            and 0 <= end["client_time"] - p["ct"] - HORIZON <= 0.065
            and ack
            and ack.get("control_values_received")
            and 0 < dose <= DOSE
            and ack.get("request_body_generation") == p["body"]
            and ack.get("last_integration_server_time", float("inf"))
            <= end["server_time"] + 0.001
        )
        if p["purpose"] == "test":
            covered = bool(
                covered
                and q
                and p["raised"]
                and q["action"] == p["action"]
                and q["dose_range"][0] <= dose <= q["dose_range"][1]
            )
        row = dict(
            id=p["id"],
            role=self.role,
            action=p["action"],
            purpose=p["purpose"],
            question=q["id"] if q else None,
            prediction=q["prediction"] if q else None,
            raised=p["raised"],
            dose=dose,
            exact=bool(q and dose == q["origin_dose"]),
            start_seq=p["seq"],
            start_ns=p["sent_ns"],
            ct=p["ct"],
            end_ct=end["client_time"] if end else None,
            end_seq=end["sequence"] if end else None,
            end_sv=end["server_time"] if end else None,
            integrated_to=(ack or {}).get("last_integration_server_time"),
            end_ns=time.monotonic_ns(),
            horizon=HORIZON,
            receiver="signed-yaw-change",
            outcome=None if yaw is None else (int(yaw > 2) - int(yaw < -2)),
            delta=yaw,
            covered=covered,
            ack=(ack or {}).get("sequence"),
        )
        self.actor.observe_motor(row)
        self.exp.returns.append(row)
        self.exp.event("motor-return", record=row)
        e.end = e.pending = None

    def decide(self, now):
        m = self.window.state
        if (
            m
            and m["health"] <= 0
            and self.exp.stock
            and now >= self.respawn_at
            and now - self.ready_at < 0.15
        ):
            self.seq += 1
            req = operands("contact", m, self.seq, 80, "say")
            wire = packed(dict(type="request", schema="el.quake.client.v1", **req))
            if self.sock.send(wire) != len(wire):
                raise OSError("incomplete respawn request")
            self.exp.event("administrative-respawn", person=self.person, request=req)
            self.respawn_at = now + 1
        if not m or m["health"] <= 0 or now - self.ready_at > 0.15 or self.age > 0.20:
            return
        if self.next == 0:
            self.next = now
        if now < self.next:
            return
        self.next = now + self.exp.cfg["params"]["cadence"]
        if self.job or self.window.pending:
            self.missed += 1
            self.missed_total += 1
            return
        sample = self.sample()
        begin = time.monotonic_ns()
        cpu = time.process_time_ns()
        d = self.actor.step(sample, self.missed)
        self.missed = 0
        dt = time.monotonic_ns() - begin
        ident = f"{self.person}/d{d['turn']}"
        if self.exp.spec["fixture"]:
            act = self.exp.fixture(self, d)
            d.update(
                action=act,
                purpose=(
                    "test"
                    if act in MOTORS
                    and d["question"]
                    and sample["raised"]
                    and d["question"]["action"] == act
                    else "fixture"
                ),
            )
        d.update(
            id=ident,
            role=self.role,
            person=self.person,
            organization=self.actor.organization,
            commit_ns=time.monotonic_ns(),
            cpu_elapsed_ns=time.process_time_ns() - cpu,
            elapsed_ns=dt,
            sample=sample,
            epoch=self.exp.epoch,
            fixture=self.exp.spec["fixture"],
            body=self.body,
        )
        self.exp.choices.append(d)
        self.exp.event("choice", record=d)
        price = self.exp.cfg["params"][
            "read_scarce" if self.exp.epoch_spec[2] else "read_generous"
        ]
        delay = price * d["direct_reads"]
        d["read_seconds"] = delay
        if d["action"] in LETTERS:
            delay += 0.68 if self.exp.epoch_spec[1] else 0.03
        self.job = (now + delay, d)

    def dispatch(self, now):
        if not self.job or now < self.job[0]:
            return
        _, d = self.job
        self.job = None
        m = self.window.state
        act = d["action"]
        if (
            not m
            or m["health"] <= 0
            or now - self.ready_at > 0.17
            or tuple(d["body"]) != self.body
        ):
            self.exp.event("cancelled", id=d["id"], reason="actuator scope or age")
            return
        self.seq += 1
        req = request(act if act in MOTORS + LETTERS else "u6", m, self.seq, DOSE)
        if act in LOCOMOTION:
            vector = {"step-left": "left", "step-right": "right"}.get(act, act)
            req = operands(vector, m, self.seq, DOSE, "say")
        if act not in LETTERS:
            req["expires_server_time"] = m["server_time"] + 0.22
            req["expires_client_time"] = m["client_time"] + 0.22
        if act in CONTACTS:
            req["impulse"] = CONTACTS[act]
        if act in LETTERS:
            self.exp.route(self, d, m, req)
        wire = packed(dict(type="request", schema="el.quake.client.v1", **req))
        if self.sock.send(wire) != len(wire):
            raise OSError("incomplete E19 request")
        ns = time.monotonic_ns()
        d.update(
            request=self.seq,
            sent_ns=ns,
            sent_sv=m["server_time"],
            sent_ct=m["client_time"],
        )
        if act in MOTORS:
            self.window.pending = dict(
                id=d["id"],
                seq=m["sequence"],
                request=self.seq,
                ct=m["client_time"],
                sent_ns=ns,
                yaw=m["view_angles"][1],
                action=act,
                body=m["body_generation"],
                purpose=d["purpose"],
                q=d["question"],
                raised=self.window.raised(),
            )
            self.window.end = None
        self.exp.event("dispatch", id=d["id"], request=req, at=ns)

    def presentation(self, *_):
        pass


class World:
    roster = StockWorld.roster
    compatible = StockWorld.compatible

    def __init__(self, cfg, spec, d, socket_dir):
        self.cfg, self.spec, self.dir, self.tag = cfg, spec, d, spec["tag"]
        self.socket_dir = Path(socket_dir)
        self.generation = {}
        self.rng = random.Random(spec["tie"])
        self.alloc = random.Random(f"public-history/{spec['allocation']}")
        self.channel_rng = {
            r: random.Random(f"channel/{r}/{spec['allocation']}") for r in "AB"
        }
        self.players = {}
        self.choices, self.received, self.returns, self.routes = [], [], [], []
        self.restored = {}
        self.echoes = []
        self.journal = Journal(d, "events")
        self.epoch = 0
        self.epoch_spec = (0, 0, 0)
        self.stock = spec["mode"] != "gallery"
        self.arms = {r: [] for r in "AB"}
        self.donors = {r: deque(maxlen=80) for r in "AB"}
        self.consumed = set()
        self.epoch_start = 0
        self.guard_at = 0

    def presentation(self, *_):
        pass

    def event(self, kind, **data):
        self.journal.add(
            packed(dict(kind=kind, ns=time.monotonic_ns(), epoch=self.epoch, **data))
        )

    def poll(self):
        for p in self.players.values():
            p.poll()
            p.finish()
            if (
                self.epoch
                and p.window.rest is None
                and p.window.state
                and p.window.state["health"] > 0
                and time.monotonic() - p.body_since > 1.5
            ):
                p.window.rest = p.window.state["position"][2]
                self.event(
                    "body-reference",
                    person=p.person,
                    seq=p.window.state["sequence"],
                    z=p.window.rest,
                )
        now = time.monotonic()
        if now >= self.guard_at:
            self.guard_at = now + 0.5
            size = sum(
                p.stat().st_size
                for p in self.dir.iterdir()
                if p.is_file() and not p.is_symlink()
            )
            if (
                size
                + sum(
                    p.stat().st_size
                    for p in (self.dir / "game/ktx/demos").glob("*.mvd")
                )
                > self.cfg["params"]["world_bytes"] - 2 * 2**20
                or shutil.disk_usage(self.dir).free < self.cfg["floor"]
            ):
                raise OSError(
                    "assigned E19 local or world reserve reached; retain prefix"
                )
            if (self.dir.parents[1] / "abort.json").exists():
                raise InterruptedError("native role ended")
        time.sleep(0.002)

    def route(self, p, d, m, req):
        r = p.role
        target = self.players["B" if r == "A" else "A"]
        # Only earlier peer deliveries uniquely joined to an ordinary dispatch
        # are eligible donors. Archive playback is kept out of the donor bank.
        for old in reversed(self.routes):
            if (
                old["role"] != r
                or old["id"] in self.consumed
                or old["arm"] not in ("live", "sham")
            ):
                continue
            receipts = [
                x
                for x in self.received
                if x["role"] == target.role
                and x["byte"] == old["wire"]
                and 0 < x["ns"] - old["ns"] < 240_000_000
            ]
            archive_ticks = []
            if self.tape and receipts:
                with (self.dir / "apparatus.tsv").open() as f:
                    for line in f:
                        if "\tpublic-history\t" in line:
                            fields = line.split("\t")
                            if int(fields[4]) == int(target.role == "B"):
                                archive_ticks.append(int(fields[2]))
            if len(receipts) == 1 and not any(
                0 <= receipts[0]["ns"] - at < 250_000_000 for at in archive_ticks
            ):
                self.donors[r].append(
                    dict(
                        id=old["id"],
                        receipt=receipts[0]["id"],
                        byte=old["wire"],
                        transit=old["transit"],
                    )
                )
                self.consumed.add(old["id"])
        if not self.arms[r]:
            self.arms[r] = ["live", "sham", "other"]
            self.channel_rng[r].shuffle(self.arms[r])
        arm = "live" if self.stock else self.arms[r].pop()
        transit = self.spec["epoch_list"][d["epoch"] - 1][1]
        pool = [row for row in self.donors[r] if row["transit"] == transit]
        donor = self.channel_rng[r].choice(pool) if pool and arm == "other" else None
        wire = donor["byte"] if donor else d["action"]
        row = dict(
            id=d["id"],
            role=r,
            request=req["request_sequence"],
            source=p.userid,
            target=target.userid,
            body=p.body[-1],
            target_body=target.body[-1],
            arm=arm,
            wire=wire,
            intended=d["action"],
            donor=donor,
            transit=transit,
            available=arm != "other" or bool(donor),
            ns=time.monotonic_ns(),
        )
        if not self.stock and arm != "live":
            values = [
                m["world_instance"],
                p.userid,
                p.body[-1],
                req["request_sequence"],
                target.userid,
                target.body[-1],
                d["action"],
                wire,
            ]
            plain(self.dir / ("route-" + r), " ".join(map(str, values)) + "\n")
        self.routes.append(row)
        self.event("channel", record=row)

    def fixture(self, player, decision):
        # Native qualification only. An admitted production schedule cannot enter here.
        if not self.cfg["disposable"]:
            raise ValueError("commissioning policy in production")
        n = decision["turn"]
        if n <= 2:
            return "u0"
        if player.role == "B":
            return ("power", "x", "power", "q", "power", "power")[n % 6]
        if not player.window.raised() and not decision["question"] and n % 3 == 0:
            return "u0"
        if player.window.raised() and decision["question"]:
            return decision["question"]["action"]
        return (
            "brace",
            "left",
            "right",
            "check",
            "right",
            "left",
            "q",
            "right",
            "left",
            "x",
        )[n % 10]

    def run(self):
        sp = self.spec
        parent_path = self.dir.parents[3] / "results" / (str(sp["parent"]) + ".json")
        parent = read(parent_path) if sp["parent"] and parent_path.exists() else {}
        self.tape = []
        if sp["generation"] in (1, 2):
            duration = len(sp["epoch_list"]) * self.cfg["params"]["descendant_epoch"]
            end = parent.get("elapsed", 0.0)
            first = max(0.0, end - duration * 0.75)
            self.tape = [
                dict(row, offset=row["offset"] - first)
                for row in parent.get("public", [])
                if first <= row["offset"] < end
            ]
            if sp["arm"] == "shuffled" and sp["generation"] == 1:
                for role in "AB":
                    rows = [x for x in self.tape if x["role"] == role]
                    values = [(x["byte"], x["source"]) for x in rows]
                    self.alloc.shuffle(values)
                    for row, (byte, source) in zip(rows, values):
                        row.update(byte=byte, source=source)
            plain(
                self.dir / "tape19",
                "".join(
                    f"{r['offset']:.9f} {int(r['role'] == 'B')} {ord(r['byte'])}\n"
                    for r in self.tape
                ),
            )
        atomic(
            self.dir / "inheritance.json",
            dict(
                parent=sp["parent"],
                records=self.tape,
                parent_status=parent.get("status"),
                arm=sp["arm"],
            ),
        )
        try:
            for j, r in enumerate("AB"):
                retained = (
                    parent.get("personal", {}).get(r)
                    if sp["arm"] == "retained"
                    else None
                )
                label = f"{self.tag}/{r}"
                self.restored[r] = dict(
                    imported=bool(retained),
                    question=retained.get("question") if retained else None,
                    motor_origins=[m["id"] for m in retained.get("motor", {}).values()]
                    if retained
                    else [],
                )
                self.players[r] = Player(
                    self, r, label, sp["organizations"][j], sp["tie"] + j, retained
                )
                self.event(
                    "entry",
                    person=label,
                    role=r,
                    organization=sp["organizations"][j],
                    imported=bool(retained),
                    offered_public=len(self.tape),
                )
            limit = time.monotonic() + 75
            while time.monotonic() < limit:
                self.poll()
                if all(
                    p.body
                    and p.userid
                    and p.window.state
                    and time.monotonic() - p.body_since > 1.5
                    for p in self.players.values()
                ) and (not self.stock or self.compatible(self.roster())):
                    break
            else:
                raise TimeoutError("E19 two-body native admission")
            for p in self.players.values():
                p.window.rest = p.window.state["position"][2]
            self.start_ns = time.monotonic_ns()
            for i, spec in enumerate(sp["epoch_list"], 1):
                self.epoch, self.epoch_spec = i, spec
                self.epoch_start = time.monotonic()
                if self.stock:
                    seconds = self.cfg["params"]["stock_seconds"]
                else:
                    plain(
                        self.dir / "control19",
                        f"{i} {spec[0]} {spec[2]} {sp['initial']}\n",
                    )
                    seconds = self.cfg["params"][
                        "founder_epoch" if sp["generation"] == 0 else "descendant_epoch"
                    ]
                self.event("epoch-start", setting=spec, seconds=seconds)
                until = self.epoch_start + seconds
                roster_due = 0
                valid = True
                while time.monotonic() < until:
                    self.poll()
                    now = time.monotonic()
                    if self.stock and now >= roster_due:
                        valid = self.compatible(self.roster())
                        roster_due = now + 0.5
                        self.event("stock-admission", admitted=valid)
                    if valid:
                        for p in self.players.values():
                            p.dispatch(now)
                            p.decide(now)
            until = time.monotonic() + 1.45
            while time.monotonic() < until:
                self.poll()
                for p in self.players.values():
                    p.dispatch(time.monotonic())
            for p in self.players.values():
                p.finish(force=True)
            return dict(
                restored=self.restored,
                echoes=self.echoes,
                choices=self.choices,
                received=self.received,
                returns=self.returns,
                routes=self.routes,
                start_ns=self.start_ns,
                elapsed=(time.monotonic_ns() - self.start_ns) / 1e9,
                tape=self.tape,
                missed={r: p.missed_total for r, p in self.players.items()},
                personal={r: p.actor.export() for r, p in self.players.items()},
                parent_status=parent.get("status"),
                stock=self.stock,
            )
        finally:
            for p in self.players.values():
                p.close()
            self.journal.close()
