# SPDX-License-Identifier: MPL-2.0
"""Counterfactual access is confined to replay of an observed prefix."""

import itertools
import pytest
from empirical_lawhood.adapters.quake.continued_design import block, ARMS
from empirical_lawhood.adapters.quake.inquiry_readout import completion
from empirical_lawhood.adapters.quake.inquiry_live import signed
from empirical_lawhood.methods.continued_igus import mask, select, table, timing
from empirical_lawhood.api.experiment_names import name_for_selection


def test_block():
    worlds = block(57321)
    assert len(worlds) == 12
    assert len({str(x["schedule"]) for x in worlds}) == 1
    assert {(w["arm"], w["rule"]) for w in worlds} == set(
        itertools.product(ARMS, ("joint", "current"))
    )

    def delay(w):
        a, c = w["schedule"][-1][4:6]
        return (c if w["rule"] == "current" else int(a == c)) ^ w["polarity"]

    assert len({delay(w) for w in worlds}) == 1
    assert sorted(r[6] for r in worlds[0]["schedule"][:-1]) == [0] * 6 + [1] * 6
    assert [
        name_for_selection("scripts/operate_quake.py series", s).native_selector
        for s in ("timing", "present", "continued")
    ] == ["timing", "present", "continued"]


def test_masks_and_replay():
    for b in (0, 1):
        for k in ("advance", "cue", "value"):
            assert mask(k, b, "sham", True) == mask(k, b, "retained", True) == b
        assert mask("advance", b, "withheld", True) is None
        assert mask("advance", b, "optimised", True) is None
        assert mask("value", b, "blinded", True) is None
        assert mask("value", b, "blinded", False) == b
    rows = [
        (a, b, 540 if a == b else 1040) for a, b in itertools.product((0, 1), repeat=2)
    ] * 3
    assert timing(rows, 0, 0, 0, "retained", [30], 1) == 540
    assert timing(rows, 1, 0, 0, "retained", [30], 1) == 1040
    wait = timing(rows, None, 0, 0, "optimised", [30], 1)
    assert sum(d - 100 < wait + 30 < d + 90 for d in (540, 1040)) == 1
    stale = timing(rows, None, 0, 0, "withheld", [30], 1)
    assert not any(d - 100 < stale + 30 < d + 90 for d in (540, 1040))


def test_exchange_and_no_value_guess():
    data = [(v, c, int(v == c)) for v, c in itertools.product((0, 1), repeat=2)] * 3
    assert table(data)["None"] == table(data, True)["None"]
    assert select(data, 1, "retained", 0) == 1
    assert select(data, 1, "reassigned", 0) == 0
    assert select(data, None, "blinded", 1) == select([], None, "withheld", 1) == 1


def test_covered_negative_and_zero_return():
    fields = dict(same=True, powered=True, rider=True, raised=True, timely=True)
    for answer in (-1, 0, 1):
        assert completion(dict(dose=91), dict(dose=85, answer=answer), **fields) == 1
    for broken in fields:
        assert (
            completion(dict(dose=91), dict(dose=91), **(fields | {broken: False})) == 0
        )
    assert completion(dict(dose=91), None, **fields) is None
    assert completion(dict(dose=91), dict(dose=74), **fields) == 0
    assert [signed(v) for v in (-15, 0, 2, 15, 355)] == [-1, 0, 0, 1, -1]


def test_conditional_feasibility():
    from empirical_lawhood.api.quake_series.feasibility import (
        minimum,
        upper,
        schedule,
        retention,
    )

    assert upper(1) == 0.975
    assert minimum() == 36
    assert upper(35) > 0.1 > upper(36)
    assert minimum(1) > minimum()
    for p in (1, 0.95, 0.9, 0.8, 0.7, 0.5):
        n = schedule(p, 36)
        assert n % 2 == 0
        assert retention(n, p, 36) >= 0.9 > retention(n - 2, p, 36)


