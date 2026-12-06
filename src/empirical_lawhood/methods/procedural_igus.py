# SPDX-License-Identifier: MPL-2.0
"""Scoped return to a blocked inquiry and prospective tests of component necessity."""

from copy import deepcopy

from empirical_lawhood.methods import component_inquiry as omission
from empirical_lawhood.methods.online_contacts import construct
from empirical_lawhood.methods.online_el import _question_identity
from empirical_lawhood.methods.online_graining import INSTRUMENT as SITUATED_INSTRUMENT
from empirical_lawhood.methods.online_procedures import AFTER, DURING, identity
from empirical_lawhood.methods.online_receivers import LEASE_SECONDS, expressions, scope
from empirical_lawhood.methods.scene_attention import QuestionSceneAgenda
from empirical_lawhood.methods.situated_igus import SituatedIGUS

PROFILE = "participant-procedure-omission-v1"
INSTRUMENT = {
    **SITUATED_INSTRUMENT,
    "identity": PROFILE,
    "parent_instrument": SITUATED_INSTRUMENT["identity"],
    "reacquisition": "one reservation for the next numeric service turn and one ordered or overlay turn on "
    "the original question; six source seconds per leg; reuse requires the fresh receipt",
    "scene_lease": "one existing row tenure globally from nomination through the first selected window, at most six source seconds",
    "component_omission": omission.RULE,
}


