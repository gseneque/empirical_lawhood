# SPDX-License-Identifier: MPL-2.0
"""Prospective signed effects, learned sources and independently chosen later experiments."""

from collections import Counter
from copy import deepcopy

import pytest

from empirical_lawhood.adapters.quake import public_marks, transfer_port as port
from empirical_lawhood.api.quake_reidentification_readout import verify_effect_schedule
from empirical_lawhood.api.quake_transfer_archive import verify_draw
from empirical_lawhood.methods import transfer_design as design
from empirical_lawhood.methods.first_use_igus import watch
from empirical_lawhood.methods.reidentification_igus import ReidentificationIGUS
from tests.test_online_igus import scene
from tests.test_quake_gallery import Gallery, attempt


class Encounter(Gallery):
    def __init__(self):
        super().__init__()
        self.actor = ReidentificationIGUS()
        self.actor.evidence_recorder = self.log.append
        self.channels, self.values, self.pointer = ["x", "y", "z"], [0, 0, 0], 20
        for _ in range(4):
            self.observe()
        self.actor._declare_controls(self.context["controls"])
        self.actor.profile = self.context["contact_profile"]

    def observe(self, dt=.08):
        collection = scene([[7, self.pointer, 0, 0]], self.seq + 1)
        collection["position_relation"] = {"body_channels": self.channels, "columns": [1, 2, 3]}
        self.frame(dt, records=[collection])

    def occasion(self, name, mark="x", confirm=True):
        a = self.actor
        a._start_seed(name, mark)
        a.receipt({"request_id": name, "status": "applied", "terminal": True, "command_dispatched": confirm})
        for i in range(40):
            if i == 3:
                self.pointer += 3
            if i == 16:
                self.values[2] += 10
            self.observe()
        return a.transfer["suppliers"]


def calibrated(consumer=True):
    w = Encounter()
    w.occasion("r1")
    (s,) = w.occasion("r2")
    for _ in range(6):
        w.observe()
    a = w.actor
    leaf = w.candidate()
    leaf.update(gate=s["gate"], independent=True)
    if consumer:
        a.reidentification["consumers"] = [{"key": design.consumer_key(leaf), "leaf": leaf}]
    s["attempts"] = [{**attempt(i, op, op == "x", False), "mode": "diagnostic"}
                     for i, op in enumerate(("q", "quiet", "x") * 2)]
    a._issue_clock = None
    return w, s, leaf


def test_first_signed_change_reidentified_at_a_translated_start_and_scoped_cue():
    w = Encounter()
    w.occasion("refusal", confirm=False)
    assert not w.actor.transfer["suppliers"]
    (s,) = w.occasion("first")
    w.occasion("second")
    assert [e["initial"] for e in s["examples"]] == ["10.0", "20.0"]
    assert s["gate"] == {"source": "z", "kind": "numeric", "test": "increases"}
    assert s["attempts"] == [] and all(e["cues"][0]["right"]["seq"] < e["hit"]["seq"] for e in s["examples"])
    w.actor._issue_clock = None
    (candidate,), eligible = w.actor._candidates()
    assert not eligible and not candidate["eligible"] and s["w_term"]["source"].startswith("objects.7.")
    assert ReidentificationIGUS(w.actor.state).state == w.actor.state
    w.body = "another-body"
    w.observe()
    assert not w.actor.transfer["suppliers"] and not w.actor.reidentification["consumers"]


def test_first_opposite_change_is_a_covered_absence_and_a_gap_is_unknown():
    for dt, expected in ((.08, False), (.30, None)):
        w = Encounter()
        a = w.actor
        term = {"source": "z", "kind": "numeric", "test": "increases"}
        window = watch(term)
        start = a.peer["now"]
        for delta, seconds in ((-2, dt), (3, .08)):
            w.values[2] += delta
            w.observe(seconds)
            now = a.peer["now"]
            a._advance_watch({"start": start, "g_watch": None}, window, now,
                             float(now["time"]) - float(start["time"]), 3)
        assert a._verdict(window, 3, "complete") is expected
        assert not window["hit"] or window["before_hit_missing"]


def test_independent_body_procedure_retains_recent_entry_before_any_supplier():
    w = Encounter()
    a = w.actor
    leaf = w.candidate()
    w.values[2] += 2
    w.observe()
    for _ in range(12):
        w.observe()
    gate = {"source": "z", "kind": "numeric", "test": "increases"}
    captured = a._observed_motor_gates()
    gates = [row for row in captured if row[0] == gate]
    assert len(gates) == 1
    witness = gates[0][1]
    assert .75 < w.when - float(witness[-1]["source_time"]) < 2
    a.marks["binding"] = {"request": "independent", "heard": None, "independent": True,
                          "gates": gates, "step": leaf["step"], "issue_cutoff": w.seq}
    a._learning_horizon = "0.25"
    w.values[1] += 1
    w.observe()
    a._learn("independent", leaf["receiver"], [a._point(a.peer["now"])], 52, w.seq)
    actual = a.reidentification["consumers"][0]["leaf"]
    assert actual["gate"] == gate and actual["dose_range"] == [52, 52] and actual["independent"]
    assert not a.transfer["suppliers"]
    for _ in range(16):
        w.observe()
    assert all(r[0] != gate for r in a._observed_motor_gates())


