# SPDX-License-Identifier: MPL-2.0
"""Exercise prospective distinctions through the ordinary contact and receipt path."""

from copy import deepcopy
from hashlib import sha256
import json

import pytest

from empirical_lawhood.api.quake_inquiry_audit import (
    choice,
    decisions,
    compare_forecast,
)
from empirical_lawhood.methods.online_contacts import construct
from empirical_lawhood.methods.online_graining import TimedHistory, previous_at
from empirical_lawhood.methods.online_igus import OnlineIGUS
from empirical_lawhood.methods.online_procedures import (
    AFTER,
    choose_consumer,
    entry_matches,
)
from empirical_lawhood.methods.online_receivers import point, scope
from empirical_lawhood.methods.situated_igus import SituatedIGUS
from tests.test_online_igus import World, choose_mode, scene


def world():
    w = World()
    w.actor = SituatedIGUS()
    w.frame()
    return w


def numerical_history(w):
    for _ in range(16):
        p = w.actor.propose({"controls": w.context["controls"]})
        w.deliver(p, dose=42)
        w.values[0] += float(p["controls"]["a0"])
        w.values[1] += float(p["controls"]["a2"])
        w.frame(0.12)
        if any(
            s["start"]["values"][0] != s["end"]["values"][0] for s in w.actor.samples
        ):
            break


@pytest.mark.parametrize("refused", [False, True])
def test_receipt_gates_independent_parameter_parent_and_recovery(refused):
    w = world()
    numerical_history(w)
    rows = list(w.actor.samples)
    p = choose_mode(w, "parameter")
    request = w.deliver(
        p, status="refused" if refused else None, dose=0 if refused else 19
    )
    w.actor = SituatedIGUS(w.actor.checkpoint())
    w.values[0] += 2
    w.frame(0.07)
    assert list(w.actor.samples) == rows
    admitted = [
        s
        for s in w.actor.construction_samples
        if s["request_id"] == request["request_id"]
    ]
    assert bool(admitted) is (not refused)
    if admitted:
        (sample,) = admitted
        assert sample["actual_duration_ms"] == 19
        assert (
            sample["start"]["sequence"]
            < sample["receipt_event_sequence"]
            < sample["end"]["sequence"]
        )
        w.actor._admit(sample, "parameter")
        assert len(w.actor.parents) == len(rows) + 1
    w.actor.continuity_break("test interrupted recording")
    assert not w.actor.construction_samples and not w.actor.timeline.rows


def test_temporal_witness_requires_causal_bracket_and_continuous_coverage():
    w = world()
    for i in range(10):
        w.values[0] = i
        w.frame(0.05)
    history = TimedHistory(w.actor.checkpoint()["situated"]["observations"])
    cur = w.actor.current
    witness = history.witness(cur, 0.26)
    assert (
        witness["observation"]["sequence"]
        < witness["following"]["sequence"]
        <= cur["sequence"]
    )
    sample = {"start": cur, "timed_witness": witness}
    assert previous_at(sample, 0.26) == witness["observation"]
    assert previous_at(sample, 0.36) is None
    w.frame(0.3)
    assert w.actor.timeline.witness(w.actor.current, 0.25) is None


def test_relative_scene_uses_received_frontier_and_loses_a_reused_key():
    w = World()
    w.actor = SituatedIGUS()
    w.channels, w.values = ["x", "y", "z"], [2, 3, 4]

    def update(rows, frontier):
        record = {
            **scene(rows, frontier),
            "position_relation": {"columns": [1, 2, 3], "body_channels": w.channels},
        }
        w.frame(0.05, records=[record])

    update([[7, 11, 13, 15]], 1)
    update([[7, 13, 13, 15]], 2)
    key = "objects.7.1.0"
    pair = w.actor.agenda.relative_sources[key]
    assert (
        list(map(float, pair[:2])) == [9, 11] and pair[3]["own_position_sequence"] == 2
    )
    update([[7, 13, 13, 15]], 2)
    assert w.actor.agenda.relative_sources[key][3]["sequence"] == 2
    update([[7, 0, 0, 0], [7, 2, 2, 2]], 3)
    assert not w.actor.agenda.relative_sources
    update([[7, 22, 2, 2]], 4)
    assert key not in w.actor.agenda.relative_sources
    assert w.actor.agenda.relative_sources["objects.7.5.0"][0] is None
    assert (
        SituatedIGUS(w.actor.checkpoint()).agenda.relative_sources
        == w.actor.agenda.relative_sources
    )


