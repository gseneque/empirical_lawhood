# SPDX-License-Identifier: MPL-2.0
"""Bounded public-mark inquiry for two independently situated participants."""

from copy import deepcopy

from empirical_lawhood.methods.online_contacts import sample_match
from empirical_lawhood.methods.online_procedures import AFTER
from empirical_lawhood.methods.online_receivers import expressions, point, scope
from empirical_lawhood.methods.procedural_igus import INSTRUMENT as PREVIOUS, ProceduralIGUS

PROFILE = "participant-public-marks-v1"
HORIZON = "2.0"
ENTRY_AGE = 0.75
CAPACITY = 24
INSTRUMENT = {
    **PREVIOUS, "identity": PROFILE, "parent_instrument": PREVIOUS["identity"],
    "public_marks": ["x", "q"], "public_command_id": "c24",
    "mark_horizon_seconds": HORIZON, "entry_witness_maximum_age_seconds": repr(ENTRY_AGE),
    "mark_memory_slots_per_register": CAPACITY,
    "mark_service": "one in eight free choices; four initial contacts per mark; later sends require a witnessed dispatch",
    "challenge": "one world; six ordinary and six exchanged peer identities at observer B after two linked uses",
}


def remember(rows, row):
    rows.append(deepcopy(row))
    del rows[:-CAPACITY]


