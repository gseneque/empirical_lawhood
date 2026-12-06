# SPDX-License-Identifier: MPL-2.0
"""Paired observer presentation, witnessed mark use and bounded live assignments."""

from copy import deepcopy
import json

import pytest

from empirical_lawhood.adapters.quake import public_marks as port
from empirical_lawhood.adapters.quake.observations import native_operands, situated_records
from empirical_lawhood.api.quake_public_readout import nominate_challenge, public_readout, sealed_readout
from empirical_lawhood.methods.online_procedures import AFTER
from empirical_lawhood.methods.online_receivers import point, scope
from empirical_lawhood.methods.public_mark_igus import PublicMarkIGUS
from tests.test_online_igus import World
from tests.test_procedural_igus import offer
from tests.test_quake_post_encounter import world as archived_world


def new_world():
    w = World()
    w.actor = PublicMarkIGUS()
    w.frame()
    w.frame()
    w.actor._declare_controls(w.context["controls"])
    w.actor.profile = w.context["contact_profile"]
    return w


def mark(w, letter="x"):
    w.seq += 1
    w.actor.consume({"kind": "ordinary-player-input", "sequence": w.seq, "ordinary_records": [],
                     "public_marks": [{"sender": "EL-A", "mark": letter, "offset": 8, "sequence": w.seq,
                                       "scope": scope(w.actor.current), "self_echo": False}]})


def target(source, val):
    return {"kind": "numeric", "test": "recurs", "source": source, "value": val}


def test_public_mark_replays_an_independently_measured_contact_and_can_fail(tmp_path):
    w = new_world()
    a = w.actor
    expr = target("x", 0.0)
    q = offer(w, expr)
    step = {"controls": {d["id"]: int(d["id"] == "a1") for d in a.controls}, "duration_ms": 64}
    mark(w)
    # The ordinary choice at this frontier independently selects this held
    # test. Only the measured result may later become a conditional response.
    a.service = 2
    original = a._choose_trial
    a._choose_trial = lambda mode: a._seal_trial("parameter", q, expr, [step], [], "0.25", AFTER)
    choice = a.propose(w.context)
    a._choose_trial = original
    assert "public_mark" not in choice["scientific"]["trial"]
    w.deliver(choice, dose=52)
    for _ in range(6):
        w.frame()
    assert a.marks["responses"][0]["request"] == "r.1"
    mark(w)
    restored = PublicMarkIGUS(a.state)
    path = tmp_path / "pair.sqlite"
    selection = {"role": "B", "database": str(path), "schedule_sha256": port.initialize(path, "world")}
    observer = port.PublicMarkPort({"world_id": "world", "public_mark_observer": selection})
    replay = []
    native = {"type": "observation", "channel": "client_state", "input_view_angles": [0, 0, 0]}
    p = observer.propose(restored, w.context, replay, native)
    observer.close()
    assert replay[0]["factual_reproduced"] and replay[0]["contact_changed"]
    assert json.loads(replay[0]["factual_native_json"]) == native_operands(p, native)
    equivalent = deepcopy(p)
    equivalent["controls"]["a0"] = "0.001"
    assert port.PublicMarkPort.contact(p, native) == port.PublicMarkPort.contact(equivalent, native)
    assert p["scientific"]["trial"]["public_mark"]["learned"]["dose"] == 52
    assert p["controls"] == step["controls"]
    w.actor = PublicMarkIGUS(restored.state)
    w.deliver(p, dose=0, status="refused")
    assert w.outcome(p["scientific"]["trial"]["id"])["status"] == "undelivered"
    assert len(w.actor.marks["responses"]) == 1


@pytest.mark.parametrize("occurs", (False, True))
def test_confirmed_send_can_supply_a_fresh_gate_to_a_distinct_contact(occurs):
    w = new_world()
    a = w.actor
    gate, receiver = target("x", 2.0), target("y", 0.0)
    offer(w, receiver)
    refs = [point(a.previous), point(a.current)]
    step = {"controls": {d["id"]: int(d["id"] == "a0") for d in a.controls}, "duration_ms": 64}
    a.marks["leaves"].append({"gate": gate, "gate_witness": refs, "receiver": receiver,
                             "step": step, "request": "past.body", "witness": refs})
    a.marks["sends"].append({"mark": "q", "request": "past.send", "receipt": 1,
                            "receiver": gate, "status": "occurred", "witness": refs})
    a.marks["turns"] = 7
    a.marks["probes"] = 8
    p = a.propose(w.context)
    native = {"type": "observation", "channel": "client_state", "input_view_angles": [0, 0, 0]}
    assert native_operands(p, native)["ordinary_command"] == "say q"
    assert p["scientific"]["trial"]["public_mark"]["role"] == "supply"
    w.deliver(p, dispatch=True)
    if occurs:
        w.values[0] = 2.0
    for _ in range(4 if occurs else 24):
        w.frame()
    expected = "occurred" if occurs else "absent"
    assert w.outcome(p["scientific"]["trial"]["id"])["status"] == expected
    a = PublicMarkIGUS(a.state)
    if occurs:
        follow = a.propose(w.context)
        assert follow["controls"] == step["controls"]
        proof = follow["scientific"]["trial"]["public_mark"]
        assert proof["supplier"] == p["scientific"]["trial"]["id"] and proof["leaf"]["request"] == "past.body"
    else:
        assert a.marks["waiting"] is None


