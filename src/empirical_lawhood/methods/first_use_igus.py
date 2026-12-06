# SPDX-License-Identifier: MPL-2.0
"""Bounded discovery and free composition of preparations from ordinary history."""

from copy import deepcopy
from itertools import groupby
from random import Random

from empirical_lawhood.methods import transfer_design as design
from empirical_lawhood.methods.online_el import _canonical
from empirical_lawhood.methods.online_procedures import AFTER, identity
from empirical_lawhood.methods.online_receivers import expressions, scope
from empirical_lawhood.methods.online_receivers import evaluate
from empirical_lawhood.methods.peer_response_igus import (
    INSTRUMENT as PARENT,
    PeerResponseIGUS,
    false_start,
    fresh,
)
from empirical_lawhood.methods.procedural_igus import ProceduralIGUS
from empirical_lawhood.methods.public_mark_igus import PublicMarkIGUS, remember

PROFILE = "participant-first-use-transfer-v1"
INSTRUMENT = {
    **PARENT,
    "identity": PROFILE,
    "parent_instrument": PARENT["identity"],
    "challenge": "first free combination of independently acquired supplier and consumer",
    "limits": design.LIMITS,
    "selection": "eligible wait, acquisition order, free arbitration",
}
CAPACITY = design.LIMITS["registers"]


def watch(term):
    return {
        "term": term,
        "hit": None,
        "prior": None,
        "missing": False,
        "before_hit_missing": False,
        "through": 0,
        "closed": False,
    }


def purpose(proposal):
    if not proposal:
        return None
    trial = (proposal.get("scientific") or {}).get("trial") or {}
    return {k: trial.get(k) for k in ("mode", "receiver", "horizon_seconds")} | {
        "controls": proposal.get("controls"),
        "command": proposal.get("command"),
    }


