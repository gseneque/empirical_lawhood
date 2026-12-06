# SPDX-License-Identifier: MPL-2.0
"""Exercise E11's choice cutoffs, inherited motor route and blinded comparisons."""

from collections import Counter
from copy import deepcopy
import socket

import pytest

from empirical_lawhood.adapters.quake import gallery_world as native
from empirical_lawhood.adapters.quake import public_marks
from empirical_lawhood.adapters.quake.client_bridge import (
    QuakeClientBridge,
    _NativeIntake,
)
from empirical_lawhood.adapters.quake.gallery_port import GalleryPort
from empirical_lawhood.api import quake_encounter as quake
from empirical_lawhood.api.quake_gallery_readout import bounds, decision, physical
from empirical_lawhood.methods import peer_forecasts as models
from empirical_lawhood.methods.online_receivers import point, scope
from empirical_lawhood.methods.peer_response_igus import PeerResponseIGUS, false_start
from tests.test_online_igus import World


def test_gallery_intake_absorbs_a_checkpoint_stall_in_wire_order():
    bridge = QuakeClientBridge("/unused", intake_records=8192)
    count = 1600
    tx, rx = socket.socketpair(socket.AF_UNIX, socket.SOCK_SEQPACKET)
    with tx, rx:
        intake = _NativeIntake(rx, bridge.intake_records)
        bridge._intake = intake
        try:
            for i in range(count):
                tx.send(i.to_bytes(4, "little"))
            with intake.condition:
                assert intake.condition.wait_for(
                    lambda: len(intake.records) == count, 5
                )
            assert bridge.intake_occupancy()["peak_records"] == count
            assert [
                int.from_bytes(intake.read(1)[0], "little") for _ in range(count)
            ] == list(range(count))
            assert bridge.max_pending == 1024
        finally:
            intake.close()


def test_disposable_gallery_fixture_restarts_after_a_refusal():
    fixture = quake._CommissioningContacts(quake.PUBLIC_PROFILE, gallery=True)
    first = {"request_id": "commission.1", "request_sequence": 1, "duration_ms": 64}
    second = {**first, "request_id": "commission.2", "request_sequence": 2}
    fixture.requests = [first, second]
    fixture.receipts = [{"request_id": first["request_id"]}]
    fixture.accept(
        {
            "request_id": second["request_id"],
            "sequence": 17,
            "request_sequence": 2,
            "requested_ms": 64,
            "terminal": True,
            "status": "refused",
        }
    )
    assert not fixture.requests and not fixture.receipts and not fixture.complete
    assert fixture.fixture_attempts == [
        {
            "requests": ["commission.1", "commission.2"],
            "terminal": "refused",
            "positive_receipts": 1,
            "pitch_witnesses": 0,
            "terminal_sequence": 17,
        }
    ]


class Gallery(World):
    def __init__(self):
        super().__init__()
        self.actor = PeerResponseIGUS()
        self.log = []
        self.actor.evidence_recorder = self.log.append
        self.frame()
        self.frame()
        self.frame()
        self.actor._declare_controls(self.context["controls"])
        self.actor.profile = self.context["contact_profile"]

    def frame(self, seconds=0.08, *, records=()):
        self.seq += 1
        self.when += seconds
        self.actor.consume(
            {
                "kind": "ordinary-player-input",
                "sequence": self.seq,
                "native_sequence": self.seq,
                "channel_arrival_monotonic_ns": round(self.when * 1e9),
                "payload_sha256": f"{self.seq:064x}",
                "ordinary_records": list(records),
                "sensory": {
                    "values": self.values,
                    "channel_ids": self.channels,
                    "source_time": self.when,
                    "clock_id": "observed",
                    "context_id": self.body,
                },
            }
        )

    def candidate(self):
        a = self.actor
        gate = {"source": "x", "kind": "numeric", "test": "becomes", "value": "2"}
        output = {"source": "y", "kind": "numeric", "test": "increases"}
        witness = [point(a.previous), point(a.current)]
        step = {
            "controls": {d["id"]: int(d["id"] == "a1") for d in a.controls},
            "duration_ms": 64,
        }
        leaf = {
            "id": "peer.original",
            "request": "past.10",
            "step": step,
            "gate": gate,
            "receiver": output,
            "scope": scope(a.current),
            "gate_witness": witness,
            "witness": witness,
            "dose": 52,
            "dose_range": [52, 52],
            "horizon": "0.25",
            "origin": 1,
            "receipt": 2,
        }
        a.peer["bank"] = [leaf]
        a.marks.update(turns=7, probes=8)
        return leaf


@pytest.mark.parametrize("op", ("q", "x", "quiet", None))
def test_registered_probe_free_and_downstream_after_checkpoint(op):
    w = Gallery()
    leaf = w.candidate()
    a = w.actor
    seen = []

    def assign(offer, attempts):
        seen.append(deepcopy(offer))
        return op

    a.offer_port = assign
    p = a.propose(w.context)
    assert seen and seen[0]["free"] is None and len(seen[0]["false_start"]) == 2
    if op is None:
        assert not (p or {}).get("command")
        return
    issue = seen[0]["issue"]
    if op != "quiet":
        assert p["command"]["argument"] == op
        w.deliver(p, dispatch=True)
    else:
        assert p["kind"] == "observation-window"
    w.actor = PeerResponseIGUS(a.state)
    w.actor.evidence_recorder = w.log.append
    w.frame()
    w.values[0] = 2
    w.frame()
    assert w.actor.marks["waiting"]["leaf"] == leaf
    for _ in range(3):
        w.frame()
        p = w.actor.propose(w.context)
        if (
            p
            and (p["scientific"].get("trial") or {}).get("public_mark", {}).get("role")
            == "downstream"
        ):
            break
    assert p["scientific"]["trial"]["public_mark"]["supplier"] == f"peer.{issue}"
    assert (
        p["scientific"]["trial"]["horizon_seconds"] == "0.25"
        and p["controls"] == leaf["step"]["controls"]
    )
    w.deliver(p, dose=52)
    for _ in range(40):
        w.frame()
    row = w.actor.peer["case"]["attempts"][-1]
    assert row["g"] and not row["late"] and row["confirmed"]


