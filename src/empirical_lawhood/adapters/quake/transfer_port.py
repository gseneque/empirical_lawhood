# SPDX-License-Identifier: MPL-2.0
"""Transactional, recipient-private assignments for the map-independent E12 protocol."""

from hashlib import sha256
import json
import secrets

from empirical_lawhood.adapters.quake.gallery_world import draw
from empirical_lawhood.adapters.quake.public_marks import (
    PublicMarkPort,
    connect,
    digest,
    encoded,
)
from empirical_lawhood.methods.transfer_design import LIMITS, MARKS, OPERATIONS
from empirical_lawhood.methods.peer_response_igus import false_start, fresh
from empirical_lawhood.methods.transfer_design import start_bin

STREAMS = ("order", "action", "presentation", "boundaries", "duration", "ties")
ROLES = ("A", "B")


def commitments(keys):
    return {k: sha256(bytes.fromhex(v)).hexdigest() for k, v in keys.items()}


def initialize(path, world, *, reidentification=False, receipt_source=False):
    keys = {name: secrets.token_hex(32) for name in STREAMS}
    db = connect(path)
    try:
        db.executescript("""
            CREATE TABLE transfer_plan(world PRIMARY KEY, keys TEXT NOT NULL);
            CREATE TABLE transfer_state(id INTEGER PRIMARY KEY, row TEXT NOT NULL);
            CREATE TABLE transfer_offers(ordinal INTEGER PRIMARY KEY,role TEXT,issue INTEGER,row TEXT,
                                         UNIQUE(role,issue));
            CREATE TABLE transfer_history(role TEXT,consumer TEXT,supplier TEXT,mark TEXT,issue INTEGER,
                                          kind TEXT, UNIQUE(role,consumer,supplier,mark,issue,kind));
            CREATE TABLE transfer_prints(arm INTEGER PRIMARY KEY, role TEXT, issue INTEGER, native REAL);
            CREATE TABLE transfer_contacts(role TEXT,request TEXT,kind TEXT,clock REAL,row TEXT,terminal TEXT,
                                           PRIMARY KEY(role,request));
            CREATE INDEX transfer_contact_clock ON transfer_contacts(role,clock);
        """)
        state = {
            "stage": "discovery",
            "first": None,
            "contenders": [],
            "role_turns": dict.fromkeys(ROLES, 0),
            "discovery_slots": dict.fromkeys(ROLES, 0),
            "interval": -1,
            "changed": False,
            "length": 0,
            "turns": 0,
            "source_index": 0,
            "slots": 0,
            "probes": 0,
            "last_window": {},
            "prescriptions": {},
            "review": [],
            "ended": None,
        }
        if reidentification:
            state.update(reidentification=True, per_supplier_diagnostics={}, effect_source=None)
        if receipt_source:
            state["receipt_source"] = True
        with db:
            db.execute("INSERT INTO transfer_plan VALUES(?,?)", (world, encoded(keys)))
            put_state(db, state)
    finally:
        db.close()
    return commitments(keys)


def keys_for(db, world, expected):
    row = db.execute("SELECT world,keys FROM transfer_plan").fetchone()
    keys = json.loads(row[1])
    if row[0] != world or commitments(keys) != expected or set(keys) != set(STREAMS):
        raise ValueError("transfer plan differs from the bound commitments")
    return keys


def get_state(db):
    return json.loads(
        db.execute("SELECT row FROM transfer_state WHERE id=1").fetchone()[0]
    )


def put_state(db, state):
    db.execute("INSERT OR REPLACE INTO transfer_state VALUES(1,?)", (encoded(state),))


def diagnostic(keys, stage, role, slot):
    return slot % 2 == draw(keys, "order", f"{stage}/{role}/{slot // 2}", 2)


def review_turns(state):
    if state.get("reidentification"):
        from empirical_lawhood.methods.reidentification_igus import LIMITS as successor_limits
        return successor_limits["reviews"]
    return LIMITS["reviews"]