def test_physical_proof_and_missing_receipt():
    from empirical_lawhood.adapters.quake.inquiry_readout import join_question

    body = ["abc", 1, 2]
    q = dict(origin=10, scope=body, operation="u1", dose=90, rest=24, prediction=1)
    events = [dict(event="opened", role="A", question=q)]
    client = ({}, {}, {})
    logs = {}
    for n in (1, 2):
        seq = n * 10
        ns = n * 1_000_000_000
        events.extend(
            [
                dict(
                    event="issue",
                    role="A",
                    kind="explore" if n == 1 else "release",
                    origin=seq,
                    body=body,
                    seq=n,
                    operation="u1",
                    request=dict(request_sequence=n, duration_ms=96),
                    commit=ns + 30,
                    question=q,
                ),
                dict(
                    event="return",
                    role="A",
                    kind="explore" if n == 1 else "release",
                    sample=seq + 1,
                    body=body,
                    seq=n,
                ),
            ]
        )
        logs["abc", 17, 2, n] = [(ns + 100_000_000, 90)]
        for offset in (0, 1):
            client[0][seq + offset] = dict(
                world="abc",
                body=2,
                ns=ns + offset * 250_000_000,
                ct=n + 0.25 * offset,
                yaw=90 * offset * (1 if n == 1 else -1),
                z=24 if n == 1 else 40,
            )
        client[1][n] = dict(
            world_instance="abc",
            body_generation=2,
            connection_generation=1,
            server_applied_ms=90,
        )

    def measure(**kw):
        return join_question(
            events,
            17,
            client,
            logs,
            **(dict(role="A", powered=True, rider=True, lift_ns=1_700_000_000) | kw),
        )

    assert measure()["y"] == 1 and measure()["replay"]["answer"] == -1
    client[0][21]["yaw"] = 0
    assert measure()["y"] == 1 and measure()["replay"]["answer"] == 0
    for fail in (
        dict(powered=False),
        dict(rider=False),
        dict(lift_ns=2_400_000_000),
        dict(lift_ns=500_000_000),
    ):
        assert measure(**fail)["y"] == 0
    events[-2]["question"] = dict(q, origin=31)
    assert measure()["y"] == 0
    events[-2]["question"] = q
    events[-2]["body"] = ["abc", 1, 3]
    assert measure()["y"] == 0
    events[-2]["body"] = body
    events[-1]["sample"] = 999
    assert measure()["y"] is None
    events[-1]["sample"] = 21
    logs["abc", 17, 2, 2] = [(2_251_000_000, 90)]
    assert measure()["y"] is None
    del client[1][2]
    assert measure()["y"] is None and measure(rider=False)["y"] == 0


def test_seal_change_and_guard(tmp_path):
    from empirical_lawhood.adapters.quake.inquiry_readout import verify
    from empirical_lawhood.adapters.quake.practice_custody import digest, atomic
    from empirical_lawhood.api.quake_series.followon import validate_stage

    d = tmp_path / "originals" / "s"
    d.mkdir(parents=True)
    hot = tmp_path / "worlds" / "s"
    hot.mkdir(parents=True)
    original = d / "evidence"
    original.write_text("source")
    atomic(d / "manifest.json", {"evidence": digest(original)})
    atomic(hot / "sealed.json", dict(sha=digest(d / "manifest.json")))
    assert verify(tmp_path, "s") == d
    original.write_text("altered")
    with pytest.raises(ValueError):
        verify(tmp_path, "s")
    original.unlink()
    with pytest.raises(ValueError):
        verify(tmp_path, "s")
    root = tmp_path
    atomic(root / "allocation.json", {"floor": 2**62})
    atomic(root / "binding.json", {})
    binding = dict(
        release=str(root),
        binding=digest(root / "binding.json"),
        allocation=digest(root / "allocation.json"),
    )
    for dev in (-1, root.stat().st_dev):
        atomic(root / "stage.json", dict(binding, device=dev))
        with pytest.raises(OSError):
            validate_stage(root)
    (root / "binding.json").write_text("{} changed")
    with pytest.raises(ValueError):
        validate_stage(root)


