# SPDX-License-Identifier: MPL-2.0
"""E16 native observation, one-receiver routing and opportunity-based succession."""

from collections import Counter
from copy import copy, deepcopy
import hashlib
import random
import time

from .practice_custody import atomic, packed
from .practice_live import Experiment, Station
from .practice_port import request
from .practice_world import convention, measured_report
from .succession_custody import Journal, Roller, restore, state_ref
from .succession_design import (
    ancestry,
    display,
    opposite,
    preference,
    replay,
    request_key,
    seed,
)
from .succession_port import ScopedWindow, calibration, translate_memory
from empirical_lawhood.methods.practice_igus import LETTERS, PracticeIGUS


def shadow_view(obs, seq):
    return (
        {**obs, "letter": opposite(obs["letter"])}
        if seq is not None
        and obs.get("print_seq") == seq
        and obs.get("letter") in LETTERS
        else obs
    )


def state_hash(actor, obs):
    return hashlib.sha256(packed([vars(actor), obs])).hexdigest()


class Participant(Station):
    def __init__(self, exp, role, person, memory):
        super().__init__(exp, role, person, memory)
        self.window = ScopedWindow(role, f"{exp.tag}/{person}/{self.token}")
        self.shadow = (
            deepcopy(self.actor)
            if person == "C" and exp.entry["kind"] == "parent"
            else None
        )
        self.index_seq = None
        self.read_after = 0
        self.index_strict = False
        self.prefix_covered = True
        self.first = {}
        self.scheduled = 0
        self.accepted = 0
        self.missing = Counter()

    def poll(self):
        if time.monotonic() >= self.read_after:
            super().poll()

    def public_packet(self, m, ns):
        for mark in m.get("public_marks", ()):
            raw = bytes.fromhex(m["packet_hex"])
            offset = mark["offset"]
            if 0 <= offset < len(raw) and chr(raw[offset]) in LETTERS:
                self.exp.received(self, m, ns, mark, chr(raw[offset]))

    def scope_change(self, scope):
        if self.exp.entry.get("map") != "dm6":
            raise ConnectionError(f"unassigned embodiment {self.person}")
        if self.pending:
            self.exp.log(
                "censored",
                person=self.person,
                choice=self.pending["id"],
                reason="stock-body-ended",
            )
        self.pending = None
        self.actor = PracticeIGUS(self.actor.seed, self.actor.memory())
        self.window = ScopedWindow(self.role, f"{self.token}/{scope}")
        self.exp.log("stock-body", person=self.person, scope=scope)

    def close_contact(self):
        if not self.pending or not self.window.state:
            return
        d = self.pending
        obs = self.window.view(f"{self.token}.{self.seq + 1}")
        receipt = self.terminal.pop(self.seq, {})
        ms = receipt.get("server_applied_ms", 0)
        exposure = {
            "ok": bool(
                receipt.get("ordinary_command_dispatched")
                if d["act"] in LETTERS
                else ms > 0
            ),
            "ms": ms,
        }
        result = self.actor.finish(obs, exposure)
        if result:
            result = {
                **result,
                "applied": receipt.get("first_integration_server_time"),
                "end_server": self.window.state["server_time"],
            }
            self.exp.outcomes[d["id"]] = result
            self.healthy += int(result["ok"])
        self.exp.log(
            "outcome",
            person=self.person,
            role=self.role,
            choice=d["id"],
            obs=obs,
            receipt=receipt,
            result=result,
        )
        if self.shadow:
            twin = self.shadow.finish(shadow_view(obs, self.index_seq), exposure)
            if self.index_seq is not None and not (
                receipt and exposure["ok"] and obs["covered"]
            ):
                self.prefix_covered = False
            if (
                self.index_strict
                and self.prefix_covered
                and result
                and result["ok"]
                and twin
                and twin["ok"]
            ):
                real_test = next(
                    (r for r in self.actor.repairs if r["test"] == d["id"]), None
                )
                alt_test = next(
                    (r for r in self.shadow.repairs if r["test"] == d["id"]), None
                )
                if real_test != alt_test and "retained" not in self.first:
                    self.first["retained"] = d["id"]
                    self.exp.capture_split(self, real_test, alt_test, obs, receipt)
        self.pending = None

    def offer(self):
        self.scheduled += 1
        now = time.monotonic()
        if (
            not self.body
            or self.age + now - self.ready_at > 0.20
            or self.window.state["health"] <= 0
            or not self.window.first
        ):
            self.missing["unavailable"] += 1
            return False
        self.close_contact()
        now = time.monotonic()
        if self.age + now - self.ready_at > 0.20:
            self.missing["stale-after-closure"] += 1
            return False
        m = self.window.state
        obs = self.window.view(f"{self.token}.{self.seq + 1}")
        self.actor.tie_coordinates = self.window.ties
        if self.shadow:
            self.shadow.tie_coordinates = self.window.ties
        pre = copy(self.actor)
        d = self.actor.choose(obs)
        if self.exp.cfg.get("fixture"):
            act = self.exp.fixture_action(self)
            d.update(act=act, mode="commissioning", question=None)
            self.actor.last = deepcopy(d)
        self.seq += 1
        self.accepted += 1
        self.pending = d
        dose = request_key(d)[1]
        if self.exp.cfg.get("fixture") and d["act"] not in LETTERS:
            dose = (130, 143, 144, 160)[self.seq % 4]
        req = request(d["act"], m, self.seq, dose)
        if self.shadow:
            alt = self.shadow.choose(shadow_view(obs, self.index_seq))
            if self.exp.cfg.get("fixture"):
                alt.update(act=d["act"], mode=d["mode"], question=None)
                self.shadow.last = deepcopy(alt)
            for k in ("mode", "question", "rivals"):
                if d.get(k) != alt.get(k) and k not in self.first:
                    self.first[k] = d["id"]
                    self.exp.log(
                        "first-difference",
                        field=k,
                        choice=d["id"],
                        actual=d.get(k),
                        alternative=alt.get(k),
                    )
            alt_request = request(
                alt["act"],
                m,
                self.seq,
                dose if self.exp.cfg.get("fixture") else request_key(alt)[1],
            )
            if alt_request != req:
                self.exp.log(
                    "first-different-request",
                    choice=d["id"],
                    actual=req,
                    alternative=alt_request,
                    differences=self.first,
                    index=self.index_seq,
                )
                self.shadow = None
        self.exp.before(self, pre, obs, d)
        deleted = None
        if d.get("repair"):
            deleted = request_key(replay(pre, obs, repair=d["repair"]))
        specific = {}
        if self.person in ("E", "F", "U", "V", "C") and (
            d["act"] != d["without_objects"] or d.get("repair")
        ):
            for k in obs["objects"]:
                a = copy(pre)._choose(
                    {
                        **obs,
                        "objects": {
                            key: v for key, v in obs["objects"].items() if key != k
                        },
                    }
                )
                if request_key(a) != request_key(d):
                    specific[k] = request_key(a)
        self.exp.log(
            "choice",
            role=self.role,
            person=self.person,
            n=self.seq,
            decision=d,
            obs=obs,
            request=req,
            without_specific_test=deleted,
            specific_coordinates=specific,
            server=m["server_time"],
            state_seq=m["sequence"],
            frontier_age=self.age + time.monotonic() - self.ready_at,
            commit_ns=time.monotonic_ns(),
        )
        packet = packed({"type": "request", "schema": "el.quake.client.v1", **req})
        if self.sock.send(packet) != len(packet):
            raise OSError("incomplete native request")
        self.exp.log("wire", id=d["id"], sent_ns=time.monotonic_ns())
        self.window.reset()
        return True


