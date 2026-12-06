# SPDX-License-Identifier: MPL-2.0
"""Prospective service, scene tenure and omission through real participant and receipt entry points."""

from copy import deepcopy
from hashlib import sha256

import pytest

from empirical_lawhood.api.quake_component_audit import LEVELS, contrast, eligible
from empirical_lawhood.api.quake_inquiry_audit import WithoutComponentOmission, choice
from empirical_lawhood.execution.operational_encounter import exact_json
from empirical_lawhood.methods.online_igus import MODES
from empirical_lawhood.methods.online_receivers import point
from empirical_lawhood.methods.procedural_igus import ProceduralIGUS
from tests.test_online_igus import World, perform_pair, scene


def new_world():
    w = World()
    w.actor = ProceduralIGUS()
    w.frame()
    w.frame()
    return w


def issue_numeric(w, controls, receiver=0):
    a = w.actor
    q = a._open_question(controls, receiver, "controlled observed input")
    a.activity_cursor = 0
    a.service = 0
    p = a.propose({"controls": w.context["controls"]})
    assert p["scientific"]["question_id"] == q["id"]
    return p


def work_turn(w, mode):
    w.actor.service = 2
    w.actor.next_mode = MODES.index(mode)
    return w.actor.propose(w.context)


def offer(w, term):
    a = w.actor
    a.agenda.questions.clear()
    a.agenda.waiting.clear()
    a.agenda.offer(
        term, [point(a.previous), point(a.current)], "0.25", a.current, a._record
    )
    return next(iter(a.agenda.questions.values()))


def compounds(w):
    controls = {d["id"]: 0 for d in w.context["controls"]}
    full = dict(controls, a1=1, a4=-1)
    for _ in range(2):
        w.actor.work_questions.clear()
        p = issue_numeric(w, full)
        w.deliver(p, dose=42)
        w.values[0] += 1
        w.frame()
    return full


@pytest.mark.parametrize(
    "ending", ["use", "counterexample", "wrong-dose", "body-loss", "refused"]
)
def test_component_contacts_are_frozen_paired_and_used_only_after_both_orders(ending):
    w = new_world()
    full = compounds(w)
    term = {"source": "x", "kind": "numeric", "test": "increases"}
    offer(w, term)
    a = w.actor
    events = []
    a.evidence_recorder = events.append
    arms = []
    baseline = w.values[0]
    for i in range(5 if ending == "use" else 2):
        w.values[0] = baseline
        w.frame(0.04)
        a.service, a.next_mode = 2, MODES.index("parameter")
        cut = a.checkpoint()
        p = a.propose(w.context)
        desc = p["scientific"]["trial"]["component_comparison"]
        arms.append(desc["arm"])

        assert (
            choice(ProceduralIGUS(cut), w.context)["sha256"]
            == sha256(exact_json(p).encode()).hexdigest()
        )
        if i == 0:
            assert (
                choice(WithoutComponentOmission(cut), w.context)["mode"] == "parameter"
            )
        changed = [k for k in full if float(full[k]) != float(p["controls"][k])]
        assert changed == ([desc["component"]] if desc["arm"] == "omitted" else [])
        if i == 4:
            assert desc["role"] == "use-supported-simplification"
            assert {k: len(v) for k, v in desc["supporting_trials"].items()} == {
                "full/omitted": 2,
                "omitted/full": 2,
            }
        w.deliver(
            p,
            dose=30 if ending == "wrong-dose" and i else 42,
            status="refused" if ending == "refused" and i else None,
        )
        if ending == "body-loss" and i:
            w.body = "different-body"
        w.frame(0.04)
        a = w.actor = ProceduralIGUS(w.actor.checkpoint())
        a.evidence_recorder = events.append
        if not (ending == "counterexample" and i):
            w.values[0] += 2
        while a.trial:
            w.frame(0.0625)
    pair = [e for e in events if e["kind"] == "component-pair-assessed"]
    ends = [e["reason"] for e in events if e["kind"] == "component-inquiry-ended"]
    if ending == "use":
        assert arms == ["full", "omitted", "omitted", "full", "omitted"]
        assert [p["result"] for p in pair] == ["both-occurred"] * 2
        assert ends == ["simpler-use-occurred"]
    else:
        assert not any(
            e["kind"] == "component-simplification-supported" for e in events
        )
        if ending == "counterexample":
            assert ends == ["matched-counterexample"]
        if ending == "wrong-dose":
            assert pair[-1]["result"] == "unmatched-dose"
        if ending == "refused":
            assert pair[-1]["result"] == "unscored-window"
        if ending == "body-loss":
            assert w.actor.omission is None and ends


