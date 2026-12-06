# SPDX-License-Identifier: MPL-2.0
"""First-use transfer through actual actor choices, durable assignments and scoring."""

from copy import deepcopy
from fractions import Fraction

import pytest

from empirical_lawhood.adapters.quake import public_marks, transfer_port as port
from empirical_lawhood.api.quake_transfer_archive import verify_draw
from empirical_lawhood.methods import transfer_design as design
from empirical_lawhood.methods.first_use_igus import FirstUseIGUS
from tests.test_quake_gallery import Gallery, attempt


class TransferWorld(Gallery):
    def __init__(self):
        super().__init__()
        self.actor = FirstUseIGUS()
        self.actor.evidence_recorder = self.log.append
        self.frame()
        self.frame()
        self.frame()
        self.actor._declare_controls(self.context["controls"])
        self.actor.profile = self.context["contact_profile"]


def setup_transfer():
    w = TransferWorld()
    leaf = w.candidate()
    a = w.actor
    a._issue_clock = None
    _, start = a._entry_support(leaf["gate"])
    sid = design.supplier_key(leaf["scope"], leaf["gate"], start)
    rows = [
        attempt(i, op, op == "x", False) for i, op in enumerate(("x", "q", "quiet") * 2)
    ]
    a.transfer["suppliers"] = [
        {
            "id": sid,
            "scope": leaf["scope"],
            "bin": start,
            "gate": leaf["gate"],
            "origin": 0,
            "origin_request": "other.11",
            "last": 1,
            "wait": 0,
            "attempts": rows,
            "w_key": None,
            "w_term": None,
            "w_bin": None,
        }
    ]
    return w, leaf, sid


def test_fresh_history_uses_inherited_numerical_work_before_any_transfer():
    w = TransferWorld()
    chosen = w.actor.propose(w.context)
    assert chosen is not None and w.actor.transfer["suppliers"] == []
    assert w.actor.transfer["ticket"] is None


def test_fair_ordinary_competition_parking_and_free_transfer():
    w, leaf, sid = setup_transfer()
    a = w.actor
    a.transfer["suppliers"][0]["origin"] = 2
    off = []
    a.offer_port = lambda o, _: off.append(o)
    p = a.propose(w.context)
    assert off[0]["nominations"] and off[0]["free"] == "x"
    assert p["command"]["argument"] == "x"
    assert off[0]["ordinary"] is not None
    w.deliver(p, dispatch=True)
    w.actor = FirstUseIGUS(a.state)
    w.actor.evidence_recorder = w.log.append
    w.frame()
    w.values[0] = 2
    w.frame()
    t = w.actor.transfer["ticket"]
    assert (
        t
        and t["issue"] == off[0]["issue"]
        and t["consumer"] == design.consumer_key(leaf)
    )
    for _ in range(40):
        w.frame()
    assert w.actor.transfer["suppliers"][0]["attempts"][-1]["g"] is True
    assert w.actor.transfer["suppliers"][0]["attempts"][-1]["confirmed"]
    assert FirstUseIGUS(w.actor.state).state == w.actor.state


def test_decision_changes_with_remembered_supplier_and_not_with_id_alias():
    w, leaf, sid = setup_transfer()
    a = w.actor
    a.transfer["suppliers"][0]["origin"] = 2
    state = a.state
    for intervention in (("binding", design.consumer_key(leaf)), ("supplier", sid)):
        copy = FirstUseIGUS(state)
        copy.intervention = intervention
        out = []
        copy.offer_port = lambda authored, _: out.append(authored)
        copy.propose(w.context)
        assert out[0]["free"] is None
    assert design.consumer_key(
        {**leaf, "id": "different", "request": "later.10"}
    ) == design.consumer_key(leaf)
    a.transfer["ordinary_wait"] = 4
    out = []
    a.offer_port = lambda o, _: out.append(o)
    a.propose(w.context)
    assert out[0]["nominations"] and out[0]["free"] is None


def test_parked_gate_does_not_block_and_can_resume():
    w, leaf, sid = setup_transfer()
    dormant = deepcopy(leaf)
    dormant["gate"] = {**leaf["gate"], "value": "0"}
    dormant["origin"] = 0
    w.actor.peer["bank"].insert(0, dormant)
    c, _ = w.actor._candidates()
    assert not any(item.get("leaf") == dormant for item in c)
    w.values[0] = 2
    w.frame()
    w.frame()
    candidates, _ = w.actor._candidates()
    assert any(item.get("leaf") == dormant for item in candidates)


