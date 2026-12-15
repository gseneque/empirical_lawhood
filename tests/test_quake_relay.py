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


def test_reader_binds_issued_drive_to_original_response():
    from empirical_lawhood.adapters.quake.relay_readout import pulse
    from copy import deepcopy

    q = dict(ids=["one", "two"], body=["w", 1, 4])
    a = dict(world="w", body=4, ns=100, ct=1.0, z=44.0)
    b = dict(a, ns=330_000_100, ct=1.32, z=46.0)
    obs = dict(
        q, event="observation", index="probe", sequence=12, ns=b["ns"] + 100, value=2.0
    )
    command = dict(
        event="issue",
        kind="probe",
        seq=8,
        body=q["body"],
        commit=150,
        origin=10,
        detail=dict(ids=q["ids"]),
        request=dict(impulse=185),
    )
    start = dict(event="lift", bbody="2", ns="100")
    drive = dict(event="drive", bbody="2", ns="200", bground="1", link=1, value=1)
    effort = dict(drive, event="effort_micro", ns="300", value=1_000_000)
    stop = dict(drive, event="drive_end", ns="160000000")
    evidence = [start, drive, effort, stop]

    def audit(trace=None, mech=None, sample=None, ns=220):
        return pulse(
            "probe",
            1,
            1,
            trace or [command, obs],
            mech or evidence,
            [{10: a, 12: sample or b}],
            {("w", 24, 4, 8): [(ns, 80)]},
            24,
            q,
        )

    assert audit()["covered"] is True
    assert audit(ns=6_000_000)["covered"] is None
    assert not audit(mech=evidence[:-1])["covered"]
    assert not audit(mech=[start, drive, dict(effort, value=995_000), stop])["covered"]
    assert audit(mech=[start, drive, dict(effort, value=999_500), stop])["covered"]
    assert not audit(mech=[start, dict(drive, bground="0"), effort, stop])["covered"]
    for bad in (dict(obs, ids=["a", "b"]), dict(obs, value=4), dict(obs, ns=99)):
        with pytest.raises(ValueError):
            audit(trace=[command, bad])
    for bad in (dict(b, body=6), dict(b, world="foreign"), dict(b, ct=3.0)):
        with pytest.raises(ValueError):
            audit(sample=bad)
    with pytest.raises(ValueError):
        audit(mech=[start, dict(drive, value=4), effort, stop])
    forged = deepcopy(command)
    forged["request"]["impulse"] = 186
    with pytest.raises(ValueError):
        audit(trace=[forged, obs])
    with pytest.raises(ValueError):
        audit(trace=[obs])
    assert not audit(trace=[dict(obs, value=None)], mech=[start])["covered"]


def test_masked_decision_has_no_hidden_argument():
    from empirical_lawhood.methods.relay_igus import retention

    model = dict(first=[2, 4], second=[2, 4], drive=[[4, 8], [8, 16]])
    for tie in (0, 1, 123456):
        a, b = [consult(retention(x, model, "M")[-1], model, tie) for x in (2.0, 4.0)]
        assert a == b and a["record"] is None
        for x in (None, 2.0, 4.0):
            steps = retention(x, model, "R")
            assert steps == [x, None, x]
            assert consult(steps[-1], model, tie) == consult(x, model, tie)
            assert retention(None, model, "F")[-1] is None