def discovery_operation(keys, role, slot, supplier=None, index=None):
    if supplier is None:
        return OPERATIONS[draw(keys, "action", f"discovery/{role}/{slot}", 3)]
    deck = list(OPERATIONS)
    for i in (2, 1):
        j = draw(keys, "action", f"reidentification/{role}/{supplier}/{index // 3}/{i}", i + 1)
        deck[i], deck[j] = deck[j], deck[i]
    return deck[index % 3]


def allocation(keys, index, namespace=""):
    # 1/5 quiet, otherwise a fair original mark and independent fair presentation.
    if draw(keys, "action", f"{namespace}quiet/{index}", 5) == 0:
        return "quiet", "quiet"
    return (
        MARKS[draw(keys, "action", f"{namespace}original/{index}", 2)],
        MARKS[draw(keys, "presentation", f"{namespace}shown/{index}", 2)],
    )


def boundary(keys, index):
    return {
        "toggle": index != draw(keys, "boundaries", "sham", 3),
        "length": LIMITS["boundary_lengths"][draw(keys, "duration", str(index), 3)],
    }


def boundary_probe(keys, interval, index):
    ops = [*MARKS, *MARKS]
    for i in (3, 2, 1):
        j = draw(keys, "action", f"boundary/{interval}/{i}", i + 1)
        ops[i], ops[j] = ops[j], ops[i]
    return ops[index]


def advance_stage(s, keys, now):
    if s["stage"] == "first-free" and now >= s["close_after"]:
        earliest = min(n["clock"] for n in s["contenders"])
        same = [n for n in s["contenders"] if n["clock"] == earliest]
        same.sort(key=lambda n: (ROLES.index(n["role"]), n["position"]))
        s["first"] = same[draw(keys, "ties", f"primary/{earliest}", len(same))]
        s["arbitrated_at"] = now
        s["stage"] = (
            "next-boundary"
            if (s["first"]["nomination"]["forecasts"]["route"] == "composed"
                or (s.get("reidentification") and s["first"]["nomination"].get("w_term")))
            else "source"
        )
        s["turns"] = 0
    if (
        s["stage"] == "recognition"
        and s["turns"] >= s["length"]
        and now >= s.get("close_after", 0)
    ):
        s["stage"] = "next-boundary" if s["interval"] < 2 else "source"
        s["turns"], s["changed"] = (
            0,
            (s["changed"] if s["stage"] == "next-boundary" else False),
        )
    if s["stage"] == "next-boundary":
        s["interval"] += 1
        spec = boundary(keys, s["interval"])
        s.update(
            stage="recognition",
            changed=s["changed"] != spec["toggle"],
            length=spec["length"],
            turns=0,
            probes=0,
            boundary_native=now,
        )
    if (
        s["stage"] == "source"
        and (
            s["source_index"] >= LIMITS["source_offers"]
            or s["turns"] >= LIMITS["source_turns"]
        )
        and now >= s.get("close_after", 0)
    ):
        s.update(stage="ended", ended=now, reason="source-opportunity-limit")
    if (
        s["stage"] == "discovery"
        and min(s["role_turns"].values()) >= review_turns(s)[-1]
    ):
        s.update(stage="ended", ended=now, reason="both-discovery-caps")