def test_protected_offer_consumed_on_decline_durable_draws_and_both_directions(
    tmp_path,
):
    w, leaf, _ = setup_transfer()
    w.actor.transfer["suppliers"][0]["origin"] = 2
    w.actor.transfer["ordinary_wait"] = 100
    offers = []
    w.actor.offer_port = lambda o, _: offers.append(o)
    w.actor.propose(w.context)
    first = offers[0]
    dbfile = tmp_path / "ledger"
    public_marks.initialize(dbfile, "world", gallery=True)
    commitments = port.initialize(dbfile, "world")
    db = public_marks.connect(dbfile)
    keys = port.keys_for(db, "world", commitments)
    row = port.register(db, keys, "B", {**first, "clock": 100}, 1.0)
    assert (
        row["kind"] == "protected-free"
        and row["assigned"] is None
        and not row["authored"]["free"]
    )
    assert port.register(db, keys, "B", row["authored"], 2.0) == row
    with pytest.raises(ValueError):
        port.register(db, keys, "B", {**row["authored"], "clock": 101}, 2.0)
    for i in range(110):
        o = {**first, "issue": first["issue"] + 1 + i, "turn": 20 + i, "clock": 101 + i}
        rr = port.register(db, keys, "B", o, 10.0 + 9 * i)
        verify_draw(keys, rr)
    s = port.get_state(db)
    assert s["first"]["role"] == "B" and s["first"]["issue"] == first["issue"]
    assert s["stage"] == "ended" and s["source_index"] == 50
    assert all(x in design.CELLS for x in [port.allocation(keys, i) for i in range(50)])
    db.close()


def test_assigned_contrasts_missingness_and_quiet():
    def rows(quiet):
        result = []
        for a, b in design.CELLS:
            for n in range(10):
                g = n < (quiet if a == "quiet" else 9 if b == "x" else 1)
                result.append(dict(index=len(result), original=a, presented=b, g=g))
        return result

    positive = design.source_contrast(rows(1), "x")
    assert (
        positive["decision"] == "material-assigned-contrast"
        and Fraction(positive["chance_product"]) >= 20
    )
    assert design.source_contrast(rows(9), "x")["decision"] == "missed-material-margin"
    assert (
        design.source_contrast([{**r, "g": None} for r in rows(1)], "x")["decision"]
        == "insufficient-opportunity"
    )
    with pytest.raises(ValueError):
        design.source_contrast(rows(1)[1:], "x")
    assert design.source_contrast([], "q")["identity_minus_quiet"] is None


def test_incidental_nomination_uses_later_prospective_attempts_only():
    w = TransferWorld()
    leaf = w.candidate()
    a = w.actor
    a._issue_clock = None
    a._acquired_terms = lambda: {"first": (leaf["gate"], leaf["gate_witness"])}
    a._open("q", leaf["receiver"], None, "startup")
    p = a.transfer["window"]
    p.update(confirmed=True, request="earlier.mark", status="confirmed")
    w.frame()
    w.values[0] = 2
    w.frame()
    for _ in range(40):
        w.frame()
    (supplier,) = a.transfer["suppliers"]
    assert supplier["gate"] == leaf["gate"] and supplier["attempts"] == []
    assert not a._stats(supplier)["choice"]


def test_source_only_exposure_preserves_direct_forecast():
    base = [
        attempt(i, op, op == "q", op == "q")
        for i, op in enumerate(("q", "x", "quiet") * 4, 1)
    ]
    # Explicitly give scored landmark forecasts from past history to both alternatives.
    for i, r in enumerate(base):
        r["late"] = r["g"]
        r["confirmed"] = True
        r["landmark"] = {
            "w": "w",
            "cutoff": i,
            "conditional": "3/4" if r["late"] else "1/4",
            "pooled": "1/2",
        }
        r["g_seq"] = 1000 + i
    candidate = {"attempts": base, "w_key": "w"}
    before = design.forecast(candidate)
    added = [
        {
            **base[0],
            "issue": 100 + i,
            "operation": op,
            "g": None,
            "late": None,
            "g_seq": None,
            "landmark": {},
            "events": {"w": op == "x"},
        }
        for i, op in enumerate(("x", "q", "x", "q"))
    ]
    after = design.forecast({**candidate, "attempts": base + added})
    assert before["direct"] == after["direct"]
    assert before["composed"] != after["composed"] and after["route"] == "composed"
    assert (before["choice"], after["choice"]) == ("q", "x")