def test_omission_keeps_gate_and_other_stage_of_a_retained_pair():
    w = new_world()
    compounds(w)
    a = w.actor
    w.actor.work_questions.clear()
    other = {d["id"]: int(i == 0) for i, d in enumerate(w.context["controls"])}
    w.deliver(issue_numeric(w, other), dose=42)
    w.values[1] -= 1
    w.frame()
    gate = {"source": "x", "kind": "numeric", "test": "increases"}
    offer(w, gate)
    first = work_turn(w, "ordered")
    perform_pair(w, first)
    (key,) = a.procedures.records
    original = deepcopy(a.procedures.records[key]["definition"])
    offer(w, gate)
    arm1 = work_turn(w, "procedure-test")
    assert arm1["scientific"]["trial"]["mode"] == "component-pair"
    assert arm1["scientific"]["trial"]["steps"] == original["steps"]
    baseline = w.values[:]
    perform_pair(w, arm1)
    w.values[:] = baseline
    w.frame(0.03)
    arm2 = work_turn(w, "procedure-test")
    plan = arm2["scientific"]["trial"]
    desc = plan["component_comparison"]
    assert desc["arm"] == "omitted" and desc["origin_procedure"] == key
    assert plan["second_stage_rule"]["predicate"] == original["gate"]
    assert plan["steps"][1 - desc["stage"]] == original["steps"][1 - desc["stage"]]
    assert original == w.actor.procedures.records[key]["definition"]
    tampered = a.checkpoint()
    tampered["receiver_engine"]["trial"]["plan"]["steps"] = original["steps"]
    with pytest.raises(ValueError, match="frozen controls"):
        ProceduralIGUS(tampered)


@pytest.mark.parametrize("ending", ["use", "refused", "scope"])
def test_reserved_waiting_operand_gets_one_turn_and_returns_to_its_origin(ending):
    w = new_world()
    a = w.actor
    menu = {d["id"]: 0 for d in w.context["controls"]}
    controls = dict(menu, a0=1)
    w.deliver(issue_numeric(w, controls), dose=42)
    w.values[0] += 1
    w.frame()
    q = offer(w, {"source": "x", "kind": "numeric", "test": "increases"})
    a.work_questions.clear()
    for _ in range(16):
        w.frame(0.012)
        a._open_question(controls, 0, "occupy a numeric slot")
    origin = {
        "scope": {
            "clock_id": a.current["clock_id"],
            "context_id": a.current["context_id"],
        },
        "sequence": a.current["sequence"],
        "source_sha256": a.current["payload_sha256"],
        "blocked_question": q["id"],
        "mode": "ordered",
        "earlier_request": "old.1",
        "earlier_receipt": 1,
    }
    a._open_question(dict(menu, a2=1), 1, "reacquire", origin=origin)
    events = []
    a.evidence_recorder = events.append
    assert a.return_work["question"] in a.numeric_waiting
    w.frame(0.02)
    a.service = 0
    p = a.propose(w.context)
    assert p["scientific"]["question_origin"] == origin
    assert len(a.work_questions) == 16 and len(a.numeric_waiting) <= 16
    req = w.deliver(p, dose=42, status="refused" if ending == "refused" else None)
    w.values[1] += 2
    if ending == "scope":
        w.body = "another-body"
    w.frame(0.05)
    if ending != "use":
        assert a.return_work is None
        return
    a = w.actor = ProceduralIGUS(a.checkpoint())
    a.evidence_recorder = events.append
    assert a.return_work["receipt"] and a.return_work["phase"] == "return"
    p = work_turn(w, "overlay")
    plan = p["scientific"]["trial"]
    assert plan["question_id"] == q["id"] and plan["mode"] == "ordered"
    assert req["request_id"] in [r["request_id"] for r in plan["parents"]]
    assert not a.return_work and any(
        e.get("reason") == "used-by-origin" for e in events
    )