def test_unattempted_renewal_occupies_a_slot_and_can_only_be_used_once():
    w = world()
    a = w.actor
    controls = {d["id"]: 0 for d in w.context["controls"]}
    a.work_questions.clear()
    for i in range(17):
        w.frame(0.02)
        a._open_question(controls, 0, "observed change", source_sequence=w.seq)
    assert len(a.work_questions) == 16 and len(a.numeric_waiting) == 1
    q = min(
        a.work_questions.values(), key=lambda x: (x["source_input_sequence"], x["id"])
    )
    (waiting,) = a.numeric_waiting
    w.frame(5.69)
    cut = a.checkpoint()
    a._service_numeric_queue()
    assert (
        q["id"] in a._renewed_origin
        and q["id"] in a.work_questions
        and waiting in a.numeric_waiting
    )
    old = SituatedIGUS(cut)
    OnlineIGUS._service_numeric_queue(old)
    assert q["id"] not in old.work_questions and waiting in old.work_questions
    p = a.propose({"controls": w.context["controls"]})
    assert (
        p["scientific"]["question_id"] == q["id"]
        and a.work_questions[q["id"]]["issued"] == 1
    )
    w.deliver(p)
    w.frame(6.02)
    a._open_question(controls, 0, "a new waiting offer", source_sequence=w.seq)
    a._service_numeric_queue()
    assert q["id"] not in a.work_questions


def test_range_needs_independent_comparable_windows_and_vetoes_observed_absence():
    w = world()
    numerical_history(w)
    template = w.actor.samples[-1]
    own, gate, leaf = (
        {"kind": "numeric", "source": s, "test": "increases"} for s in ("x", "z", "y")
    )
    pt = point(w.actor.current)
    body = scope(w.actor.current)
    record = {
        "definition": {
            "receiver": own,
            "gate": gate,
            "origin_question": "supply",
            "parents": [],
        },
        "tested_output": {
            "scope": body,
            "gate_value": None,
            "output": {"value": "10.0", "witness": [pt]},
        },
    }
    q = {
        "id": "other",
        "scope": body,
        "receiver": leaf,
        "horizon": "0.5",
        "origin": [pt],
        "latest_occurrence": [pt],
        "last_selected": 0,
    }

    def witness(rid, coord, status):
        sample = deepcopy(template)
        sample.update(
            request_id=rid,
            window_evidence={
                "status": status,
                "phase": AFTER,
                "receiver": leaf,
                "horizon": "0.5",
            },
        )
        sample["start"]["values"][0] = str(coord)
        return sample

    samples = [witness("a", 8, "occurred"), witness("b", 12, "occurred")]

    def select(rows, continuous):
        return choose_consumer(
            record, [q], rows, w.actor.current, lambda _: "11.0", continuous=continuous
        )

    assert select(samples, {}) is None
    selected = select(samples, {"x": None})
    (req,) = selected["definition"]["requirements"]
    assert [r["request_id"] for r in req["bracket"]] == ["a", "b"]
    assert entry_matches(req, "11.5") and not entry_matches(req, "12.01")
    assert select(samples + [witness("negative", 9, "absent")], {"x": None}) is None
    assert entry_matches(
        {"value": "359", "interval": ["-2", "3"], "period": "360"}, "1"
    )
    assert not entry_matches(
        {"value": "359", "interval": ["-2", "3"], "period": "360"}, "10"
    )