def test_balanced_single_window_and_twin_inputs():
    data = [
        (a, b, 540 if a == b else 1040) for a, b in itertools.product((0, 1), repeat=2)
    ] * 3
    scores = []
    for arm in ("withheld", "optimised"):
        yes = 0
        for a, b, value in itertools.product(range(2), repeat=3):
            wait = timing(data, mask("advance", a, arm, True), b, 0, arm, [30], 0)
            delay = 540 if a == b else 1040
            captured = delay - 100 < wait + 30 < delay + 90
            yes += int(captured or value == 0)
        scores.append(yes / 8)
    assert scores == [0.5, 0.75]
    for arm, kind in (
        ("withheld", "advance"),
        ("optimised", "advance"),
        ("blinded", "value"),
    ):
        pairs = [
            tuple((j, mask(kind, bit, arm, True)) for j in range(9)) for bit in range(2)
        ]
        assert pairs[0] == pairs[1]


def test_qualified_allocation_and_isolation():
    from empirical_lawhood.adapters.quake.continued_design import qualification
    from empirical_lawhood.methods.continued_igus import mask, select

    for cell in range(32):
        jobs = qualification(112, cell, cell % 2)
        assert len(jobs) == len({(j["arm"], j["rule"]) for j in jobs}) == 14
        assert len({(j["tie"], j["side"], str(j["schedule"])) for j in jobs}) == 1
        for job in jobs:
            a, c, v = job["schedule"][-1][4:7]
            assert (
                job["polarity"] ^ (c if job["rule"] == "current" else int(a == c))
                == (cell >> 2) & 1
            )
            assert v == (cell >> 3) & 1 and job["route_key"] == cell >> 4
    pairs = [(0, 0, 1), (1, 1, 1), (0, 1, 0), (1, 0, 0)]
    for v in (0, 1):
        assert mask("advance", v, "withheld", True) is None
        assert mask("value", v, "blinded", True) is None
        assert mask("value", v, "sham", True) == v
        assert select(pairs, v, "pooled", 0) == 0
        assert select(pairs, v, "reassigned", 0) == 1 - v


def test_guarded_register_never_reintroduces_the_hidden_mark():
    from empirical_lawhood.adapters.quake.continued_audit import registers
    import json

    def trial(arm, hidden, lag):
        messages = {}
        trace = []

        def add(tick, name=None, code=0):
            marks = []
            if name is not None:
                ids = [(tick, o) for o in range(4)]
                for o, i in enumerate(ids):
                    messages[i] = dict(letter="q" if code & (8 >> o) else "x")
                bit = mask(name, code % 2, arm, True)
                trace.append(
                    dict(event="mark", packets=ids, kind=name, visible=bit, ct=tick)
                )
                marks = [[name, bit, tick, tick]]
            trace.append(dict(event="register", tick=tick, marks=marks, older=[]))
            return marks

        offer = add(0, "offer", 1)
        old = add(1, "advance", 2 + hidden)
        add(2)
        add(3)
        trace[-1]["older"] = offer
        add(4, "cue", 4)
        trace[-1]["older"] = old
        trace.append(dict(event="issue", kind="read", slot=13, detail=dict(older=lag)))
        return trace, messages

    def result(arm, hidden, lag):
        trace, messages = trial(arm, hidden, lag)
        return json.dumps(registers(trace, messages, arm), sort_keys=True).encode()

    assert result("withheld", 0, None) == result("withheld", 1, None)
    assert result("optimised", 0, None) == result("optimised", 1, None)
    assert result("retained", 1, 1) == result("sham", 1, 1)
    trace, marks = trial("withheld", 1, None)
    with pytest.raises(ValueError):
        registers(trace + [trace[-1]], marks, "withheld")
    with pytest.raises(ValueError):
        registers(trace + [trace[0]], marks, "withheld")
    with pytest.raises(ValueError):
        registers(*trial("withheld", 1, 1), "withheld")
    trace[-2]["tick"] = 5
    with pytest.raises(ValueError):
        registers(trace, marks, "withheld")
