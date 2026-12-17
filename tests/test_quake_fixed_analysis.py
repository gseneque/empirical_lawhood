# SPDX-License-Identifier: MPL-2.0
import pytest

from empirical_lawhood.api.quake_series.fixed import analysis as a
from empirical_lawhood.api.quake_series.fixed import design

units = design.roster("offline", [], 27100)
u = units[0]


def observed(unit=u, pattern="reversal"):
    rows = a.assigned(unit)
    for r in rows:
        arm = r["arm"]
        old = r["first"]
        z = r["later"]
        use = arm in ("S", "S′")
        if pattern == "null" or (pattern == "stable" and arm == "S′"):
            use = False
        guess = old if use else int(arm == "L")
        effort = 4 - 2 * guess
        dock = guess == (old if pattern == "both" else z)
        r.update(
            choice=dict(drive=effort, record=old if use else None),
            probe=dict(value=old),
            prior=0,
            reply=0,
            power=0,
            procedure=0,
            selected=0,
            decision=dict(tie=1),
            lift=True,
            rider=True,
            powered=True,
            original=dict(dose=80),
            opened=10,
            report_ns=200,
            class1=old,
            drive=dict(
                commit=30, delivered=True, linked=True, amount=effort, covered=True
            ),
            docked=dock,
            Y1=1,
            D1=1,
            Y2=int(dock),
            D2=int(dock),
            gain1=0.2475,
            gain2=0.2475 * int(dock),
            joined=use and dock,
        )
    return rows


@pytest.mark.parametrize(
    "mode,expected",
    [
        ("reversal", (0.5, 0.5, 0.5, -0.5)),
        ("null", (0, 0, 0, 0)),
        ("stable", (0.5, 0.5, 0, 0)),
        ("both", (0.5, 0, 0.5, 0.5)),
    ],
)
def test_reversal(mode, expected):
    r = a.unit_result(u, observed(pattern=mode))
    assert (
        tuple(
            r["intervals"][k][0]
            for k in ("retained", "interaction", "preserved", "switched")
        )
        == expected
    )
    assert r["demonstrated"] == (mode in ("reversal", "stable"))
    if mode == "reversal":
        assert r["cells"]["stable"] == {"10": 4, "11": 4} and r["cells"][
            "switched"
        ] == {"01": 4, "00": 4}
        assert r["intervals"]["ceiling"] == [0.5, 0.5]


def test_pair_requires_single_link():
    rows = observed()
    for k, x in enumerate(r for r in rows if r["arm"] == "S" and r["first"]):
        if k == 0:
            x["report_ns"] += 40000001
        if k == 1:
            x["original"]["dose"] += 17
        if k == 2:
            x.update(power=1)
        if k == 3:
            x["drive"]["linked"] = False
    r = a.unit_result(u, rows)
    assert not r["demonstrated"]
    x["drive"]["linked"] = True
    x.update(D2=0, gain2=-0.6525)
    y = a.unit_result(u, rows)
    assert y["demonstrated"] and not any(r["identified"] for r in y["paired"]["stable"])
    x.update(Y2=0, gain2=0)
    assert not a.unit_result(u, rows)["demonstrated"]
    x.update(Y2=1, gain2=-0.6525, D1=0)
    assert not a.unit_result(u, rows)["demonstrated"]


def test_unknowns_and_unavailable():
    r = a.unit_result(u, [], "no fit")
    assert (
        r["possible"]
        and not r["demonstrated"]
        and r["intervals"]["interaction"] == [-2, 2]
    )
    assert r["intervals"]["ceiling"] == [0, 1]
    cases = [x for x in observed() if x["arm"] != "H"]
    assert a.unit_result(u, cases, "broken")["intervals"]["ceiling"] == [0.5, 1]
    for rows in [cases, observed() + cases[:1]]:
        with pytest.raises(ValueError):
            a.unit_result(u, rows)
    rows = observed()
    rows[0]["first"] ^= 1
    with pytest.raises(ValueError):
        a.unit_result(u, rows)
    assert a.lower(12) < 0.5 < a.lower(13)
    blank = [a.unit_result(unit, [], "failed parent") for unit in units]
    result = a.aggregate(blank, 1)
    assert not result["directions"] and result["possible"] == 16 and not result["k"]
    assert result["statistics"]["interaction"]["observed_only"] is None
    with pytest.raises(ValueError):
        a.aggregate(blank[1:] + blank[-1:], 1)