def test_cold_decision_and_precommitted_error_on_one_delivered_contact():
    w = world()
    a = w.actor
    context = {**w.context, "duration_ms": 64, "contact_available": True}
    # Use a scripted calibration history in this fixture, then re-enter the actual selector.
    numerical_history(w)
    for _ in range(34):
        p = a.propose({"controls": w.context["controls"]})
        w.deliver(p, dose=42)
        w.values[0] += float(p["controls"]["a0"])
        w.frame(0.12)
    sample = a.samples[-1]
    control = sample["controls"]
    a.work_questions.clear()
    a.numeric_waiting.clear()
    q = a._open_question(control, 0, "matched contact", family=1)
    model_op = a._operation_for_question(q)
    assert model_op
    a.activity_cursor = 0
    a.service = 0
    state = a.checkpoint()
    pre = choice(SituatedIGUS(state), context)
    p = a.propose(context)
    assert p["scientific"]["paired_comparison"]["status"] == "precommitted"
    assert pre["proposal_id"] == p["proposal_id"]
    request = w.deliver(p, dose=42)
    w.frame(0.12)
    group = "assessments"
    outcome = next(
        r
        for r in a.records[group]
        if r.get("request_id") == request["request_id"] and "model_id" in r
    )
    rid = request["request_id"]
    directory = "operations/" + sha256(rid.encode()).hexdigest()

    class Store:
        def read(self, name):
            if name == directory + "/request.json":
                return {
                    "request_json": json.dumps(request),
                    "scientific_proposal": "sealed",
                }
            if name.endswith("/outcomes-one.json"):
                return {
                    "request_id": rid,
                    "checkpoint": "later",
                    "records": [[group, outcome["id"]]],
                }
            return {
                "inquiry_evidence": [
                    {
                        "kind": "decision-opportunity",
                        "cutoff": state["last_input_sequence"],
                        "ordinal": 1,
                        "disposition": "contact",
                        "predecision": "prior",
                        "contact_available": True,
                        "mode_search": [],
                        "proposal_sha256": pre["sha256"],
                    }
                ]
            }

        def read_ref(self, ref):
            if ref == "sealed":
                return {
                    "proposal_json": json.dumps(p),
                    "information_cutoff_sequence": state["last_input_sequence"],
                    "actor_checkpoint": "prior",
                }
            return {"actor": state if ref == "prior" else a.checkpoint()}

        def matching(self, directory, pattern):
            return ["outcomes-one.json"]

    store = Store()
    initial = deepcopy(state)
    assert decisions(store, 1, 1)["opportunities"][0]["matches"]
    result = compare_forecast(store, rid)
    assert (
        result["status"] == "paired"
        and result["receipt_sequence"]
        and result["dose_ms"] == 42
    )
    assert state == initial


def test_renewal_and_a_measured_parameter_are_both_required_for_one_pair():
    w = World()
    w.channels, w.values = ["x", "y", "z"], [0.0, 0.0, 0.0]
    w.actor = SituatedIGUS()
    w.frame()
    numerical_history(w)
    a = w.actor
    control = deepcopy(a.samples[-1]["controls"])
    p = choose_mode(w, "parameter")
    w.deliver(p, dose=19)
    w.values[1] += 2
    w.frame(0.05)
    while a.trial:
        w.frame(0.07)
    assert {
        tuple(s["controls"].values())
        for s in a.samples
        if any(map(float, s["controls"].values()))
    } == {tuple(control.values())}
    a.work_questions.clear()
    a.numeric_waiting.clear()
    neutral = {k: 0 for k in control}
    for i in range(17):
        w.frame(0.02)
        q = a._open_question(
            control if i == 0 else neutral,
            2,
            "recontact measured coordinate",
            source_sequence=w.seq,
        )
        if i == 0:
            wanted = q["id"]
    w.frame(5.69)
    logged = []
    a.evidence_recorder = logged.append
    cut = a.checkpoint()
    old = SituatedIGUS(cut)
    OnlineIGUS._service_numeric_queue(old)
    assert wanted not in old.work_questions
    a.service = 0
    issued = a.propose({"controls": w.context["controls"]})
    assert issued["scientific"]["question_id"] == wanted
    assert any(r["kind"] == "renewed-question-served" for r in logged)
    term = {"kind": "numeric", "source": "z", "test": "increases"}
    probe = {"receiver": term, "latest_occurrence": [point(a.current)]}
    assert a._construct("ordered", probe, 0) is None
    request = w.deliver(issued, dose=42)
    w.values[2] += 1
    w.frame(0.12)
    result = a._construct("ordered", probe, 0)
    assert result and result[2][0]["request_id"] == request["request_id"]
    assert any(
        r["branch"] == "parameter" and r["request_id"] == result[2][1]["request_id"]
        for r in a.parents
    )
    assert (
        construct(
            "ordered",
            probe,
            a.samples,
            a.current,
            a.channel_kinds,
            a.controls,
            a.profile,
            0,
        )
        is None
    )


