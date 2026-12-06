# SPDX-License-Identifier: MPL-2.0
"""An ordinary participant can compare public preparations for its own existing inquiry."""

from copy import deepcopy
from math import floor

from empirical_lawhood.methods import peer_forecasts as models
from empirical_lawhood.methods.online_el import _canonical
from empirical_lawhood.methods.online_procedures import AFTER, identity
from empirical_lawhood.methods.online_receivers import evaluate, scope
from empirical_lawhood.methods.public_mark_igus import (
    INSTRUMENT as PARENT,
    PublicMarkIGUS,
    remember,
)

PROFILE = "participant-peer-response-v1"
INSTRUMENT = {
    **PARENT,
    "identity": PROFILE,
    "parent_instrument": PARENT["identity"],
    "challenge": "source-bound original letter, quiet and peer preparation comparison",
    "attempt_slots": 24,
    "gate_horizon": "3.0",
    "event_landmark": "1.0",
    "maximum_gap": "0.20",
    "support_bin_units": 8,
    "direct_minimum_per_operation": 2,
    "landmark_minimum_common": 4,
    "selection": "unique mark above alternative and quiet, qualified composition before direct",
}


def fresh(a, b):
    return (
        a["scope"] == b["scope"]
        and a["seq"] < b["seq"]
        and 0 < float(b["time"]) - float(a["time"]) <= 0.20
        and 0 <= b["arrival"] - a["arrival"] <= 200_000_000
    )


def false_start(term, history, now):
    test = term["test"]
    count = 3 if test in ("increases", "decreases") else 2
    rows = history[-count:]
    if (
        len(rows) != count
        or rows[-1]["scope"] != now["scope"]
        or not 0 <= float(now["time"]) - float(rows[-1]["time"]) <= 0.20
        or not 0 <= now["arrival"] - rows[-1]["arrival"] <= 200_000_000
        or not all(fresh(a, b) for a, b in zip(rows, rows[1:]))
    ):
        return None
    values = [r["value"] for r in rows]
    if test in ("recurs", "becomes"):
        ok = all(float(v) != float(term["value"]) for v in values)
    elif test in ("enters-range", "leaves-range"):
        lo, hi = map(float, term["range"])
        ok = all((lo <= float(v) <= hi) == (test == "leaves-range") for v in values)
    elif test in ("bit-enter", "bit-leave"):
        ok = all(
            bool(int(float(v)) & term["mask"]) == (test == "bit-leave") for v in values
        )
    elif test in ("member-enters", "member-leaves"):
        ok = all((term["member"] in v) == (test == "member-leaves") for v in values)
    elif test in ("increases", "decreases"):
        ok = all(evaluate(term, a, b) is False for a, b in zip(values, values[1:]))
    else:
        return None
    return deepcopy(rows) if ok else None


