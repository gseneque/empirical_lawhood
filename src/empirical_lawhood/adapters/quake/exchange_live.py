# SPDX-License-Identifier: MPL-2.0
"""An explicit pair of ordinary histories and their checkpointed live exchanges."""

from collections import deque
from hashlib import sha256
import random
import time
from .practice_custody import atomic, read, digest, packed
from .present_live import plain
from .inquiry_live import Session
from .inquiry_readout import verify
from empirical_lawhood.methods.present_igus import DEPTH_COST, projected
from empirical_lawhood.methods import exchange_igus as method


def seal(value):
    return sha256(packed(value)).hexdigest()


def bank_view(player):
    s = player.window.scene
    if not s:
        return None
    return {k: s[k] for k in ("seq", "ct", "sv", "ns", "level", "entity", "packet")}


def fresh(s):
    if s and s["level"] in (0, 1) and 0 <= time.monotonic_ns() - s["ns"] <= 100_000_000:
        return s["level"]
    return None


def history(root, tag):
    return read(verify(root, tag) / "recorded.json")


def sender(session, person, letter, channel, donor, decision):
    p = session.players[person]
    target = session.players["B" if person == "A" else "A"]
    if channel == "donor" and donor is None:
        session.event("donor_missing", role=person)
        return None
    wire = donor["letter"] if donor else letter
    if channel in ("donor", "sham"):
        values = [
            p.body[0],
            p.userid,
            p.body[-1],
            p.seq + 1,
            target.userid,
            target.body[-1],
            letter,
            wire,
        ]
        plain(session.dir / ("route-" + person), " ".join(map(str, values)) + "\n")
    return p.send(
        "report" if person == "A" else "reply",
        op=letter,
        detail=dict(channel=channel, donor=donor, wire=wire, decision=decision),
    )