def test_free_choice_requires_supplier_and_binding_and_releases_measured_procedure():
    w, supplier, leaf = calibrated()
    a = w.actor
    snapshot = a.state
    for condition, expected in ((None, "x"), (("supplier", supplier["id"]), None),
                                (("binding", design.consumer_key(leaf)), None), (("source", supplier["id"]), "x")):
        replica = ReidentificationIGUS(snapshot)
        replica.intervention = condition
        offers = []
        replica.offer_port = lambda offer, _: offers.append(offer)
        replica.propose(w.context)
        assert offers[0]["free"] == expected
    seen = []
    a.offer_port = lambda offer, _: seen.append(offer)
    p = a.propose(w.context)
    assert p["command"]["argument"] == "x" and seen[0]["ordinary"] is not None
    w.deliver(p, dispatch=True)
    w.observe()
    w.values[2] += 2
    w.observe()
    assert a.transfer["ticket"]["consumer"] == design.consumer_key(leaf)
    for _ in range(12):
        w.observe()
    p = a.propose(w.context)
    assert p["controls"] == leaf["step"]["controls"] and p["scientific"]["trial"]["receiver"] == leaf["receiver"]
    w.deliver(p, dose=52)
    for _ in range(40):
        w.observe()
    release = next(r for r in w.log if r["kind"] == "public-mark-transfer-release" and r["result"] == "accepted")
    assert .75 < float(release["represented_release"]) - float(release["represented_hit"]) <= 2
    assert release["same_scope"]


def test_independent_private_source_open_without_consumer_and_actual_partner_print(tmp_path):
    w, supplier, _ = calibrated(consumer=False)
    seen = []
    w.actor.offer_port = lambda o, _: seen.append(o)
    w.actor.propose(w.context)
    template = seen[0]
    assert template["selected"]["forecasts"]["choice"] == "x" and template["nominations"] == []
    path = tmp_path / "ledger"
    public_marks.initialize(path, "w", gallery=True)
    commitments = port.initialize(path, "w", reidentification=True)
    db = public_marks.connect(path)
    keys = port.keys_for(db, "w", commitments)
    recipient = object.__new__(port.TransferPort)
    recipient.db, recipient.role, recipient.fixture = db, "B", False
    offers, swapped = [], 0
    for i in range(220):
        t = i * 9 + 1
        authored = {**template, "turn": i + 10, "issue": i + 1, "clock": i + 1}
        row = port.register(db, keys, "A", authored, t)
        offers.append(row)
        verify_draw(keys, row)
        if row["kind"] == "effect-source-probe" and row["assigned"] in design.MARKS:
            args = {"bridge_instance": "recipient", "sequence": i + 1, "server_time": t + .1}
            pair = recipient.assignment(args, 0, row["assigned"])
            assert pair[1] == row["presented"] and recipient.assignment(args, 0, row["assigned"]) == pair
            swapped += pair[1] != row["assigned"]
    verify_effect_schedule(offers, keys)
    assert swapped and offers[0]["effect_registration"]["supplier"] == supplier["id"]
    assert not port.get_state(db)["first"] and 192 <= sum("effect_opportunity" in r for r in offers) <= 200
    assert sum(r["kind"] == "effect-source-probe" for r in offers) == 50
    balanced = [r["assigned"] for r in offers if r["kind"] == "diagnostic"]
    for j in range(0, len(balanced)-2, 3):
        assert Counter(balanced[j:j+3]) == Counter(("x", "q", "quiet"))
    copy = deepcopy(offers)
    del copy[0]["effect_registration"]
    with pytest.raises(ValueError, match="registration"):
        verify_effect_schedule(copy, keys)
    db.close()


