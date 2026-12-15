# SPDX-License-Identifier: MPL-2.0
"""A full crossing inside a visible context, including an independent later setting."""

from collections import Counter
from itertools import product
import pytest
from empirical_lawhood.adapters.quake import relay_design as d, relay_readout
from empirical_lawhood.api.quake_series import contrasts, relay
from empirical_lawhood.api.quake_series.continued import jobs_for
from empirical_lawhood.methods import exchange_igus


@pytest.fixture
def allocation(monkeypatch):
    monkeypatch.setattr(d, "inherited", lambda p: {"h": "frozen"})

    def make(seed=23, block=1, side=1, mode="rehearsal"):
        return jobs_for(
            "relay",
            mode,
            seed,
            dict(
                parent="test",
                seals={"h": "frozen"},
                side=side,
                practice_access="scheduled",
                prefix_block=block,
            ),
        )

    return make


def test_crossing(allocation):
    assert {d.signs(b, c) for b, c in product(range(4), range(2))} == set(
        product(range(2), repeat=3)
    )
    for seed, block, side in product(range(12), range(4), range(2)):
        jobs = allocation(seed, block, side)
        assert [len(j["slots"]) for j in jobs] == [16] + [24] * 5
        assert all(j["side"] == side for j in jobs)
        assert all(r["channel"] == "fast" for r in jobs[0]["slots"])
        for j in jobs[1:]:
            assert Counter(
                (r["context"], r["first"], r["second"]) for r in j["slots"]
            ) == Counter({k: 3 for k in product(range(2), repeat=3)})
        rows = [r for j in jobs[1:] for r in j["slots"]]
        assert all(r["channel"] == "intact" for r in rows)
        for arm, ctx in product(d.ARMS, (0, 1)):
            group = [r for r in rows if r["arm"] == arm and r["context"] == ctx]
            assert len({tuple(d.exchange_inputs(r).items()) for r in group}) == 1
            assert set(d.exchange_inputs(group[0])) == {
                "phase",
                "a",
                "b",
                "z",
                "channel",
                "cut",
                "repeat",
            }
            assert all(r["repeat"] % 8 // 4 == ctx for r in group)
            if arm in d.REDRAW:
                assert Counter(
                    (r["first"], r["second"], r["later"]) for r in group
                ) == Counter(product(range(2), repeat=3))
            else:
                assert Counter((r["first"], r["second"]) for r in group) == Counter(
                    product(range(2), repeat=2)
                )
                assert all(r["first"] == r["later"] for r in group)
            # Retrospective rules on the exposed founder, with oracle access even to unread z.
            for rule in (
                lambda r: r["first"] == (r["a"] == r["z"]),
                lambda r: r["second"] == (r["b"] == r["z"]),
                lambda r: r["second"] == r["first"] ^ r["a"] ^ r["b"],
            ):
                assert sum(map(rule, group)) * 2 == len(group)


def test_challenge_separate_from_fit(allocation):
    jobs = allocation(mode="calibration")
    assert [(j["tag"], j["side"]) for j in jobs] == [
        ("check0", 0),
        ("check1", 1),
        ("guard0", 0),
        ("guard1", 1),
    ]
    for j in jobs[:2]:
        assert Counter(
            (r["first"], r["second"], r["calibration_drive"]) for r in j["slots"]
        ) == Counter(product(range(2), range(2), (2, 4)))
    for j in jobs[2:]:
        assert Counter((r["first"], r["second"]) for r in j["slots"]) == Counter(
            product(range(2), repeat=2)
        )
        assert all(
            r["arm"] == "S"
            and r["channel"] == "intact"
            and r["calibration_drive"] is None
            for r in j["slots"]
        )
    for wrong in (True, 4, -1, 1.0, "0"):
        with pytest.raises(ValueError):
            allocation(block=wrong)
    with pytest.raises(ValueError):
        d.design(4, "test", {"h": "frozen"}, 0, prefix_block=1)


def test_redraw_denominator_and_pairing(allocation):
    rows = [
        dict(
            r,
            Y1=1,
            D1=1,
            Y2=int(r["arm"] == "S′" and r["repeat"] >= 8),
            D2=0,
            gain1=0.0,
            gain2=0.0,
            decision={"tie": r["context"]},
        )
        for j in allocation()[1:]
        for r in j["slots"]
    ]
    result = contrasts.relay(rows)
    assert result["decoupled"] == contrasts.Bounds(0.5, 0.5)
    assert result["interaction"] == contrasts.Bounds(-0.5, -0.5)
    assert contrasts.mismatch("relay", rows) == dict(sham=False, restore=False)
    last = next(r for r in rows if r["repeat"] == 15 and r["arm"] == "M′")
    rest = [r for r in rows if r is not last]
    with pytest.raises(ValueError):
        contrasts.relay(rest)
    for bad in [
        dict(last, **{k: 1 - last[k]})
        for k in ("later", "context", "first", "second", "a", "z", "coupled")
    ] + [dict(last, decision={"tie": 34}), dict(last, repeat=0)]:
        with pytest.raises(ValueError):
            contrasts.relay([*rest, bad])


def test_exchange_prefix_trace():
    seed = 222
    tie = exchange_igus.index(seed, "exchange", 1, "held")
    row = dict(context=1, decision=dict(tie=tie, level=0, letter="q"))
    trace = [
        dict(event=name, tie=tie)
        for name in ("report_choice", "power_choice", "route_choice")
    ]
    trace += [
        dict(event="comparison", ns=1, view=dict(letter="q", level=0)),
        dict(event="consult", ns=4),
    ]
    relay_readout.check_prefix(row, trace, seed)
    for field, bad in (("level", 1), ("letter", "x"), ("tie", tie + 1)):
        with pytest.raises(ValueError):
            relay_readout.check_prefix(
                dict(row, decision=dict(row["decision"], **{field: bad})), trace, seed
            )
    with pytest.raises(ValueError):
        relay_readout.check_prefix(row, trace, seed + 1)


def test_exposed_history_cannot_qualify_itself(allocation, monkeypatch, tmp_path):
    q = dict(prefix_block=1, practice_access="scheduled", seals={"h": "same"})
    monkeypatch.setattr(relay, "read", lambda _: dict(qualification=q))
    with pytest.raises(ValueError, match="reused founder"):
        relay.require_crossed(q, tmp_path)
    with pytest.raises(ValueError):
        relay.require_crossed(dict(q, prefix_block=None), tmp_path)

    rows = [
        dict(r, Y1=1, Y2=1)
        for j in allocation(mode="calibration")[2:]
        for r in j["slots"]
    ]
    result = dict(rows=rows, model={"first": [2, 4]})
    monkeypatch.setattr(
        relay,
        "read",
        lambda path: (
            dict(qualification=q) if path.name == "allocation.json" else result
        ),
    )
    monkeypatch.setattr(relay, "summary", lambda path, persist: result)
    new = dict(q, seals={"h": "other"})
    relay.require_crossed(new, tmp_path)
    for r in rows:
        r["Y2"] = r["second"]
    with pytest.raises(ValueError, match="challenge"):
        relay.require_crossed(new, tmp_path)
