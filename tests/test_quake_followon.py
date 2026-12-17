# SPDX-License-Identifier: MPL-2.0
from copy import deepcopy
from empirical_lawhood.adapters.quake.exchange_controls import restore
from empirical_lawhood.methods.exchange_igus import personal, decode


def test_isolated_dictionary():
    states = [{k: personal(14, k) for k in "AB"} for _ in range(2)]
    states[0]["B"]["dictionary"] = {"q": [8, 0], "x": [0, 8]}
    states[1]["B"]["dictionary"] = {"q": [0, 8], "x": [8, 0]}
    original = deepcopy(states)
    for key in ("original", "sham", "restore", "absent", "cross"):
        s = restore(states, dict(i=0, j=0, dictionary=key))
        assert states == original and s["A"] == states[0]["A"]
        for level in (0, 1):
            replies = [decode(s["B"], level, k, 140) for k in "qx"]
            if key == "absent":
                assert all(r["common"] is None for r in replies)
                assert len({(r["reply"], r["procedure"]) for r in replies}) == 1
            else:
                assert replies[0]["common"] == level ^ (key == "cross")
        s["B"]["dictionary"] = states[0]["B"]["dictionary"]
        assert s == states[0]


def test_relay_inherits_an_unexposed_prefix():
    from empirical_lawhood.api.quake_series.qualification import assigned

    q = assigned("exchange", 22, {"purpose": "relay-acquisition"})
    assert len(q) == 6
    assert sum(len(j["slots"]) for j in q) == 176
    assert not any(r["phase"] == "held" for j in q for r in j["slots"])
