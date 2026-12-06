# SPDX-License-Identifier: MPL-2.0
"""Learn and use a scene distinction while an embodied question is still open."""

from copy import deepcopy

from empirical_lawhood.methods import receipt_forecasts as model
from empirical_lawhood.methods import transfer_design as design
from empirical_lawhood.methods.first_use_igus import purpose, watch
from empirical_lawhood.methods.online_procedures import identity
from empirical_lawhood.methods.peer_response_igus import fresh
from empirical_lawhood.methods.procedural_igus import ProceduralIGUS
from empirical_lawhood.methods.reidentification_igus import (
    INSTRUMENT as PARENT,
    LIMITS as PARENT_LIMITS,
    ReidentificationIGUS,
    stationary,
)

PROFILE = "participant-receipt-timed-source-v1"
SPECIFICATION = "encounter-14-receipt-timed-source.md"
LIMITS = {
    **PARENT_LIMITS,
    "seed_search_seconds": 3,
    "seed_cues": 24,
    "risk_band_seconds": "0.5",
    "receipt_review_windows": 8,
    "source_memory_windows": 48,
}
INSTRUMENT = {
    **PARENT,
    "identity": PROFILE,
    "parent_instrument": PARENT["identity"],
    "limits": LIMITS,
    "challenge": "predict on receipt and use a learned source to prepare independent work",
    "source_support": "ordinary collection, body-relative axis and sign across locally supported sightings",
}


