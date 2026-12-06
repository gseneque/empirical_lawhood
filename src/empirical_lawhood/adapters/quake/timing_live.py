# SPDX-License-Identifier: MPL-2.0
"""Acquire a single E17 world through the actual native ordinary client socket."""

from dataclasses import asdict
import json
import math
from pathlib import Path
import shutil
import socket
import time

from .practice_custody import Journal, atomic, packed
from .practice_port import request
from empirical_lawhood.methods.temporal_igus import (
    CADENCE,
    MOTOR_HORIZON,
    Observer,
    Sample,
    sector,
    wait_for,
)

WORDS = ("offer", "advance", "cue", "value")


class Marks:
    def __init__(self):
        self.bits = None
        self.packets = []

    def feed(self, m):
        result = []
        raw = bytes.fromhex(m["packet_hex"])
        for mark in m.get("public_marks", []):
            pos = mark["offset"]
            char = raw[pos : pos + 1]
            if char not in (b"x", b"q"):
                raise ValueError("ordinary mark offset differs from native print")
            if mark["sender"] == "EL-B" and char == b"q":
                if self.bits is not None:
                    raise ValueError("incomplete instrument word")
                self.bits, self.packets = [], []
            self.packets.append((m["sequence"], pos))
            if mark["sender"] == "EL-A" and self.bits is not None:
                self.bits.append(int(char == b"q"))
                if len(self.bits) == 3:
                    a, b, value = self.bits
                    result.append(
                        (
                            WORDS[2 * a + b],
                            value,
                            m["client_time"] * 1000,
                            list(self.packets),
                        )
                    )
                    self.bits, self.packets = None, []
        return result


