# SPDX-License-Identifier: MPL-2.0
"""Discover, retest and use signed changes in a participant's ordinary history."""

from copy import deepcopy

from empirical_lawhood.methods import transfer_design as design
from empirical_lawhood.methods.first_use_igus import FirstUseIGUS, INSTRUMENT as PARENT
from empirical_lawhood.methods.online_el import _canonical
from empirical_lawhood.methods.online_procedures import identity
from empirical_lawhood.methods.online_receivers import evaluate, scalar_expression
from empirical_lawhood.methods.peer_response_igus import fresh

PROFILE = "participant-reidentified-consequence-v1"
LIMITS = {
    **design.LIMITS,
    "reviews": [64, 128, 256, 512],
    "entry_lease": "2.0",
    "focus_attempts": 18,
    "qualified_focus_attempts": 120,
    "effect_source_turns": 200,
    "full_windows_per_source_watch": 2,
    "focus_idle_turns": 48,
    "seed_examples": 4,
    "seed_cues": 4,
    "independent_entries": 4,
}
INSTRUMENT = {
    **PARENT, "identity": PROFILE, "parent_instrument": PARENT["identity"],
    "challenge": "reidentification, source learning and free use of an embodied consequence",
    "limits": LIMITS, "source_support": "fresh stationary start in continuous scope and tenure",
}


def stationary(history, now, clock=None):
    rows = history[-3:]
    if (len(rows) != 3 or rows[-1]["seq"] != now["seq"] or rows[-1]["scope"] != now["scope"]
            or not all(fresh(a, b) for a, b in zip(rows, rows[1:]))
            or not all(float(r["value"]) == float(rows[-1]["value"]) for r in rows)):
        return None
    if clock is not None and not 0 <= clock - rows[-1]["arrival"] <= 200_000_000:
        return None
    return rows


def start_class(term):
    return ["stationary", term["kind"]]


def signed(term):
    return term.get("kind") in ("numeric", "periodic") and term.get("test") in ("increases", "decreases")