def prior_exposure(db, role, nomination):
    """Search ordinary measured contacts even when a different question selected them."""
    leaf = nomination["leaf"]
    signed_still = nomination["bin"][0] == "stationary"
    lease = 2.0 if signed_still else 0.75
    status = "unused"
    sources = []
    for raw, terminal, stamp in db.execute(
        "SELECT row,terminal,clock FROM transfer_contacts WHERE role=? AND kind='public-start' ORDER BY clock",
        (role,),
    ):
        send = json.loads(raw)
        if (
            send["operation"] != nomination["mark"]
            or send["start"]["scope"] != leaf["scope"]
        ):
            continue
        if terminal and not json.loads(terminal).get("command_dispatched"):
            continue
        gate = leaf["gate"]
        history = send["history"].get(gate["source"], [])
        support = false_start(gate, history, send["start"])
        count = 3 if gate["test"] in ("increases", "decreases") else 2
        recent = history[-count:]
        complete = (
            len(recent) == count
            and all(fresh(a, b) for a, b in zip(recent, recent[1:]))
            and send["start"]["scope"] == recent[-1]["scope"]
            and 0 <= float(send["start"]["time"]) - float(recent[-1]["time"]) <= 0.20
            and 0 <= send["start"]["arrival"] - recent[-1]["arrival"] <= 200_000_000
        )
        if complete and support is None:
            continue
        if support:
            if signed_still:
                from empirical_lawhood.methods.reidentification_igus import stationary
                if not stationary(support, send["start"]):
                    continue
            elif start_bin(gate, support[-1]["value"]) != nomination["bin"]:
                continue
        for body, receipt in db.execute(
            "SELECT row,terminal FROM transfer_contacts WHERE role=? AND kind='motor-start' AND clock>? AND clock<=?",
            (role, stamp, stamp + 3 + lease),
        ):
            motor = json.loads(body)
            if (
                motor["step"] != leaf["step"]
                or motor["start"]["scope"] != leaf["scope"]
            ):
                continue
            native = json.loads(receipt) if receipt else {}
            dose = native.get("applied_duration_ms", 0)
            if receipt and (
                not native.get("control_values_received")
                or not int(leaf["dose_range"][0]) <= dose <= int(leaf["dose_range"][1])
            ):
                continue
            observed = any(
                term == gate
                and stamp < float(points[-1]["source_time"]) <= stamp + 3
                and 0
                <= float(motor["start"]["time"]) - float(points[-1]["source_time"])
                <= lease
                for term, points in motor["gates"]
            )
            sources.append([send["request"], motor["request"]])
            if support and observed and terminal and receipt:
                return "practiced", sources
            status = "unknown"
    return status, sources