class World:
    def __init__(self, cfg, spec, directory, socket_dir):
        self.cfg, self.spec, self.d = cfg, spec, directory
        self.actor = Observer(spec["actor"], spec["tie"])
        self.raw = Journal(directory, "raw-A1")
        self.events = Journal(directory, "decisions")
        self.samples = Journal(directory, "registers")
        self.sockpath = Path(socket_dir) / f"{spec['tag']}-A1.sock"
        self.sock = None
        self.marks = Marks()
        self.state = self.seq = self.wire = self.scope = None
        self.ack = {}
        self.pending = None
        self.motor_receiver = None
        self.tick = 0
        self.offers = []
        self.words = []
        self.passes = 0
        self.buffer = []
        self.last_act = None
        self.next = None
        self.socket_ns = self.state_ns = 0
        self.actions = []
        self.returns = []
        self.test_decisions = []
        self.test = False
        self.start_pose = None
        self.cost = dict(
            ticks=0,
            register_reads=0,
            updater_reads=0,
            cpu_ns=0,
            update_cpu_ns=0,
            elapsed_ns=0,
            peak_retained_bytes=0,
            max_elapsed_ns=0,
        )
        self.latest_value = None
        self.old_direct_at = None
        self.blocked = 0
        self.last_state_seq = None
        self.greeted = False
        self.body_since = None
        self.min_lag = math.inf

    def journal(self, event, **data):
        self.events.add(packed(dict(event=event, **data)))

    def tick_at(self, t, registration, boundary_ns, behind):
        self.tick += 1
        m = self.state
        ns = time.monotonic_ns()
        gap = (
            not m
            or behind
            or t - m["client_time"] * 1000 > 100
            or (ns - self.state_ns) / 1e6 > 150
            or not self.buffer
            and self.last_state_seq == m["sequence"]
        )
        yaw = None if gap else m["view_angles"][1]
        ret = None
        if self.pending and (
            self.motor_receiver is not None
            or t >= self.pending["at"] + MOTOR_HORIZON + CADENCE
        ):
            p = self.pending
            receipt = self.ack.get(p["id"], {})
            returned = self.motor_receiver
            end_yaw = returned["view_angles"][1] if returned else None
            covered = bool(
                returned is not None
                and receipt.get("terminal")
                and receipt.get("control_values_received")
                and 0 < receipt.get("server_applied_ms", 0) <= p["requested"]
            )
            ret = dict(
                **p,
                end=sector(end_yaw) if end_yaw is not None else None,
                end_yaw=end_yaw,
                dose=receipt.get("server_applied_ms"),
                covered=covered,
                receiver_seq=returned["sequence"] if returned else None,
                receiver_ms=returned["client_time"] * 1000 if returned else None,
                receipt_seq=receipt.get("sequence"),
                horizon=MOTOR_HORIZON,
            )
            self.returns.append(ret)
            self.pending = None
            self.motor_receiver = None
        sample = Sample(
            self.tick,
            t,
            self.wire if not behind else None,
            self.buffer,
            yaw,
            self.last_act,
            ret,
            gap,
        )
        self.buffer = []
        self.last_act = None
        self.last_state_seq = m["sequence"] if m else None
        self.samples.add(packed(asdict(sample)))
        choice, view, cost = self.actor.step(sample)
        for k in (
            "register_reads",
            "updater_reads",
            "cpu_ns",
            "update_cpu_ns",
            "elapsed_ns",
        ):
            self.cost[k] += cost[k]
        self.cost["ticks"] += 1
        self.cost["peak_retained_bytes"] = max(
            self.cost["peak_retained_bytes"], cost["peak_retained_bytes"]
        )
        self.cost["max_elapsed_ns"] = max(
            self.cost["max_elapsed_ns"], cost["elapsed_ns"]
        )
        if self.test:
            bank = self.actor.bank
            if self.spec["actor"] == "AB" and len(bank) > self.cfg["params"]["lag"]:
                if (
                    any(w[0] == "cue" for w in bank[0].marks)
                    and self.old_direct_at is None
                ):
                    self.old_direct_at = t
            if (
                "fixture_offset" in self.spec
                and view["cue"] is not None
                and not any(a["act"] == "read" for a in self.actions)
            ):
                if not self.cfg["disposable"]:
                    raise ValueError("operator calibration in scientific world")
                if self.old_direct_at is None:
                    choice = {"act": "pass"}
                else:
                    choice = dict(
                        act="read",
                        wait=wait_for(self.spec["fixture_offset"], t, view["cue"]),
                    )
        can_act = not gap and not self.pending and m["health"] > 0
        cutoff = time.monotonic_ns()
        row = dict(
            tick=self.tick,
            t=t,
            registration=registration,
            frontier=sample.frontier,
            boundary_socket_ns=boundary_ns,
            sample_socket_ns=self.socket_ns,
            commit_ns=cutoff,
            choice=choice,
            view=view,
            available=can_act,
            gap=gap,
            cost=cost,
        )
        if self.test and (choice["act"] != "pass" or sample.marks or ret):
            self.test_decisions.append(row)
        if choice["act"] != "pass" and can_act:
            act = choice["act"]
            self.seq += 1
            req = request(
                choice.get("motor", "u6"), m, self.seq, choice.get("dose", 90)
            )
            # Bounded native expiry allows a final confirmed dose by the motor horizon.
            req["expires_server_time"] = m["server_time"] + 0.17
            req["expires_client_time"] = m["client_time"] + 0.17
            if act in ("read", "activate"):
                req["impulse"] = (
                    180 if act == "activate" else 181 + choice["wait"] // 20
                )
            wire = packed(dict(type="request", schema="el.quake.client.v1", **req))
            if self.sock.send(wire) != len(wire):
                raise OSError("incomplete ordinary request")
            sent = time.monotonic_ns()
            row.update(request=req, sent_ns=sent)
            self.last_act = dict(act=act, at=t)
            if act in ("explore", "prepare", "release"):
                self.pending = dict(
                    id=self.seq,
                    requested=req["duration_ms"],
                    purpose=act,
                    motor=choice["motor"],
                    start=sector(yaw),
                    start_yaw=yaw,
                    value=self.latest_value,
                    at=t,
                )
            self.actions.append(
                dict(
                    act=act,
                    tick=self.tick,
                    t=t,
                    request=self.seq,
                    commit_ns=cutoff,
                    sent_ns=sent,
                    question=view["question"],
                    frontier=sample.frontier,
                )
            )
        elif choice["act"] != "pass":
            self.blocked += 1
        else:
            self.passes += 1
        self.journal("decision", **row)

    def ingest(self, raw, ns):
        self.raw.add(str(ns).encode() + b" " + raw)
        m = json.loads(raw)
        if self.wire is not None and m["sequence"] != self.wire + 1:
            raise ConnectionError("sequence gap on ordinary client")
        ct = m["client_time"] * 1000
        # A new record witnesses passage of a boundary. Only earlier registered
        # receipts are eligible at that boundary, even in a socket backlog.
        if self.next is not None:
            while self.next < ct:
                lag = ns / 1e6 - ct
                behind = ct - self.next >= CADENCE or lag - self.min_lag > 100
                self.tick_at(self.next, ct, ns, behind)
                self.next += CADENCE
        self.socket_ns = ns
        self.wire = m["sequence"]
        self.min_lag = min(self.min_lag, ns / 1e6 - ct)
        if m["type"] == "hello":
            if (
                self.greeted
                or m.get("dropped_records")
                or m.get("last_request_sequence")
            ):
                raise ValueError("expected an unused client")
            self.greeted = True
        if not self.greeted:
            raise ValueError("missing native greeting")
        if (
            m.get("channel") == "client_state"
            and m.get("body_generation")
            and m.get("world_instance")
            and m["health"] > 0
        ):
            scope = (
                m["world_instance"],
                m["connection_generation"],
                m["body_generation"],
            )
            if self.scope != scope:
                if self.next is not None:
                    raise ConnectionError("body changed during timed history")
                self.body_since = ct
            self.scope = scope
            self.state, self.state_ns = m, ns
            if self.pending and self.motor_receiver is None:
                age = ct - self.pending["at"]
                if MOTOR_HORIZON <= age < MOTOR_HORIZON + CADENCE:
                    self.motor_receiver = m
            if self.next is None and ct - self.body_since >= 1600:
                self.start_pose = dict(
                    position=m["position"], angles=m["view_angles"], health=m["health"]
                )
                self.seq = 0
                self.next = (math.floor(ct / CADENCE) + 1) * CADENCE
                (self.d / "timing-start").touch(exist_ok=False)
        if m["type"] == "receipt" and "server_applied_ms" in m:
            self.ack[m["request_sequence"]] = m
        if m.get("channel") == "ordinary_server_packet" and self.scope:
            for kind, bit, t, packets in self.marks.feed(m):
                self.buffer.append((kind, bit, t))
                word = dict(
                    kind=kind,
                    bit=bit,
                    t=t,
                    sequence=m["sequence"],
                    socket_ns=ns,
                    packets=packets,
                )
                self.words.append(word)
                if kind == "offer":
                    self.offers.append(word)
                    self.test = bool(bit)
                    self.latest_value = None
                elif kind == "value":
                    self.latest_value = bit

    def run(self):
        atomic(
            self.d / "want-A.json",
            dict(generation=1, socket=str(self.sockpath), person=self.spec["actor"]),
        )
        start = time.monotonic()
        last = 0
        tail = None
        try:
            while True:
                now = time.monotonic()
                if not self.sock and self.sockpath.is_socket():
                    self.sock = socket.socket(socket.AF_UNIX, socket.SOCK_SEQPACKET)
                    self.sock.connect(str(self.sockpath))
                    self.sock.setblocking(False)
                if self.sock:
                    for _ in range(512):
                        try:
                            raw, _, flags, _ = self.sock.recvmsg(262144)
                        except BlockingIOError:
                            break
                        if not raw or flags & socket.MSG_TRUNC:
                            raise ConnectionError("incomplete native stream")
                        self.ingest(raw, time.monotonic_ns())
                if now - last > 0.15:
                    last = now
                    if (self.d.parent.parent / "abort.json").exists():
                        raise InterruptedError("native role stopped")
                    if shutil.disk_usage(self.d).free < self.cfg["floor"]:
                        raise OSError("local recording reserve reached")
                    if now - start > 105:
                        raise TimeoutError(
                            "no native completion before instrument watchdog"
                        )
                    if not tail:
                        tail = (self.d / "apparatus.tsv").open("rb")
                    if any(b"\tend\t" in line for line in tail.readlines()):
                        break
                time.sleep(0.001)
        finally:
            if self.sock:
                self.sock.close()
            if tail:
                tail.close()
            for j in (self.raw, self.events, self.samples):
                j.close()
        return dict(
            tag=self.spec["tag"],
            start_pose=self.start_pose,
            words=self.words,
            choices=self.test_decisions,
            actions=self.actions,
            returns=self.returns,
            old_direct_at=self.old_direct_at,
            cost=self.cost,
            blocked=self.blocked,
            passes=self.passes,
            receipts=self.ack,
        )