def test_one_nominated_scene_tenure_displaces_another_and_expires_on_real_loss():
    w = World()
    w.actor = ProceduralIGUS()
    w.channels, w.values = ["x", "y", "z"], [0.0, 0.0, 0.0]
    rows = [[i, i, i, i] for i in range(10)]
    events = []
    w.actor.evidence_recorder = events.append

    def frame(rows, frontier):
        w.frame(
            0.01,
            records=[
                {
                    **scene(rows, frontier),
                    "position_relation": {
                        "columns": [1, 2, 3],
                        "body_channels": w.channels,
                    },
                }
            ],
        )

    frame(rows, 1)
    frame(rows, 2)
    a = w.actor
    q = offer(
        w,
        {"source": "objects.0.1.0", "kind": "numeric", "test": "recurs", "value": "0"},
    )
    assert a.agenda.lease["question"] == q["id"]
    for i in range(3, 11):
        frame(rows, i)
    assert max(len(t) for t in a.agenda.tracks.values()) == 8 and a.agenda.lease
    assert any(
        e["kind"] == "scene-rotation-changed"
        and e["retained"] == "0"
        and e["displaced"] != "0"
        for e in events
    )
    w.actor = a = ProceduralIGUS(a.checkpoint())
    assert a.agenda.lease["birth"] == 1
    frame(rows[1:], 11)
    assert a.agenda.lease is None and "objects.0.1.0" not in a.agenda.relative_sources


def test_investigator_contrast_retains_reverse_order_and_unsupported_combinations():
    def sampled(rid, t, arm, dose=42, continuity=0):
        x = ["0"] * 20
        x[9] = "100"
        start = {
            "values": x,
            "sequence": t,
            "source_time": t,
            "clock_id": "clock",
            "context_id": "body",
        }
        return eligible(
            {
                "request": rid,
                "controls": {"a3": -1, "a6": int(arm == "full")},
                "requested": 64,
                "dose": dose,
                "horizon": "0.5",
                "start": start,
                "previous": start,
                "end": start,
                "continuity": continuity,
            }
        )

    result = contrast(
        [
            sampled("a", 1, "full"),
            sampled("b", 2, "omitted"),
            sampled("c", 3, "full"),
            sampled("d", 4, "full", 41),
            sampled("e", 5, "full", continuity=1),
        ]
    )
    for level in LEVELS:
        r = result["by_entry"][level]
        assert (
            r["matched"],
            r["distinct_controls"],
            r["full_first"],
            r["omitted_first"],
        ) == (2, 1, 1, 1)
        assert r["unmatched"] == ["d", "e"]


def test_omission_instrument_can_be_published_as_an_exact_primary_manifest():
    from empirical_lawhood.api.quake_component_audit import READOUT
    from empirical_lawhood.methods.procedural_igus import INSTRUMENT
    from empirical_lawhood.storage.operational_encounter import document_bytes

    assert document_bytes(
        {"instrument": {**INSTRUMENT, "investigator_readout": READOUT}}
    )


def test_native_pitch_fixture_can_observe_recentering_during_held_delivery():
    from empirical_lawhood.api.quake_encounter import _pitch_reading

    def observe(input_pitch, prediction):
        return _pitch_reading(
            {
                "channel": "client_state",
                "input_view_angles": [input_pitch, 0, 0],
                "view_angles": [prediction, 0, 0],
            },
            345,
        )

    assert observe(-15.0018310546875, -15.0018310546875)["channel"] == "input"
    assert (
        observe(-14.917499542236328, -15.0018310546875)["channel"]
        == "predicted-with-signed-input"
    )
    at_stop = _pitch_reading(
        {
            "channel": "client_state",
            "input_view_angles": [-66.7104721069336, 0, 0],
            "view_angles": [-69.9993896484375, 0, 0],
        },
        -100,
    )
    assert at_stop["channel"] == "predicted-with-signed-input"
    assert observe(80, -15) is None
    assert observe(345, -15) is None
    assert observe(80, 80) is None
    assert observe(0, 0) is None