class ProceduralIGUS(SituatedIGUS):
    schema = "el.online-organization.v7"
    proposal_schema = "el.online-inquiry-proposal.v7"
    allow_reacquisition = True
    allow_omission = True

    def __init__(self, state=None):
        super().__init__(state)
        agenda = (
            deepcopy(state["receiver_engine"]["agenda"])
            if state
            else self.agenda.state()
        )
        self.agenda = QuestionSceneAgenda(agenda, self.evidence)
        saved = deepcopy((state or {}).get("procedure_inquiry", {}))
        self.return_work = saved.get("return_work")
        self.omission = saved.get("omission")
        self.nominations = saved.get("nominations", 0)
        self.last_reserved_service = saved.get("last_reserved_service", -10)
        if self.omission:
            inquiry = self.omission
            if (
                identity("omission", inquiry["definition"]) != inquiry["id"]
                or not 0 <= inquiry["assigned"] <= omission.MAX_ATTEMPTS + 1
                or inquiry["ready"] != (len(inquiry["supporting_pairs"]) == 2)
                or not set(inquiry["supporting_pairs"])
                <= {"full/omitted", "omitted/full"}
            ):
                raise ValueError("invalid bounded omission inquiry")
            for order, pair in inquiry["supporting_pairs"].items():
                if (
                    len(pair) != 2
                    or "/".join(r["arm"] for r in pair) != order
                    or pair[0]["end"] > pair[1]["start"]["sequence"]
                    or omission.compare(*pair, len(inquiry["definition"]["steps"]))
                    != "both-occurred"
                ):
                    raise ValueError("invalid retained positive omission witnesses")
        if self.trial and self.trial["plan"].get("component_comparison"):
            p = self.trial["plan"]
            c = p["component_comparison"]
            if (
                not self.omission
                or self.omission["id"] != c["id"]
                or c["arm"] not in ("full", "omitted")
                or omission.arm_steps(self.omission["definition"], c["arm"])
                != p["steps"]
            ):
                raise ValueError(
                    "component assignment differs from its frozen controls"
                )

    def checkpoint_fields(self):
        return {
            **super().checkpoint_fields(),
            "procedure_inquiry": {
                "return_work": self.return_work,
                "omission": self.omission,
                "nominations": self.nominations,
                "last_reserved_service": self.last_reserved_service,
            },
        }

    def _end_return(self, reason, **fields):
        if self.return_work:
            self.evidence(
                "prerequisite-return-ended",
                reservation=self.return_work,
                reason=reason,
                **fields,
            )
            self.return_work = None

    def _end_omission(self, reason):
        if self.omission:
            self.evidence(
                "component-inquiry-ended",
                comparison=self.omission["id"],
                reason=reason,
                pending_arm=self.omission["first_arm"],
                attempts=self.omission["assigned"],
                supporting_pairs=self.omission["supporting_pairs"],
            )
            self.omission = None

    def continuity_break(self, reason):
        # Close an assigned arm before clearing the comparison that owns it.
        super().continuity_break(reason)
        self._end_return(str(reason))
        self._end_omission(str(reason))

    def close_window(self, reason):
        super().close_window(reason)
        self._end_return(str(reason))
        self._end_omission(str(reason))
        self.agenda.release(str(reason))

    def _open_question(
        self,
        controls,
        receiver,
        reason,
        *,
        family=0,
        source_sequence=None,
        origin=None,
        record_distinction=None,
    ):
        q = super()._open_question(
            controls,
            receiver,
            reason,
            family=family,
            source_sequence=source_sequence,
            origin=origin,
            record_distinction=record_distinction,
        )
        if (
            not self.allow_reacquisition
            or not origin
            or "blocked_question" not in origin
            or origin["sequence"] != self.current["sequence"]
        ):
            return q
        key = _question_identity(controls, receiver, family, origin, record_distinction)
        if self.return_work and self.return_work["question"] == key:
            return q
        if self.return_work or (not q and key not in self.numeric_waiting):
            self.evidence(
                "prerequisite-reservation-declined",
                question=key,
                reason="occupied" if self.return_work else "queue-full",
            )
            return q
        self.return_work = {
            "question": key,
            "blocked": origin["blocked_question"],
            "mode": origin["mode"],
            "scope": scope(self.current),
            "continuity": self.breaks,
            "nomination": origin["sequence"],
            "earlier_request": origin["earlier_request"],
            "phase": "offered",
            "until": repr(float(self.current["source_time"]) + LEASE_SECONDS),
        }
        self.evidence("prerequisite-reserved", reservation=self.return_work)
        return q

    def _select_work(self, candidates, duration_ms=64):
        ticket = self.return_work
        if (
            not self.allow_reacquisition
            or not ticket
            or ticket["phase"] != "offered"
            or self.next_joined
            or (self.service - 1) % 3
            or self.service - self.last_reserved_service < 6
            or self.current["sequence"] <= ticket["nomination"]
        ):
            return super()._select_work(candidates, duration_ms)
        key = ticket["question"]
        q = self.work_questions.get(key)
        displaced = None
        if q is None and key in self.numeric_waiting:
            queued = self.numeric_waiting.pop(key)
            if len(self.work_questions) == self.question_limit:
                victim = min(
                    self.work_questions.values(),
                    key=lambda v: (
                        v["status"] == "open" and not v.get("issued"),
                        v["last_selected"],
                        v["id"],
                    ),
                )
                displaced = victim["id"]
                del self.work_questions[displaced]
                if victim["status"] == "open":
                    self.numeric_waiting[displaced] = {
                        **victim,
                        "queued_at": self.current["source_time"],
                        "occurrences": 1,
                    }
            fields = (
                "controls",
                "receiver",
                "reason",
                "family",
                "origin",
                "record_distinction",
            )
            q = super()._open_question(**{k: queued[k] for k in fields})
        if (
            q is None
            or q["status"] != "open"
            or self.current["values"][q["receiver"]] is None
            or not self._records_met(q)
        ):
            self._end_return("numerical-question-or-support-unavailable")
            return super()._select_work(candidates, duration_ms)
        q["last_selected"] = self.serial + 1
        q["attempts"] += 1
        self.activity_cursor = 1
        ticket["phase"] = "measuring"
        self.last_reserved_service = self.service
        self.evidence(
            "prerequisite-early-service",
            question=key,
            displaced=displaced,
            origin=ticket["blocked"],
        )
        return q["controls"], "observe-recorded-relation", None, None, q

    def _service_numeric_queue(self):
        # A displaced open question keeps its service history when its ordinary slot returns.
        displaced = {
            k: q for k, q in self.numeric_waiting.items() if "last_selected" in q
        }
        super()._service_numeric_queue()
        for key in displaced.keys() & self.work_questions.keys():
            q = self.work_questions[key]
            for field in ("last_selected", "issued", "attempts", "operation_id"):
                if field in displaced[key]:
                    q[field] = displaced[key][field]

    def _admit(self, sample, branch):
        super()._admit(sample, branch)
        ticket = self.return_work
        origin = sample.get("prerequisite")
        if (
            ticket
            and origin
            and ticket["phase"] in ("offered", "measuring")
            and origin["sequence"] == ticket["nomination"]
            and origin["blocked_question"] == ticket["blocked"]
            and scope(sample["start"]) == ticket["scope"]
            and ticket["continuity"] == self.breaks
        ):
            if float(sample["end"]["source_time"]) >= float(ticket["until"]):
                self._end_return(
                    "measurement-after-deadline", request=sample["request_id"]
                )
            else:
                ticket.update(
                    phase="return",
                    request=sample["request_id"],
                    receipt=sample["receipt_event_sequence"],
                    until=repr(float(sample["end"]["source_time"]) + LEASE_SECONDS),
                )
                self.evidence("prerequisite-measured-for-return", reservation=ticket)
        if branch == "numerical":
            self.evidence(
                "numerical-contact-measured",
                request=sample["request_id"],
                controls=sample["controls"],
                start=sample["start"],
                previous=sample.get("previous"),
                end=sample["end"],
                horizon=sample["elapsed"],
                receipt=sample["receipt_event_sequence"],
                requested=sample["requested_duration_ms"],
                dose=sample["actual_duration_ms"],
            )

    def receipt(self, receipt, event_sequence=None):
        pending = self.pending
        super().receipt(receipt, event_sequence)
        if (
            pending
            and self.pending is None
            and self.return_work
            and pending["question_id"] == self.return_work["question"]
        ):
            self._end_return(
                "delivery-unavailable",
                request=pending.get("request_id"),
                receipt=event_sequence,
                disposition=receipt.get("status"),
            )

    def _return_to_question(self, ticket, scheduled):
        q = self.agenda.questions.get(ticket["blocked"])
        if q is None or not self.agenda.in_scope(q, self.current):
            self._end_return("originating-question-unavailable")
            return None
        if any(self._baseline(term) is None for term in expressions(q["receiver"])):
            self._end_return("originating-receiver-unavailable")
            return None
        rows = self.construction_samples
        fresh = next((s for s in rows if s["request_id"] == ticket["request"]), None)
        mode = ticket["mode"]
        ordinal = self.mode_uses.get(mode, 0)
        if fresh:
            for other in reversed(rows):
                if other is fresh:
                    continue
                # Try the fresh operand in both parent roles, using the original construction rules.
                for operands in ([other, fresh], [fresh, other]):
                    design = construct(
                        mode,
                        q,
                        operands,
                        self.current,
                        self.channel_kinds,
                        self.controls,
                        self.profile,
                        ordinal,
                        situated=True,
                    )
                    if design is None:
                        continue
                    receiver, steps, parents = design
                    if any(
                        self._baseline(term) is None for term in expressions(receiver)
                    ):
                        continue
                    phase = (
                        DURING
                        if ordinal % 2 and receiver["test"] != "followed-by"
                        else AFTER
                    )
                    proposal = self._seal_trial(
                        mode, q, receiver, steps, parents, q["horizon"], phase
                    )
                    self._end_return(
                        "used-by-origin",
                        trial=self.trial["plan"]["id"],
                        scheduled=scheduled,
                        parents=[p["request_id"] for p in parents],
                    )
                    return proposal
        self._end_return(
            "no-compatible-second-parent" if fresh else "measured-parent-evicted",
            scheduled=scheduled,
        )
        return None

    def _component_turn(self, mode):
        if self.omission:
            d = self.omission["definition"]
            if mode != d["service_mode"]:
                return None
            q = self.agenda.questions.get(d["question"])
            if not q or not self.agenda.in_scope(q, self.current):
                self.evidence(
                    "component-opportunity",
                    comparison=self.omission["id"],
                    disposition="question-unavailable",
                )
                return None
            if omission.support(self, d["receiver"], d["gate"]) != d["entry"]:
                self.evidence(
                    "component-opportunity",
                    comparison=self.omission["id"],
                    disposition="entry-unavailable",
                )
                return None
            if d["procedure"] and d["procedure"] not in self.procedures.records:
                self._end_omission("origin-procedure-evicted")
                return None
        else:
            qs = sorted(
                self.agenda.questions.values(),
                key=lambda q: (
                    q["last_selected"],
                    q["origin"][-1]["sequence"],
                    q["id"],
                ),
            )
            for q in qs:
                if not self.agenda.in_scope(q, self.current):
                    continue
                seed = omission.nomination(self, mode, q, self.mode_uses.get(mode, 0))
                if seed and (
                    case := omission.new_inquiry(self, mode, q, seed, self.nominations)
                ):
                    self.omission = case
                    self.nominations += 1
                    self.evidence(
                        "component-inquiry-nominated",
                        comparison=case["id"],
                        definition=case["definition"],
                    )
                    break
            else:
                self.evidence(
                    "component-opportunity",
                    service=mode,
                    disposition="no-supported-compound-origin",
                )
                return None
        return omission.select_arm(self, self.omission, q)

    def _choose_trial(self, mode):
        ticket = self.return_work
        if (
            self.allow_reacquisition
            and ticket
            and ticket["phase"] == "return"
            and mode in ("ordered", "overlay")
        ):
            proposal = self._return_to_question(ticket, mode)
            if proposal:
                self.attempted_modes.append(
                    {
                        "mode": mode,
                        "examined": [[ticket["blocked"], True]],
                        "reservation": "return",
                    }
                )
                return proposal
        if self.allow_omission and mode in ("procedure-test", "parameter"):
            proposal = self._component_turn(mode)
            if proposal:
                self.attempted_modes.append(
                    {
                        "mode": mode,
                        "examined": [[self.trial["plan"]["question_id"], True]],
                        "comparison": self.omission["id"],
                    }
                )
                return proposal
        return super()._choose_trial(mode)

    def _seal_trial(self, *args, **kwargs):
        p = super()._seal_trial(*args, **kwargs)
        self.agenda.selected(self.trial["plan"])
        return p

    def _assess(self, t, status, reason, *, consumer=False, supplier=False):
        super()._assess(t, status, reason, consumer=consumer, supplier=supplier)
        plan = t["plan"]
        if self.agenda.lease and self.agenda.lease["trial"] == plan["id"]:
            self.agenda.release(status)
        c = plan.get("component_comparison")
        if c is None:
            return
        inquiry = self.omission
        row = omission.result(self, t, status, reason)
        self.evidence("component-arm-assessed", assignment=c, result=row)
        if c["role"] == "use-supported-simplification":
            exposures = [
                r for pair in inquiry["supporting_pairs"].values() for r in pair
            ]
            mismatch = next(
                (
                    v
                    for r in exposures
                    if (v := omission.exposure_difference(r, row, len(plan["steps"])))
                ),
                None,
            )
            self.evidence(
                "component-simplification-use",
                comparison=c["id"],
                trial=plan["id"],
                result=status,
                exposure=mismatch or "matched",
                requests=row["requests"],
            )
            self._end_omission("simpler-use-" + (mismatch or status))
            return
        first = inquiry["first_arm"]
        if first is None:
            inquiry["first_arm"] = row
            return
        inquiry["first_arm"] = None
        paired = omission.compare(first, row, len(plan["steps"]))
        opposite = "omitted/full" if c["order"] == "full/omitted" else "full/omitted"
        other = inquiry["supporting_pairs"].get(opposite, [])
        if paired == "both-occurred" and any(
            omission.exposure_difference(x, y, len(plan["steps"]))
            for x in other
            for y in (first, row)
        ):
            paired = "positive-at-different-exposure"
        self.evidence(
            "component-pair-assessed",
            comparison=c["id"],
            order=c["order"],
            result=paired,
            arms=[first, row],
        )
        if paired == "discordant":
            self._end_omission("matched-counterexample")
        elif paired == "both-occurred":
            inquiry["supporting_pairs"][c["order"]] = [first, row]
            if len(inquiry["supporting_pairs"]) == 2:
                inquiry["ready"] = True
                self.evidence(
                    "component-simplification-supported",
                    comparison=c["id"],
                    pairs=inquiry["supporting_pairs"],
                )
        if (
            self.omission
            and inquiry["assigned"] >= omission.MAX_ATTEMPTS
            and not inquiry["ready"]
        ):
            self._end_omission("assignment-limit")

    def propose(self, context):
        if self.current:
            now = float(self.current["source_time"])
            if self.return_work and now >= float(self.return_work["until"]):
                self._end_return("source-time-limit")
            if self.omission and not (
                self.trial and self.trial["plan"].get("component_comparison")
            ):
                if (
                    now
                    - float(self.omission["definition"]["nomination"]["source_time"])
                    >= omission.MAX_AGE
                ):
                    self._end_omission("source-time-limit")
        return super().propose(context)