class Slot:
    def __init__(self, session, slot, people, donor):
        self.s = session
        self.cfg = slot
        self.a, self.b = session.players.values()
        self.people = people
        self.donor = donor
        self.phase = slot["phase"]
        self.training = self.phase in ("motor", "calibration", "consequence")
        self.channel = slot["channel"]
        self.clock = self.phase == "clock"
        self.tie = method.index(
            people["A"]["seed"], "exchange", slot["repeat"], slot["phase"]
        )
        self.inbox = {"A": None, "B": None}
        self.echo = {"A": None, "B": None}
        self.bank = {k: deque(maxlen=4) for k in "AB"}
        self.received = []
        self.role_depth = {k: method.depth(v) for k, v in people.items()}
        if self.clock:
            self.role_depth["B"] = (0, 1, 2, 4)[slot["repeat"] % 4]
        for role, p in session.players.items():
            p.on_mark = lambda m, ns, r=role: self.receive(r, m, ns)
            p.reset_question()
            p.window.reset()

    def receive(self, role, m, ns):
        for mark in m.get("public_marks", []):
            sender = mark["sender"]
            if sender not in ("EL-A", "EL-B"):
                continue
            raw = bytes.fromhex(m["packet_hex"])
            off = mark["offset"]
            literal = (sender + ": ").encode()
            letter = raw[off : off + 1].decode()
            if (
                letter not in ("q", "x")
                or raw[off - len(literal) : off] != literal
                or raw[off + 1 : off + 3] != b"\n\0"
            ):
                raise ValueError("unbound native print")
            own = bank_view(self.s.players[role])
            copy = role == sender[-1]
            # Mask before any personal bank, cached choice or projection.
            visible = (
                None
                if self.channel == "masked" and role == "A" and not copy
                else letter
            )
            row = dict(
                receiver=role,
                sender=sender[-1],
                seq=m["sequence"],
                offset=off,
                ct=m["client_time"],
                ns=ns,
                letter=visible,
                own=own,
                level=fresh(own),
                echo=copy,
            )
            self.s.event("packet", packet=row)
            self.received.append(row)
            (self.echo if copy else self.inbox)[role] = row

    def tick(self, n):
        for role, p in self.s.players.items():
            scene = bank_view(p)
            packet = self.inbox[role]
            row = dict(
                seq=scene["seq"] if scene else None,
                level=fresh(scene),
                raised=p.window.raised(),
                letter=packet["letter"] if packet else None,
                mark=packet["seq"] if packet else None,
                mark_age=(time.monotonic_ns() - packet["ns"]) / 1e9 if packet else None,
                tick=n,
            )
            self.bank[role].append(row)
            self.s.event("bank", role=role, row=row, depth=self.role_depth[role])
            if self.training:
                self.people[role]["turns"] += 1

    def view(self, role):
        return projected(list(self.bank[role]), self.role_depth[role])

    def wait(self, offset):
        self.s.wait(self.start + offset)

    def charge(self, role, transit=0):
        cost = 0.036 * DEPTH_COST[self.role_depth[role]]
        self.s.event("cost", role=role, seconds=cost, transit=transit)
        self.s.wait(time.monotonic() + cost + transit)

    def run(self):
        cfg = self.cfg
        s = self.s
        a, b = self.a, self.b
        am, bm = self.people["A"], self.people["B"]
        prior = seal(self.people)
        s.event("restore", prior=prior, depth=self.role_depth, phase=self.phase)
        plain(
            s.dir / "slot21",
            " ".join(
                map(
                    str,
                    (
                        s.slot,
                        cfg["a"],
                        cfg["b"],
                        cfg["z"],
                        int(self.channel == "reversed"),
                        cfg.get("cut", 0),
                    ),
                )
            )
            + "\n",
        )
        self.start = time.monotonic() + 2
        self.wait(-1.75)
        b.explore()
        self.wait(-1.10)
        b.explore()
        self.wait(-0.3)
        resting = b.window.state["position"][2]
        if any(abs(p.window.state["position"][2] - 24) > 1 for p in (a, b)):
            raise RuntimeError("platform reset failed")
        s.event("neutral", a=bank_view(a), b=bank_view(b), rest=resting)
        for n in range(1, 27):
            self.wait(0.32 * n)
            self.tick(n)
            if n == 1:
                view = self.view("A")
                sign = view["level"]
                report = method.encode(am, sign, self.tie)
                s.event(
                    "report_choice",
                    view=view,
                    source=bank_view(a),
                    letter=report,
                    tie=self.tie,
                )
                self.charge("A", 0.680)
                dispatch = sender(s, "A", report, self.channel, self.donor, view)
            elif n == 5:
                view = self.view("B")
                received = self.inbox["B"]
                local = view["level"]
                leg = view["letter"]
                if self.channel == "late":
                    leg = None
                decision = method.decode(
                    bm, local, leg, self.tie, explore=self.phase == "consequence"
                )
                proc = decision["procedure"]
                if self.channel in ("fast", "late"):
                    proc = int(self.channel == "late")
                    decision["consulted"] = None
                if self.phase in ("motor", "calibration"):
                    proc = 0
                if self.clock:
                    proc = 1 - cfg["repeat"] % 2
                s.event(
                    "comparison",
                    view=view,
                    receipt=received,
                    decision=decision,
                    procedure=proc,
                    depth=self.role_depth["B"],
                    frontier=b.window.state["sequence"],
                )
                if self.training:
                    method.update_depth(bm, list(self.bank["B"]))
                self.charge("B", 0.030)
                sender(s, "B", decision["reply"], "intact", None, decision)
            elif n == 8:
                letter = self.view("A")["letter"]
                chosen = method.power(am, letter, self.tie, self.phase == "consequence")
                slot = chosen
                if self.channel in ("fast", "late"):
                    slot = int(self.channel == "late")
                if self.clock or self.phase in ("motor", "calibration"):
                    slot = proc
                s.event(
                    "power_choice",
                    view=self.view("A"),
                    letter=letter,
                    slot_choice=slot,
                    pooled=method.power(am, None, self.tie),
                    tie=self.tie,
                    receipt=self.inbox["A"],
                )
                self.charge("A")
                if not slot:
                    power = a.send("power", impulse=182, detail=dict(late=False))
            elif n == 11 and proc:
                self.charge("B")
                b.send("check", impulse=180)
            elif n == 12:
                check = bank_view(b) if proc else None
                checked = fresh(check)
                s.event("checked", scene=check, level=checked)
            elif n == 14 and slot:
                self.charge("A")
                power = a.send("power", impulse=182, detail=dict(late=True))
            if (n == 10 and not proc) or (n == 16 and proc):
                reading = checked if proc and checked is not None else local
                if self.channel == "fast":
                    reading = decision["expected"]
                choice = method.route(bm, reading, self.tie)
                if self.phase == "motor":
                    choice = cfg["explore"]
                if self.clock:
                    choice = int(reading or 0)
                s.event(
                    "route_choice",
                    level=reading,
                    choice=choice,
                    checked=bool(proc),
                    fallback=bool(proc and checked is None),
                    tie=self.tie,
                )
                self.charge("B")
                route = b.send("route", impulse=183 + choice)
            if n >= 11 and n in ((17, 18, 19) if proc else (11, 12, 13)):
                b.release()
            if n >= 12 and n == (18 if proc else 12):
                height = b.window.state
                lifted = height["position"][2] >= resting + 8
                s.event(
                    "height",
                    z=height["position"][2],
                    seq=height["sequence"],
                    lift=lifted,
                )
            if n == 22:
                feedback = fresh(bank_view(a))
                s.event("delayed", scene=bank_view(a), feedback=feedback)

            if hasattr(self,"instrument"):
                self.instrument.tick(self,n,resting)

        def confirmed(p, row):
            if not row:
                return False
            receipt = p.terminal.get(row["seq"], {})
            return receipt.get("server_received_impulse") == row["request"]["impulse"]

        contact = confirmed(b, route)
        charged = confirmed(a, power)
        if self.training:
            if self.phase == "calibration":
                if self.echo["A"] and self.echo["A"]["letter"] == report:
                    method.update_code(am, sign, report)
                if received:
                    method.update_code(bm, received["level"], received["letter"])
            if contact and reading is not None:
                bm["motor"].append([reading, choice, int(lifted)])
            if self.phase == "consequence":
                if contact:
                    bm["procedure"].append([decision["consulted"], proc, int(lifted)])
                if charged and feedback is not None:
                    am["power"].append([letter, slot, feedback])
                if (
                    self.echo["B"]
                    and self.echo["B"]["letter"] == decision["reply"]
                    and decision["consulted"] is not None
                ):
                    bm["reply"][decision["reply"]][decision["consulted"]] += 1
        elif seal(self.people) != prior:
            raise ValueError("frozen state changed")
        s.event(
            "close",
            contact=contact,
            charged=charged,
            after=seal(self.people),
            prior=prior,
        )
        return dict(
            slot=s.slot,
            source=report,
            seq=dispatch["seq"] if dispatch else None,
            feedback=feedback,
            receipt=received,
            echo=self.echo["A"],
            reply=decision["reply"],
            prints=len(self.received),
            history=prior,
        )