class FirstUseIGUS(PeerResponseIGUS):
    entry_lease = 0.75
    schema = "el.online-organization.v10"
    proposal_schema = "el.online-inquiry-proposal.v10"

    def __init__(self, state=None):
        super().__init__(state)
        self.transfer = deepcopy(
            (state or {}).get(
                "transfer",
                {
                    "suppliers": [],
                    "parked": [],
                    "watches": {},
                    "window": None,
                    "ticket": None,
                    "last_window": None,
                    "last_mark": None,
                    "ordinary_wait": 0,
                    "collection_history": {},
                },
            )
        )
        if (
            len(self.transfer["suppliers"]) > CAPACITY
            or len(self.transfer["parked"]) > CAPACITY
            or any(len(s["attempts"]) > CAPACITY for s in self.transfer["suppliers"])
        ):
            raise ValueError("transfer checkpoint exceeds declared memory")
        self.intervention = None
        self._decision_context = {}

    def checkpoint_fields(self):
        return {**super().checkpoint_fields(), "transfer": _canonical(self.transfer)}

    def _report(self, kind, **fields):
        self.evidence("public-mark-transfer-" + kind, **fields)

    def _mark_horizon(self, role, proof):
        if "transfer_issue" in proof and role == "probe":
            return "3.0"
        return super()._mark_horizon(role, proof)

    def _end_scope(self, reason):
        if hasattr(self, "transfer"):
            self._finish_window(reason)
            self._drop_ticket(reason)
            self.transfer.update(
                last_window=None, last_mark=None, collection_history={}
            )
        super()._end_scope(reason)

    def _drop_ticket(self, reason):
        ticket = self.transfer.get("ticket")
        if ticket:
            self._report(
                "release",
                issue=ticket["issue"],
                consumer=ticket["consumer"],
                result=reason,
            )
            self.transfer["ticket"] = None

    def _entry_support(self, term):
        now = self.peer["now"]
        history = self.peer["history"].get(
            term["source"], self.transfer["collection_history"].get(term["source"], [])
        )
        if not now or not self._available(term):
            return None
        rows = false_start(term, history, now)
        if not rows or (
            self._issue_clock is not None
            and not 0 <= self._issue_clock - rows[-1]["arrival"] <= 200_000_000
        ):
            return None
        return rows, design.start_bin(term, rows[-1]["value"])

    def _get_supplier(self, key):
        return next((s for s in self.transfer["suppliers"] if s["id"] == key), None)

    def _stats(self, supplier):
        if self.intervention == ("supplier", supplier["id"]):
            return design.forecast({**supplier, "attempts": []})
        return design.forecast(
            supplier, direct_only=self.intervention == ("source", supplier["id"])
        )

    def _ordinary(self):
        # A preview has its own checkpoint. Only the actually chosen route mutates the actor.
        actor = type(self)(self.state)
        return purpose(ProceduralIGUS.propose(actor, self._decision_context))

    def _source_target(self, supplier):
        return supplier["w_term"]

    def propose(self, context):
        self._decision_context = context
        self._issue_clock = context.get("peer_issue_monotonic_ns")
        ticket = self.transfer["ticket"]
        if ticket and self.current and not self._live(ticket):
            self._drop_ticket("expired-or-scope-lost")
        free = (
            self.current
            and self.profile
            and not self.trial
            and not self.pending
            and not self.next_joined
            and self.current["sequence"] > self.decision_after_sequence
            and context.get("contact_available", True)
        )
        if free and self.transfer["ticket"] and not self.marks["heard"]:
            ticket = self.transfer["ticket"]
            alternative = self._ordinary()
            accept = self._available(ticket["leaf"]["receiver"]) and (
                alternative is None or ticket["wait"] >= self.transfer["ordinary_wait"]
            )
            self._report(
                "release",
                issue=ticket["issue"],
                consumer=ticket["consumer"],
                witness=ticket["witness"],
                alternative=alternative,
                result="accepted" if accept else "other-work",
            )
            self.transfer["ticket"] = None
            if accept:
                self.transfer["ordinary_wait"] += 1
                self.marks["turns"] += 1
                leaf = ticket["leaf"]
                return self._trial_for(
                    "downstream",
                    leaf["receiver"],
                    leaf["step"],
                    ticket["witness"],
                    supplier=f"transfer.{ticket['issue']}",
                    transfer_issue=ticket["issue"],
                    consumer=ticket["consumer"],
                    gate=leaf["gate"],
                    leaf=leaf,
                )
            self.transfer["ordinary_wait"] = 0
            self.marks["turns"] += 1
            return ProceduralIGUS.propose(self, context)
        # E12 tickets arbitrate above. The public recipient still has its original choice.
        previous = self.marks["turns"]
        selected = PublicMarkIGUS.propose(self, context)
        if self.marks["turns"] > previous and not (
            (selected or {}).get("scientific", {}).get("trial") or {}
        ).get("public_mark"):
            self.transfer["ordinary_wait"] = 0
        return selected

    def _acquired_terms(self):
        entries = []
        for leaf in self.peer["bank"]:
            if leaf["scope"] == scope(self.current):
                entries.append((leaf["origin"], leaf["gate"], leaf["gate_witness"]))
        for q in self.agenda.questions.values():
            if (
                self.agenda.in_scope(q, self.current)
                and len(expressions(q["receiver"])) == 1
            ):
                entries.append(
                    (q["origin"][-1]["sequence"], q["receiver"], q["latest_occurrence"])
                )
        found = {}
        for _, term, proof in sorted(entries, key=lambda t: t[0]):
            if self._available(term):
                found.setdefault(identity("term", term), (term, proof))
        return found

    def _candidates(self):
        parked = self.transfer["parked"]
        by_key = {p["key"]: p for p in parked}
        candidates, needs = [], []
        for leaf in self.peer["bank"]:
            if leaf["scope"] != scope(self.current) or not self._available(
                leaf["receiver"]
            ):
                continue
            key = design.consumer_key(leaf)
            support = self._entry_support(leaf["gate"])
            if not support:
                continue
            rows, starting = support
            cid = identity("case", [key, starting])
            if cid in {c["key"] for c in candidates}:
                continue
            candidate = by_key.get(cid)
            if candidate is None:
                candidate = {
                    "key": cid,
                    "wait": 0,
                    "origin": leaf["origin"],
                    "last": self.peer["service"],
                }
                if len(parked) == CAPACITY:
                    inactive = [
                        p
                        for p in parked
                        if p["key"] not in {c["key"] for c in candidates}
                    ]
                    if not inactive:
                        continue
                    evicted = min(inactive, key=lambda p: (p["last"], p["origin"]))
                    parked.remove(evicted)
                    self._report("evicted", register="parked", key=evicted["key"])
                parked.append(candidate)
            sid = design.supplier_key(leaf["scope"], leaf["gate"], starting)
            supplier = self._get_supplier(sid)
            stats = self._stats(supplier) if supplier else None
            independent = bool(
                supplier
                and leaf.get("independent", True)
                and leaf["request"] != supplier["origin_request"]
                and leaf["origin"] != supplier["origin"]
            )
            eligible = bool(
                independent
                and stats["choice"]
                and self.intervention != ("binding", key)
            )
            c = {
                **candidate,
                "type": "consumer",
                "consumer": key,
                "leaf": leaf,
                "supplier": sid,
                "gate": leaf["gate"],
                "bin": starting,
                "start": rows,
                "forecasts": stats,
                "eligible": eligible,
                "w_only": False,
            }
            candidates.append(c)
            if eligible:
                needs.append(c)
        for s in self.transfer["suppliers"]:
            if s["scope"] != scope(self.current):
                continue
            common = self._entry_support(s["gate"])
            supported = bool(common and common[1] == s["bin"])
            early = self._entry_support(s["w_term"]) if s["w_term"] else None
            if not supported and not (early and early[1] == s["w_bin"]):
                continue
            candidates.append(
                {
                    "key": s["id"],
                    "type": "supplier",
                    "wait": s["wait"],
                    "origin": s["origin"],
                    "supplier": s["id"],
                    "gate": s["gate"],
                    "bin": s["bin"],
                    "start": common[0] if supported else [],
                    "w_only": not supported,
                    "forecasts": self._stats(s),
                    "eligible": False,
                }
            )
        return candidates, needs

    def _mark_turn(self):
        self.peer["service"] += 1
        turn = self.peer["service"]
        now = self.peer["now"]
        startup = self.marks["probes"] < 8
        spaced = bool(
            now
            and (
                self.transfer["last_window"] is None
                or float(now["time"]) - float(self.transfer["last_window"])
                >= design.LIMITS["spacing"]
            )
        )
        candidates, needs = self._candidates() if now and not startup else ([], [])
        ranked = sorted(candidates, key=lambda c: (-c["wait"], c["origin"]))
        seed = self._decision_context.get("transfer_tie_seed", "fixture")
        draw = Random(f"{seed}/{self.last_input_sequence}")
        groups = []
        for _, tied in groupby(ranked, key=lambda c: (c["wait"], c["origin"])):
            slots = list(tied)
            draw.shuffle(slots)
            groups.extend(slots)
        ranked = groups
        selected = (
            ranked[0] if ranked and spaced and not self.transfer["window"] else None
        )
        free = (
            (selected["forecasts"] or {}).get("choice")
            if selected and selected["eligible"]
            else None
        )
        ordinary = self._ordinary() if selected else None
        if free and ordinary and self.transfer["ordinary_wait"] > selected["wait"]:
            free = None
        summary = [
            {
                k: c.get(k)
                for k in (
                    "type",
                    "key",
                    "supplier",
                    "consumer",
                    "wait",
                    "origin",
                    "eligible",
                    "w_only",
                )
            }
            for c in ranked
        ]
        nominations = []
        if selected and ordinary is not None:
            for c in (item for item in ranked if item["eligible"]):
                supplier = self._get_supplier(c["supplier"])
                if not any(
                    r["confirmed"]
                    and r["g"] is True
                    and r["operation"] == c["forecasts"]["choice"]
                    for r in supplier["attempts"]
                ):
                    continue
                nominations.append(
                    {
                        "supplier": supplier["id"],
                        "consumer": c["consumer"],
                        "leaf": c["leaf"],
                        "bin": c["bin"],
                        "mark": c["forecasts"]["choice"],
                        "forecasts": c["forecasts"],
                        "w_term": supplier["w_term"],
                        "w_key": supplier["w_key"],
                        "supplier_origin": supplier["origin"],
                        "origin_request": supplier["origin_request"],
                        "evidence": [r["issue"] for r in supplier["attempts"]],
                        "false_start": c["start"],
                    }
                )
        offer = _canonical(
            {
                "issue": self.last_input_sequence,
                "turn": turn,
                "start": now,
                "clock": self._issue_clock,
                "startup": startup,
                "spaced": spaced,
                "open_window": bool(self.transfer["window"]),
                "candidates": summary,
                "selected": selected,
                "free": free,
                "ordinary": ordinary,
                "nominations": nominations,
                "tie_seed": seed,
                "parked": len(self.transfer["parked"]),
                "retained": len(self.peer["bank"]),
                "feedback": {
                    s["id"]: s.get("feedback", {}) for s in self.transfer["suppliers"]
                },
            }
        )
        assigned = self.offer_port(offer, ()) if self.offer_port else None
        self._report("service", **offer, assigned=assigned)
        if startup or (not selected and spaced and not self.transfer["window"]):
            proposal = PublicMarkIGUS._mark_turn(self)
            if proposal and spaced and not self.transfer["window"]:
                proof = self.trial["plan"]["public_mark"]
                self._open(
                    proof["mark"],
                    self.trial["plan"]["receiver"],
                    None,
                    "startup" if startup else "exploration",
                )
                self.transfer["window"]["trial"] = self.trial["plan"]["id"]
            return proposal
        if not selected:
            return None
        for row in [*self.transfer["parked"], *self.transfer["suppliers"]]:
            key = row.get("key", row.get("id"))
            if key in {c["key"] for c in ranked}:
                if key == selected["key"]:
                    row.update(wait=0, last=turn)
                else:
                    row["wait"] += 1
        op = assigned if assigned is not None else free
        target = selected["gate"]
        if selected["w_only"]:
            target = self._source_target(self._get_supplier(selected["supplier"]))
        self._open(
            op, target, selected, "diagnostic" if assigned is not None else "free"
        )
        p = self.transfer["window"]
        if op in design.MARKS:
            leaf = selected.get("leaf")
            origin = (leaf or {}).get("gate_witness") or [self._point(now)]
            proposal = self._send(
                "probe",
                op,
                target,
                origin,
                transfer_issue=p["issue"],
                peer_issue=p["issue"],
                transfer_consumer=selected.get("consumer"),
                preparation=free is not None and assigned is None,
            )
        elif op == "quiet":
            q = {
                "id": f"peer.quiet.{p['issue']}",
                "scope": now["scope"],
                "origin": [self._point(now)],
                "latest_occurrence": [self._point(now)],
                "trials": 0,
            }
            proposal = self._seal_trial("peer-quiet", q, target, [], [], "3.0", AFTER)
        else:
            return None
        p["trial"] = self.trial["plan"]["id"]
        self.transfer["ordinary_wait"] += 1
        return proposal

    def _open(self, op, target, chosen, mode):
        now = self.peer["now"]
        terms = self._acquired_terms()
        ages = self.transfer["watches"]
        supported = []
        for key, (term, _) in terms.items():
            result = self._entry_support(term)
            if result:
                supported.append((key, term, result))
        supported.sort(key=lambda item: -ages.get(item[0], 0))
        watches = []

        def add(term, rows, starting, supplier, w_only=False):
            sid = design.supplier_key(now["scope"], term, starting)
            if any(p["id"] == sid for p in watches):
                return
            early = None
            if supplier and supplier["w_term"]:
                result = self._entry_support(supplier["w_term"])
                if result and result[1] == supplier["w_bin"]:
                    early = (supplier["w_term"], result)
            else:
                early = next(
                    (
                        (other, res)
                        for _, other, res in supported
                        if other["source"] != term["source"]
                    ),
                    None,
                )
                if supplier is not None and early:
                    supplier.update(
                        w_term=early[0],
                        w_bin=early[1][1],
                        w_key=identity("event", early[0]),
                    )
            watches.append(
                {
                    "id": sid,
                    "gate": watch(term),
                    "false_start": rows,
                    "bin": starting,
                    "existing": supplier is not None,
                    "w_only": w_only,
                    "w": watch(early[0]) if early else None,
                    "w_bin": early[1][1] if early else None,
                    "w_key": identity("event", early[0]) if early else None,
                    "stats": self._stats(supplier) if supplier else None,
                    "landmark": {},
                }
            )

        if chosen:
            add(
                chosen["gate"],
                chosen["start"],
                chosen["bin"],
                self._get_supplier(chosen["supplier"]),
                chosen["w_only"],
            )
        for key, term, (rows, starting) in supported:
            if len(watches) >= design.LIMITS["watches"]:
                break
            add(
                term,
                rows,
                starting,
                self._get_supplier(design.supplier_key(now["scope"], term, starting)),
            )
        chosen_terms = [p["gate"]["term"] for p in watches]
        self.transfer["watches"] = {
            key: 0 if term in chosen_terms else ages.get(key, 0) + 1
            for key, term, _ in supported
        }
        self.transfer["last_window"] = now["time"]
        self.transfer["window"] = {
            "issue": self.last_input_sequence,
            "start": deepcopy(now),
            "operation": op,
            "mode": mode,
            "target": target,
            "chosen": deepcopy(chosen),
            "watches": watches,
            "confirmed": op == "quiet",
            "status": "quiet" if op == "quiet" else "unsent",
        }
        self._report(
            "watch",
            issue=self.last_input_sequence,
            operation=op,
            mode=mode,
            target=target,
            operands=[
                {
                    k: a[k]
                    for k in (
                        "id",
                        "gate",
                        "false_start",
                        "bin",
                        "w",
                        "w_bin",
                        "w_only",
                    )
                }
                for a in watches
            ],
        )

    def note_contact(self, proposal, request, receipt=None):
        result = super().note_contact(proposal, request, receipt)
        trial = ((proposal.get("scientific") or {}).get("trial") or {}).get("id")
        window = self.transfer["window"]
        if window and trial and window.get("trial") == trial:
            window.update(request=request["request_id"], status="issued")
        if proposal.get("command", {}).get("argument") in design.MARKS:
            self.transfer["last_mark"] = self.peer["now"]["time"]
            self._report(
                "public-start",
                request=request["request_id"],
                operation=proposal["command"]["argument"],
                start=self.peer["now"],
                history={**self.transfer["collection_history"], **self.peer["history"]},
            )
        elif request.get("duration_ms", 0) > 0 and self.peer["now"]:
            self._report(
                "motor-start",
                request=request["request_id"],
                start=self.peer["now"],
                step={
                    k: proposal[k] for k in ("controls", "duration_ms") if k in proposal
                },
                gates=self._observed_motor_gates(),
            )
        if (
            self.marks["binding"]
            and self.marks["binding"]["request"] == request["request_id"]
        ):
            recent = self.transfer["last_mark"]
            self.marks["binding"]["independent"] = (
                recent is None
                or float(self.peer["now"]["time"]) - float(recent)
                > design.LIMITS["entry_horizon"]
            )
        return result

    def _learn(self, request, expr, witness, dose, receipt):
        binding = self.marks["binding"]
        independent = bool(binding and binding.get("independent", False))
        super()._learn(request, expr, witness, dose, receipt)
        for leaf in self.peer["bank"]:
            if leaf["request"] == request:
                leaf["independent"] = independent

    def receipt(self, receipt, event_sequence=None):
        p = self.transfer["window"]
        if (
            p
            and receipt.get("terminal")
            and p.get("request") == receipt.get("request_id")
        ):
            p["confirmed"] = receipt.get("status") == "applied" and bool(
                receipt.get("command_dispatched")
            )
            p["status"] = "confirmed" if p["confirmed"] else "refused"
        return super().receipt(receipt, event_sequence)

    def consume(self, event):
        super().consume(event)
        now = self.peer["now"]
        if (
            not now
            or now["seq"] != event["sequence"]
            or event.get("infrastructure_exposure")
        ):
            return
        hist = self.transfer["collection_history"]
        for key, row in self.agenda.collections.items():
            vals = hist.setdefault(key, [])
            if row["point"]["sequence"] == now["seq"]:
                if row["members"] is None:
                    vals.clear()
                else:
                    vals.append({**now, "value": row["members"]})
                    del vals[:-3]
        self.peer["history"].update(hist)
        for s in self.transfer["suppliers"]:
            if s["scope"] != now["scope"]:
                continue
            feedback = s.setdefault(
                "feedback",
                {"returns": 0, "gaps": 0, "other_direct_cues": 0, "covered_tests": 0},
            )
            observed = self.peer["history"].get(s["gate"]["source"], [])
            if (
                len(observed) < 2
                or observed[-1]["seq"] != now["seq"]
                or not fresh(*observed[-2:])
            ):
                if not s.get("uncovered"):
                    feedback["gaps"] += 1
                s["uncovered"] = True
                continue
            s["uncovered"] = False
            a, b = observed[-2:]
            if evaluate(s["gate"], a["value"], b["value"]):
                feedback["returns"] += 1
            recent = self.transfer["last_mark"]
            if (
                recent is not None
                and 0 <= float(now["time"]) - float(recent) <= 3
                and a["value"] != b["value"]
            ):
                feedback["other_direct_cues"] += 1
        p = self.transfer["window"]
        if not p:
            return
        elapsed = float(now["time"]) - float(p["start"]["time"])
        if elapsed <= 0:
            return
        for a in p["watches"]:
            g = a["gate"]
            if not a["w_only"]:
                self._advance_watch(
                    {"start": p["start"], "g_watch": None}, g, now, elapsed, 3
                )
            self._observe_source(p, a, now, elapsed)
            c = p["chosen"]
            if (
                c
                and c.get("leaf")
                and c["supplier"] == a["id"]
                and g["hit"]
                and not g["before_hit_missing"]
                and not a.get("returned")
            ):
                a["returned"] = True
                leaf = c["leaf"]
                self._drop_ticket("superseded")
                self.transfer["ticket"] = {
                    "issue": p["issue"],
                    "consumer": c["consumer"],
                    "leaf": leaf,
                    "witness": [self._point(g["prior"]), self._point(g["hit"])],
                    "scope": now["scope"],
                    "until": repr(float(g["hit"]["time"]) + self.entry_lease),
                    "wait": c["wait"],
                }
                self._report("return", **self.transfer["ticket"])
        if elapsed >= 3:
            self._finish_window("complete")

    def _observe_source(self, p, a, now, elapsed):
        w = a["w"]
        if w:
            self._advance_watch({"start": p["start"], "g_watch": None}, w, now, elapsed, 1)
        if not a["landmark"] and elapsed >= 1 and a["stats"]:
            val = self._verdict(w, 1, "complete") if w else None
            a["landmark"] = {"cutoff": now["seq"], "w": a["w_key"], "pooled": a["stats"]["pooled"],
                             "conditional": a["stats"]["conditional"][int(val)] if val is not None else None}

    def _source_value(self, p, a, outcome, reason):
        return self._verdict(a["w"], 1, reason) if a["w"] else None

    def _finish_window(self, reason):
        p = self.transfer["window"]
        if not p:
            return
        for a in p["watches"]:
            g, w = a["gate"], a["w"]
            outcome = None if a["w_only"] else self._verdict(g, 3, reason)
            value = self._source_value(p, a, outcome, reason)
            late = (
                float(g["hit"]["time"]) - float(p["start"]["time"]) > 1
                if outcome
                else outcome
            )
            row = {
                "issue": p["issue"],
                "mode": p["mode"],
                "operation": p["operation"],
                "confirmed": p["confirmed"],
                "status": p["status"],
                "g": outcome,
                "late": late,
                "g_seq": g["hit"]["seq"] if g["hit"] else None,
                "events": {a["w_key"]: value} if w else {},
                "landmark": a["landmark"],
            }
            supplier = self._get_supplier(a["id"])
            nominated = (
                p["confirmed"]
                and p["operation"] in design.MARKS
                and outcome is True
                and g["term"] not in expressions(p["target"])
            )
            if supplier and a["existing"]:
                remember(supplier["attempts"], row)
                if outcome is not None and (p["confirmed"] or p["operation"] is None):
                    feedback = supplier.setdefault(
                        "feedback",
                        {
                            "returns": 0,
                            "gaps": 0,
                            "other_direct_cues": 0,
                            "covered_tests": 0,
                        },
                    )
                    feedback["covered_tests"] += 1
            elif nominated and supplier is None:
                suppliers = self.transfer["suppliers"]
                if len(suppliers) == CAPACITY:
                    protected = {v["id"] for v in p["watches"] if v["existing"]}
                    lost = min(
                        (s for s in suppliers if s["id"] not in protected),
                        key=lambda s: (s["last"], s["origin"]),
                    )
                    suppliers.remove(lost)
                    self._report("evicted", register="suppliers", key=lost["id"])
                suppliers.append(
                    {
                        "id": a["id"],
                        "gate": g["term"],
                        "bin": a["bin"],
                        "scope": p["start"]["scope"],
                        "w_key": a["w_key"],
                        "w_term": w["term"] if w else None,
                        "w_bin": a["w_bin"],
                        "origin": p["issue"],
                        "origin_request": p.get("request"),
                        "attempts": [],
                        "last": self.peer["service"],
                        "wait": 0,
                    }
                )
            self._report(
                "outcome",
                supplier=a["id"],
                assessment=row,
                gate=g,
                early=w,
                nominated=nominated and not a["existing"],
                start=p["start"],
                request=p.get("request"),
                scope=p["start"]["scope"],
                chosen=(p["chosen"] or {}).get("key"),
                reason=reason,
            )
        self.transfer["window"] = None