class Succession(Experiment):
    station_type = Participant
    backup_type = Roller
    journal_type = Journal

    def __init__(self, cfg, entry, d, cold, registry):
        super().__init__(cfg, entry, d, cold, [])
        self.registry = registry
        self.root = entry["root"]
        self.kind = entry["kind"]
        self.routes = {}
        self.inbox = []
        self.assign = None
        self.founder = set()
        self.since = 0
        self.panelno = 0
        self.public_reverse = False
        self.donor_pool = []
        self.diag = None
        self.fault = None
        self.private = {}
        self.procedure = []
        self.publications = []
        self.last_forecast = None
        self.founder_forecasts = []
        self.seen_uses = set()
        self.first_holdout = None
        self.forecasts = {}
        self.origin_phases = {}
        self.closed_rows = {}
        self.overlap_ids = set()
        self.expired = False
        self.recent_frames = []
        self.hot_peak = 0
        self.last_status = 0

    def log(self, kind, **fields):
        super().log(kind, **fields)
        if kind == "choice":
            d = fields["decision"]
            self.origin_phases[d["id"]] = self.phase
            if fields["person"] == "C" and self.phase in ("screen", "overlap"):
                self.overlap_ids.add(d["id"])
            if (
                self.phase == "founders"
                and d.get("question")
                and d.get("expected") is not None
            ):
                self.founder_forecasts.append(
                    dict(
                        choice=d["id"],
                        person=fields["person"],
                        question=d["question"],
                        operation=d["act"],
                        mark=d["mark"],
                        features=d["objects"],
                        expected=d["expected"],
                        witnesses=d.get("witnesses", []),
                    )
                )
            if d.get("rivals"):
                self.forecasts[d["id"]] = d
        if kind == "outcome" and fields.get("result"):
            self.closed_rows[fields["choice"]] = [
                fields["role"],
                fields["person"],
                fields["result"],
            ]
        if kind == "outcome" and fields.get("result") and self.phase == "founders":
            r = fields["result"]
            if r.get("receiver") is not None or r.get("forecast_pass") is not None:
                self.procedure.append(fields)

    def poll(self, act=False):
        super().poll(False)
        row = self.ticks.row
        if row and (
            not self.recent_frames or self.recent_frames[-1]["frame"] != row["frame"]
        ):
            self.recent_frames = [
                r for r in self.recent_frames if r["time"] >= row["time"] - 0.6
            ] + [row]
        if hasattr(self, "role_root") and time.monotonic() - self.last_status > 2:
            from fcntl import flock, LOCK_EX, LOCK_NB

            self.last_status = time.monotonic()
            sizes = []
            for p in self.dir.iterdir():
                try:
                    if p.is_file():
                        sizes.append(p.stat().st_size)
                except FileNotFoundError:
                    continue  # The roller verified the chunk and released staging.
            self.hot_peak = max(self.hot_peak, sum(sizes))
            for role in ("server", "client"):
                with (self.role_root / (role + ".lock")).open("a") as handle:
                    try:
                        flock(handle, LOCK_EX | LOCK_NB)
                    except BlockingIOError:
                        continue
                    raise InterruptedError(f"{role} role disappeared")
        if (self.dir.parents[1] / "abort.json").exists():
            raise InterruptedError("native role interrupted")

    def exchange(self, who):
        super().exchange(who)
        for role, s in self.stations.items():
            if role not in who and s.shadow:
                s.shadow.waiting = s.shadow.recent_mark = None

    def presentation(self, *args):
        pass  # E16 reads both peers and echoes from the actual packet byte below.

    def received(self, s, m, ns, mark, letter):
        if not self.routes or not self.dir.joinpath("prints.tsv").exists():
            return
        rows = self.native_prints()
        candidates = []
        for r in rows:
            if (
                r["dst"] != s.userid
                or not s.body
                or r["world"] != s.body[0]
                or r["dbody"] != s.body[2]
                or r["out"] != letter
            ):
                continue
            if not 0 <= ns - r["clock"] <= 1_250_000_000:
                continue
            route = self.routes.get((r["world"], r["src"], r["sbody"], r["request"]))
            if (
                route
                and route["sender"] == mark["sender"]
                and (s.token, r["clock"]) not in self.seen_uses
            ):
                candidates.append((r, route))
        audit = dict(
            person=s.person,
            token=s.token,
            body=s.body,
            packet=m["sequence"],
            offset=mark["offset"],
            letter=letter,
            sender=mark["sender"],
            read_ns=ns,
            packet_sha256=hashlib.sha256(bytes.fromhex(m["packet_hex"])).hexdigest(),
        )
        if len(candidates) != 1:
            self.log("unjoined-print", **audit, candidates=len(candidates))
            return
        r, route = candidates[0]
        self.seen_uses.add((s.token, r["clock"]))
        audit.update(
            native=r,
            choice=route["choice"],
            lag_ns=ns - r["clock"],
            strict=ns - r["clock"] <= 250_000_000,
        )
        self.log("received-print", **audit)
        if r["echo"]:
            route["echo"] = audit
            return
        route.update(
            received=True,
            print_seq=m["sequence"],
            receipt_ns=ns,
            peer=s.token,
            strict=audit["strict"],
        )
        if route.get("index") and r["routed"] and r["out"] == route["presented"]:
            s.index_seq = m["sequence"]
            s.index_strict = audit["strict"]
            self.log("indexed-receipt", **audit)
        if self.phase == "baseline" and s.role == "A" and route.get("measured"):
            self.donor_pool.append(
                dict(
                    letter=letter,
                    period=route["period"],
                    choice=route["choice"],
                    age=route["age"],
                    seq=m["sequence"],
                )
            )

    def native_prints(self):
        if not hasattr(self, "printfile"):
            self.printfile = (self.dir / "prints.tsv").open()
            self.recent = []
        while True:
            pos = self.printfile.tell()
            line = self.printfile.readline()
            if not line.endswith("\n"):
                self.printfile.seek(pos)
                break
            w, src, sb, n, dst, db, orig, out, echo, matched, t, clock = line.split()
            self.recent.append(
                dict(
                    world=w,
                    src=int(src),
                    sbody=int(sb),
                    request=int(n),
                    dst=int(dst),
                    dbody=int(db),
                    original=orig,
                    out=out,
                    echo=int(echo),
                    routed=int(matched),
                    server=float(t),
                    clock=int(clock),
                )
            )
        self.recent = self.recent[-32:]
        return self.recent

    def fixture_action(self, s):
        local = s.seq - self.block_start[s.role]
        if self.phase.startswith("pin"):
            return ("u2", "u3", "u2", "u3")[local % 4]
        if self.phase in ("open", "connected"):
            return (
                ("u6", "u6", "u6", "u0", "u1", "u0")
                if s.role == "A"
                else ("u0", "u1", "x", "q", "u0", "q")
            )[local % 6]
        return (
            ("u0", "u1", "u2", "x", "u3", "q")
            if s.role == "A"
            else ("x", "q", "u0", "u1", "u2", "u3")
        )[local % 6]

    def before(self, s, pre, obs, d):
        if (
            s.person == "C"
            and self.phase == "successors"
            and not self.expired
            and self.overlap_ids
            and not any(r["id"] in self.overlap_ids for r in pre.rows)
        ):
            self.expired = True
            self.log(
                "overlap-rows-expired",
                choice=d["id"],
                retained=[x["test"] for x in pre.repairs],
            )
        if d.get("question") and d.get("prediction"):
            self.last_forecast = dict(
                choice=d["id"],
                question=d["question"],
                prediction=d["prediction"],
                person=s.person,
                phase=self.phase,
            )
        if s.role == "A" and d["act"] in ("u0", "u1") and d["act"] != d["without_mark"]:
            for route in reversed(self.routes.values()):
                if (
                    route.get("peer") == s.token
                    and route.get("print_seq") == d["mark_origin"]
                ):
                    route["used_by"] = d["id"]
                    break
        if (
            d.get("repair")
            and d["act"] in LETTERS + ("u2", "u3")
            and request_key(replay(pre, obs, repair=d["repair"])) != request_key(d)
        ):
            self.publications.append(
                dict(
                    choice=d["id"],
                    test=d["repair"],
                    act=d["act"],
                    role=s.role,
                    phase=self.phase,
                )
            )
        if d["act"] not in LETTERS:
            return
        literal = d["act"]
        route = dict(
            original=literal,
            presented=literal,
            choice=d["id"],
            sender="EL-" + s.role,
            index=False,
            period=[self.ticks.row["panel"], self.ticks.row["seed"]],
            age=None,
            arm="live",
            learned=False,
            measured=None,
        )
        peer = self.stations["A" if s.role == "B" else "B"]
        if s.role == "B":
            native_d = dict(d)
            received = self.outcomes.get(d.get("probe_origin"))
            if received and received.get("motion"):
                inv = {v: k for k, v in s.window.keys.items()}
                mot = received["motion"]
                native_r = {**received, "motion": [inv.get(mot[0]), *mot[1:]]}
                route["measured"] = measured_report(
                    native_d, {received["id"]: native_r}, self.ticks.events
                )
            route["learned"] = bool(
                d.get("witnesses")
                and literal != d["without_probe"]
                and literal != d["without_binding"]
            )
            if route["measured"]:
                route["age"] = min(
                    3,
                    int(
                        (s.window.state["server_time"] - route["measured"]["time"])
                        / 0.92
                    ),
                )
            if self.phase == "screen" and self.assign is None:
                cand = ancestry(pre, obs, d, self.founder, self.outcomes)
                if cand:
                    age = peer.accepted - self.since
                    cand.update(choice=d["id"], pre_hash=state_hash(pre, obs))
                    self.log("screen-candidate", candidate=cand, age=age)
                    allocation = self.registry.enroll(
                        self.root, self.entry["cohort"], cand, age, self.entry["side"]
                    )
                    if allocation:
                        route["presented"] = (
                            literal if allocation == "intact" else opposite(literal)
                        )
                        route["index"] = True
                        self.assign = dict(
                            arm=allocation,
                            intended=literal,
                            alternative=opposite(literal),
                            choice=d["id"],
                            age=age,
                            candidate=cand,
                            after_c=peer.accepted,
                            turn=s.seq,
                        )
                        atomic(self.dir / "assignment.json", self.assign)
                        self.log("assignment", **self.assign)
            if self.public_reverse:
                route["presented"] = opposite(literal)
            if self.phase == "pulse" and self.diag and not self.diag.get("report"):
                self.diag["report"] = d["id"]
                if self.diag["info"] == "donor":
                    available = [
                        r
                        for r in self.donor_pool
                        if r["period"] != route["period"]
                        and route["age"] is not None
                        and r["age"] == route["age"]
                    ]
                    donor = self.yoke_rng.choice(available) if available else None
                    if donor:
                        self.donor_pool.remove(donor)
                        route["presented"] = donor["letter"]
                    route["donor"] = donor
                    self.diag["available"] = bool(donor)
            if self.phase in ("route-fixture", "late-route"):
                if self.phase == "late-route":
                    peer.read_after = time.monotonic() + 0.44
                route["presented"] = opposite(literal) if s.seq % 2 else literal
                route["index"] = True
            spec = f"{s.body[0]} {s.userid} {s.body[2]} {s.seq} {peer.userid} {peer.body[2]} {literal} {route['presented']}\n"
            tmp = self.dir / "route.next"
            tmp.write_text(spec)
            tmp.replace(self.dir / "route")
        self.routes[(s.body[0], s.userid, s.body[2], s.seq)] = route
        self.log(
            "dispatch-intent",
            role=s.role,
            person=s.person,
            n=s.seq,
            body=s.body,
            userid=s.userid,
            peer=peer.token,
            route=route,
        )

    def panel(self, mode, setting):
        self.panelno += 1
        p = self.dir / "panel.next"
        p.write_text(f"{self.panelno} {mode} {setting}\n")
        p.replace(self.dir / "panel")
        self.wait(lambda: self.ticks.row["panel"] == self.panelno, 5)

    def block(self, name, n, stations="A", until=None, preflight=None):
        self.phase = name
        h = {r: (s.accepted, s.scheduled, s.healthy) for r, s in self.stations.items()}
        self.block_start = {r: s.seq for r, s in self.stations.items()}
        starting = not self.ticks.row["run"]
        if starting:
            self.control(True)
        self.log("start", budget=n, stations=stations, initial=h, native=self.ticks.row)
        if starting:
            for s in self.stations.values():
                s.window.reset()
        next_slot = time.monotonic() + self.interval
        while True:
            self.poll()
            if time.monotonic() < next_slot:
                continue
            next_slot = time.monotonic() + self.interval
            if preflight:
                for s in self.stations.values():
                    s.close_contact()
                if preflight():
                    enough = exhausted = False
                    break
            for s in self.stations.values():
                s.offer()
            enough = min(self.stations[r].accepted - h[r][0] for r in stations) >= n
            exhausted = (
                min(self.stations[r].scheduled - h[r][1] for r in stations) >= 4 * n
            )
            if enough or exhausted or until and until():
                break
        stop = "opportunities" if enough else "unavailable" if exhausted else "trigger"
        record = dict(
            stage=name,
            stop=stop,
            offered={r: s.scheduled - h[r][1] for r, s in self.stations.items()},
            eligible={r: s.accepted - h[r][0] for r, s in self.stations.items()},
            covered={r: s.healthy - h[r][2] for r, s in self.stations.items()},
        )
        for role, s in self.stations.items():
            self.log(
                "typed-scene",
                role=role,
                person=s.person,
                handles=s.window.keys,
                scope=s.body,
            )
        self.phases.append(record)
        self.log("stage-end", **record)
        print(self.tag, name, stop, record["eligible"], flush=True)

    def settle(self):
        if any(s.pending for s in self.stations.values()):
            end = time.monotonic() + self.interval
            self.wait(lambda: time.monotonic() >= end, 4)
            for s in self.stations.values():
                s.close_contact()
        self.control(False)
        self.wait(
            lambda: (
                not self.ticks.row["latched"]
                and abs(self.ticks.row["plate"]) < 0.001
                and self.ticks.row["needle"] == 112
            ),
            15,
        )
        needle = self.ticks.row["needle_id"]
        if needle and (
            needle in self.stations["A"].seen_scene
            or needle not in self.stations["B"].seen_scene
        ):
            raise ValueError("private ordinary-scene boundary failed")
        return self.ticks.snapshot()

    def checkpoint(self, name):
        apparatus = self.settle()
        state = dict(
            initial=apparatus,
            people={
                r: dict(
                    memory=s.actor.memory(), book=s.window.scene_book(), person=s.person
                )
                for r, s in self.stations.items()
            },
            strokes=self.strokes(),
            writers=self.writers(),
            publications=list(self.publications),
        )
        self.private[name] = state_ref(self.dir, self.cold, name, state)
        self.log("checkpoint", name=name, reference=self.private[name])
        return state

    def strokes(self):
        return [
            list(map(int, line.split()[5:7]))
            for line in (self.dir / "material.tsv").read_text().splitlines()
            if len(line.split()) == 9
        ][-16:]

    def writers(self):
        writers = [None, None]
        previous = [self.entry["initial"]["pin0"], self.entry["initial"]["pin1"]]
        history = []
        physical = [
            (value.get("applied"), value.get("end_server"), idx, role, person)
            for idx, (role, person, value) in self.closed_rows.items()
            if value["act"] in ("u2", "u3")
            and value.get("ok")
            and value.get("applied") is not None
        ]
        for line in (self.dir / "material.tsv").read_text().splitlines():
            z = line.split()
            j = int(z[3])
            t = float(z[1])
            pair = list(map(int, z[5:7]))
            if pair[j] != previous[j]:
                matches = [
                    (idx, person)
                    for first, last, idx, role, person in physical
                    if "AB".index(role) == j and first - 0.045 <= t <= last
                ]
                choice, person = matches[0] if len(matches) == 1 else (None, None)
                pub = next(
                    (r for r in self.publications if r["choice"] == choice), None
                )
                writers[j] = dict(
                    frame=int(z[0]),
                    station=j,
                    server=t,
                    choice=choice,
                    person=person,
                    correction=pub["test"] if pub else None,
                )
            history.append(list(writers))
            previous = pair
        return history[-16:]

    def capture_split(self, s, real, alt, obs, receipt):
        row = self.ticks.row
        state = dict(
            versions=[s.actor.memory(), s.shadow.memory()],
            book=s.window.scene_book(),
            initial={k: row[k] for k in self.entry["initial"]},
            tests=[real, alt],
            index=s.index_seq,
            obs=obs,
            receipt=receipt,
            frame=row,
        )
        ref = state_ref(self.dir, self.cold, "split", state)
        self.log("closed-common-contact", reference=ref, tests=[real, alt])
        with self.registry.transaction():
            if self.entry["cohort"] == "primary" and self.registry.claim(
                "split", self.root
            ):
                rng = random.Random(seed(self.entry["allocation_seed"], "split"))
                versions = [0, 1, rng.randrange(2)]
                ordering = list(enumerate(versions))
                rng.shuffle(ordering)
                for slot, (i, v) in enumerate(ordering):
                    self.child(
                        f"split{slot}",
                        "split",
                        ref,
                        state["initial"],
                        version=v,
                        duplicate=i == 2,
                    )

    def child(self, tag, kind, ref, initial, **overrides):
        group = {"static": "founder-material", "playback": "founder-material"}.get(
            kind, kind
        )
        spec = {
            **self.entry,
            "kind": kind,
            "tag": self.root + "-" + tag,
            "ref": ref,
            "initial": dict(initial),
            "actor_seed": seed(self.entry["actor_seed"], group),
            "allocation_seed": seed(self.entry["allocation_seed"], group),
            **overrides,
        }
        self.registry.job(spec)

    def restored_pair(self, spec):
        source = restore(spec["ref"])
        blank = {"A": ("C", None), "B": ("D", None)}
        books = {}
        key = spec["kind"]
        if key == "split":
            blank["B"] = (
                "D",
                PracticeIGUS(seed(spec["actor_seed"], "matched-D")).memory(),
            )
            m = source["versions"][spec["version"]]
            blank["A"] = ("C", m)
            books["A"] = source["book"]
        else:
            for role in "AB":
                original = source["people"][role]
                use = role in spec.get("keep", "")
                person = (
                    ("E" if role == "A" else "D")
                    if key in ("static", "playback", "material")
                    else blank[role][0]
                )
                m = original["memory"] if use else None
                # Blank comparators receive the identical tie seed, with no acquired records.
                if not use:
                    matched_seed = original["memory"]["seed"]
                    if (
                        key in ("static", "playback")
                        or key == "material"
                        and role == "A"
                        or key in ("stock", "benchmark")
                        and role == "B"
                    ):
                        matched_seed = seed(spec["actor_seed"], role, "blank tie")
                    m = PracticeIGUS(matched_seed).memory()
                blank[role] = (person, m)
                if use:
                    books[role] = original["book"]
        if key == "exchange" and spec.get("donor"):
            donor = restore(spec["donor"])["people"]["B"]
            blank["B"] = ("M", donor["memory"])
            books["B"] = donor["book"]
        self.exchange(blank)
        for role, book in books.items():
            s = self.stations[role]
            links = (
                {}
                if spec.get("map") == "dm6"
                else calibration(book, s.window.scene_book())
            )
            s.actor = PracticeIGUS(
                s.actor.seed, translate_memory(s.actor.memory(), links)
            )
            self.log(
                "calibration",
                role=role,
                matched=links,
                old=book,
                new=s.window.scene_book(),
                initial=s.actor.memory(),
                imported=blank[role][1],
                incompatible=sorted(set(book) - set(links)),
            )

    def material_jobs(self, name, state, enriched=False):
        ref = self.private[name]
        rng_seed = seed(self.entry["allocation_seed"], name, "display")
        if name == "founder":
            for i in range(2):
                initial = dict(state["initial"])
                if i:
                    initial["pin0"], initial["pin1"] = initial["pin1"], initial["pin0"]
                self.child(f"static{i}", "static", ref, initial, keep="", swapped=i)
        kind = "playback" if name == "founder" else "material"
        initial = {**state["initial"], "pin0": 0, "pin1": 0}
        for keep in ("",) if name == "founder" else ("", "B"):
            for shifted in (False, True):
                tape = display(state["strokes"], random.Random(rng_seed), shifted)
                n = len(state["strokes"])
                draw = random.Random(rng_seed)
                if n:
                    draw.randrange(n)
                shift = draw.randrange(1, n) if n > 1 and shifted else 0
                self.child(
                    f"{name}-{keep or 'blank'}-{int(shifted)}",
                    kind,
                    ref,
                    initial,
                    keep=keep,
                    shifted=shifted,
                    display=tape,
                    display_shift=shift,
                    enriched=enriched,
                    heldout=seed(rng_seed, "heldout") % 2,
                )

    def parent(self, b):
        self.exchange({"A": ("A", None), "B": ("B", None)})
        self.block("founders", b["founders"], "AB")
        state = self.checkpoint("founder")
        self.founder = {r["id"] for r in self.stations["B"].actor.rows}
        atomic(
            self.dir / "founder-catalogue.json",
            {
                "procedures": self.procedure,
                "people": {
                    r: s.actor.memory()["questions"] for r, s in self.stations.items()
                },
                "forecast": self.last_forecast,
                "forecasts": self.founder_forecasts,
            },
        )
        primary = self.entry["cohort"] == "primary"
        material = primary and self.registry.claim("material", self.root)
        if material:
            self.material_jobs("founder", state)
        self.exchange({"A": ("C", None)})
        self.since = self.stations["A"].accepted
        self.block("screen", b["screen"], until=lambda: self.assign is not None)
        if self.assign:
            self.block("overlap", b["overlap"])
        withdrawal = self.checkpoint("withdrawal")
        with self.registry.transaction():
            if primary and self.registry.claim("benchmark", self.root):
                for keep in ("", "A"):
                    self.child(
                        "discovery-" + (keep or "blank"),
                        "benchmark",
                        self.private["withdrawal"],
                        {**withdrawal["initial"], "pin0": 0, "pin1": 0},
                        keep=keep,
                    )
        self.exchange({"B": ("D", None)})
        c = self.stations["A"]
        if c.shadow:
            c.shadow.recent_mark = c.shadow.waiting = None
        self.block("successors", b["successors"])
        state = self.checkpoint("post-primary")
        if not primary:
            return
        code = convention(
            r
            for r in self.routes.values()
            if r["sender"] == "EL-B"
            and self.origin_phases.get(r["choice"]) == "successors"
        )
        if code and not all(
            any(letter == code["code"][i] for letter, _ in code["recipient_uses"][i])
            for i in (0, 1)
        ):
            code = None
        self.log("convention", code=code)
        if code:
            atomic(
                self.dir / "convention.json",
                dict(code=code, ref=self.private["post-primary"]),
            )
        ref = self.private["post-primary"]
        if (
            len(self.registry.rows("select root from draws where panel='source'"))
            < self.cfg["limits"]["source"]
        ):
            self.child("source", "source", ref, state["initial"], keep="AB")
        if self.registry.claim("stock", self.root):
            for keep in ("", "A"):
                self.child(
                    "dm6-" + (keep or "blank"),
                    "stock",
                    ref,
                    state["initial"],
                    keep=keep,
                    map="dm6",
                )
        self.fault = self.registry.draw(
            "challenge",
            self.root,
            [self.assign["arm"] if self.assign else "unassigned"],
            ["physical", "public", "sham"],
            dict(forecast=self.last_forecast),
        )
        self.log("fault", allocation=self.fault, forecast=self.last_forecast)
        self.reverse = self.fault == "physical"
        self.public_reverse = self.fault == "public"
        before = {r["test"] for r in c.actor.repairs}
        self.block("discovery", b["discovery"])
        self.settle()
        tests = [r for r in c.actor.repairs if r["test"] not in before]
        nomination = tests[-1] if tests else None
        atomic(
            self.dir / "nomination.json",
            {
                "test": nomination,
                "model": nomination["models"][nomination["survivor"]]
                if nomination
                else None,
                "forecasts": self.forecasts[nomination["test"]]["rivals"]
                if nomination
                else None,
                "previous": self.last_forecast,
            },
        )
        self.block("holdout", b["holdout"])
        state = self.checkpoint("successor")
        produced = self.verified_publication()
        enriched = (
            not material
            and bool(produced)
            and self.registry.claim("enriched", self.root)
        )
        if material or enriched:
            self.material_jobs("successor", state, enriched)
        self.exchange({"A": ("E", None)})
        self.block("newcomer", b["newcomer"])
        self.settle()
        self.exchange({"B": ("F", None)})
        self.block("second_newcomer", b["second_newcomer"], "B")

    def verified_publication(self):
        for r in self.publications:
            if r["phase"] not in ("discovery", "holdout"):
                continue
            outcome = self.outcomes.get(r["choice"]) or {}
            if not outcome.get("ok"):
                continue
            if r["act"] in LETTERS and any(
                x["choice"] == r["choice"] and x.get("received")
                for x in self.routes.values()
            ):
                return r
            if r["act"] in ("u2", "u3") and outcome.get("applied") is not None:
                events = (self.dir / "material.tsv").read_text().splitlines()
                if any(
                    int(z[3]) == "AB".index(r["role"])
                    and outcome["applied"] - 0.045
                    <= float(z[1])
                    <= outcome["end_server"]
                    for z in (v.split() for v in events)
                ):
                    return r
        return None

    def diagnostic(self, b):
        self.block("baseline", b["baseline"], "AB")
        self.settle()
        atomic(self.dir / "donor-pool.json", self.donor_pool)
        count = 0
        offers = 0
        c = self.stations["A"]
        rng = self.yoke_rng
        while count < 64 and offers < b["diagnostic"]:

            def ready():
                row = self.ticks.row
                history = self.recent_frames
                stationary = (
                    len(history) >= 2
                    and history[-1]["time"] - history[0]["time"] >= 0.49
                    and max(r["az"] for r in history) - min(r["az"] for r in history)
                    < 1
                    and all(r["aground"] for r in history)
                )
                return (
                    stationary
                    and row["aground"]
                    and abs(row["plate"]) < 0.001
                    and not row["latched"]
                    and c.actor.waiting is None
                    and c.window.gate != 1
                    and c.actor.need
                    and c.actor.need["gate"] == 1
                    and c.window.state
                    and time.monotonic() - c.ready_at + c.age <= 0.2
                    and preference(c.actor) is not None
                )

            remaining = b["diagnostic"] - offers
            self.block("source-screen", remaining, "AB", preflight=ready)
            record = self.phases[-1]
            offers += min(record["eligible"].values())
            if record["stop"] != "trigger" or not ready():
                break
            count += 1
            self.log(
                "ready-before-next-native-request",
                frame=self.ticks.row,
                observations={
                    r: s.window.view(s.token) for r, s in self.stations.items()
                },
            )
            prior = preference(c.actor)
            setting = rng.randrange(2)
            self.log(
                "diagnostic-period",
                index=count,
                preferred=prior,
                setting=setting,
                question=c.actor.need,
            )
            if setting != prior and self.registry.claim("source", self.root):
                cell = self.registry.draw(
                    "source",
                    self.root,
                    [],
                    [
                        "current-connected",
                        "current-open",
                        "donor-connected",
                        "donor-open",
                    ],
                    dict(preference=prior, setting=setting, question=c.actor.need),
                )
                info, power = cell.split("-")
                self.diag = dict(
                    info=info,
                    power=power,
                    setting=setting,
                    preference=prior,
                    question=c.actor.need,
                )
                atomic(self.dir / "source-assignment.json", self.diag)
                self.panel(1 if power == "connected" else 2, setting)
                self.block("pulse", b["pulse"], "AB")
                self.block("pulse-followup", 2, "AB")
                break
            self.panel(3, setting)
            if offers >= b["diagnostic"]:
                break
            self.block("congruent", min(b["pulse"], b["diagnostic"] - offers), "AB")
            offers += min(self.phases[-1]["eligible"].values())
            self.settle()

    def run16(self):
        b = self.cfg["budget"]
        try:
            if self.kind == "parent":
                self.parent(b)
            elif self.kind == "fixture":
                self.exchange({"A": ("A", None), "B": ("B", None)})
                for name, mode, rev, n in (
                    ("route-fixture", 0, False, 8),
                    ("late-route", 0, False, 6),
                    ("pin-fixture", 0, False, 4),
                    ("open", 2, False, 6),
                    ("connected", 1, False, 6),
                    ("reverse", 3, True, 6),
                    ("sham", 3, False, 4),
                ):
                    self.settle()
                    self.reverse = rev
                    self.panel(mode, 0)
                    self.block(name, n, "AB")
                self.settle()
                self.exchange({"A": ("C", None)})
                self.block("blank", 3, "AB")
            else:
                self.restored_pair(self.entry)
                if self.kind == "source":
                    self.diagnostic(b)
                elif self.kind in ("static", "playback", "material"):
                    half = b["material"] // 2
                    self.block("material", half, "AB")
                    n = (b["material"] - half) // 2
                    for i, k in enumerate((n, b["material"] - half - n)):
                        self.settle()
                        self.panel(
                            3,
                            self.entry.get("heldout", self.entry["allocation_seed"] % 2)
                            ^ i,
                        )
                        self.block(f"material-setting-{i}", k, "AB")
                else:
                    self.block(
                        self.kind,
                        b["stock"] if self.kind == "stock" else b["memory"],
                        "AB" if self.kind == "stock" else "A",
                    )
            self.settle()
            return dict(
                root=self.root,
                kind=self.kind,
                tag=self.tag,
                assignment=self.assign,
                fault=self.fault,
                phases=self.phases,
                source=self.diag,
                provenance=self.private,
                hot_peak=self.hot_peak,
                publication=self.verified_publication(),
            )
        finally:
            for s in self.stations.values():
                s.close()
            if hasattr(self, "printfile"):
                self.printfile.close()
            self.ticks.file.close()
            self.journal.close()
            self.backup.finish()