def register(db, keys, role, authored, now):
    issue = authored["issue"]
    with db:
        db.execute("BEGIN IMMEDIATE")
        old = db.execute(
            "SELECT row FROM transfer_offers WHERE role=? AND issue=?", (role, issue)
        ).fetchone()
        if old:
            row = json.loads(old[0])
            if row["authored"] != authored:
                raise ValueError("a retried offer changed its pre-choice operands")
            return row
        s = get_state(db)
        advance_stage(s, keys, now)
        stage = s["stage"]
        row = {
            "role": role,
            "native": now,
            "stage": stage,
            "interval": s["interval"],
            "changed": s["changed"],
            "authored": authored,
            "assigned": None,
            "presented": None,
            "index": None,
            "slot": None,
            "kind": "unavailable",
            "world_clock": authored["clock"],
            "boundary_native": s.get("boundary_native"),
            "excluded_nominations": [],
        }
        s["role_turns"][role] = authored["turn"]
        if authored["turn"] in review_turns(s):
            s["review"].append([role, authored["turn"], issue])
        chosen = authored["selected"]
        available = bool(
            chosen
            and not authored["startup"]
            and authored["spaced"]
            and not authored["open_window"]
            and now >= s["last_window"].get(role, 0)
        )
        # Freeze a source question while it can be studied, even without a consumer.
        early = s.get("effect_source")
        study_effect = False
        if (s.get("reidentification") and stage == "discovery" and available and not chosen["w_only"]
                and authored["turn"] <= review_turns(s)[-1]):
            from empirical_lawhood.methods.reidentification_igus import LIMITS as successor_limits
            preference = (chosen.get("forecasts") or {}).get("choice")
            if early is None and preference in MARKS:
                early = {"role": role, "supplier": chosen["supplier"], "mark": preference,
                         "gate": chosen["gate"], "issue": issue, "native": now, "offers": 0,
                         "assigned": 0, "diagnostics": 0}
                s["effect_source"] = early
                row["effect_registration"] = {k: early[k] for k in ("role","supplier","mark","gate","issue","native")}
            if (early and early["role"] == role and early["supplier"] == chosen["supplier"]
                    and early["offers"] < successor_limits["effect_source_turns"]
                    and early["assigned"] < LIMITS["source_offers"]):
                early["offers"] += 1
                row["effect_opportunity"] = early["offers"]
                study_effect = True
        contender = None
        if (
            available
            and stage in ("discovery", "first-free")
            and authored["turn"] <= review_turns(s)[-1]
        ):
            for pos, n in enumerate(authored["nominations"]):
                if s.get("receipt_source") and n["forecasts"]["route"] != "composed":
                    continue
                past = db.execute(
                    """SELECT 1 FROM transfer_history WHERE role=? AND consumer=?
                                     AND supplier=? AND mark=? LIMIT 1""",
                    (role, n["consumer"], n["supplier"], n["mark"]),
                ).fetchone()
                novelty, earlier = (
                    prior_exposure(db, role, n) if not past else ("practiced", [])
                )
                if novelty != "practiced" or s.get("reidentification"):
                    other = next(m for m in MARKS if m != n["mark"])
                    other_status, other_contacts = prior_exposure(
                        db, role, {**n, "mark": other}
                    )
                    other_intents = [
                        [issue, mark, kind]
                        for issue, mark, kind in db.execute(
                            "SELECT issue,mark,kind FROM transfer_history WHERE role=? AND consumer=? AND mark<>? ORDER BY issue",
                            (role, n["consumer"], n["mark"]),
                        )
                    ]
                    contender = {
                        "role": role,
                        "issue": issue,
                        "clock": authored["clock"],
                        "position": pos,
                        "nomination": n,
                        "novelty": novelty,
                        "earlier_contacts": earlier,
                        "other_public_preparation": {
                            "mark": other,
                            "status": other_status,
                            "contacts": other_contacts,
                            "history": other_intents,
                        },
                    }
                    break
                row["excluded_nominations"].append(
                    {
                        "consumer": n["consumer"],
                        "supplier": n["supplier"],
                        "earlier": earlier,
                    }
                )
        if contender:
            row.update(kind="protected-free", nomination=contender)
            s["contenders"].append(contender)
            if stage == "discovery":
                s.update(stage="first-free", close_after=now + LIMITS["spacing"])
        elif (
            stage == "discovery"
            and available
            and authored["turn"] <= review_turns(s)[-1]
            and not chosen["w_only"]
        ):
            slot = s["discovery_slots"][role]
            s["discovery_slots"][role] += 1
            row.update(kind="free", slot=slot)
            if diagnostic(keys, stage, role, slot):
                if study_effect:
                    early["diagnostics"] += 1
                if study_effect and early["diagnostics"] % 2 == 1:
                    ix = early["assigned"]
                    early["assigned"] += 1
                    op, shown = allocation(keys, ix, "effect/")
                    row.update(kind="effect-source-probe", index=ix, assigned=op, presented=shown)
                elif s.get("reidentification"):
                    sid = chosen["supplier"]
                    counters = s["per_supplier_diagnostics"].setdefault(role, {})
                    index = counters.get(sid, 0)
                    counters[sid] = index + 1
                    row["supplier_draw"] = index
                    op = discovery_operation(keys, role, slot, sid, index)
                else:
                    op = discovery_operation(keys, role, slot)
                if row["kind"] != "effect-source-probe":
                    row.update(kind="diagnostic", assigned=op, presented=op)
        elif stage in ("recognition", "source") and role == s["first"]["role"]:
            n = s["first"]["nomination"]
            if not s.get("receipt_source") or (available and chosen["supplier"] == n["supplier"]):
                s["turns"] += 1
            if available and chosen["supplier"] == n["supplier"]:
                if stage == "recognition" and s["turns"] <= s["length"]:
                    row["kind"] = "free"
                    if chosen["w_only"] and s["probes"] < 4:
                        ix = s["probes"]
                        op = boundary_probe(keys, s["interval"], ix)
                        row.update(
                            kind="w-probe",
                            index=ix,
                            assigned=op,
                            presented=next(m for m in MARKS if m != op)
                            if s["changed"]
                            else op,
                        )
                        s["probes"] += 1
                elif (
                    stage == "source"
                    and s["turns"] <= LIMITS["source_turns"]
                    and not chosen["w_only"]
                    and chosen.get("consumer") == n["consumer"]
                    and s["source_index"] < LIMITS["source_offers"]
                ):
                    slot = s["slots"]
                    s["slots"] += 1
                    row.update(kind="free", slot=slot)
                    if diagnostic(keys, stage, role, slot):
                        ix = s["source_index"]
                        op, shown = allocation(keys, ix)
                        row.update(
                            kind="source-probe", index=ix, assigned=op, presented=shown
                        )
                        s["source_index"] += 1
        if available:
            s["last_window"][role] = now + LIMITS["spacing"]
            if row["kind"] in ("source-probe", "w-probe", "free") and stage in (
                "source",
                "recognition",
            ):
                s["close_after"] = now + LIMITS["spacing"]
        if s.get("receipt_source") and row["kind"] in ("source-probe", "effect-source-probe"):
            cells = s.setdefault("receipt_cells", {}).setdefault(row["kind"], [])
            cell = [row["assigned"],row["presented"]]
            if cell not in cells:
                cells.append(cell)
                if len(cells)==5:
                    row["first_full_cells"]={"role":role,"kind":row["kind"],"supplier":chosen["supplier"],
                                             "issue":issue,"assignments":row["index"]+1}
        if row["kind"] in ("source-probe", "effect-source-probe") and row["assigned"] in MARKS:
            s["prescriptions"][role] = {
                "issue": issue,
                "original": row["assigned"],
                "shown": row["presented"],
                "from": now,
                "until": now + 3,
                "consumed": False,
            }
        if (
            available
            and authored["free"] in MARKS
            and row["assigned"] is None
            and chosen.get("consumer")
        ):
            db.execute(
                "INSERT OR IGNORE INTO transfer_history VALUES(?,?,?,?,?,?)",
                (
                    role,
                    chosen["consumer"],
                    chosen["supplier"],
                    authored["free"],
                    issue,
                    "intent",
                ),
            )
        row["seal"] = digest(
            [role, authored, stage, row["kind"], row["slot"], row["index"]]
        )
        db.execute(
            "INSERT INTO transfer_offers(role,issue,row) VALUES(?,?,?)",
            (role, issue, encoded(row)),
        )
        put_state(db, s)
        return row


