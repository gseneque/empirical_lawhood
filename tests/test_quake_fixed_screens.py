# SPDX-License-Identifier: MPL-2.0
from copy import deepcopy

import pytest

from empirical_lawhood.api.quake_series.fixed import analysis as a
from empirical_lawhood.api.quake_series.fixed import design as d
from empirical_lawhood.api.quake_series.fixed import observations as o
from empirical_lawhood.api.quake_series.fixed import screens as s


def disposable():
    rows = []
    for u in d.roster("screen", [], 29000):
        for r in a.assigned(u):
            r.update(
                batch=u["batch"],
                founder=u["founder"],
                key=len(rows),
                class1=1,
                views={k: [None, 0, 1] for _, k, _ in s.SCREENS},
            )
            rows.append(r)
    return rows


def test_both_labels_disposable_and_absent():
    rows = disposable()
    out = s.run(rows)
    assert len(out["screens"]) == 17
    for key, r in out["screens"].items():
        assert r["inconclusive"] and r["sensitive"] and not r["flag"]
        cases = deepcopy(r["cases"])
        for x in cases:
            x["x"] = [x["target"], None, 0]
        cases[0]["x"] = None
        fitted = s.screen(cases)
        assert (
            fitted["flag"]
            and fitted["natural"]["balanced"] == 1
            and not fitted["inconclusive"]
        )
        for x in cases:
            if x["batch"] == 2:
                x["target"] = 1 - x["target"]
        flipped = s.screen(cases)
        assert flipped["flag"] and flipped["natural"]["balanced"] == 0
        assert fitted["natural"]["weights"] == flipped["natural"]["weights"]
        for x in cases:
            if x["batch"] == 1:
                x["target"] = 0
        assert s.screen(cases)["inconclusive"]
    with pytest.raises(ValueError):
        s.run(rows[:-120])
    with pytest.raises(ValueError):
        s.screen([dict(x, founder="same") for x in cases])


def test_cutoffs_and_privileged_variables():
    with pytest.raises(ValueError):
        o.inspect({"view": [{"later": 1}]})
    with pytest.raises(ValueError):
        o.window({}, 4, 3, [], [])
    x = {"world_instance": "w", "body_generation": 2}
    r = dict(
        body=["w", 1, 2], comparison_ns=1900000001, report_ns=1, power_ns=2, route_ns=3
    )
    with pytest.raises(ValueError, match="future input"):
        o.window(r, 0, 1900000000, [(1800000000, x)], [])
    assert o.window(r, 0, 1900000000, [(1900000000, x)], []) is None


def test_route_issue_without_native_contact():
    from empirical_lawhood.api.quake_series.fixed import closeout, spectral

    r = dict(
        route_ns=None,
        contact=False,
        lift=False,
        powered=False,
        reset_ns=1,
        comparison_ns=2,
        power_ns=3,
        setting=None,
        selected=1,
        decision=dict(level=0, letter="q", expected=1, common=1),
        study="exchange",
        y=0,
    )
    events = [
        dict(event="route_choice", ns=5, choice=1),
        dict(event="issue", kind="route", ns=7, commit=6),
        dict(event="checked", ns=8),
        dict(event="close", ns=15, contact=False),
    ]
    o.no_route(r, events, 10)
    assert spectral.sample("exchange", r)["y"] == [0, 0]
    assert r["route_ns"] is None
    for case in (
        dict(r, lift=True),
        dict(r, contact=True),
        dict(r, selected=0),
        dict(r, route_ns=7),
    ):
        with pytest.raises(ValueError):
            o.no_route(case, events, 10)
    with pytest.raises(ValueError):
        o.no_route(r, events, 8)
    with pytest.raises(ValueError):
        o.no_route(r, events[1:], 10)
    with pytest.raises(ValueError):
        closeout.check_reader({"x": "1"}, {"x": "2"})
