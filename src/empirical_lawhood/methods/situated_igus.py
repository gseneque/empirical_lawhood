# SPDX-License-Identifier: MPL-2.0
"""A situated EL participant with bounded, witnessed alternatives for later use."""

from collections import deque
from copy import deepcopy
from statistics import median

from empirical_lawhood.methods.online_contacts import construct
from empirical_lawhood.methods.online_el import _canonical, _question_identity
from empirical_lawhood.methods.online_graining import (
    PARENT_LIMIT,
    PARTNER_FAMILY,
    TIMED_FAMILY,
    SituatedAgenda,
    TimedHistory,
    previous_at,
)
from empirical_lawhood.methods.online_igus import OnlineIGUS
from empirical_lawhood.methods.online_procedures import choose_consumer
from empirical_lawhood.methods.online_receivers import (
    DEFERRED_SECONDS,
    LEASE_SECONDS,
    MAX_BLIND_SECONDS,
    scope,
)


class SituatedIGUS(OnlineIGUS):
    schema = "el.online-organization.v6"
    proposal_schema = "el.online-inquiry-proposal.v6"

    def __init__(self, state=None):
        super().__init__(state)
        self.agenda = SituatedAgenda(
            self.agenda.state()
            if not state
            else deepcopy(state["receiver_engine"]["agenda"])
        )
        saved = deepcopy((state or {}).get("situated", {}))
        parents = saved.get("parents", [])
        if len(parents) > PARENT_LIMIT or len(
            {r["request_id"] for r in parents}
        ) != len(parents):
            raise ValueError("invalid chronological parent register")
        self.parents = deque(parents, maxlen=PARENT_LIMIT)
        self.timeline = TimedHistory(saved.get("observations", ()))
        self.parameter = saved.get("parameter")
        self.scene_start = saved.get("scene_start", {})
        self.continuous_entries = saved.get("continuous_entries", {})
        self.evidence_recorder = None
        self.attempted_modes = []
        self._cached_parents = None
        self._renewed_origin = saved.get("renewed_origins", [])
        if len(self._renewed_origin) > self.question_limit + 16 + 32:
            raise ValueError(
                "renewal history exceeds reachable question and operation identities"
            )
        # References to numerical contacts must resolve after a cold start.
        self.construction_samples

    def checkpoint_fields(self):
        return {
            **super().checkpoint_fields(),
            "situated": {
                "parents": list(self.parents),
                "observations": list(self.timeline.rows),
                "parameter": self.parameter,
                "scene_start": self.scene_start,
                "continuous_entries": self.continuous_entries,
                "renewed_origins": self._renewed_origin,
            },
        }

    def evidence(self, kind, **fields):
        if self.evidence_recorder is not None:
            self.evidence_recorder(
                _canonical(
                    {
                        "kind": kind,
                        "cutoff": self.last_input_sequence,
                        "continuity": self.breaks,
                        **fields,
                    }
                )
            )

    @property
    def construction_samples(self):
        if self._cached_parents is None:
            numerical = {s["request_id"]: s for s in self.samples}
            self._cached_parents = [
                r["sample"] if "sample" in r else numerical[r["request_id"]]
                for r in self.parents
            ]
        return self._cached_parents

    def _admit(self, sample, branch):
        rid = sample["request_id"]
        if any(row["request_id"] == rid for row in self.parents):
            return
        entry = {"request_id": rid, "branch": branch}
        if branch == "parameter":
            entry["sample"] = sample
        evicted = (
            self.parents[0]["request_id"] if len(self.parents) == PARENT_LIMIT else None
        )
        self.parents.append(entry)
        self._cached_parents = None
        self.evidence(
            "parent-admitted",
            branch=branch,
            request_id=rid,
            evicted=evicted,
            start=sample["start"]["sequence"],
            end=sample["end"]["sequence"],
            receipt=sample["receipt_event_sequence"],
            dose=sample["actual_duration_ms"],
            prerequisite=sample.get("prerequisite"),
        )

    def _scene_at(self, current):
        now = float(current["source_time"])
        return {
            name: [p[1], p[3]]
            for name, p in self.agenda.relative_sources.items()
            if 0 <= now - float(p[3]["source_time"]) <= MAX_BLIND_SECONDS
        }

    @staticmethod
    def _scene_changes(before, after):
        return [
            {
                "source": name,
                "before": a,
                "after": after[name][0],
                "origin": [ref, after[name][1]],
            }
            for name, (a, ref) in before.items()
            if name in after
            and ref["sequence"] < after[name][1]["sequence"]
            and a != after[name][0]
        ]

    def _lag(self):
        if self.current:
            times = [
                float(s["elapsed"])
                for s in self.samples
                if scope(s["start"]) == scope(self.current)
            ]
            if times:
                return repr(max(0.25, min(2.0, median(times))))
        return None

    def consume(self, event):
        previous_count = self.transitions
        previous_pending = self.pending
        super().consume(event)
        sensory = event.get("sensory")
        if not sensory:
            return
        self.continuous_entries = sensory.get("continuous_entries", {})
        self.timeline.append(self.current)
        if self.transitions > previous_count:
            sample = self.samples[-1]
            sample["scene_changes"] = self._scene_changes(
                self.scene_start, self._scene_at(self.current)
            )
            self.scene_start = {}
            if previous_pending and previous_pending.get("timed_witness"):
                sample["timed_witness"] = previous_pending["timed_witness"]
            if previous_pending and previous_pending.get("prerequisite"):
                sample["prerequisite"] = previous_pending["prerequisite"]
            self._admit(sample, "numerical")
            self._nominate_refinement(sample)
        p = self.parameter
        if (
            p
            and p.get("receipt")
            and self.current["sequence"] > p["receipt"]["event_sequence"]
        ):
            start, end = p["start"], self.current
            elapsed = float(end["source_time"]) - float(start["source_time"])
            native_receipt = p["receipt"].get("sequence")
            follows_receipt = (
                native_receipt is None
                or end.get("native_sequence") is None
                or end["native_sequence"] > native_receipt
            )
            if scope(start) == scope(end) and elapsed > 0 and follows_receipt:
                r = p["receipt"]
                sample = {
                    "start": start,
                    "end": end,
                    "elapsed": repr(elapsed),
                    "controls": p["controls"],
                    "actual_duration_ms": r["applied_duration_ms"],
                    "requested_duration_ms": r["requested_duration_ms"],
                    "request_id": r["request_id"],
                    "receipt_event_sequence": r["event_sequence"],
                    "proposal_id": p["proposal_id"],
                    "scene_changes": self._scene_changes(
                        p["scene_start"], self._scene_at(end)
                    ),
                }
                if p.get("window_evidence"):
                    sample["window_evidence"] = p["window_evidence"]
                sample["membership_changes"] = self._membership_changes(
                    p["collections"], end
                )
                self._admit(sample, "parameter")
                self.parameter = None

    def _nominate_refinement(self, sample):
        """Find two factual endpoints that agree at the selected channel and disagree at its receiver."""
        opened = sorted(self.work_questions.values(), key=self._question_order)
        for q in opened:
            if (
                q["family"] != 0
                or q["controls"] != sample["controls"]
                or q["status"] in ("awaiting-fresh-context",)
            ):
                continue
            i = q["receiver"]
            v = sample["start"]["values"][i]
            end = sample["end"]["values"][i]
            op = self.repertoire.get(q.get("operation_id"))
            if (
                v is None
                or end is None
                or op is None
                or any(op["scope"][k] != sample["start"][k] for k in op["scope"])
            ):
                continue
            if any(
                other["origin"].get("refines") == q["id"]
                for other in (
                    *self.work_questions.values(),
                    *self.numeric_waiting.values(),
                )
            ):
                continue
            tol = 0.01 * float(op["model"]["scale"][i])
            for old in reversed(self.samples):
                if (
                    sample is old
                    or old["controls"] != sample["controls"]
                    or scope(old["start"]) != scope(sample["start"])
                    or old["actual_duration_ms"] != sample["actual_duration_ms"]
                    or old["requested_duration_ms"] != sample["requested_duration_ms"]
                    or abs(float(old["elapsed"]) - float(sample["elapsed"])) > 0.010
                    or old["start"]["values"][i] != v
                    or old["end"]["values"][i] is None
                    or abs(self._delta(end, old["end"]["values"][i], i)) <= tol
                ):
                    continue
                lag = (sample.get("timed_witness") or {}).get("target_seconds")
                a, b = previous_at(old, lag), previous_at(sample, lag)
                if (
                    a
                    and b
                    and a["values"][i] is not None
                    and b["values"][i] is not None
                    and a["values"][i] != b["values"][i]
                ):
                    family = TIMED_FAMILY
                else:
                    j = next(
                        (
                            j
                            for j, (x, y) in enumerate(
                                zip(
                                    old["start"]["values"],
                                    sample["start"]["values"],
                                    strict=True,
                                )
                            )
                            if j != i and x is not None and y is not None and x != y
                        ),
                        None,
                    )
                    if j is None:
                        continue
                    family, lag = PARTNER_FAMILY + j, None
                origin = {
                    "sequence": sample["end"]["sequence"],
                    "source_sha256": sample["end"]["payload_sha256"],
                    "scope": {k: sample["end"][k] for k in ("clock_id", "context_id")},
                    "refines": q["id"],
                    "refinement_root": q["origin"].get("refinement_root", q["id"]),
                    "basis_operation": op["id"],
                    "receiver_tolerance": repr(tol),
                    "witnesses": [old["request_id"], sample["request_id"]],
                    "lookback_seconds": lag,
                }
                self._open_question(
                    q["controls"],
                    i,
                    "Matched contacts distinguished a candidate description for this receiver.",
                    family=family,
                    origin=origin,
                    record_distinction=q["record_distinction"],
                )
                self.evidence(
                    "description-nominated",
                    origin=origin,
                    family=family,
                    receiver=i,
                    tolerance=tol,
                )
                return

    def _consumer(self, record, questions):
        return choose_consumer(
            record,
            questions,
            self.construction_samples,
            self.current,
            self._baseline,
            continuous={**self.continuous_entries, **dict.fromkeys(self.agenda.relative_sources)},
        )

    def _model_previous(self, model):
        if model.get("lookback_seconds") is None:
            return self.previous
        w = self.timeline.witness(self.current, model["lookback_seconds"])
        return w["observation"] if w else None

    def _anchor_previous(self, question, sample):
        return (
            previous_at(sample, question["origin"].get("lookback_seconds"))
            if question["family"] == TIMED_FAMILY
            else sample["previous"]
        )

    def _transferable(self, model, question):
        return super()._transferable(model, question) and model.get(
            "lookback_seconds"
        ) == question["origin"].get("lookback_seconds")

    def fit_description(self, receiver, family, lag=None):
        if family < TIMED_FAMILY:
            return self._fit(receiver, family)
        indices = [receiver]
        rows = self.samples
        timed = family == TIMED_FAMILY
        if timed:
            if lag is None:
                return None
            rows = [
                {**s, "previous": prior}
                for s in self.samples
                if (prior := previous_at(s, lag)) is not None
            ]
        else:
            partner = family - PARTNER_FAMILY
            if not 0 <= partner < len(self.channel_ids) or partner == receiver:
                raise ValueError("invalid complementary coordinate")
            indices.append(partner)
        model = self._fit(
            receiver, family, rows=rows, indices=indices, history_enabled=timed
        )
        if model is not None and timed:
            model["lookback_seconds"] = lag
        return model

    def _fit_question(self, question):
        return self.fit_description(
            question["receiver"],
            question["family"],
            question["origin"].get("lookback_seconds"),
        )

    def _assess(self, t, status, reason, *, consumer=False, supplier=False):
        super()._assess(t, status, reason, consumer=consumer, supplier=supplier)
        if t["plan"]["mode"] != "parameter" or not t["requests"]:
            return
        p = t["plan"]
        win = {
            "trial_id": p["id"],
            "receiver": p["receiver"],
            "phase": p["observation_phase"],
            "horizon": p["horizon_seconds"],
            "status": status,
            "sequence": self.last_input_sequence,
            "witnesses": (t.get("window") or {}).get("witnesses", []),
        }
        rid = t["requests"][0]
        if self.parameter and self.parameter["request_id"] == rid:
            self.parameter["window_evidence"] = win
        else:
            row = next(
                (r for r in reversed(self.parents) if r["request_id"] == rid), None
            )
            if row:
                row["sample"]["window_evidence"] = win

    def note_contact(self, proposal, request, receipt=None):
        if self.parameter is not None:
            self.evidence(
                "parent-unavailable",
                request_id=self.parameter["request_id"],
                reason="intervening-contact",
            )
            self.parameter = None
        if self.trial and self.trial["plan"]["mode"] == "parameter":
            self.parameter = {
                "start": self.current,
                "scene_start": self._scene_at(self.current),
                "collections": {
                    k: v
                    for k, v in self.agenda.collections.items()
                    if 0
                    <= float(self.current["source_time"])
                    - float(v["point"]["source_time"])
                    <= MAX_BLIND_SECONDS
                },
                "proposal_id": proposal["proposal_id"],
                "controls": proposal["controls"],
                "request_id": request["request_id"],
            }
        elif self.trial is None:
            self.scene_start = self._scene_at(self.current)
        super().note_contact(proposal, request, receipt)

    def receipt(self, receipt, event_sequence=None):
        p = self.parameter
        if p and self.trial and receipt.get("request_id") == p["request_id"]:
            t = self.trial
            expected = t["plan"]["steps"][t["stage"]]["duration_ms"]
            if (
                receipt.get("request_sequence") == t.get("request_sequence")
                and receipt.get("requested_duration_ms") == expected
                and receipt.get("terminal") is True
            ):
                dose = receipt.get("applied_duration_ms")
                if (
                    receipt.get("status") in ("applied", "partially_applied")
                    and type(dose) is int
                    and 0 < dose <= expected
                    and receipt.get("control_values_received") is True
                    and type(event_sequence) is int
                ):
                    p["receipt"] = {**receipt, "event_sequence": event_sequence}
                else:
                    self.parameter = None
        super().receipt(receipt, event_sequence)

    def continuity_break(self, reason):
        if self.parents:
            self.evidence(
                "construction-scope-ended",
                reason=reason,
                removed=[r["request_id"] for r in self.parents],
            )
        super().continuity_break(reason)
        self.timeline.rows.clear()
        self.parents.clear()
        self.samples.clear()
        self._cached_parents = None
        self.scene_start = {}
        self.parameter = None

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
        if origin and "parent_operation_id" in origin and "refines" not in origin:
            parent = self.repertoire.get(origin["parent_operation_id"])
            if parent:
                origin = {
                    **origin,
                    "refines": parent["question_id"],
                    "refinement_root": parent["question_origin"].get(
                        "refinement_root", parent["question_id"]
                    ),
                }
        old = set(self.work_questions)
        prior_waiting = set(self.numeric_waiting)
        old_q = (
            None
            if origin is None
            else self.work_questions.get(
                _question_identity(
                    controls, receiver, family, origin, record_distinction
                )
            )
        )
        q = super()._open_question(
            controls,
            receiver,
            reason,
            family=family,
            source_sequence=source_sequence,
            origin=origin,
            record_distinction=record_distinction,
        )
        if q and old_q and q is not old_q:
            q["issued"] = old_q.get("issued", 0)
            if "renewed_until" in old_q:
                q["renewed_until"] = old_q["renewed_until"]
        if (
            old - self.work_questions.keys()
            or self.numeric_waiting.keys() - prior_waiting
        ):
            self.evidence(
                "question-capacity",
                removed=sorted(old - self.work_questions.keys()),
                waiting=sorted(self.numeric_waiting.keys() - prior_waiting),
                admitted=q["id"] if q else None,
            )
        return q

    def _service_numeric_queue(self):
        now = float(self.current["source_time"])
        active = self.work_questions
        waiting = self.numeric_waiting
        for question in active.values():
            if "renewed_until" in question and now >= float(question["renewed_until"]):
                question.pop("renewed_until")
        reachable = (
            set(active)
            | set(waiting)
            | {op["question_id"] for op in self.repertoire.values()}
        )
        self._renewed_origin = [qid for qid in self._renewed_origin if qid in reachable]
        old = set(active)
        available = [
            key
            for key, q in waiting.items()
            if now - float(q["queued_at"]) < DEFERRED_SECONDS
        ]
        if available and len(active) == self.question_limit:
            due = sorted(
                (
                    q
                    for q in active.values()
                    if q["status"] != "open"
                    or now - float(q["admitted_at"]) >= LEASE_SECONDS
                ),
                key=lambda q: (q["source_input_sequence"], q["id"]),
            )
            for q in due:
                if (
                    q["status"] != "open"
                    or q.get("issued", 0)
                    or q["id"] in self._renewed_origin
                    or self.current["values"][q["receiver"]] is None
                    or not self._records_met(q)
                ):
                    break
                q["admitted_at"] = self.current["source_time"]
                q["renewed_until"] = repr(now + LEASE_SECONDS)
                self._renewed_origin.append(q["id"])
                self.evidence(
                    "question-renewed",
                    question=q["id"],
                    until=q["renewed_until"],
                    waiting=available,
                    reference_victim=q["id"],
                )
                break
        super()._service_numeric_queue()
        if old - active.keys():
            self.evidence(
                "queue-replacement",
                removed=sorted(old - active.keys()),
                admitted=sorted(active.keys() - old),
            )

    @staticmethod
    def _question_order(item):
        return (
            not bool(item.get("renewed_until") and not item.get("issued")),
            *OnlineIGUS._question_order(item),
        )

    def _select_work(self, candidates, duration_ms=64):
        if any(
            q.get("renewed_until")
            and not q.get("issued")
            and q["status"] == "open"
            and float(self.current["source_time"]) < float(q["renewed_until"])
            for q in self.work_questions.values()
        ):
            self.activity_cursor = 0
        return super()._select_work(candidates, duration_ms)

    def _construct(self, mode, question, ordinal):
        result = construct(
            mode,
            question,
            self.construction_samples,
            self.current,
            self.channel_kinds,
            self.controls,
            self.profile,
            ordinal,
            situated=True,
        )
        if self.attempted_modes:
            self.attempted_modes[-1]["examined"].append([question["id"], bool(result)])
        return result

    def _choose_trial(self, mode):
        self.attempted_modes.append({"mode": mode, "examined": []})
        proposal = super()._choose_trial(mode)
        if proposal is None and mode in ("ordered", "overlay"):
            self._missing_parent(mode)
        return proposal

    def _missing_parent(self, mode):
        examined = self.attempted_modes[-1]["examined"]
        if not examined:
            return
        existing = {
            tuple(sorted((k, float(v)) for k, v in s["controls"].items() if float(v)))
            for s in self.construction_samples
            if any(map(float, s["controls"].values()))
        }
        if len(existing) >= 2:
            return
        target = examined[0][0]
        shortage = {
            "question": target,
            "mode": mode,
            "distinct_local_inputs": len(existing),
        }
        if any(
            q["origin"].get("blocked_question") == target
            for q in (*self.work_questions.values(), *self.numeric_waiting.values())
        ):
            self.evidence(
                "prerequisite-outstanding",
                **shortage,
                reason="reacquisition-already-offered",
            )
            return
        for _, rec in sorted(
            self.procedures.records.items(),
            key=lambda item: (-item[1]["formed"], item[0]),
        ):
            definition = rec["definition"]
            for step, measured in zip(
                definition["steps"], definition["parents"], strict=True
            ):
                key = tuple(
                    sorted(
                        (k, float(v)) for k, v in step["controls"].items() if float(v)
                    )
                )
                source = measured["expression"]["source"]
                if not key or key in existing or source not in self.channel_ids:
                    continue
                i = self.channel_ids.index(source)
                if (
                    self.channel_kinds[i]["kind"] not in ("periodic", "numeric")
                    or self.current["values"][i] is None
                ):
                    continue
                origin = {
                    "sequence": self.current["sequence"],
                    "source_sha256": self.current["payload_sha256"],
                    "scope": {k: self.current[k] for k in ("clock_id", "context_id")},
                    "blocked_question": target,
                    "mode": mode,
                    "earlier_request": measured["request_id"],
                    "earlier_receipt": measured["receipt_sequence"],
                }
                offered = self._open_question(
                    step["controls"],
                    i,
                    "A missing distinct local parent prompted a fresh measured contact.",
                    origin=origin,
                )
                key = _question_identity(step["controls"], i, 0, origin, None)
                admission = (
                    "active"
                    if offered
                    else "waiting"
                    if key in self.numeric_waiting
                    else "declined"
                )
                self.evidence(
                    "prerequisite-nominated",
                    origin=origin,
                    question=key,
                    admission=admission,
                )
                return
        self.evidence(
            "prerequisite-outstanding",
            **shortage,
            reason="no-retained-observable-operand",
        )

    def _retained_refinements(self, question_id, receiver, controls, distinction):
        """Follow the issued question's original evidence across queue and repertoire eviction."""
        current_scope = {k: self.current[k] for k in ("clock_id", "context_id")}
        candidates = {}

        def consider(key, family, origin, operand, condition):
            if (
                family
                and operand == controls
                and condition == distinction
                and origin["scope"] == current_scope
                and question_id
                in (origin.get("refines"), origin.get("refinement_root"))
            ):
                candidates[key] = {
                    "question_id": key,
                    "family": family,
                    "lag": origin.get("lookback_seconds"),
                    "origin": origin,
                }

        for register in (self.work_questions, self.numeric_waiting):
            for key, q in register.items():
                if q["receiver"] == receiver:
                    consider(
                        key,
                        q["family"],
                        q["origin"],
                        q["controls"],
                        q["record_distinction"],
                    )
        for op in self.repertoire.values():
            if op["model"]["valid_outputs"][receiver]:
                consider(
                    op["question_id"],
                    op["model"]["family"],
                    op["question_origin"],
                    op["controls"],
                    op["record_distinction"],
                )
        return sorted(
            candidates.values(),
            key=lambda c: (c["origin"]["sequence"], c["family"], c["question_id"]),
        )

    def _comparison_recipe(self, scientific, controls):
        model = scientific["sealed_response_function"]
        receiver = model["valid_outputs"].index(True)
        operation = self.repertoire[scientific["operation_id"]]
        question_id = operation["question_id"]
        candidates = []
        if model["family"]:
            candidates.append({"family": 1 if model["family"] == 2 else 0, "lag": None})
        else:
            candidates = self._retained_refinements(
                question_id, receiver, controls, operation["record_distinction"]
            )
        return {
            "kind": "paired-forecast-on-issued-contact",
            "receiver": receiver,
            "issued_question_id": question_id,
            "cutoff": self.last_input_sequence,
            "anchor_rule": "last eight same-control numerical starts in the issue scope, median per-model movement radius",
            "status": "precommitted"
            if candidates
            else "no-supported-refinement-nominated",
            "ordered_candidates": candidates,
            "training_requests": model["training_requests"],
            "scale": scientific["comparison"]["scale"],
            "fit_cutoff": model["fit_cutoff_sequence"],
        }

    def _fit(self, receiver=0, family=0, **kwargs):
        model = super()._fit(receiver, family, **kwargs)
        if model is not None:
            rows = self.samples if kwargs.get("rows") is None else kwargs["rows"]
            model["training_requests"] = [
                s["request_id"]
                for s in rows
                if scope(s["start"]) == scope(self.current)
            ]
        return model

    def propose(self, context):
        self.attempted_modes = []
        result = super().propose(context)
        if result and self.pending:
            qid = self.pending["question_id"]
            q = self.work_questions.get(qid)
            if q:
                q["issued"] = q.get("issued", 0) + 1
                if q.get("renewed_until"):
                    self.evidence(
                        "renewed-question-served",
                        question=qid,
                        proposal=result["proposal_id"],
                    )
                    q.pop("renewed_until")
                if q["origin"].get("blocked_question"):
                    self.pending["prerequisite"] = q["origin"]
            model = self.pending.get("conditional_model")
            lag = (model or {}).get("lookback_seconds") or self._lag()
            self.pending["timed_witness"] = self.timeline.witness(self.current, lag)
            if model is not None:
                recipe = self._comparison_recipe(
                    result["scientific"], result["controls"]
                )
                result["scientific"]["paired_comparison"] = recipe
                self.pending["proposal"]["scientific"]["paired_comparison"] = recipe
                self.last_choice["scientific"]["paired_comparison"] = recipe
        return result
