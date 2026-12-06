# SPDX-License-Identifier: MPL-2.0
"""Prospective E18 distinctions, real receipt gates and independent denominators."""

from collections import deque
import random

from empirical_lawhood.adapters.quake.stock_design import (
    PARAMS,
    schedule,
    server_config,
)
from empirical_lawhood.adapters.quake.stock_live import World, operands
from empirical_lawhood.adapters.quake.stock_readout import item_witness, review
from empirical_lawhood.methods.stock_igus import Inquirer


def sample(t=1, pos=(0, 0, 0), objects=None, armor=0):
    return dict(
        seq=round(100 * t),
        t=t,
        sv=t,
        ns=round(t * 1e9),
        pos=list(pos),
        complete=True,
        objects=objects or {},
        armor=armor,
        hp=100,
        yaw=24,
        peers=[],
        packet=round(t * 10),
    )


def test_original_schedule_and_world_units():
    specs = schedule(99)
    assert specs == schedule(99) and len(specs) == 24
    for i in range(0, 24, 4):
        group = specs[i : i + 4]
        assert len({w["tie"] for w in group}) == 1
        assert {w["arm"] for w in group} == {"fresh", "retained", "compared", "open"}
    result = review(
        specs,
        {specs[0]["tag"]: dict(tag=specs[0]["tag"], status="interrupted")},
        PARAMS,
    )
    assert (result["assigned"], result["closed"], result["independent_blocks"]) == (
        24,
        0,
        1,
    )
    assert result["blocks"][0]["live"]["rate"] is None
    assert "map e1m1" in server_config("coop") and "deathmatch 3" in server_config(
        "ffa"
    )
    assert "set k_matchless 0" in server_config("tdm")


def test_ordinary_actuator_and_private_team_command():
    state = dict(
        type="observation",
        channel="client_state",
        input_view_angles=[0, 90, 0],
        world_instance="a" * 32,
        world_generation=1,
        body_generation=2,
        connection_generation=1,
        bridge_instance="stock.A1",
        server_time=5,
        client_time=5,
    )
    assert operands("forward", state, 1, 160, "say")["forwardmove"] > 0
    assert operands("jump", state, 2, 160, "say")["buttons"] == 2
    req = operands("x", state, 3, 160, "say_team")
    assert req["duration_ms"] == 0 and req["ordinary_command"] == "say_team x"


def test_delivered_duration_binds_question_and_completed_absence():
    a = Inquirer(2)
    rc = dict(server_applied_ms=158, control_values_received=True)
    c = dict(id="first", act="forward", sample=sample(), reason="explore")
    a.finish(c, sample(1.64, pos=(0, 0, 8)), rc, True)
    a.finish(dict(c, id="second"), sample(2), rc, True)
    q = a.questions[-1]
    assert q["source"] == "first" and q["dose"] == 158 and q["gate"] == 1
    c = dict(c, id="test", reason="test", question=q)
    end = dict(sample(3), yaw=110)
    assert a.finish(c, end, dict(rc, server_applied_ms=152), True)["occurrence"] is None
    assert a.finish(c, end, rc, True)["occurrence"] is False
    assert not a.finish(c, end, rc, False)["usable"]


def test_revisit_is_prospective_and_compared_with_both_alternatives():
    a = Inquirer(1)
    e = dict(key="55.1.0.0.0", site=[0, 0, 0], present=False, seq=12, t=45)
    a.resets[e["key"]] = dict(current=e, own=dict(e, t=5))
    a.cycles[e["key"]].extend([dict(off=1, on=2, lag=20), dict(off=3, on=4, lag=20)])
    s = sample(63, pos=(215, 0, 0))
    r = a.choose("now", s, [], False)
    assert r["reason"] == "revisit" and r["forecast"]["due"] == 65
    assert r["forecast"]["without_clock"] == r["forecast"]["without_reset"]
    assert (
        a.choose("visible", dict(s, objects={e["key"]: e["site"]}), [], False)["reason"]
        != "revisit"
    )


def test_yoke_draws_only_an_earlier_delivered_unmodified_message():
    w = World.__new__(World)
    w.alloc = random.Random(8)
    w.sent = {"A": deque()}
    w.donors = {"A": deque()}
    w.arms = {"A": []}
    w.event = lambda *args, **kwargs: None
    c = dict(id="a", act="x", report={})
    assert w.assign("A", c, True)["arm"] == "warmup"
    w.donors["A"].append(dict(id="a", letter="x", receiver_seq=42))
    results = [w.assign("A", dict(c, id=j, act="q"), True) for j in ("b", "c")]
    assert {r["arm"] for r in results} == {"live", "other"}
    replay = next(r for r in results if r["arm"] == "other")
    assert (
        replay["chosen"] == "q"
        and replay["wire"] == "x"
        and replay["donor"]["receiver_seq"] == 42
    )


def test_packet_culling_and_duplicate_native_edges_never_prove_item_take():
    e = dict(
        present=False,
        key="73.2.1.0.0",
        prior_ns=1_000_000_000,
        ns=1_500_000_000,
        site=[16, 0, 0],
    )
    take = dict(event="take", entity=73, ns=1_200_000_000, pos=[16, 0, 0])
    assert item_witness(e, []) is None and item_witness(e, [take, take]) is None
    assert item_witness(e, [take]) == take


def test_one_brush_must_account_for_the_entire_received_height_threshold():
    from empirical_lawhood.adapters.quake.stock_readout import grounded_intervals

    rows = [
        dict(n=i, ground=True, link=43, gen=1, pos=[0, 0, x])
        for i, x in enumerate((40, 38, 36))
    ]
    assert list(grounded_intervals(rows, -1)) == [(rows[0], rows[2])]
    assert not list(
        grounded_intervals([rows[0], dict(rows[1], ground=False), rows[2]], -1)
    )
    assert not list(grounded_intervals(rows[:2], -1))