def test_prior_practice_preserves_dose_and_obscured_novelty(tmp_path):
    w, leaf, _ = setup_transfer()
    gate = leaf["gate"]
    start = w.actor.peer["now"]
    history, bin_value = w.actor._entry_support(gate)
    t = float(start["time"])
    dbfile = tmp_path / "ledger"
    public_marks.initialize(dbfile, "w", gallery=True)
    port.initialize(dbfile, "w")
    db = public_marks.connect(dbfile)
    nomination = {"mark": "q", "leaf": {**leaf, "id": "new-name"}, "bin": bin_value}
    send = {
        "request": "prior-mark",
        "operation": "q",
        "start": start,
        "history": {gate["source"]: history},
    }
    body = {
        "request": "prior-motor",
        "step": leaf["step"],
        "start": {**start, "time": str(t + 0.6)},
        "gates": [[gate, [{"source_time": str(t + 0.5)}]]],
    }
    assert port.prior_exposure(db, "B", nomination)[0] == "unused"
    for kind, clock, event, receipt in (
        ("public-start", t, send, {"command_dispatched": True}),
        (
            "motor-start",
            t + 0.6,
            body,
            {
                "control_values_received": True,
                "applied_duration_ms": leaf["dose_range"][0],
            },
        ),
    ):
        db.execute(
            "INSERT INTO transfer_contacts VALUES(?,?,?,?,?,?)",
            (
                "B",
                event["request"],
                kind,
                clock,
                public_marks.encoded(event),
                public_marks.encoded(receipt),
            ),
        )
    assert port.prior_exposure(db, "B", nomination)[0] == "practiced"
    db.execute("UPDATE transfer_contacts SET terminal=NULL WHERE request='prior-motor'")
    assert port.prior_exposure(db, "B", nomination)[0] == "unknown"
    assert port.prior_exposure(db, "A", nomination)[0] == "unused"
    db.close()


def test_private_boundaries_and_prepared_source_cells_are_exchangeable(tmp_path):
    dbfile = tmp_path / "ledger"
    public_marks.initialize(dbfile, "w", gallery=True)
    keys = port.initialize(dbfile, "w")
    db = public_marks.connect(dbfile)
    secrets = port.keys_for(db, "w", keys)
    assert sorted(port.boundary(secrets, i)["toggle"] for i in range(3)) == [
        False,
        True,
        True,
    ]
    for i in range(3):
        assert port.boundary(secrets, i)["length"] in (24, 32, 40)
        assert sorted(port.boundary_probe(secrets, i, j) for j in range(4)) == [
            "q",
            "q",
            "x",
            "x",
        ]
    assert set(port.allocation(secrets, i) for i in range(1000)) == set(design.CELLS)
    db.close()


def test_native_generic_cause_requires_peer_input_at_rest_and_stationary_observer(
    tmp_path,
):
    from empirical_lawhood.adapters.quake.transfer_motion import (
        HEADER,
        MOVE,
        NativeMoves,
    )

    path = tmp_path / "motion"

    def movement(i, t, slot, request, before, after):
        fields = [
            i,
            1,
            20 + slot,
            slot,
            2,
            request,
            t,
            10,
            0,
            300 if request else 0,
            0,
            0,
            0,
            1,
            1,
            0,
            0,
        ]
        return MOVE.pack(
            b"a" * 32, *fields, before, 0, 0, after, 0, 0, 0, 0, 0, 0, 0, 0
        )

    path.write_bytes(
        HEADER
        + b"".join(
            (
                movement(1, 1.0, 0, 0, 2, 2),
                movement(2, 1.0, 1, 0, 5, 5),
                movement(3, 1.04, 0, 0, 2, 2),
                movement(4, 1.04, 1, 7, 5, 7),
                movement(5, 1.08, 0, 0, 2, 2),
                movement(6, 1.08, 1, 0, 7, 7),
            )
        )
    )
    native = NativeMoves(path)
    loc = {"world": "a" * 32, "body": 2, "identity": ["a" * 32, 0, 20, "EL-B"]}
    w = {
        "term": {"kind": "numeric", "source": "r1.1.333.0", "test": "increases"},
        "prior": {"value": 3},
        "hit": {"value": 5},
        "prior_location": {**loc, "server_time": 1.0},
        "hit_location": {**loc, "server_time": 1.08},
    }
    assert native.relative_change(w, 7, 1.035, 1.06)["status"] == "attributed"
    assert native.relative_change(w, 8, 1.035, 1.06) is None
    w["hit"]["value"] = 8
    assert native.relative_change(w, 7, 1.035, 1.06) is None
