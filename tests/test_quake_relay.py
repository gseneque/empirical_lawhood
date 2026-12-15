# SPDX-License-Identifier: MPL-2.0
from itertools import product
import pytest
from empirical_lawhood.methods.relay_igus import (
    fit,
    classify,
    consult,
    intervention,
    centers,
)
from empirical_lawhood.adapters.quake.relay_readout import settled, one
from empirical_lawhood.adapters.quake import relay_design


def test_mechanical_alternatives_and_retention():
    rows = [
        dict(first=x, height=x * v, drive=v, second=b if x * v == 8 else None)
        for x, v, b in product((2, 4), repeat=3)
    ]
    model = fit(rows)
    assert (
        classify(None, model["first"]) is None and classify(3, model["first"]) is None
    )
    for x in (2, 4):
        for arm in ("O", "R", "S", "M", "F"):
            record = intervention(x, model, arm)
            decision = consult(record, model, 0)
            if arm == "M":
                assert record is None and decision["docking"] == [0.5, 0.5]
            else:
                assert (decision["drive"] * x == 8) == (arm != "F")
            assert sum(decision["drive"] * g == 8 for g in (2, 4)) == 1
    with pytest.raises(ValueError):
        centers([2, 2, 2, 2])
    with pytest.raises(ValueError):
        fit(rows[:4])


def test_physical_stop():
    rows = [dict(ns=i * 10**7, bground="1", bz=32) for i in range(13)]
    assert settled(rows, 12 * 10**7, 24)
    assert not settled(rows[8:], 12 * 10**7, 24)
    for patch in (dict(bz=35), dict(bz=32.6), dict(bground="0")):
        assert not settled([*rows[:-1], rows[-1] | patch], 12 * 10**7, 24)
    with pytest.raises(ValueError):
        one([1, 1])


def test_randomized_sets(monkeypatch):
    monkeypatch.setattr(relay_design, "inherited", lambda p: {})
    q = relay_design.design(123, "", {}, 1)
    slots = [r for job in q[1:] for r in job["slots"]]
    assert len(slots) == 104
    for k in range(8):
        s = [r for r in slots if r["repeat"] == k]
        assert set(r["arm"] for r in s) == set(relay_design.ARMS)
        assert (
            len({tuple(r[x] for x in ("a", "b", "z", "first", "second")) for r in s})
            == 1
        )
    for arm in ("S′", "M′"):
        assert (
            len(
                {
                    (r["first"], r["second"], r["later"])
                    for r in slots
                    if r["arm"] == arm
                }
            )
            == 8
        )


def test_foreign_rider():
    from empirical_lawhood.adapters.quake.relay_readout import same_rider

    start = {"event": "lift", "bbody": "2", "ns": "20"}
    contact = {"event": "drive", "bbody": "2", "ns": "100"}
    assert same_rider(contact, [start, contact])
    assert not same_rider(
        contact, [start, dict(event="tick", ns="42", bbody="4"), contact]
    )


def test_practice_access_only(monkeypatch):
    monkeypatch.setattr(relay_design, "inherited", lambda p: {})
    old = relay_design.design(567, "", {}, 0)
    new = relay_design.design(567, "", {}, 0, practice_access="scheduled")
    assert old[1:] == new[1:]
    assert len(new[0]["slots"]) == 16
    for oldrow, newrow in zip(old[0]["slots"], new[0]["slots"], strict=True):
        assert newrow == dict(oldrow, channel="fast")
        assert newrow["a"] == newrow["b"] == newrow["z"]
    assert all(row["channel"] == "intact" for j in new[1:] for row in j["slots"])
    with pytest.raises(ValueError):
        relay_design.design(12, "", {}, 1, practice_access="forced")
