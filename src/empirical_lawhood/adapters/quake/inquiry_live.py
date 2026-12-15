# SPDX-License-Identifier: MPL-2.0
"""Ordinary receipt port and signed yaw question shared by the live follow-ons."""

from dataclasses import asdict, dataclass
from pathlib import Path
import random
import time
import shutil
from .practice_custody import Journal, packed, atomic
from .practice_live import Station
from .practice_port import request
from .present_live import Eye


def signed(yaw):
    d = (yaw + 180) % 360 - 180
    return 1 if d > 2 else -1 if d < -2 else 0


@dataclass(frozen=True)
class Question:
    identity: str
    scope: tuple
    operation: str
    prediction: int
    dose: int
    origin: int
    at: float
    rest: float
    receiver: str = "yaw"
    horizon_ms: int = 240


class Client(Station):
    def __init__(self, world, role):
        super().__init__(world, role, world.tag + "-" + role, None)
        self.window = Eye()
        self.on_mark = None
        self.reset_question()

    def public_packet(self, m, ns):
        if self.on_mark:
            self.on_mark(m, ns)

    def reset_question(self):
        self.question = None
        self.turn = None
        self.released = False
        self.opened = 0

    def send(self, kind, *, impulse=0, op="u6", dose=40, detail=None):
        m = self.window.state
        if (
            not m
            or self.age > 0.15
            or time.monotonic() - self.ready_at > 0.15
            or m["health"] <= 0
        ):
            self.exp.event("unavailable", role=self.role, kind=kind)
            return None
        self.seq += 1
        req = request(op, m, self.seq, dose)
        if impulse:
            req["impulse"] = impulse
        if op not in ("q", "x"):
            req["expires_server_time"] = m["server_time"] + 0.19
            req["expires_client_time"] = m["client_time"] + 0.19
        row = dict(
            kind=kind,
            role=self.role,
            seq=self.seq,
            body=self.body,
            request=req,
            operation=op,
            origin=m["sequence"],
            ct=m["client_time"],
            sv=m["server_time"],
            yaw=m["view_angles"][1],
            z=m["position"][2],
            detail=detail,
            question=asdict(self.question) if self.question else None,
            commit=time.monotonic_ns(),
        )
        self.exp.event("issue", **row)
        wire = packed(dict(type="request", schema="el.quake.client.v1", **req))
        if self.sock.send(wire) != len(wire):
            raise OSError("partial contact")
        self.exp.event("dispatch", seq=self.seq, role=self.role)
        return row

    def explore(self):
        if self.question or self.turn or self.opened >= 2:
            return
        self.opened += 1
        self.turn = self.send("explore", op="u0" if self.opened == 1 else "u1", dose=96)

    def release(self):
        q = self.question
        if (
            q
            and not self.released
            and q.scope == self.body
            and self.window.state["position"][2] >= q.rest + 8
        ):
            self.turn = self.send("release", op=q.operation, dose=96)
            self.released = bool(self.turn)

    def finish(self):
        row = self.turn
        if not row:
            return
        m = self.window.state
        age = m["client_time"] - row["ct"]
        if age < 0.240:
            return
        result = self.terminal.get(row["seq"], {})
        dose = result.get("server_applied_ms", 0)
        answer = signed(m["view_angles"][1] - row["yaw"])
        covered = age <= 0.305 and dose > 0 and self.body == row["body"]
        self.exp.event(
            "return",
            role=self.role,
            seq=row["seq"],
            kind=row["kind"],
            ct=m["client_time"],
            age=age,
            sample=m["sequence"],
            body=self.body,
            dose=dose,
            receipt=result.get("sequence"),
            yaw=m["view_angles"][1],
            answer=answer,
            covered=covered,
        )
        if covered and not self.question and row["kind"] == "explore" and answer:
            self.question = Question(
                f"{self.person}.{self.exp.slot}.{row['seq']}",
                self.body,
                row["operation"],
                answer,
                dose,
                row["origin"],
                row["ct"],
                row["z"],
            )
            self.exp.event("opened", role=self.role, question=asdict(self.question))
        self.turn = None


class Session:
    def __init__(self, d, socket_dir, tag, roles, seed, floor):
        self.dir, self.tag, self.socket_dir = d, tag, Path(socket_dir)
        self.generation = {}
        self.rng = random.Random(seed)
        self.log = Journal(d, "events")
        self.slot = 0
        self.floor = floor
        self.guard_at = 0
        self.players = {r: Client(self, r) for r in roles}

    def event(self, event, **data):
        self.log.add(
            packed(dict(event=event, slot=self.slot, ns=time.monotonic_ns(), **data))
        )

    def poll(self):
        for p in self.players.values():
            p.poll()
            p.finish()
        if time.monotonic() > self.guard_at:
            self.guard_at = time.monotonic() + 0.5
            if (self.dir.parents[1] / "abort.json").exists() or shutil.disk_usage(
                self.dir
            ).free < self.floor:
                raise InterruptedError("storage or other live role unavailable")
        time.sleep(0.001)

    def wait(self, until):
        while time.monotonic() < until:
            self.poll()

    def start(self):
        limit = time.monotonic() + 70
        while not all(
            p.body
            and p.userid
            and p.window.state["health"] > 0
            and time.monotonic() - p.body_since > 1.6
            for p in self.players.values()
        ):
            if time.monotonic() > limit:
                raise TimeoutError("ordinary client never settled")
            self.poll()
        for role, p in self.players.items():
            m = p.window.state
            self.event(
                "initial",
                role=role,
                userid=p.userid,
                body=p.body,
                sample=m["sequence"],
                z=m["position"][2],
            )
        atomic(self.dir / "armed.json", {"tag": self.tag})

    def close(self):
        for p in self.players.values():
            p.close()
        self.log.close()
