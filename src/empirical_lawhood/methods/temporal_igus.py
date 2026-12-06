# SPDX-License-Identifier: MPL-2.0
"""Temporal IGUS. Inputs are sampled ordinary receipts and the body's own acts.
Schema scratch used to fit past conjunctions is private to the updater.
"""

from collections import deque
from dataclasses import dataclass, asdict
from statistics import median
from time import process_time_ns, perf_counter_ns
import json
import random

CADENCE = 50  # local milliseconds per register
LAG = 3
CAPACITY = 1200
MOTOR_HORIZON = 250
ORGANIZATIONS = ("reference", "SS", "AB", "NS")
FIXED_TIMER = 700
MAX_WAIT = 1400


def sector(yaw):
    return int((yaw + 7.5) % 360 // 15)


def outward(choice):
    return choice["act"], choice.get("wait"), choice.get("motor"), choice.get("dose")


def wait_for(target, now, cue):
    return max(0, min(MAX_WAIT, 20 * round((target - (now - cue)) / 20)))


@dataclass
class Sample:
    tick: int
    t: float
    frontier: int | None
    marks: list  # (kind, literal, registration ms), in ordinary arrival order
    yaw: float | None
    last_act: dict | None
    motor_return: dict | None
    gap: bool = False


class Schema:
    def __init__(self):
        self.offer = None
        self.closed = False
        self.contact = False
        self.cue = None
        self.cue_bit = None
        self.value = None
        self.read = False
        self.advance = None
        self.pair = None
        self.intervals = []
        self.motors = []
        self.prepared = False
        self.released = False
        self.after_value = False
        self.last_motor = -1e9
        self.frontier = None
        self.version = 0
        self.target = None

    def update(self, s, hide_recent=False):
        self.version += 1
        self.frontier = s.frontier if s.frontier is not None else self.frontier
        a = s.last_act
        if a:
            kind = a["act"]
            if kind == "activate":
                self.contact = True
            if kind == "read":
                self.read = True
            if kind in ("explore", "prepare", "release"):
                self.last_motor = a["at"]
                self.prepared |= kind == "prepare"
                self.released |= kind == "release"
        if s.motor_return and s.motor_return["covered"]:
            self.motors.append(s.motor_return)
            self.motors = self.motors[-64:]
            if not self.closed:
                self.target = question(self.motors, s.motor_return["end_yaw"])
        for kind, bit, t in s.marks:
            if kind == "offer":
                self.offer, self.closed = t, bool(bit)
                self.cue = self.cue_bit = self.advance = self.pair = self.value = None
                self.contact = self.read = self.prepared = self.released = (
                    self.after_value
                ) = False
            elif kind == "advance":
                self.advance = bit
            elif kind == "cue" and not hide_recent:
                self.cue, self.cue_bit, self.pair = t, bit, self.advance
                self.advance = None
            elif kind == "value" and self.offer is not None:
                if not self.closed and self.cue is not None:
                    self.intervals.append((self.pair, self.cue_bit, t - self.cue))
                    self.intervals = self.intervals[-16:]
                self.value = bit
                self.after_value = True


def question(motors, yaw):
    if yaw is None:
        return None
    # A question originates in a completed bodily probe. Require a separate
    # observed route to its missing entry sector. Freeze its original receiver.
    for m in reversed(motors):
        if m["purpose"] != "explore" or m["start"] == sector(yaw):
            continue
        if any(p["end"] == m["start"] and p["start"] != p["end"] for p in motors):
            return {k: m[k] for k in ("id", "motor", "dose", "start", "end", "horizon")}
    return None


def preparation(rows, q, bit, start, tie):
    trials = [p for p in rows if p["start"] == start and p["purpose"] == "explore"]
    same = [p for p in trials if p["value"] == bit] if bit is not None else []
    group = same or trials

    def rank(m):
        arm = [p for p in group if p["motor"] == m]
        return (
            (1 + sum(p["end"] == q["start"] for p in arm)) / (2 + len(arm)),
            m == tie,
        )

    return max(("u0", "u1"), key=rank)


class Observer:
    def __init__(self, organization, seed):
        if organization not in ORGANIZATIONS:
            raise ValueError(organization)
        self.organization = organization
        self.seed = seed
        self.bank = deque(
            maxlen=CAPACITY
            if organization == "NS"
            else LAG + 1
            if organization in ("SS", "AB")
            else 1
        )
        self.schema = None if organization == "NS" else Schema()
        self.peak = 0
        self.recent_bytes = deque(maxlen=self.bank.maxlen)
        self.bank_bytes = 0

    def feed(self, s, hide_recent=False, schema_sample=None):
        self.bank.append(s)
        if self.schema is not None:
            self.schema.update(
                s if schema_sample is None else schema_sample, hide_recent
            )
        # Serialized retained record bytes; measured separately from inference CPU.
        size = len(json.dumps(asdict(s), separators=(",", ":")).encode())
        if len(self.recent_bytes) == self.recent_bytes.maxlen:
            self.bank_bytes -= self.recent_bytes[0]
        self.recent_bytes.append(size)
        self.bank_bytes += size

    def decision(self, intervention=None):
        org = self.organization
        if org == "NS":
            state = Schema()
            for item in self.bank:
                state.update(item)
            direct = list(self.bank)
        else:
            state = self.schema
            direct = [self.bank[-1]] if org != "AB" else []
            if len(self.bank) > LAG and org in ("SS", "AB"):
                direct.insert(0, self.bank[0])
            if intervention == "older" and org == "SS":
                direct = direct[-1:]
        now = self.bank[-1].t
        operative = [s for s in direct if not s.gap]
        visible = [
            (kind, b, t)
            for s in operative
            for kind, b, t in s.marks
            if state.offer is not None and t >= state.offer
        ]
        cues = [(b, t) for kind, b, t in visible if kind == "cue"]
        adv = [b for kind, b, _ in visible if kind == "advance"]
        cue_bit, cue = cues[-1] if cues else (state.cue_bit, state.cue)
        older = adv[-1] if adv else None
        rows = state.intervals
        if intervention == "erase_intervals":
            rows = []
        if intervention == "shuffle":
            delays = [r[2] for r in rows]
            random.Random(self.seed ^ 7919).shuffle(delays)
            rows = [(a, b, d) for (a, b, _), d in zip(rows, delays)]
        # Compare groups only when the observed marks support repeated occasions.
        # Otherwise pool the observations. A common median also fits constant delays.
        joint = [r[2] for r in rows if older is not None and r[:2] == (older, cue_bit)]
        current = [r[2] for r in rows if cue_bit is not None and r[1] == cue_bit]
        # A finer fit must improve observed absolute error on its own cases.
        pool = [r[2] for r in rows]
        forecast = median(pool) if pool else FIXED_TIMER
        for group in (current, joint):
            if len(group) >= 2:
                center = median(group)
                if sum(abs(v - center) for v in group) < sum(
                    abs(v - forecast) for v in group
                ):
                    forecast = center
        if intervention == "last":
            forecast = rows[-1][2] if rows else FIXED_TIMER
        if intervention == "fixed":
            forecast = FIXED_TIMER
        info = dict(
            direct=[s.tick for s in direct],
            ages=[now - s.t for s in direct],
            schema_version=state.version if self.schema else None,
            schema_frontier=state.frontier if self.schema else None,
            cue=cue,
            cue_bit=cue_bit,
            advance=older,
            intervals=len(rows),
            forecast=forecast,
        )
        # Only a directly accessible body reading supplies a new entry condition.
        body = operative[-1].yaw if operative else None
        # The selection of the reference question is reconstructed from the prefix
        # preceding the test offer, including its last actually observed heading.
        target = state.target
        info["question"] = target if state.closed else None
        act = dict(act="pass")
        if now - state.last_motor < MOTOR_HORIZON:
            return act, info
        if state.offer is not None and not state.contact and now - state.offer < 380:
            act = dict(act="activate")
        elif (
            state.closed
            and cue is not None
            and not state.read
            and (rows or intervention == "fixed")
        ):
            act = dict(act="read", wait=wait_for(forecast, now, cue))
        elif (
            state.closed
            and state.after_value
            and intervention != "no_value"
            and target
            and body is not None
        ):
            if not state.prepared and sector(body) != target["start"]:
                tie = ("u0", "u1")[self.seed % 2]
                bit = 1 - state.value if intervention == "other_value" else state.value
                m = preparation(state.motors, target, bit, sector(body), tie)
                act = dict(act="prepare", motor=m, dose=90)
            elif (
                state.prepared
                and not state.released
                and now - state.last_motor >= MOTOR_HORIZON
                and sector(body) == target["start"]
            ):
                act = dict(act="release", motor=target["motor"], dose=target["dose"])
        elif (
            not state.closed
            and state.after_value
            and now - state.last_motor >= MOTOR_HORIZON + 50
            and body is not None
        ):
            # Finite exploratory movements. Ties depend only on the common personal
            # seed and previously completed bodily probes.
            m = ("u0", "u1")[random.Random(self.seed + len(state.motors)).randrange(2)]
            act = dict(act="explore", motor=m, dose=90)
        return act, info

    def step(self, sample):
        start_cpu, start = process_time_ns(), perf_counter_ns()
        self.feed(sample)
        update_cpu, updated = process_time_ns() - start_cpu, perf_counter_ns()
        action, info = self.decision()
        ended = perf_counter_ns()
        cpu = process_time_ns() - start_cpu
        size = self.bank_bytes
        if self.schema:
            size += len(json.dumps(vars(self.schema), separators=(",", ":")).encode())
        self.peak = max(self.peak, size)
        return (
            action,
            info,
            dict(
                update_cpu_ns=update_cpu,
                cpu_ns=cpu,
                update_elapsed_ns=updated - start,
                elapsed_ns=ended - start,
                register_reads=len(info["direct"]),
                updater_reads=int(self.schema is not None),
                peak_retained_bytes=self.peak,
            ),
        )