def test_presentation_is_recipient_only_balanced_and_does_not_expose_original(tmp_path):
    dbpath = tmp_path / "marks.sqlite"
    commitment = port.initialize(dbpath, "physical")
    def observer(role):
        return port.PublicMarkPort({"world_id": "physical", "public_mark_observer":
                                    {"role": role, "database": str(dbpath), "schedule_sha256": commitment}})
    a, b = observer("A"), observer("B")
    a.identity, b.identity = ["native", 0, 4, "EL-A"], ["native", 1, 5, "EL-B"]
    with b.db:
        b.db.execute("INSERT INTO challenge VALUES('x','[]')")
    wire = b"\x08\x03EL-A: x\n\0"
    outcomes = []
    for i in range(14):
        native = {"type": "observation", "channel": "ordinary_server_packet", "packet_hex": wire.hex(),
                  "sequence": i, "world_instance": "native", "bridge_instance": "client-b",
                  "connection_generation": 1, "body_generation": 1, "world_generation": 1,
                  "public_marks": [{"sender": "EL-A", "offset": 8}]}
        event = {"sequence": i, "raw_json": json.dumps(native), "payload_sha256": "original",
                 "ordinary_records": situated_records(native), "infrastructure_exposure": i == 0}
        logs = []
        shown = b.present(event, native, logs)
        original = a.present(event, native, [])
        assert "raw_json" not in shown
        if i == 0:
            assert not shown.get("public_marks") and logs[0]["assigned_arm"] is None
            continue
        assert original["public_marks"][0]["self_echo"] and original["public_marks"][0]["mark"] == "x"
        m = shown["public_marks"][0]["mark"]
        assert bytes.fromhex(shown["ordinary_records"][0]["value"])[8] == ord(m)
        assert native["packet_hex"] == wire.hex() and logs[0]["original"] == "x"
        assert b.present(event, native, []) == shown
        if i <= 12:
            assert logs[0]["assigned_arm"] == i
            outcomes.append(m)
        else:
            assert logs[0]["assigned_arm"] is None
    assert outcomes.count("x") == outcomes.count("q") == 6
    b.close()
    a.close()


def test_candidate_challenge_requires_two_distinct_confirmed_directional_uses(tmp_path):
    path = tmp_path / "marks.sqlite"
    port.initialize(path, "world")
    db = port.connect(path)
    row = {"sender": "A", "mark": "x", "step": {"duration_ms": 64}, "factual_reproduced": True,
           "disposition": "one-way-use", "send": "a.1", "recipient_request": "b.4"}
    report = {"sends": [row]}
    report["sends"].append(deepcopy(row))
    nominate_challenge(db, report)
    assert not db.execute("SELECT * FROM challenge").fetchall()
    report["sends"].append({**deepcopy(row), "send": "a.2", "recipient_request": "b.7"})
    nominate_challenge(db, report)
    assert db.execute("SELECT mark FROM challenge").fetchone()[0] == "x"
    assert public_readout({})["independent_worlds"] == 1
    db.close()


def exchange():
    receiver = target("x", 1)
    step = {"controls": {"a1": 1}, "duration_ms": 64}
    nomination = {"uses": [["a.1", "b.2"], ["a.2", "b.3"]], "step": step}
    loc = {"world": "native", "arrival": 1_000_000_000}
    heard = {"sequence": 1, "offset": 8, "sender": "EL-A", "mark": "x", "self_echo": False}
    delivery = {"kind": "public-mark-delivery", "cutoff": 1, "original": "x", "assigned_arm": None,
                "assisted": False, "location": {**loc, "arrival": loc["arrival"] + 100_000_000}}
    signal = {"kind": "public-mark-issued", "cutoff": 1, "trial": "a.send", "request": "a.8",
              "receiver": receiver, "location": loc, "dependency": {"role": "supply", "mark": "x"}}
    receipt = {"kind": "public-mark-terminal", "cutoff": 1, "request": "a.8",
               "native_receipt": {"command_dispatched": True, "status": "applied"}, "location": delivery["location"]}
    a1 = [signal, receipt, {**delivery, "observation": {**heard, "self_echo": True}}]
    b1 = [{**delivery, "observation": heard, "assigned_arm": 1, "nomination": nomination}]
    physical = {"request_world_instance": "native", "last_integration_server_time": "10.3",
                "control_values_received": True, "applied_duration_ms": 56}
    b2 = [{"kind": "public-mark-free-decision", "cutoff": 2, "trial": "b.react", "heard": heard, "decision": "contact"},
          {"kind": "public-mark-free-contact", "cutoff": 2, "trial": "b.react", "heard": heard,
           "step": step, "request": "b.9"},
          {"kind": "public-mark-issued", "cutoff": 2, "trial": "b.react", "request": "b.9", "receiver": receiver,
           "dependency": {"role": "recipient", "heard": heard, "learned": {"request": "b.4", "step": step}}},
          {"kind": "public-mark-replay", "cutoff": 2, "trial": "b.react", "contact_changed": True, "factual_reproduced": True},
          {"kind": "public-mark-terminal", "cutoff": 2, "request": "b.9", "native_receipt": physical}]
    a2 = [{"kind": "public-mark-assessed", "cutoff": 2, "trial": "a.send", "status": "occurred",
           "witness_location": {"server_time": "10.4"}},
          {"kind": "public-mark-issued", "cutoff": 2, "trial": "a.follow", "request": "a.9", "receiver": receiver,
           "dependency": {"role": "downstream", "supplier": "a.send"}},
          {"kind": "public-mark-terminal", "cutoff": 2, "request": "a.9", "native_receipt": physical}]
    return {"A": {1: a1, 2: a2}, "B": {1: b1, 2: b2}}