class TransferPort(PublicMarkPort):
    def __init__(self, config):
        super().__init__(config)
        self.keys = keys_for(
            self.db, config["world_id"], config["transfer"]["commitments"]
        )
        self.fixture = config.get("commissioning_config") is None
        self._evidence = None

    def reserve(self, authored, native, evidence):
        return register(self.db,self.keys,self.role,authored,float(native["server_time"]))

    def choose(self, actor, context, evidence, native):
        return super().propose(actor,context,evidence,native)

    def propose(self, actor, context, evidence, native):
        def offer(authored, _):
            row = self.reserve(authored,native,evidence)
            evidence.append(
                {
                    "kind": "public-mark-transfer-assignment",
                    "cutoff": authored["issue"],
                    "reference": row["seal"],
                    "assigned": row["assigned"],
                }
            )
            return row["assigned"]

        actor.offer_port = offer
        try:
            return self.choose(actor,context,evidence,native)
        finally:
            actor.offer_port = None

    def assignment(self, native, offset, mark):
        if self.fixture:
            return None, mark
        key = (native["bridge_instance"], native["sequence"], offset)
        now = float(native["server_time"])
        sender = "B" if self.role == "A" else "A"
        with self.db:
            self.db.execute("BEGIN IMMEDIATE")
            old = self.db.execute(
                "SELECT arm,presented FROM assignments WHERE bridge=? AND native=? AND offset=?",
                key,
            ).fetchone()
            if old:
                return tuple(old)
            s = get_state(self.db)
            shown, issue = mark, None
            if (
                s["first"]
                and sender == s["first"]["role"]
                and s["stage"] == "recognition"
                and s["changed"]
            ):
                shown = next(m for m in MARKS if m != mark)
            p = s["prescriptions"].get(sender)
            if (
                p
                and not p["consumed"]
                and p["original"] == mark
                and p["from"] - 0.20 <= now <= p["until"]
            ):
                shown, issue = p["shown"], p["issue"]
                p["consumed"] = True
                put_state(self.db, s)
            arm = self.db.execute(
                "SELECT coalesce(max(arm),0)+1 FROM assignments"
            ).fetchone()[0]
            self.db.execute(
                "INSERT INTO assignments VALUES(?,?,?,?,?,?)", (*key, arm, mark, shown)
            )
            self.db.execute(
                "INSERT INTO transfer_prints VALUES(?,?,?,?)", (arm, sender, issue, now)
            )
            return arm, shown

    def assignment_note(self, mark):
        return {}

    def present(self, event, native, evidence):
        loc = self.locations.get(event["sequence"])
        if loc is not None:
            loc["available_ns"] = event.get("available_monotonic_ns")
        return super().present(event, native, evidence)

    def anchor(self, evidence):
        super().anchor(evidence)
        if self.locations:
            last = next(reversed(self.locations))
            evidence.append(
                {
                    "kind": "public-mark-peer-frontier",
                    "cutoff": last,
                    "location": self.locations[last],
                }
            )
        for e in evidence:
            if e["kind"] == "public-mark-transfer-outcome":
                for w in (e["gate"], e["early"]):
                    if w:
                        for tag in ("prior", "hit"):
                            w[tag + "_location"] = (
                                self.locations.get(w[tag]["seq"]) if w[tag] else None
                            )

    def committed(self, checkpoint, evidence):
        super().committed(checkpoint, evidence)
        # Keep the complete archival practice index outside participant memory.
        for e in evidence:
            if e["kind"] in (
                "public-mark-transfer-public-start",
                "public-mark-transfer-motor-start",
            ):
                with self.db:
                    self.db.execute(
                        "INSERT OR IGNORE INTO transfer_contacts VALUES(?,?,?,?,?,NULL)",
                        (
                            self.role,
                            e["request"],
                            e["kind"].removeprefix("public-mark-transfer-"),
                            float(e["start"]["time"]),
                            encoded(e),
                        ),
                    )
            if e["kind"] == "public-mark-peer-native-terminal":
                with self.db:
                    self.db.execute(
                        "UPDATE transfer_contacts SET terminal=? WHERE role=? AND request=? AND terminal IS NULL",
                        (encoded(e["native_receipt"]), self.role, e["request"]),
                    )
            if (
                e["kind"] != "public-mark-assessed"
                or e["dependency"]["role"] != "downstream"
            ):
                continue
            d = e["dependency"]
            if "transfer_issue" not in d or not e["receipt"].get("applied_duration_ms"):
                continue
            prior = self.db.execute(
                "SELECT row FROM transfer_offers WHERE role=? AND issue=?",
                (self.role, d["transfer_issue"]),
            ).fetchone()
            if prior:
                offer = json.loads(prior[0])
                c = offer["authored"]["selected"]
                op = offer["assigned"] or offer["authored"]["free"]
                with self.db:
                    self.db.execute(
                        "INSERT OR IGNORE INTO transfer_history VALUES(?,?,?,?,?,?)",
                        (
                            self.role,
                            d["consumer"],
                            c["supplier"],
                            op,
                            d["transfer_issue"],
                            "practice",
                        ),
                    )


def advance(db, pair):
    # The native time of the earlier recorded frontier bounds shared opportunity.
    with db:
        db.execute("BEGIN IMMEDIATE")
        s = get_state(db)
        keys = keys_for(db, pair["world"], pair["transfer"]["commitments"])
        ends = []
        for role in ROLES:
            row = db.execute(
                """SELECT row FROM evidence WHERE role=? AND kind='public-mark-peer-frontier'
                                ORDER BY rowid DESC LIMIT 1""",
                (role,),
            ).fetchone()
            if row:
                loc = json.loads(row[0]).get("location") or {}
                if loc.get("identity") and loc.get("server_time") is not None:
                    ends.append(float(loc["server_time"]))
        if len(ends) == 2:
            now = min(ends)
            if "healthy_start" not in s:
                s["healthy_start"] = max(ends)
            advance_stage(s, keys, now)
            if (
                now - s["healthy_start"] >= LIMITS["healthy_seconds"]
                and s["stage"] != "ended"
            ):
                s.update(
                    stage="ended", ended=now, reason="three-hours-shared-recording"
                )
        put_state(db, s)
        return s["stage"] == "ended"