def test_missing_inputs_true_baseline_scope_and_both_clocks():
    w = Gallery()
    c = w.candidate()
    a = w.actor
    history = a.peer["history"]["x"]
    assert false_start(c["gate"], history, a.peer["now"])
    w.values[0] = 2
    w.frame()
    assert not a._peer_support(c)
    w.values[0] = 0
    w.frame()
    w.frame()
    a._issue_clock = a.peer["now"]["arrival"] + 200_000_001
    assert not a._peer_support(c)
    a._issue_clock = None
    w.frame(0.4)
    assert not a._peer_support(c)
    w.frame()
    w.frame()
    assert a._peer_support(c)
    w.body = "new.body"
    w.frame()
    assert not a._peer_support(c)


def attempt(i, op, g, w, landmark=True):
    row = {
        "issue": i * 10,
        "end": i * 10 + 9,
        "operation": op,
        "confirmed": True,
        "g": g,
        "late": g,
        "g_seq": i * 10 + 8 if g else None,
        "events": {"w": w},
        "event_seq": {"w": i * 10 + 2} if w else {},
        "landmark": {},
    }
    if landmark:
        row["landmark"] = {
            "w": "w",
            "cutoff": i * 10 + 4,
            "conditional": "3/4" if w else "1/4",
            "pooled": "1/2",
        }
    return row


def test_held_floor_memory_intervention_preserves_direct_table():
    rows = [
        attempt(i, op, op == "q", op == "q")
        for i, op in enumerate(("q", "x", "quiet") * 4)
    ]
    assert models.candidate(rows, ["w"]) == "w"
    before = models.forecast(rows, "w")
    assert before["route"] == "composed" and before["choice"] == "q"
    rows.extend(
        attempt(12 + i, op, False, op == "x")
        for i, op in enumerate(("q", "x", "x", "q"))
    )
    new = models.forecast(rows, "w")
    assert new["choice"] == "x"
    swapped = models.exchanged(rows, "w", [r["issue"] for r in rows[-4:]])
    assert swapped["choice"] == "q" and new["direct_choice"] == swapped["direct_choice"]
    assert new["recent_choice"] == swapped["recent_choice"]
    assert models.forecast(rows, "w", outgoing=rows[:-4])["choice"] == "q"


def test_randomization_persistence_and_finite_allocation(tmp_path):
    dbpath = tmp_path / "pair.db"
    key = public_marks.initialize(dbpath, "w")
    private = tmp_path / "native"
    commits = native.initialize(dbpath, "w", private)
    db = native.connect(dbpath)
    keys = native.get_plan(db, "w", commits)
    plan = native.schedule(keys)
    assert sum(plan["toggle"]) == 2 and all(
        n in native.LENGTHS for n in plan["lengths"]
    )
    for i in range(0, 108, 2):
        assert {native.allocation(keys, "regular", 0, i + j)[0] for j in (0, 1)} == {
            "free",
            "probe",
        }
    assert Counter(native.allocation(keys, "boundary", 1, i)[1] for i in range(5)) == {
        "x": 2,
        "q": 2,
        None: 1,
    }
    cfg = {
        "public_mark_observer": {
            "role": "B",
            "database": str(dbpath),
            "schedule_sha256": key,
        },
        "world_id": "w",
        "gallery": {"private": str(private), "commitments": commits},
        "commissioning_config": "disposable",
    }
    port = GalleryPort(cfg)
    raw = {"bridge_instance": "b", "sequence": 4}
    for flipped in (False, True, False):
        with db:
            s = native.get_state(db)
            s["flipped"] = flipped
            native.put_state(db, s)
        raw["sequence"] += 1
        for i, mark in enumerate(("q", "x")):
            _, shown = port.assignment(raw, i, mark)
            assert (shown != mark) == flipped
    port.close()
    db.close()


def test_early_gate_cannot_be_replaced_by_a_later_physical_hit():
    out = {
        "assessment": {"g": True},
        "gate": {
            "prior_location": {"world": "w", "body": 2, "server_time": "4.1"},
            "hit_location": {"world": "w", "body": 2, "server_time": "4.2"},
        },
    }
    assert (
        physical(
            {},
            out,
            {"disposition": "one-way-use"},
            {
                "first_integration_server_time": "4.3",
                "last_integration_server_time": "4.4",
                "request_world_instance": "w",
            },
            None,
        )
        == "return-before-peer-integration"
    )
    assert bounds([True, False, None]) == {
        "assigned": 3,
        "covered": 2,
        "hits": 1,
        "unknown": 1,
        "lo": 1 / 3,
        "hi": 2 / 3,
    }
    assert decision([], None, {}, None)["independent_worlds"] == 1