def test_cold_grade_distinguishes_source_memory_from_direct_use_and_future_evidence():
    from empirical_lawhood.api.quake_reidentification_readout import assess

    gate = {"source": "s2", "kind": "numeric", "test": "increases"}
    nomination = {"supplier": "s", "consumer": "p", "mark": "q", "leaf": {"receiver": "Y"}}
    frozen = {"role": "B", "issue": 30, "nomination": nomination, "novelty": "practiced"}
    grade = {"nomination": frozen, "primary": "verified-first-free-transfer",
             "physical_source": "verified-partner-supply", "recognition_across_boundaries": False}
    selected = {**nomination, "gate": gate, "forecasts": {"route": "composed"},
                "entry_already_available": False, "start": [{"value": "16"}]}
    row = {"role": "B", "issue": 30, "kind": "protected-free", "authored": {
        "selected": selected, "free": "q", "clock": 100}, "public_send": {"mark": "q"},
        "positive_peer": True, "consumer_assessed": True, "p_request": "rP", "p_dose": 52,
        "y": "absent", "physical_g": {"status": "attributed", "mechanism": "native-look-delayed-brush-carries-observer"},
        "physical_w": {"status": "attributed"}, "replay": {"factual": {"reproduced": True, "purpose": "G,P,Y"},
        "supplier": {"purpose": "other"}, "binding": {"purpose": "other"}, "source": {"purpose": "other"}}}
    def watched(seq, clock):
        return {"hit": {"seq": seq, "scope": "body-1"}, "hit_location": {"available_ns": clock}}
    out = {"observer": "B", "supplier": "s", "assessment": {"issue": 30, "confirmed": True},
           "gate": watched(32, 120), "early": watched(31, 115)}
    evidence = {"public-mark-peer-decision-clock": [{"observer": "B", "cutoff": 34, "clock_ns": 140}],
                "public-mark-issued": [{"observer": "B", "request": "rP", "cutoff": 34}],
                "public-mark-transfer-outcome": [out], "public-mark-transfer-release": [
                    {"observer": "B", "issue": 30, "consumer": "p", "result": "accepted",
                     "represented_hit": "1.5", "represented_release": "2.5", "same_scope": True}]}
    def result():
        return assess([row], {"first": frozen}, evidence, grade, {})
    assert result()["recognized_and_used_original_body_lift"]
    assert result()["primary"] == "verified-source-sensitive-use"
    assert not result()["releases"][0]["within_original_lease"]
    row["replay"]["source"]["purpose"] = "G,P,Y"
    assert result()["primary"] == "verified-deliberate-use" and not result()["recognized_and_used"]
    out["gate"]["hit_location"]["available_ns"] = 150
    assert result()["primary"] == "incomplete-physical-chain"
    assert not result()["verified_instrumental_recruitment"]


def test_acquired_cue_can_be_examined_while_the_body_also_affords_a_test():
    from empirical_lawhood.methods.online_procedures import identity

    w, s, _ = calibrated()
    a = w.actor
    a._candidates()
    cue = identity("event", s["w_term"])
    rows = []
    for i, op in enumerate(("x", "q", "quiet") * 4, 1):
        row = {**attempt(i, op, op == "q", op == "q"), "mode": "diagnostic"}
        row["events"] = {cue: row["events"]["w"]}
        row["landmark"]["w"] = cue
        rows.append(row)
    s.update(attempts=rows, full_since_source=2)
    (candidate,), eligible = a._candidates()
    assert candidate["forecasts"]["route"] == "composed" and a._entry_support(s["gate"])
    assert candidate["w_only"] and not eligible
    a._open("x", s["w_term"], candidate, "diagnostic")
    assert a.transfer["window"]["watches"][0]["w_only"]
    assert s["full_since_source"] == 0


def test_archived_height_witness_requires_the_sender_and_a_unique_tick_pair():
    from empirical_lawhood.adapters.quake.reidentification_physics import received_witness

    class Ticks:
        def interval(self, *_):
            return [{"time": t, "tick": n, "arrival": t, "A": {"position": [0, 0, z]}}
                    for n, t, z in ((4, 2., 51.5), (5, 2.02, 53.25))]

    route = {"world": "w", "sender": "A", "recipient": "B", "own_body": 7, "own_entity": 2,
             "source_body": 5, "body_carried": True, "floor_ticks": [4, 6], "request": "r",
             "integration": [1, 1.02], "dose_ms": 41}
    loc = {"body": 7, "world": "w", "identity": ["w", 1, 19, "EL-A"]}
    watch = {"term": {"source": "s2", "test": "increases", "kind": "numeric"},
             "prior": {"seq": 33, "value": "51.5"}, "hit": {"seq": 34, "value": "53.25"},
             "prior_location": {**loc, "server_time": 2., "arrival": 2100000000},
             "hit_location": {**loc, "server_time": 2.02, "arrival": 2200000000, "available_ns": 2300000000}}
    assert received_witness(Ticks(), route, watch)["received"] == [33, 34]
    assert received_witness(Ticks(), {**route, "body_carried": False}, watch) is None
    watch["hit_location"]["identity"] = ["w", 0, 19, "EL-A"]
    assert received_witness(Ticks(), route, watch) is None


def test_an_entry_already_in_memory_never_counts_as_needing_reproduction():
    w, s, _ = calibrated()
    w.values[2] += 1
    for _ in range(3):
        w.observe()
    (candidate,), nominations = w.actor._candidates()
    assert candidate["gate"] == s["gate"] and candidate["entry_already_available"] and not nominations
    for _ in range(26):
        w.observe()
    (candidate,), nominations = w.actor._candidates()
    assert not candidate["entry_already_available"] and nominations == [candidate]