class PublicMarkIGUS(ProceduralIGUS):
    schema = "el.online-organization.v8"
    proposal_schema = "el.online-inquiry-proposal.v8"
    allow_mark_associations = True

    def __init__(self, state=None):
        super().__init__(state)
        self.marks = deepcopy((state or {}).get("public_mark_inquiry", {
            "turns": 0, "probes": 0, "heard": None, "binding": None, "waiting": None,
            "leaves": [], "responses": [], "sends": [], "issued": [],
        }))
        if any(len(self.marks[key]) > CAPACITY for key in ("leaves", "responses", "sends")):
            raise ValueError("public mark register exceeds its capacity")
        self._selected_peer = None

    def checkpoint_fields(self):
        return {**super().checkpoint_fields(), "public_mark_inquiry": deepcopy(self.marks)}

    def _has_trial_question(self, plan):
        proof = plan.get("public_mark")
        if proof:
            role = proof["role"]
            return (role in ("recipient", "probe", "supply", "downstream") and plan["mode"] == "mark-" + role
                    and plan["question_id"] == f"mark.{role}.{plan['cutoff_sequence']}")
        return super()._has_trial_question(plan)

    def _drop(self, key, reason):
        if item := self.marks[key]:
            if key != "binding" or item["heard"]:
                self.evidence("public-mark-ended", opportunity=key, reason=reason, item=item)
            self.marks[key] = None

    def _end_scope(self, reason):
        for key in ("heard", "binding", "waiting"):
            self._drop(key, reason)

    def continuity_break(self, reason):
        super().continuity_break(reason)
        self._end_scope(str(reason))

    def close_window(self, reason):
        super().close_window(reason)
        self._end_scope(str(reason))

    def consume(self, event):
        super().consume(event)
        if self.current:
            for key in ("heard", "waiting"):
                item = self.marks[key]
                if item and not self._live(item):
                    self._drop(key, "expired-or-scope-changed")
        for observation in event.get("public_marks", ()):
            if observation["self_echo"] or not self.current:
                continue
            if observation["scope"] != scope(self.current):
                self.evidence("public-mark-ended", opportunity="receipt", reason="body-unavailable",
                              item=observation)
                continue
            self._drop("heard", "another-peer-mark")
            self.marks["heard"] = {**observation, "until": repr(float(self.current["source_time"]) + float(HORIZON))}
            self.evidence("public-mark-question", observation=observation,
                          question=f"peer.{observation['sequence']}.{observation['offset']}")

    def _live(self, item):
        return item["scope"] == scope(self.current) and float(self.current["source_time"]) <= float(item["until"])

    def _available(self, expr):
        return all(self._baseline(term) is not None for term in expressions(expr))

    def _questions(self):
        return sorted((q for q in self.agenda.questions.values()
                       if self.agenda.in_scope(q, self.current) and len(expressions(q["receiver"])) == 1
                       and self._available(q["receiver"])), key=lambda q: (q["last_selected"], q["id"]))

    def _entry(self, expr):
        # A gate is a recent observed transition. A value visible in an older
        # question cannot by itself admit a fresh downstream contact.
        for q in self.agenda.questions.values():
            if q["receiver"] == expr and self.agenda.in_scope(q, self.current):
                last = q["latest_occurrence"][-1]
                if 0 <= float(self.current["source_time"]) - float(last["source_time"]) <= ENTRY_AGE:
                    return q["latest_occurrence"]
        return None

    def _trial_for(self, role, expr, action, origin, **proof):
        q = {"id": f"mark.{role}.{self.last_input_sequence}", "scope": scope(self.current),
             "receiver": expr, "origin": origin, "latest_occurrence": origin,
             "last_selected": 0, "trials": 0}
        horizon = self._mark_horizon(role, proof)
        proposal = self._seal_trial("mark-" + role, q, expr, [action], [], horizon, AFTER)
        dependency = {"role": role, **deepcopy(proof)}
        self.trial["plan"]["public_mark"] = dependency
        proposal["scientific"]["trial"]["public_mark"] = deepcopy(dependency)
        proposal["scientific"]["decision"].update(selection_basis="public-mark-" + role,
                                                 public_mark=deepcopy(dependency))
        self.last_choice = deepcopy(proposal)
        self.evidence("public-mark-selected", trial=self.trial["plan"]["id"], receiver=expr,
                      horizon=horizon, step=action, dependency=dependency)
        return proposal

    def _mark_horizon(self, role, proof):
        return HORIZON

    def _send(self, role, mark, expr, origin, **proof):
        step = {"controls": {d["id"]: 0 for d in self.controls}, "duration_ms": 0,
                "command": {"id": INSTRUMENT["public_command_id"], "argument": mark}}
        return self._trial_for(role, expr, step, origin, mark=mark, **proof)

    def _supplier(self):
        # A separately witnessed body contact supplies the downstream task.
        # The retained mark must have produced its named entry in a prior window.
        for leaf in reversed(self.marks["leaves"]):
            gate = leaf["gate"]
            if self._entry(gate) or not self._available(gate) or not self._available(leaf["receiver"]):
                continue
            for send in reversed(self.marks["sends"]):
                if send["receiver"] == gate and send["status"] == "occurred":
                    return self._send("supply", send["mark"], gate, send["witness"],
                                      earlier_send=send["request"], missing_at=self.last_input_sequence, leaf=leaf)
        return None

    def _mark_turn(self):
        questions = self._questions()
        if not questions:
            return None
        ordinal = self.marks["probes"]
        marks = INSTRUMENT["public_marks"]
        if ordinal < 8:
            mark = marks[ordinal % len(marks)]
            earlier = None
        elif self.marks["sends"]:
            if supplier := self._supplier():
                return supplier
            earlier = self.marks["sends"][ordinal % len(self.marks["sends"])]
            mark = earlier["mark"]
        else:
            return None
        self.marks["probes"] += 1
        # Measure potential consumer entries when they are currently observable.
        leaves = [r for r in self.marks["leaves"] if self._available(r["gate"]) and not self._entry(r["gate"])]
        if leaves:
            leaf = leaves[ordinal % len(leaves)]
            expr, origin = leaf["gate"], leaf["gate_witness"]
        else:
            q = questions[ordinal % len(questions)]
            expr, origin = q["receiver"], q["latest_occurrence"]
        return self._send("probe", mark, expr, origin, earlier_send=earlier and earlier["request"])

    def propose(self, context):
        self.attempted_modes = []
        if (not self.current or not self.profile or self.trial or self.pending or self.next_joined
                or self.current["sequence"] <= self.decision_after_sequence
                or not context.get("contact_available", True)):
            return super().propose(context)
        self.marks["turns"] += 1
        waiting = self.marks["waiting"]
        heard = self.marks["heard"]
        self.marks["heard"] = None
        choice = None
        if waiting:
            self.marks["waiting"] = None
            leaf = waiting["leaf"]
            if self._live(waiting) and self._available(leaf["receiver"]):
                choice = self._trial_for("downstream", leaf["receiver"], leaf["step"], waiting["witness"],
                                         supplier=waiting["supplier"], gate=leaf["gate"], leaf=leaf)
            else:
                self.evidence("public-mark-ended", opportunity="waiting", reason="entry-expired", item=waiting)
        if heard and self._live(heard) and not choice and self.allow_mark_associations:
            for row in reversed(self.marks["responses"]):
                if (row["mark"] == heard["mark"] and row["sender"] == heard["sender"]
                        and self._available(row["receiver"])):
                    choice = self._trial_for("recipient", row["receiver"], row["step"], row["witness"],
                                             heard=heard, learned=row)
                    break
        if not choice and not heard and self.marks["turns"] % 8 == 0:
            choice = self._mark_turn()
        if not choice:
            choice = super().propose(context)
        if heard:
            self.evidence("public-mark-free-decision", heard=heard, proposal=choice and choice["proposal_id"],
                          trial=self.trial and self.trial["plan"]["id"], decision=(
                              "contact" if choice and "controls" in choice else "observe-or-hold"))
            if choice and "controls" in choice:
                self._selected_peer = (choice["proposal_id"], heard)
        return choice

    def note_contact(self, proposal, request, receipt=None):
        public = self.trial and self.trial["plan"].get("public_mark")
        heard = self._selected_peer
        heard = heard[1] if heard and heard[0] == proposal["proposal_id"] else None
        trial = self.trial and self.trial["plan"]["id"]
        if public or heard:
            remember(self.marks["issued"], {"request": request["request_id"], "trial": trial})
        if heard:
            step = {k: proposal[k] for k in ("controls", "duration_ms", "command") if k in proposal}
            self.evidence("public-mark-free-contact", heard=heard, trial=trial, step=step, request=request["request_id"])
        if public:
            self.evidence("public-mark-issued", trial=self.trial["plan"]["id"], request=request["request_id"],
                          dependency=public, receiver=self.trial["plan"]["receiver"])
        elif request["duration_ms"] > 0:
            self._drop("binding", "intervening-contact")
            gates = [(q["receiver"], q["latest_occurrence"]) for q in self._questions()
                     if self._entry(q["receiver"])]
            self.marks["binding"] = {"request": request["request_id"],
                "heard": heard,
                "gates": gates[:4], "step": {"controls": proposal["controls"], "duration_ms": request["duration_ms"]}}
        self._selected_peer = None
        return super().note_contact(proposal, request, receipt)

    def receipt(self, receipt, event_sequence=None):
        if receipt.get("terminal") and event_sequence is not None:
            matched = next((r for r in self.marks["issued"] if r["request"] == receipt.get("request_id")), None)
            if matched:
                self.evidence("public-mark-terminal", **matched, native_receipt=receipt,
                              receipt_sequence=event_sequence)
                self.marks["issued"].remove(matched)
        return super().receipt(receipt, event_sequence)

    def _learn(self, request, expr, witness, dose, receipt):
        binding = self.marks["binding"]
        if not binding or binding["request"] != request or not dose or not witness:
            return
        self.marks["binding"] = None
        row = {"request": request, "receipt": receipt, "dose": dose, "step": binding["step"],
               "receiver": expr, "witness": witness}
        if heard := binding["heard"]:
            response = {**row, "sender": heard["sender"], "mark": heard["mark"], "heard": heard["sequence"]}
            remember(self.marks["responses"], response)
            self.evidence("public-mark-association", response=response)
        for gate, before in binding["gates"]:
            if gate != expr:
                remember(self.marks["leaves"], {**row, "gate": gate, "gate_witness": before})
                break

    def _admit(self, sample, branch):
        super()._admit(sample, branch)
        if self.marks["binding"] and self.marks["binding"]["request"] == sample["request_id"]:
            for q in self._questions():
                if sample_match(sample, q["receiver"]):
                    self._learn(sample["request_id"], q["receiver"], [point(sample["start"]), point(sample["end"])],
                                sample["actual_duration_ms"], sample["receipt_event_sequence"])
                    break

    def _track_window(self, t, cur, frame):
        result = super()._track_window(t, cur, frame)
        if t["plan"]["mode"] == "mark-supply" and t["window"]["observed"] and not t["window"]["missing"]:
            return "occurred"
        return result

    def _assess(self, t, status, reason, **kwargs):
        super()._assess(t, status, reason, **kwargs)
        plan = t["plan"]
        proof = plan.get("public_mark")
        request = t["requests"][-1] if t["requests"] else None
        receipt = t["receipts"][-1] if t["receipts"] else {}
        window = t.get("window") or {}
        witnesses = window.get("witnesses") or []
        witness = witnesses[0] if witnesses else []
        if not proof:
            if status == "occurred" and len(t["requests"]) == 1:
                self._learn(request, plan["receiver"], witness, receipt.get("applied_duration_ms"), receipt.get("event_sequence"))
            return
        self.evidence("public-mark-assessed", trial=plan["id"], request=request, dependency=proof,
                      receiver=plan["receiver"], horizon=plan["horizon_seconds"], status=status, reason=reason,
                      receipt=receipt, witness=witness)
        if proof["role"] in ("probe", "supply") and receipt.get("command_dispatched") and receipt.get("status") == "applied":
            remember(self.marks["sends"], {"mark": proof["mark"], "request": request, "receipt": receipt["event_sequence"],
                                          "receiver": plan["receiver"], "status": status, "witness": witness})
            if proof["role"] == "supply" and status == "occurred" and witness:
                self.marks["waiting"] = {"supplier": plan["id"], "leaf": proof["leaf"], "witness": witness,
                    "scope": plan["scope"], "until": repr(float(witness[-1]["source_time"]) + ENTRY_AGE)}