def test_witnessed_interval_can_admit_a_consumer_that_subsequently_fails():
    from tests.test_online_igus import procedure_world, perform_pair

    w = World()
    w.actor = SituatedIGUS()
    w, first = procedure_world(world=w)
    a = w.actor
    definition = perform_pair(w, first)
    z = w.channels.index(definition["receiver"]["source"])
    w.values[z] = 0.0
    w.frame(0.05)
    perform_pair(w, choose_mode(w, "procedure-test"))
    # Calibrate the constructor with exactly two independently issued post-terminal contacts.
    controls = next(
        s["controls"] for s in a.samples if any(map(float, s["controls"].values()))
    )
    a.parents.clear()
    a._cached_parents = None
    receiver = {"kind": "numeric", "test": "increases", "source": "x"}
    q = next(q for q in a.agenda.questions.values() if q["receiver"] == receiver)
    for height in (0.8, 1.4):
        w.values[z] = height
        w.frame(0.05)
        probe = a._seal_trial(
            "parameter",
            q,
            receiver,
            [{"controls": controls, "duration_ms": 64}],
            [],
            q["horizon"],
            AFTER,
        )
        w.deliver(probe, dose=42)
        w.frame(0.05)
        w.values[0] += 1.0
        w.frame(0.05)
        while a.trial:
            w.frame(0.06)
    w.values[z] = 0.2
    w.frame(0.05)
    a.continuous_entries = {"z": None}
    supply = choose_mode(w, "procedure-supply")
    plan = supply["scientific"]["trial"]
    assert len(plan["consumer"]["definition"]["requirements"][0]["bracket"]) == 2
    perform_pair(w, supply)
    a = w.actor = SituatedIGUS(w.actor.checkpoint())
    third = a.propose(w.context)
    (check,) = third["scientific"]["consumer_recheck"]["requirements"]
    assert check["met"] and not check["exact_met"]
    w.deliver(third)
    for _ in range(12):
        w.frame(0.06)
    records = [r for r in a.records["assessments"] if r.get("trial_id") == plan["id"]]
    assert [r["status"] for r in records] == ["occurred", "absent"]


def test_pairing_uses_the_issued_questions_lineage_after_its_refinement_leaves_the_queue():
    w = world()
    numerical_history(w)
    a = w.actor
    controls = a.samples[-1]["controls"]
    a.work_questions.clear()
    parent = a._open_question(controls, 0, "an observed receiver")
    op = a._operation_for_question(parent)
    origin = {
        "sequence": a.current["sequence"],
        "source_sha256": a.current["payload_sha256"],
        "scope": op["scope"],
        "parent_operation_id": op["id"],
    }
    child = a._open_question(
        controls, 0, "scoped prospective failure", family=1, origin=origin
    )
    assert a._operation_for_question(child)
    a._open_question(
        controls,
        0,
        "a different originating question",
        family=5,
        origin={**origin, "refines": "another", "refinement_root": "another"},
    )
    del a.work_questions[child["id"]]
    recorded = {
        "operation_id": op["id"],
        "sealed_response_function": op["model"],
        "comparison": {"scale": op["model"]["scale"][0]},
    }
    recipe = a._comparison_recipe(recorded, controls)
    assert recipe["issued_question_id"] == parent["id"]
    (candidate,) = recipe["ordered_candidates"]
    assert candidate["family"] == 1 and candidate["question_id"] == child["id"]
    assert not a._retained_refinements(
        parent["id"], 0, controls, {"id": "different-condition"}
    )
