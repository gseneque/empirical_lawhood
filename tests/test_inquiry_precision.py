# SPDX-License-Identifier: MPL-2.0
from itertools import product
import pytest
from empirical_lawhood.api.quake_series import contrasts as c, precision as p
from empirical_lawhood.adapters.quake.relay_design import ARMS
from empirical_lawhood.adapters.quake.expiry_design import design


def test_relay_bounds_and_reversal():
    rows = []
    for k, (first, later, second) in enumerate(product(range(2), repeat=3)):
        for arm in ARMS:
            works = int(arm not in ("M", "L", "H", "F", "B0", "M′", "S′"))
            rows.append(
                dict(
                    arm=arm,
                    repeat=k,
                    a=0,
                    b=1,
                    z=0,
                    first=first,
                    second=second,
                    later=later if arm in ("S′", "M′") else first,
                    Y1=1,
                    D1=1,
                    Y2=works,
                    D2=works,
                    gain1=0.2475,
                    gain2=0.2475 * works,
                )
            )
    result = c.relay(rows)
    assert set(result) == set(p.FAMILIES["relay"])
    assert result["interaction"] == result["retained"] == c.Bounds(1, 1)
    assert c.mismatch("relay", rows) == dict(sham=False, restore=False)
    with pytest.raises(ValueError):
        c.relay(rows[1:])
    with pytest.raises(ValueError):
        c.relay([*rows, rows[1]])
    next(r for r in rows if r["arm"] == "S")["Y2"] = None
    assert c.relay(rows)["retained"] == c.Bounds(0.875, 1)
    assert c.mismatch("relay", rows)["sham"] is None


def test_timing_pairing_does_not_drop_a_cost():
    rows = [
        dict(r, y=1, choice=dict(check=r["old"]))
        for j in design(106)[1:]
        for r in j["slots"]
    ]
    assert set(c.expiry(rows)) == set(p.FAMILIES["expiry"])
    for r in rows:
        if r["delay"] and r["arm"] == "sham" and r["old"]:
            r["y"] = 0
    assert c.expiry(rows)["interaction"] == c.Bounds(-0.5, -0.5)
    assert c.mismatch("expiry", rows)["restore"]
    rows[0]["old"] ^= 1
    with pytest.raises(ValueError):
        c.expiry(rows)


def sample(n, flip=1):
    return [
        (
            i,
            i % 2,
            {
                k: c.Bounds(x, x)
                for k, x in (
                    ("velocity_static", flip * (i % 3 - 1) * 0.5),
                    ("velocity_fixed", 0),
                )
            },
        )
        for i in range(n)
    ]


def test_blind_reassessment_and_minimal_allocation():
    with pytest.raises(ValueError):
        p.masked("matched", sample(14))
    a = p.masked("matched", sample(16))
    assert a == p.masked("matched", sample(16, -1))
    result = p.reassess(a, cap=128)
    assert 16 <= result["allocated"] <= 128
    assert p.reassess(a, cap=12)["allocated"] == 0
    for study in p.FAMILIES:
        q = p.size(study, {k: 0.2 for k in p.FAMILIES[study]})
        assert not q["n"] % p.protocol(study)["step"] and q["assurance"] >= 0.90
        assert (
            p.retention(
                q["n"] - p.protocol(study)["step"], q["p"], q["complete_required"]
            )
            < 0.9
        )
    with pytest.raises(ValueError):
        p.size("matched", {"velocity_static": 0.1})


def test_recovery_and_logical_limits():
    rows = sample(16)
    assert not p.resample("matched", rows[:2])["supported"]
    with pytest.raises(ValueError):
        p.resample("matched", rows + [rows[1]])
    a = p.resample("matched", rows)
    assert a == p.resample("matched", rows[::-1])
    assert not a["family"]["velocity_fixed"]["clears"]
    for i, side, row in rows:
        if side == 1:
            row["velocity_fixed"] = c.Bounds(-1, 1)
    x = p.resample("matched", rows)["family"]["velocity_fixed"]
    assert x["logical"] == [-0.5, 0.5] and x["complete_only"] is None
    assert x["unsupported_fraction"] == 1


def test_discordance_including_cancellation_and_missingness():
    assert c.any_difference([(1, 0), (0, 1)])
    assert p.discordance("exchange", [False] * 36)["exact95"] < 0.1
    assert p.discordance("exchange", [False] * 36)["adjusted"] > 0.1
    assert p.discordance("exchange", [False] * 100 + [None] * 10)["adverse"] > 0.1
    result = dict(
        supported=True,
        n=100,
        family={k: dict(clears=True) for k in p.FAMILIES["exchange"]},
    )
    flags = dict(sham=[False] * 100, restore=[False] * 100)
    assert p.family_decision("exchange", result, flags)["passes"]
    with pytest.raises(ValueError):
        p.family_decision("exchange", result, {})
    flags["restore"] = [True] * 100
    assert not p.family_decision("exchange", result, flags)["passes"]


def test_target_for_checking_fits_the_assigned_cost():
    d = p.protocol("expiry")["goals"]
    assert d["long"]["difference"] == d["interaction"]["difference"] == 0.10
    assert d["long"]["difference"] < 0.5 * (0.75 - 0.5)
    assert p.protocol("relay")["goals"]["interaction"]["difference"] == 0.20


def test_missing_dictionary_benchmarks_share_a_single_history():
    arms = (
        "00",
        "01",
        "10",
        "11",
        "sham",
        "cross",
        "absent",
        "restore",
        "B0",
        "B1",
        "masked",
        "late",
        "fast",
        "reversed",
        "donor",
    )

    def row(a, b, t, arm):
        return dict(
            a=a,
            b=b,
            cell=f"{a}{b}",
            z=b ^ t,
            repeat=t,
            arm=arm,
            decision=dict(tie=t),
            prior="original",
            y=int(arm == "sham"),
        )

    base = [row(*r) for r in product((0, 1), (0, 1), (0, 1), arms)]
    extra = [
        row(*r)
        for r in product(
            (0, 1), (0, 1), (0, 1), ("sham", "absent", "default0", "default1")
        )
    ]
    result = c.exchange(base, extra)
    assert set(result) == set(p.FAMILIES["exchange"]) and result[
        "default0"
    ] == c.Bounds(1, 1)
    extra[0]["prior"] = "other"
    with pytest.raises(ValueError):
        c.exchange(base, extra)
