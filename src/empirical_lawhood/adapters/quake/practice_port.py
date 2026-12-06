# SPDX-License-Identifier: MPL-2.0
"""Ordinary E15 port. The investigator's physical records never enter this module."""

import math
from collections import deque

from empirical_lawhood.adapters.quake.observations import (
    native_operands,
    sensory_vector,
)
from empirical_lawhood.domains.quake.native_contracts import (
    ORDINARY_COMMANDS,
    validate_request,
)
from empirical_lawhood.methods.practice_igus import LETTERS, direction

SAY = "c" + str(sorted(ORDINARY_COMMANDS).index("say"))
# A short look, a pitch stroke, a lateral step, or a held neutral contact.
VECTORS = (
    ("a4", -1),
    ("a4", 1),
    ("a3", -1),
    ("a3", 1),
    ("a1", -0.25),
    ("a1", 0.25),
    ("a0", 0),
)
SYMBOLS = {65: "A", 66: "B"}


def request(action, state, sequence, dose=64):
    controls = {f"a{i}": 0 for i in range(11)}
    cmd = None
    if action in LETTERS:
        cmd = {"id": SAY, "argument": action}
    else:
        key, value = VECTORS[int(action[1:])]
        controls[key] = value
    op = native_operands(
        {
            "controls": controls,
            "scientific": {"schema": "el.online-inquiry-proposal.v12"},
            "duration_ms": 0 if cmd else dose,
            "command": cmd,
        },
        state,
    )
    bound = {
        k: state[k]
        for k in (
            "world_instance",
            "world_generation",
            "body_generation",
            "connection_generation",
            "bridge_instance",
        )
    }
    return validate_request(
        {
            **bound,
            **op,
            "request_id": f"p{sequence}",
            "request_sequence": sequence,
            "expires_server_time": state["server_time"] + 0.78,
            "expires_client_time": state["client_time"] + 0.78,
        }
    )


class OrdinaryWindow:
    def __init__(self, role):
        self.role = role
        self.state = None
        self.scene = {}
        self.reset()

    def reset(self):
        self.first = None
        self.prev = None
        self.first_scene = dict(self.scene)
        self.scene_frontiers = 0
        self.motion = None
        self.peak = 0
        self.max_gap = 0
        self.gate = 0
        self.gate_at = None
        self.marks = []
        self.scope = None
        self.broken = False
        self.frames = 0

    def feed(self, m):
        if m.get("channel") == "ordinary_server_packet":
            for p in m.get("public_marks", ()):
                raw = bytes.fromhex(m["packet_hex"])
                offset = p["offset"]
                letter = chr(raw[offset]) if 0 <= offset < len(raw) else ""
                if (
                    p["sender"] == "EL-" + ("B" if self.role == "A" else "A")
                    and letter in LETTERS
                ):
                    self.marks.append((letter, m["sequence"], m["server_time"]))
            return
        if (
            m.get("channel") != "client_state"
            or not m.get("body_generation")
            or not m.get("world_instance")
        ):
            return
        t = m["client_time"]
        scope = tuple(
            m[k] for k in ("world_instance", "connection_generation", "body_generation")
        )
        if self.scope and self.scope != scope:
            self.broken = True
        self.scope = scope
        self.state = m
        if not self.first:
            self.first = m
        if self.prev:
            self.max_gap = max(self.max_gap, t - self.prev["client_time"])
        self.prev = m
        self.frames += 1
        delta = m["position"][2] - self.first["position"][2]
        if not self.gate and abs(delta) >= 4:
            self.gate = direction(0, delta)
            self.gate_at = [m["sequence"], m["server_time"]]
        scene = m.get("ordinary_scene")
        if scene is None:
            return
        if not scene.get("entities_complete"):
            self.broken = True
            return
        # Body-local, anonymous track identities and absolute position bins. No
        # model name, geometry, hidden party, native edict lookup or server query.
        now = {str(r[0]): r[1:4] for r in scene["entities"]}
        for key, p in now.items():
            if key in self.first_scene:
                for axis, (a, b) in enumerate(zip(self.first_scene[key], p)):
                    if abs(b - a) > max(3.99, self.peak):
                        self.peak = abs(b - a)
                        self.motion = [key, axis, direction(a, b)]
        self.scene = now
        if not self.first_scene:
            self.first_scene = dict(now)
        self.scene_frontiers += 1

    def view(self, identity):
        m = self.state
        values = sensory_vector(m)
        return {
            "id": identity,
            "t": m["client_time"],
            "end": m["sequence"],
            "begin": self.first["sequence"] if self.first else None,
            "gate": self.gate,
            "gate_at": self.gate_at,
            "motion": self.motion,
            "values": {
                f"s{k}": values[k] for k in (6, 7, 14, 18) if values[k] is not None
            },
            "objects": {
                f"{key}.{axis}": math.floor(v / 8)
                for key, p in self.scene.items()
                for axis, v in enumerate(p)
            },
            "letter": self.marks[-1][0] if self.marks else None,
            "print_seq": self.marks[-1][1] if self.marks else None,
            "covered": bool(
                self.first
                and self.frames >= 3
                and not self.broken
                and self.max_gap <= 0.25
                and m["client_time"] - self.first["client_time"] >= 0.30
                and self.scene_frontiers > 0
            ),
            "gap": self.max_gap,
            "frames": self.frames,
        }


class Yoke:
    """Inject only a previously delivered live print, once, at a genuine send."""

    def __init__(self, rng):
        self.rng = rng
        self.donors = deque()
        self.block = []
        self.pending = []
        self.assignments = 0

    def assign(self, choice, stamp, period, live=False):
        if not self.block:
            self.block = [0, 1, 0, 1]
            self.rng.shuffle(self.block)
        arm = "live" if live else ("live", "yoked")[self.block.pop()]
        self.assignments += 1
        donor = None
        literal = choice
        available = [
            r for r in self.donors if r["period"] != period and r["receipt"] < stamp
        ]
        if arm == "yoked" and available:
            donor = self.rng.choice(available)
            self.donors.remove(donor)
            literal = donor["letter"]
        eligible = arm == "live" or donor is not None
        self.pending.append(
            {
                "original": choice,
                "letter": literal,
                "arm": arm,
                "donor": donor,
                "send": stamp,
                "n": self.assignments,
                "eligible": eligible,
                "period": period,
            }
        )
        return dict(self.pending[-1])

    def receive(self, letter, stamp, seq):
        self.pending = [r for r in self.pending if stamp - r["send"] <= 1.25]
        candidates = [
            r
            for r in self.pending
            if r["letter"] == letter and 0 <= stamp - r["send"] <= 1.25
        ]
        if len(candidates) != 1:
            return None
        row = candidates[0]
        self.pending.remove(row)
        if row["arm"] == "live":
            self.donors.append(
                {
                    "letter": letter,
                    "send": row["send"],
                    "receipt": stamp,
                    "seq": seq,
                    "n": row["n"],
                    "period": row["period"],
                }
            )
        return {**row, "receipt": stamp, "seq": seq}