class ReidentificationIGUS(FirstUseIGUS):
    schema = "el.online-organization.v11"
    proposal_schema = "el.online-inquiry-proposal.v11"
    entry_lease = 2.0
    seed_horizon = LIMITS["landmark"]
    seed_cue_limit = LIMITS["seed_cues"]

    def _stationary_start(self, key, history, now):
        return stationary(history, now, self._issue_clock)

    def _seed_cue(self, item):
        return item

    def _between_scene_samples(self, key, history, now):
        return False

    def _lock_ready(self, stats):
        return True

    def __init__(self, state=None):
        super().__init__(state)
        self._issue_clock = None
        self.reidentification = deepcopy((state or {}).get("reidentification", {
            "seed": None, "recent": [], "consumers": [], "focus": None,
            "locked": None, "activated": 0, "uses": 0, "last_supported": 0,
        }))
        for name in ("recent", "consumers"):
            if len(self.reidentification[name]) > LIMITS["registers"]:
                raise ValueError("reidentification checkpoint exceeds memory bound")

    def checkpoint_fields(self):
        return {**super().checkpoint_fields(), "reidentification": _canonical(self.reidentification)}

    def _report(self, kind, **fields):
        if kind == "release" and self.current and self.transfer.get("ticket"):
            ticket = self.transfer["ticket"]
            fields.update(represented_release=self.current["source_time"],
                          represented_hit=ticket["witness"][-1]["source_time"],
                          same_scope=ticket["scope"] == [self.current["clock_id"], self.current["context_id"]])
        super()._report(kind, **fields)

    def _advance_watch(self, p, w, now, elapsed, limit):
        super()._advance_watch(p, w, now, elapsed, limit)
        if w["closed"] or w["hit"] or not signed(w["term"]):
            return
        history = self.peer["history"].get(w["term"]["source"], [])
        if len(history) < 2 or history[-1]["seq"] != now["seq"] or not fresh(*history[-2:]):
            return
        a, b = history[-2:]
        opposite = {**w["term"], "test": "decreases" if w["term"]["test"] == "increases" else "increases"}
        if a["seq"] >= p["start"]["seq"] and evaluate(opposite, a["value"], b["value"]):
            w.update(closed=True, opposite=[a, b])

    def _verdict(self, watch, horizon, reason):
        if watch.get("opposite"):
            return None if watch["missing"] else False
        return super()._verdict(watch, horizon, reason)

    def _end_scope(self, reason):
        if hasattr(self, "reidentification"):
            self._finish_seed(reason)
            self._report("effect-scope-ended", reason=reason, focus=self.reidentification["focus"],
                         consumers=len(self.reidentification["consumers"]))
            self.reidentification.update(recent=[], consumers=[], focus=None, locked=None)
            self.transfer["suppliers"].clear()
        super()._end_scope(reason)

    def _acquired_terms(self):
        # Prospective windows watch the chosen hypothesis and its own frozen cue.
        return {}

    def _entry_support(self, term):
        now = self.peer["now"]
        if not now or not signed(term) or not self._available(term):
            return None
        rows = stationary(self.peer["history"].get(term["source"], []), now, self._issue_clock)
        return (rows, start_class(term)) if rows else None

    def _observed_motor_gates(self):
        gates = super()._observed_motor_gates()
        now = self.peer["now"]
        if not now:
            return gates
        recent = [item for item in reversed(self.reidentification["recent"])
                  if item["right"]["scope"] == now["scope"] and
                  0 <= float(now["time"]) - float(item["right"]["time"]) <= self.entry_lease]
        focus = self._get_supplier(self.reidentification["focus"])
        recent.sort(key=lambda item: not (focus and item["term"] == focus["gate"]))
        extra = [(item["term"], [self._point(item["left"]), self._point(item["right"])])
                 for item in recent[:LIMITS["independent_entries"]]]
        return extra + [item for item in gates if item[0] not in [r[0] for r in extra]]

    def _learn(self, request, expr, witness, dose, receipt):
        binding = self.marks["binding"]
        if binding and binding.get("heard"):
            binding["independent"] = False
        super()._learn(request, expr, witness, dose, receipt)
        memory = self.reidentification["consumers"]
        for leaf in self.peer["bank"]:
            if (leaf["request"] != request or not leaf.get("independent") or not signed(leaf["gate"])
                    or leaf["gate"]["source"] not in self.channel_ids):
                continue
            key = design.consumer_key(leaf)
            if any(r["key"] == key for r in memory):
                continue
            if len(memory) == LIMITS["registers"]:
                protected = (self.reidentification["locked"] or {}).get("consumer")
                focus = self._get_supplier(self.reidentification["focus"])
                discard = next((r for r in memory if r["key"] != protected
                                and (not focus or r["leaf"]["gate"] != focus["gate"])), None)
                if discard is None:
                    discard = next(r for r in memory if r["key"] != protected)
                memory.remove(discard)
                self._report("effect-evicted", register="consumers", key=discard["key"])
            memory.append({"key": key, "leaf": deepcopy(leaf)})
            self._report("effect-consumer", consumer=key, leaf=leaf)

    def _start_seed(self, request, mark):
        self._finish_seed("next-public-contact")
        now = self.peer["now"]
        if not now:
            return
        stable = {}
        own = dict(zip(self.channel_ids, self.channel_kinds))
        for key, history in self.peer["history"].items():
            kind = own.get(key)
            if kind is None and key in self.agenda.relative_sources:
                kind = {"kind": "numeric"}
            if kind and kind["kind"] in ("numeric", "periodic") and self._stationary_start(key, history, now):
                stable[key] = {"kind": kind, "own": key in own, "value": history[-1]["value"]}
        self.reidentification["seed"] = {
            "issue": self.last_input_sequence, "request": request, "mark": mark, "start": deepcopy(now),
            "stable": stable, "cues": [], "effects": [], "confirmed": False, "invalid": [],
            "previous": now, "gap": False,
        }
        self._report("effect-seed-start", request=request, mark=mark, issue=self.last_input_sequence,
                     start=now, stationary=stable)

    def note_contact(self, proposal, request, receipt=None):
        result = super().note_contact(proposal, request, receipt)
        mark = (proposal.get("command") or {}).get("argument")
        if mark in design.MARKS:
            self._start_seed(request["request_id"], mark)
        return result

    def receipt(self, receipt, event_sequence=None):
        seed = self.reidentification["seed"]
        if seed and receipt.get("request_id") == seed["request"] and receipt.get("terminal"):
            seed["confirmed"] = bool(receipt.get("command_dispatched") and receipt["status"] == "applied")
        return super().receipt(receipt, event_sequence)

    def consume(self, event):
        previous = self.peer["now"]
        super().consume(event)
        now = self.peer["now"]
        if (not now or not event.get("sensory") or event.get("infrastructure_exposure")
                or now["seq"] != self.last_input_sequence):
            return
        if previous and now["seq"] != previous["seq"] and not fresh(previous, now):
            self._drop_ticket("entry-continuity-lost")
        own = dict(zip(self.channel_ids, self.channel_kinds))
        seed = self.reidentification["seed"]
        if seed:
            elapsed = float(now["time"]) - float(seed["start"]["time"])
            if now["scope"] != seed["start"]["scope"] or elapsed > LIMITS["entry_horizon"]:
                self._finish_seed("scope" if now["scope"] != seed["start"]["scope"] else "complete")
                seed = None
            elif now["seq"] <= seed["previous"]["seq"]:
                return
            elif not fresh(seed["previous"], now):
                seed["gap"] = True
        recent = self.reidentification["recent"]
        if recent and (recent[-1]["right"]["scope"] != now["scope"]
                       or (self.peer["history"].get(recent[-1]["term"]["source"]) or [{}])[-1].get("seq") != now["seq"]):
            recent.clear()
        if seed:
            seed["previous"] = now
        for key in dict.fromkeys([*own, *((seed or {}).get("stable", {}))]):
            kind = own.get(key)
            spec = seed["stable"].get(key) if seed else None
            if not kind and spec:
                kind = spec["kind"]
            if not kind or kind["kind"] not in ("numeric", "periodic"):
                continue
            history = self.peer["history"].get(key, [])
            if spec and key not in own and self._between_scene_samples(key, history, now):
                continue
            if len(history) < 2 or history[-1]["seq"] != now["seq"] or not fresh(*history[-2:]):
                if spec and key not in seed["invalid"]:
                    seed["invalid"].append(key)
                if key in own:
                    recent[:] = [r for r in recent if r["term"]["source"] != key]
                continue
            left, right = history[-2:]
            if left["value"] == right["value"]:
                continue
            term = scalar_expression(key, kind, left["value"], right["value"])
            if not signed(term) or not evaluate(term, left["value"], right["value"]):
                continue
            item = {"term": term, "left": left, "right": right}
            if key in own:
                recent[:] = [r for r in recent if r["term"] != term]
                recent.append(item)
                del recent[:-LIMITS["registers"]]
            if not spec or seed["gap"] or key in seed["invalid"]:
                continue
            if key not in own and elapsed <= self.seed_horizon:
                if len(seed["cues"]) < self.seed_cue_limit:
                    cue = self._seed_cue(item)
                    if cue is not None:
                        seed["cues"].append(cue)
            elif key in own:
                seed["effects"].append({**item, "initial": spec["value"],
                                        "cues": [c for c in seed["cues"] if c["right"]["seq"] < right["seq"]]})
            # A later change in the same channel cannot replace the first one.
            seed["invalid"].append(key)

    def _finish_seed(self, reason):
        seed = self.reidentification["seed"]
        if not seed:
            return
        self.reidentification["seed"] = None
        self._report("effect-seed-end", request=seed["request"], issue=seed["issue"], reason=reason,
                     confirmed=seed["confirmed"], gap=seed["gap"], changes=len(seed["effects"]))
        if reason != "complete" or not seed["confirmed"]:
            return
        for effect in seed["effects"]:
            self._remember_effect(seed, effect)

    def _remember_effect(self, seed, effect):
        term = effect["term"]
        starting = start_class(term)
        sid = design.supplier_key(seed["start"]["scope"], term, starting)
        supplier = self._get_supplier(sid)
        if supplier is None:
            bank = self.transfer["suppliers"]
            if len(bank) == LIMITS["registers"]:
                candidates = [s for s in bank if s["id"] != self.reidentification["focus"]]
                lost = min(candidates, key=lambda s: (len(s["examples"]), s["last_example"]))
                bank.remove(lost)
                self._report("effect-evicted", register="suppliers", key=lost["id"])
            supplier = {"id": sid, "scope": seed["start"]["scope"], "gate": term, "bin": starting,
                        "origin": seed["issue"], "origin_request": seed["request"], "examples": [],
                        "last": 0, "wait": 0, "attempts": [], "w_key": None, "w_term": None,
                        "w_bin": None, "visits": 0, "frozen": False}
            bank.append(supplier)
        example = {"issue": seed["issue"], "request": seed["request"], "mark": seed["mark"],
                   "initial": effect["initial"], "prior": effect["left"], "hit": effect["right"],
                   "cues": effect["cues"]}
        supplier["examples"].append(example)
        del supplier["examples"][:-LIMITS["seed_examples"]]
        supplier["last_example"] = seed["issue"]
        self._report("effect-example", supplier=sid, gate=term, example=example)

    def _stats(self, supplier):
        confirmed = [r for r in supplier["attempts"] if r["mode"] == "diagnostic"]
        stats = super()._stats({**supplier, "attempts": confirmed})
        op = stats["choice"]
        using_source = stats["route"] == "composed" and supplier.get("qualified_mark")
        if op and not using_source and sum(r["confirmed"] and r["operation"] == op and r["g"] is True for r in confirmed) < 2:
            stats["choice"] = None
        return stats

    @staticmethod
    def _cue(supplier):
        counts = {}
        for example in supplier["examples"]:
            for cue in example["cues"]:
                key = identity("event", cue["term"])
                if key not in counts:
                    counts[key] = [0, cue["term"]]
                counts[key][0] += 1
        return max(counts.values(), key=lambda item: item[0], default=(0, None))

    def _candidates(self):
        mem = self.reidentification
        now, turn = self.peer["now"], self.peer["service"]
        lock = mem["locked"]
        focus = self._get_supplier(mem["focus"])
        ready = [s for s in self.transfer["suppliers"] if s["scope"] == now["scope"]
                 and len(s["examples"]) >= 2 and self._entry_support(s["gate"])]
        limit = LIMITS["qualified_focus_attempts"] if focus and focus.get("qualified_mark") else LIMITS["focus_attempts"]
        if not lock and (focus is None or mem["uses"] >= limit
                         or turn - mem["last_supported"] >= LIMITS["focus_idle_turns"]):
            if ready:
                focus = min(ready, key=lambda s: (s["visits"], -self._cue(s)[0], s["origin"]))
                focus["visits"] += 1
                if not focus["frozen"]:
                    _, cue = self._cue(focus)
                    focus.update(w_term=cue, w_key=identity("event", cue) if cue else None,
                                 w_bin=start_class(cue) if cue else None, frozen=True)
                mem.update(focus=focus["id"], activated=turn, last_supported=turn, uses=0)
                self._report("effect-focus", supplier=focus["id"], gate=focus["gate"],
                             cue=focus["w_term"], examples=[s["issue"] for s in focus["examples"]],
                             supported_alternatives=[s["id"] for s in ready])
        if focus is None:
            return [], []
        support = self._entry_support(focus["gate"])
        early = self._entry_support(focus["w_term"]) if focus["w_term"] else None
        if not support and not early:
            return [], []
        if support:
            mem["last_supported"] = turn
        match = next((r for r in mem["consumers"] if r["leaf"]["gate"] == focus["gate"]
                      and r["leaf"]["scope"] == now["scope"] and self._available(r["leaf"]["receiver"])
                      and r["leaf"]["request"] != focus["origin_request"]
                      and (not lock or r["key"] == lock["consumer"])), None)
        if match and lock and self.intervention == ("binding", match["key"]):
            match = None
        stats = self._stats(focus)
        if stats["choice"] and not focus.get("qualified_mark") and self.intervention is None:
            focus["qualified_mark"] = stats["choice"]
            self._report("effect-qualified", supplier=focus["id"], mark=stats["choice"],
                         attempts=[r["issue"] for r in focus["attempts"]])
        # An acquired source model earns its own question, even while G is available.
        source_turn = bool(early and focus.get("qualified_mark") and stats["route"] == "composed"
                           and focus.get("full_since_source", 0) >= LIMITS["full_windows_per_source_watch"])
        w_only = not support or source_turn
        already = any(r["term"] == focus["gate"] and r["right"]["scope"] == now["scope"] and
                      0 <= float(now["time"]) - float(r["right"]["time"]) <= self.entry_lease
                      for r in mem["recent"])
        eligible = bool(not w_only and not already and match and stats["choice"]
                        and self.intervention != ("binding", match["key"]))
        if eligible and not lock and self._lock_ready(stats):
            mem["locked"] = {"supplier": focus["id"], "consumer": match["key"]}
        c = {"key": focus["id"], "supplier": focus["id"], "origin": focus["origin"],
             "gate": focus["gate"], "bin": focus["bin"], "start": support[0] if support else [],
             "type": "supplier", "w_only": w_only, "forecasts": stats,
             "entry_already_available": already,
             "wait": max(1, turn-focus["last"]), "eligible": eligible}
        if match and not w_only:
            c.update(type="consumer", consumer=match["key"], leaf=match["leaf"])
        return [c], [c] if eligible else []

    def _open(self, op, target, chosen, mode):
        super()._open(op, target, chosen, mode)
        if chosen:
            s = self._get_supplier(chosen["supplier"])
            s["full_since_source"] = 0 if chosen["w_only"] else s.get("full_since_source", 0) + 1
            if not chosen["w_only"] and mode == "diagnostic":
                self.reidentification["uses"] += 1