def test_both_original_prefixes_distinguish_exposure_one_way_and_joint_use(tmp_path, monkeypatch):
    from empirical_lawhood.api import quake_encounter
    stores = {}
    configs = {}
    for role, evidence in exchange().items():
        root = tmp_path / role
        root.mkdir()
        cfg, store = archived_world("rolling", root, monkeypatch, public_role=role, evidence=evidence)
        stores[role] = store
        configs[role] = json.loads(cfg.read_text())
        configs[role]["role"] = role
    def lookup(cfg):
        original = stores[cfg["role"]]
        reader = type(original)(original.standard, "world.fixture", minimum_free_bytes=0, work=original.work,
                                retention=cfg["rolling_retention"])
        return None, None, None, reader
    monkeypatch.setattr(quake_encounter, "_storage", lookup)
    early = sealed_readout(configs, {"A": 1, "B": 1})
    assert early["sends"][0]["disposition"] == "no-free-decision"
    assert early["arms"][0]["comparison"] == "insufficient-opportunity"
    one_way = sealed_readout(configs, {"A": 1, "B": 2})
    assert one_way["sends"][0]["disposition"] == "one-way-use"
    assert one_way["arms"][0]["comparison"] == "target-contact"
    joint = sealed_readout(configs, {"A": 2, "B": 2})
    assert joint["sends"][0]["disposition"] == "joint-use-candidate"
    assert joint["sends"][0]["downstream_dose"] == 56
    assert joint["identity_challenge"]["review"].startswith("insufficient")
    assert sealed_readout(configs, {"A": 1, "B": 1}) == early


@pytest.mark.parametrize("changed", (True, False))
def test_twelve_assignments_count_the_actual_chosen_contact_or_covered_hold(changed):
    from collections import defaultdict
    events = defaultdict(list)
    for i in range(12):
        case = exchange()
        aid, at = f"send.{i}", f"source.{i}"
        issue, receipt, own = case["A"][1]
        peer, = case["B"][1]
        heard = {**peer["observation"], "sequence": i + 1, "mark": "q" if i % 2 else "x"}
        for e in (issue, receipt, own, peer):
            e["location"] = {**e["location"], "arrival": e["location"]["arrival"] + i * 2_000_000_000}
        issue.update(request=aid, trial=at)
        receipt["request"] = aid
        own["observation"]["sequence"] = i + 1
        peer.update(assigned_arm=i + 1, observation=heard)
        for e in (issue, receipt, own):
            events[e["kind"]].append({**e, "observer": "A", "checkpoint": at})
        rows = [peer, {"kind": "public-mark-free-decision", "heard": heard, "decision": "observe-or-hold"}]
        if not (changed and i % 2):
            rows[-1]["decision"] = "contact"
            contact, terminal = case["B"][2][1], case["B"][2][-1]
            rows += [{**contact, "heard": heard, "request": f"body.{i}"}, {**terminal, "request": f"body.{i}"}]
        for e in rows:
            events[e["kind"]].append({**e, "observer": "B", "checkpoint": "receipt"})
    contrast = public_readout(events)["identity_challenge"]
    assert contrast["counts"]["unchanged"] == {"target-contact": 6}
    if changed:
        assert contrast["counts"]["exchanged"] == {"other-decision": 6}
        assert contrast["review"] == "target contact more frequent with original identity"
    else:
        assert contrast["counts"]["exchanged"] == {"target-contact": 6}
        assert contrast["review"] == "equal target contact counts across identities"
    events["public-mark-free-contact"].pop()
    assert public_readout(events)["identity_challenge"]["review"].startswith("insufficient")