class ReceiptIGUS(ReidentificationIGUS):
    schema = "el.online-organization.v12"
    proposal_schema = "el.online-inquiry-proposal.v12"
    seed_horizon = LIMITS["seed_search_seconds"]
    seed_cue_limit = LIMITS["seed_cues"]
    _cue = staticmethod(model.select_cue)

    def __init__(self, state=None):
        super().__init__(state)
        self.receipt_clock = deepcopy((state or {}).get("receipt_clock", {}))

    def checkpoint_fields(self):
        return {**super().checkpoint_fields(), "receipt_clock": self.receipt_clock}

    def _end_scope(self, reason):
        super()._end_scope(reason)
        if hasattr(self, "receipt_clock"):
            self.receipt_clock.clear()

    def _ordinary(self):
        # ProceduralIGUS uses its own inherited state. Its preview has no sender,
        # recorder or native port. Keep the live actor and its agenda untouched.
        memo = {
            id(x): None
            for x in (self.offer_port, self.evidence_recorder)
            if x is not None
        }
        for memory in (
            self.marks,
            self.peer,
            self.transfer,
            self.reidentification,
            self.receipt_clock,
        ):
            memo[id(memory)] = {}
        preview = deepcopy(self, memo)
        return purpose(ProceduralIGUS.propose(preview, self._decision_context))

    def consume(self, event):
        sensory = event.get("sensory")
        if sensory and not event.get("infrastructure_exposure"):
            for rec in event.get("ordinary_records", ()):
                rel = rec.get("position_relation")
                if rel:
                    values = dict(zip(sensory["channel_ids"], sensory["values"]))
                    history = self.receipt_clock.setdefault(rec["id"], [])
                    frontier = rec.get("frontier")
                    if frontier is None or rec.get("value") is None:
                        history.clear()
                        continue
                    if history and history[-1]["frontier"] == frontier:
                        continue
                    history.append(
                        {
                            "seq": event["sequence"],
                            "frontier": frontier,
                            "body": [str(values.get(k)) for k in rel["body_channels"]],
                        }
                    )
                    del history[:-2]
        super().consume(event)

    def _body_still(self, key, left, right):
        collection, _, _, axis = key.rsplit(".", 3)
        history = self.receipt_clock.get(collection, [])
        return (
            len(history) == 2
            and [r["seq"] for r in history] == [left["seq"], right["seq"]]
            and history[0]["body"][int(axis)] != "None"
            and history[0]["body"][int(axis)] == history[1]["body"][int(axis)]
        )

    def _stationary_start(self, key, history, now):
        if (
            key in self.agenda.relative_sources
            and history
            and history[-1]["seq"] < now["seq"]
        ):
            if not fresh(history[-1], now):
                return None
            return stationary(history, history[-1], self._issue_clock)
        return super()._stationary_start(key, history, now)

    def _seed_cue(self, item):
        if item["left"]["seq"] >= self.reidentification["seed"]["start"][
            "seq"
        ] and self._body_still(item["term"]["source"], item["left"], item["right"]):
            return item
        return None

    def _between_scene_samples(self, key, history, now):
        return (
            key in self.agenda.relative_sources
            and history
            and history[-1]["seq"] < now["seq"]
            and history[-1]["scope"] == now["scope"]
            and 0 <= float(now["time"]) - float(history[-1]["time"]) <= 0.20
        )

    def _lock_ready(self, stats):
        return stats["route"] == "composed"

    def _tracks(self, term):
        descriptor = model.pattern(term)
        if descriptor is None:
            return {}
        collection, axis, _ = descriptor
        now = self.peer["now"]
        return {
            k: rows
            for k in self.agenda.relative_sources
            if k.rsplit(".", 3)[0] == collection
            and k.rsplit(".", 1)[1] == str(axis)
            and (
                rows := self._stationary_start(k, self.peer["history"].get(k, []), now)
            )
        }

    def _entry_support(self, term):
        if model.pattern(term) is None:
            return super()._entry_support(term)
        tracks = self._tracks(term)
        return (
            (next(iter(tracks.values())), ["stationary", term["kind"]])
            if tracks
            else None
        )

    def _source_target(self, supplier):
        term = supplier["w_term"]
        tracks = self._tracks(term)
        return {**term, "source": next(iter(tracks), term["source"])}

    def _candidates(self):
        # A bodily effect can precede discovery of its first usable scene cue.
        for s in self.transfer["suppliers"]:
            if s["frozen"] and not s.get("w_term"):
                _, term = self._cue(s)
                if term:
                    s.update(
                        w_term=term,
                        w_key=identity("event", term),
                        w_bin=["stationary", "numeric"],
                    )
                    self._report(
                        "receipt-candidate",
                        supplier=s["id"],
                        term=term,
                        pattern=list(model.pattern(term)),
                    )
        candidates = super()._candidates()
        for s in self.transfer["suppliers"]:
            if s.get("w_term") and "receipt_control_lag" not in s:
                delays = [
                    float(c["right"]["time"]) - float(e["issue_time"])
                    for e in s["examples"]
                    for c in e["cues"]
                    if model.pattern(c["term"]) == model.pattern(s["w_term"])
                ]
                if delays:
                    s["receipt_control_lag"] = repr(delays[0])
        for c in candidates[0]:
            supplier = self._get_supplier(c["supplier"])
            if supplier.get("w_term"):
                c["receipt_pattern"] = list(model.pattern(supplier["w_term"]))
        return candidates

    def _stats(self, supplier):
        direct = super()._stats({**supplier, "w_key": None})
        if not supplier.get("w_key") or self.intervention in (
            ("source", supplier["id"]),
            ("supplier", supplier["id"]),
        ):
            return direct
        return model.choice(
            supplier.get("receipt_history", []), direct, supplier["w_key"]
        )

    def _open(self, op, target, chosen, mode):
        super()._open(op, target, chosen, mode)
        if not chosen:
            return
        p = self.transfer["window"]
        s = self._get_supplier(chosen["supplier"])
        a = p["watches"][0]
        if not s.get("w_term"):
            return
        term = s["w_term"]
        ranks = self._tracks(term)
        lag = s["receipt_control_lag"]
        a["w"] = watch(self._source_target(s)) if ranks else None
        a["w_key"] = s["w_key"]
        a["receipt"] = {
            "tracks": list(ranks),
            "active": list(ranks),
            "lost": [],
            "pattern": list(model.pattern(term)),
            "status": "open" if ranks else "unsupported-start",
            "points": [],
            "control": repr(float(lag)),
            "controlled": False,
            "last_scene": p["start"]["time"],
            "previous": p["start"],
            "body_supported": bool(super()._entry_support(s["gate"])),
            "body_watch": watch(s["gate"]),
            "witness": None,
        }
        self._report(
            "receipt-open",
            issue=p["issue"],
            supplier=s["id"],
            operation=op,
            pattern=a["receipt"]["pattern"],
            tracks=list(ranks),
            control=a["receipt"]["control"],
            body_supported=a["receipt"]["body_supported"],
        )

    def _remember_effect(self, seed, effect):
        super()._remember_effect(seed, effect)
        sid = design.supplier_key(
            seed["start"]["scope"],
            effect["term"],
            ["stationary", effect["term"]["kind"]],
        )
        s = self._get_supplier(sid)
        s["examples"][-1]["issue_time"] = seed["start"]["time"]

    def _observe_source(self, p, a, now, elapsed):
        r = a.get("receipt")
        if r is None:
            return
        if r.get("body_closed"):
            return
        s = self._get_supplier(a["id"])
        if r["body_supported"]:
            self._advance_watch(
                {"start": p["start"], "g_watch": None}, r["body_watch"], now, elapsed, 3
            )
        g = r["body_watch"]
        if not fresh(r["previous"], now) and r["status"] == "open":
            r["status"] = "gap"
        r["previous"] = now
        if r["status"] == "open":
            lost = [k for k in r["active"] if k not in self.agenda.relative_sources]
            r["lost"].extend(lost)
            r["active"] = [k for k in r["active"] if k not in lost]
            if not r["active"] or float(now["time"]) - float(r["last_scene"]) > 0.20:
                r["status"] = "track-lost"
        if g["hit"] or g.get("opposite") or g["missing"]:
            r["body_closed"] = True
            if r["status"] == "open":
                r["status"] = (
                    "gap"
                    if g["missing"]
                    else "track-lost"
                    if r["lost"]
                    else "no-prior-cue"
                )
            return
        if elapsed >= 3:
            return
        changed = []
        if r["status"] == "open":
            for k in r["active"]:
                hist = self.peer["history"].get(k, [])
                if not hist or hist[-1]["seq"] != now["seq"]:
                    continue
                r["last_scene"] = now["time"]
                if len(hist) < 2 or not fresh(*hist[-2:]):
                    r["status"] = "gap"
                    break
                left, right = hist[-2:]
                if left["value"] != right["value"]:
                    changed.append((k, left, right))
        trigger = None
        if changed and r["status"] == "open":
            if len(changed) > 1:
                r["status"] = "ambiguous"
            else:
                k, left, right = changed[0]
                if left["seq"] < p["start"]["seq"]:
                    r["status"] = "crosses-start"
                elif not self._body_still(k, left, right):
                    r["status"] = "own-motion"
                else:
                    sign = (
                        "increases"
                        if float(right["value"]) > float(left["value"])
                        else "decreases"
                    )
                    term = {"source": k, "test": sign, "kind": "numeric"}
                    r["status"] = "cue" if sign == r["pattern"][2] else "rival"
                    r["witness"] = {**watch(term), "prior": left, "hit": right}
                    if r["status"] == "cue":
                        a["w"] = r["witness"]
                    trigger = r["status"]
        if elapsed >= float(r["control"]) and not r["controlled"]:
            r["controlled"] = True
            trigger = trigger or "matched-time"
        if (
            trigger
            and r["body_supported"]
            and r["status"] in ("cue", "rival", "open")
            and not (r["status"] == "open" and r["lost"])
        ):
            hit = r["witness"]
            point = model.predict(
                s.get("receipt_history", []),
                p["operation"],
                elapsed,
                r["status"] == "cue",
            )
            point.update(
                trigger=trigger,
                cutoff=now["seq"],
                track=hit["term"]["source"] if hit else None,
                state=r["status"],
            )
            r["points"].append(point)
            self._report(
                "receipt-forecast",
                issue=p["issue"],
                supplier=s["id"],
                operation=p["operation"],
                start=p["start"],
                forecast=point,
                witness_pair=hit,
            )

    def _source_value(self, p, a, outcome, reason):
        r = a.get("receipt")
        if r is None:
            return None
        g = r["body_watch"]
        body = self._verdict(g, 3, reason) if r["body_supported"] else None
        covered = (
            reason == "complete"
            and float(r["previous"]["time"]) - float(p["start"]["time"]) >= 2.8
        )
        state = r["status"]
        source = (
            True
            if state == "cue"
            else False
            if state in ("rival", "no-prior-cue")
            or (state == "open" and not r["lost"] and (body is not None or covered))
            else None
        )
        row = {
            "issue": p["issue"],
            "operation": p["operation"],
            "mode": p["mode"],
            "confirmed": p["confirmed"],
            "body": body,
            "source": source,
            "status": state,
            "points": r["points"],
            "w_only": a["w_only"],
        }
        s = self._get_supplier(a["id"])
        if s and p["operation"] in design.OPERATIONS:
            history = s.setdefault("receipt_history", [])
            history.append(row)
            del history[: -LIMITS["source_memory_windows"]]
            if not s.get("receipt_reviewed"):
                first = model.review(
                    [h for h in history if h["confirmed"] and h["mode"] == "diagnostic"]
                )
                if first["reviewable"]:
                    s["receipt_reviewed"] = p["issue"]
                    self._report(
                        "receipt-review",
                        issue=p["issue"],
                        supplier=s["id"],
                        review=first,
                    )
            if (
                a["w_only"]
                and body is not None
                and p["confirmed"]
                and p["operation"] in design.MARKS
            ):
                feedback = s.setdefault(
                    "feedback",
                    {
                        "returns": 0,
                        "covered_tests": 0,
                        "gaps": 0,
                        "other_direct_cues": 0,
                    },
                )
                feedback["covered_receipt_body"] = (
                    feedback.get("covered_receipt_body", 0) + 1
                )
        self._report(
            "receipt-assessed",
            supplier=a["id"],
            assessment=row,
            gate=g,
            witness_pair=r["witness"],
            reason=reason,
            tracks=r["tracks"],
        )
        return source