class PeerResponseIGUS(PublicMarkIGUS):
    schema = "el.online-organization.v9"
    proposal_schema = "el.online-inquiry-proposal.v9"

    def __init__(self, state=None):
        super().__init__(state)
        self.peer = deepcopy(
            (state or {}).get(
                "peer_response",
                {
                    "history": {},
                    "case": None,
                    "bank": [],
                    "examined": {},
                    "pending": None,
                    "service": 0,
                    "now": None,
                },
            )
        )
        if len(self.peer["bank"]) > 24 or (
            self.peer["case"] and len(self.peer["case"]["attempts"]) > 24
        ):
            raise ValueError("peer response memory exceeds its declared capacity")
        self.offer_port = None
        self.estimate_replay = None
        self._learning_horizon = None

    def checkpoint_fields(self):
        return {**super().checkpoint_fields(), "peer_response": _canonical(self.peer)}

    def _has_trial_question(self, plan):
        if plan["mode"] == "peer-quiet":
            return plan["question_id"] == f"peer.quiet.{plan['cutoff_sequence']}"
        return super()._has_trial_question(plan)

    def _mark_horizon(self, role, proof):
        return (
            proof["leaf"]["horizon"]
            if role == "downstream" and "horizon" in proof["leaf"]
            else super()._mark_horizon(role, proof)
        )

    def _finish_peer(self, reason):
        pending = self.peer["pending"]
        if not pending:
            return
        c = self.peer["case"]
        g = pending["g_watch"]
        events = {k: self._verdict(v, 1, reason) for k, v in pending["watches"].items()}
        outcome = self._verdict(g, 3, reason)
        late = (
            float(g["hit"]["time"]) - float(pending["start"]["time"]) > 1
            if outcome
            else False
            if outcome is False
            else None
        )
        row = {
            "issue": pending["issue"],
            "operation": pending["operation"],
            "confirmed": pending["confirmed"],
            "g": outcome,
            "g_seq": g["hit"]["seq"] if g["hit"] else None,
            "late": late,
            "events": events,
            "event_seq": {
                k: v["hit"]["seq"] for k, v in pending["watches"].items() if v["hit"]
            },
            "landmark": pending.get("landmark", {}),
            "forecasts": pending["forecasts"],
            "end": self.last_input_sequence,
            "reason": reason,
        }
        remember(c["attempts"], row)
        self.evidence(
            "public-mark-peer-outcome",
            case=c["id"],
            assessment=row,
            gate=g,
            ordinary_events=pending["watches"],
            request=pending.get("request"),
        )
        self.peer["pending"] = None

    def _verdict(self, watch, horizon, reason):
        if watch["hit"] and not watch["before_hit_missing"]:
            return True
        if (
            reason == "complete"
            and not watch["missing"]
            and float(watch["through"]) >= horizon - 0.20
        ):
            return False
        return None

    def _end_scope(self, reason):
        if hasattr(self, "peer"):
            self._finish_peer(reason)
            self.peer["history"].clear()
            self.peer["now"] = None
            self.peer["case"] = None
        super()._end_scope(reason)

    def _learn(self, request, expr, witness, dose, receipt):
        binding = self.marks["binding"]
        if binding and binding["request"] == request and dose and witness:
            for gate, previous in binding["gates"]:
                if (
                    gate == expr
                    or not previous
                    or previous[-1]["sequence"] >= witness[-1]["sequence"]
                ):
                    continue
                horizon = self._learning_horizon or next(
                    (q["horizon"] for q in self._questions() if q["receiver"] == expr),
                    None,
                )
                if horizon is None or not 0 < float(horizon) <= 2:
                    continue
                leaf = {
                    "request": request,
                    "step": binding["step"],
                    "dose": dose,
                    "dose_range": [dose, dose],
                    "horizon": horizon,
                    "receipt": receipt,
                    "receiver": expr,
                    "witness": witness,
                    "gate": gate,
                    "gate_witness": previous,
                    "scope": scope(self.current),
                    "origin": binding.get("issue_cutoff", previous[-1]["sequence"]),
                }
                leaf["id"] = identity("peer", [request, gate, expr, horizon])
                remember(self.peer["bank"], leaf)
                self.evidence("public-mark-peer-procedure", leaf=leaf)
        return super()._learn(request, expr, witness, dose, receipt)

    def note_contact(self, proposal, request, receipt=None):
        self.evidence(
            "public-mark-peer-native-request",
            request=request["request_id"],
            ordinal=request["request_sequence"],
            step={
                k: proposal[k]
                for k in ("controls", "duration_ms", "command")
                if k in proposal
            },
            trial=(proposal.get("scientific", {}).get("trial") or {}).get("id"),
        )
        out = super().note_contact(proposal, request, receipt)
        binding = self.marks["binding"]
        if binding and binding["request"] == request["request_id"]:
            binding["issue_cutoff"] = self.last_input_sequence
            binding["gates"] = self._observed_motor_gates()
        pending = self.peer["pending"]
        if pending and pending.get("trial") == (
            (proposal.get("scientific") or {}).get("trial") or {}
        ).get("id"):
            pending["request"] = request["request_id"]
        return out

    def _observed_motor_gates(self):
        return [(q["receiver"], q["latest_occurrence"])
                for q in self._questions() if self._entry(q["receiver"])]

    def receipt(self, receipt, event_sequence=None):
        if receipt.get("terminal") and event_sequence is not None:
            self.evidence(
                "public-mark-peer-native-terminal",
                request=receipt.get("request_id"),
                receipt_sequence=event_sequence,
                native_receipt=receipt,
            )
        pending = self.peer["pending"]
        if (
            pending
            and receipt.get("terminal")
            and pending.get("request") == receipt.get("request_id")
        ):
            pending["confirmed"] = receipt.get("status") == "applied" and bool(
                receipt.get("command_dispatched")
            )
        return super().receipt(receipt, event_sequence)

    def _assess(self, t, status, reason, **kwargs):
        self._learning_horizon = t["plan"]["horizon_seconds"]
        try:
            return super()._assess(t, status, reason, **kwargs)
        finally:
            self._learning_horizon = None

    def _track_window(self, t, cur, frame):
        result = super()._track_window(t, cur, frame)
        dependency = t["plan"].get("public_mark", {})
        if (dependency.get("peer_issue") or t["plan"]["mode"] == "peer-quiet") and t[
            "window"
        ]["observed"]:
            return "occurred"
        return result

    def consume(self, event):
        super().consume(event)
        if (
            not self.current
            or not event.get("sensory")
            or event.get("infrastructure_exposure")
        ):
            return
        cur = self.current
        now = {
            "seq": cur["sequence"],
            "time": cur["source_time"],
            "arrival": event["channel_arrival_monotonic_ns"],
            "scope": scope(cur),
            "sha256": cur["payload_sha256"],
        }
        self.peer["now"] = now
        values = dict(zip(cur["channel_ids"], cur["values"]))
        for key, pair in self.agenda.relative_sources.items():
            if pair[3]["sequence"] == cur["sequence"]:
                values[key] = pair[1]
        history = self.peer["history"]
        supported = set(cur["channel_ids"]) | self.agenda.relative_sources.keys()
        for key in history.keys() - supported:
            del history[key]
        for key, val in values.items():
            rows = history.setdefault(key, [])
            if val is None:
                rows.clear()
            elif not rows or float(now["time"]) > float(rows[-1]["time"]):
                rows.append({**now, "value": val})
                del rows[:-3]
        p = self.peer["pending"]
        if not p:
            return
        elapsed = float(now["time"]) - float(p["start"]["time"])
        if elapsed <= 0:
            return
        if elapsed >= 1 and "landmark" not in p:
            # Only past frontiers may determine a landmark forecast. A hit on the
            # exact landmark is consumed below before sealing at that frontier.
            if elapsed > 1:
                self._landmark(p, now)
        self._advance_watch(p, p["g_watch"], now, elapsed, 3)
        for watch in p["watches"].values():
            self._advance_watch(p, watch, now, elapsed, 1)
        if elapsed == 1 and "landmark" not in p:
            self._landmark(p, now)
        if elapsed >= 3:
            self._finish_peer("complete")

    def _advance_watch(self, p, w, now, elapsed, limit):
        if w["closed"]:
            return
        key = w["term"]["source"]
        rows = self.peer["history"].get(key, [])
        if elapsed > limit:
            w["closed"] = True
        if not rows or rows[-1]["seq"] != now["seq"] or len(rows) < 2:
            if min(elapsed, limit) - float(w["through"]) > 0.20:
                w["missing"] = True
            return
        left, right = rows[-2:]
        if (
            not fresh(left, right)
            or left["seq"] < p["start"]["seq"]
            or elapsed - float(w["through"]) > 0.20
        ):
            w["missing"] = True
        if elapsed > limit:
            return
        w["through"] = elapsed
        if w["hit"] is None and evaluate(w["term"], left["value"], right["value"]):
            w.update(hit=right, prior=left, before_hit_missing=w["missing"])
            if (
                w is p["g_watch"]
                and not w["missing"]
                and p["operation"] in models.OPERATIONS
            ):
                c = self.peer["case"]
                witness = [self._point(left), self._point(right)]
                self.marks["waiting"] = {
                    "supplier": f"peer.{p['issue']}",
                    "leaf": deepcopy(c["leaf"]),
                    "witness": witness,
                    "scope": right["scope"],
                    "until": repr(float(right["time"]) + 0.75),
                }
                self.evidence(
                    "public-mark-peer-return",
                    case=c["id"],
                    issue=p["issue"],
                    witness=witness,
                )

    @staticmethod
    def _point(row):
        return {
            "sequence": row["seq"],
            "source_time": row["time"],
            "clock_id": row["scope"][0],
            "context_id": row["scope"][1],
            "payload_sha256": row["sha256"],
        }

    def _landmark(self, p, now):
        stats = p["forecasts"]
        key = stats["w"]
        w = p["watches"].get(key)
        value = self._verdict(w, 1, "complete") if w else None
        p["landmark"] = {
            "w": key,
            "cutoff": now["seq"],
            "pooled": stats["pooled"],
            "conditional": stats["conditional"][int(value)]
            if value is not None
            else None,
        }
        self.evidence(
            "public-mark-peer-landmark", issue=p["issue"], forecast=p["landmark"]
        )

    def _peer_support(self, leaf):
        if (
            not self.peer["now"]
            or leaf["scope"] != scope(self.current)
            or not self._available(leaf["receiver"])
        ):
            return None
        term = leaf["gate"]
        rows = false_start(
            term, self.peer["history"].get(term["source"], []), self.peer["now"]
        )
        if not rows:
            return None
        clock = getattr(self, "_issue_clock", None)
        if clock is not None and not 0 <= clock - rows[-1]["arrival"] <= 200_000_000:
            return None
        val = rows[-1]["value"]
        return rows, floor(float(val) / 8) if not isinstance(val, list) else None

    def propose(self, context):
        self._issue_clock = context.get("peer_issue_monotonic_ns")
        c = self.peer["case"]
        if c and self.current:
            support = self._peer_support(c["leaf"])
            if support and support[1] == c["bin"]:
                self.evidence(
                    "public-mark-peer-in-support",
                    case=c["id"],
                    busy=bool(self.trial or self.pending),
                    free_turn=self.marks["turns"] + 1,
                )
        waiting = self.marks["waiting"]
        if (
            waiting
            and self.current
            and self._live(waiting)
            and self._available(waiting["leaf"]["receiver"])
            and not self.trial
            and not self.pending
            and context.get("contact_available", True)
        ):
            self.evidence(
                "public-mark-peer-release-opportunity", supplier=waiting["supplier"]
            )
        return super().propose(context)

    def _mark_turn(self):
        self.peer["service"] += 1
        self.evidence(
            "public-mark-peer-service",
            turn=self.peer["service"],
            retained=len(self.peer["bank"]),
        )
        if self.marks["probes"] < 8:
            return super()._mark_turn()
        if self.peer["pending"]:
            return None
        c = self.peer["case"]
        if c and (
            c["leaf"]["scope"] != scope(self.current)
            or not self._available(c["leaf"]["receiver"])
            or not self._available(c["leaf"]["gate"])
        ):
            self.evidence(
                "public-mark-peer-suspended",
                case=c["id"],
                reason="scope-or-track-unavailable",
            )
            self.peer["case"] = c = None
        if c:
            support = self._peer_support(c["leaf"])
            if not support or support[1] != c["bin"]:
                self.evidence(
                    "public-mark-peer-suspended",
                    case=c["id"],
                    reason="false-start-or-bin-unavailable",
                )
                return None
        else:
            order = self.peer["examined"]
            for leaf in sorted(
                self.peer["bank"],
                key=lambda l: (
                    order.get(l["id"], 0),
                    l["origin"],
                    l["request"],
                    l["id"],
                ),
            ):
                order[leaf["id"]] = self.peer["service"]
                support = self._peer_support(leaf)
                if support:
                    c = {
                        "id": identity("inquiry", [leaf["id"], support[1]]),
                        "leaf": deepcopy(leaf),
                        "bin": support[1],
                        "attempts": [],
                        "terms": {},
                        "w": None,
                    }
                    self.peer["case"] = c
                    break
            self.peer["examined"] = {
                l["id"]: order[l["id"]] for l in self.peer["bank"] if l["id"] in order
            }
            if not c:
                return super()._mark_turn()
        candidates = {}
        for q in self._questions():
            t = q["receiver"]
            if t["source"] in self.agenda.relative_sources and t != c["leaf"]["gate"]:
                candidates[identity("event", t)] = t
        if c["w"]:
            candidates[c["w"]] = c["terms"][c["w"]]
        c["terms"] = candidates
        if not c["w"]:
            c["w"] = models.candidate(c["attempts"], candidates)
        stats = models.forecast(c["attempts"], c["w"])
        if self.estimate_replay is not None:
            stats = self.estimate_replay(c, stats)
        issue = self.last_input_sequence
        offer = {
            "case": c["id"],
            "leaf": c["leaf"],
            "bin": c["bin"],
            "issue": issue,
            "start": self.peer["now"],
            "false_start": support[0],
            "forecasts": stats,
            "w_term": candidates.get(c["w"]),
            "free": stats["choice"],
        }
        assigned = self.offer_port(offer, c["attempts"]) if self.offer_port else None
        op = assigned if assigned is not None else stats["choice"]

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

        p = {
            "issue": issue,
            "start": self.peer["now"],
            "operation": op,
            "confirmed": op == "quiet",
            "forecasts": stats,
            "g_watch": watch(c["leaf"]["gate"]),
            "watches": {k: watch(v) for k, v in candidates.items()},
        }
        self.peer["pending"] = p
        self.evidence(
            "public-mark-peer-choice",
            **offer,
            operation=op,
            assigned=assigned is not None,
        )
        if op in ("q", "x"):
            proposal = self._send(
                "probe",
                op,
                c["leaf"]["gate"],
                c["leaf"]["gate_witness"],
                peer_issue=issue,
            )
        elif op == "quiet":
            origin = c["leaf"]["gate_witness"]
            q = {
                "id": f"peer.quiet.{issue}",
                "scope": scope(self.current),
                "origin": origin,
                "latest_occurrence": origin,
                "trials": 0,
            }
            proposal = self._seal_trial(
                "peer-quiet", q, c["leaf"]["gate"], [], [], "3.0", AFTER
            )
        else:
            return None
        p["trial"] = self.trial["plan"]["id"]
        return proposal