def donors(root, spec, parent=None):
    parent = parent or root
    # Consume verified, distinct ordinary forward transmissions only.
    allocation = read(root / "allocation.json")
    plan = {}
    for h in (0, 1):
        tag = f"h{h}ver"
        old = history(parent, tag)
        from .exchange_readout import verified_prints

        proofs = verified_prints(verify(parent, tag))
        pools = {k: [] for k in "qx"}
        for row in old["slots"]:
            k = row["source"]
            if (
                row["echo"]
                and row["receipt"]
                and row["receipt"]["letter"] == k
                and row["echo"]["letter"] == k
                and row["prints"] == 4
                and proofs.get(("A", row["seq"])) == k
            ):
                pools[k].append(
                    dict(
                        tag=tag,
                        slot=row["slot"],
                        seq=row["seq"],
                        letter=k,
                        seal=digest(parent / "originals" / tag / "manifest.json"),
                    )
                )
        rng = random.Random(f"donors/{spec['tie']}/{h}")
        for pool in pools.values():
            rng.shuffle(pool)
        order = {}
        for job in allocation["jobs"]:
            for i, slot in enumerate(job["slots"], 1):
                if (
                    slot["phase"] != "held"
                    or slot["channel"] != "donor"
                    or slot["i"] != h
                ):
                    continue
                key = slot["j"], slot["a"], slot["b"]
                if key not in order:
                    order[key] = list("qx")
                    rng.shuffle(order[key])
                letter = order[key].pop()
                plan[f"{job['tag']}/{i}"] = (
                    pools[letter].pop() if pools[letter] else None
                )
    return plan


def record(d, socket_dir, spec, cfg):
    root = d.parents[1]
    tag = spec["tag"]
    frozen = {}
    if tag.startswith("held"):
        from pathlib import Path
        from .exchange_controls import inherited, restore

        q = cfg.get("qualification", {})
        parent = Path(q.get("parent", root))
        if "seals" in q and inherited(parent) != q["seals"]:
            raise ValueError("inherited state drift")
        for h in (0, 1):
            frozen[h] = history(parent, f"h{h}con")["people"]
        path = root / "donors.json"
        if not path.exists():
            atomic(path, donors(root, spec, parent))
        plan = read(path)
    elif tag.endswith("ver"):
        people = history(root, tag[:2] + "con")["people"]
    elif tag.endswith("con"):
        people = history(root, tag[:2] + "learn")["people"]
    else:
        people = {k: method.personal(spec["tie"], k) for k in "AB"}
    session = Session(d, socket_dir, tag, "AB", spec["tie"], cfg["floor"])
    answers = []
    try:
        session.start()
        for i, slot in enumerate(spec["slots"], 1):
            session.slot = i
            donor = None
            if tag.startswith("held"):
                people = restore(frozen, slot)
                session.event(
                    "handling",
                    access=slot.get("dictionary", "original"),
                    state=seal(people),
                )
                donor = plan.get(f"{tag}/{i}")
            answers.append(Slot(session, slot, people, donor).run())
        if tag.endswith("con"):
            people["B"]["depth"] = method.best_depth(people["B"])
        return dict(people=people, slots=answers)
    finally:
        session.close()
