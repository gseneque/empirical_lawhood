# SPDX-License-Identifier: MPL-2.0
from itertools import product
from empirical_lawhood.methods.expiry_igus import fit, intervene
from empirical_lawhood.adapters.quake.expiry_design import design


def test_costly_check():
    for seed in range(8):
        jobs = design(seed)
        train = jobs[0]["slots"]

        def hit(s):
            if s["arm"] == "check":
                return not s["brief"]
            return not (s["old"] and s["delay"] and s["a"] != s["z"])

        model = fit(
            [(s["delay"], s["old"], int(s["arm"] == "check"), hit(s)) for s in train]
        )
        for delay, old in product(range(2), repeat=2):

            def test(arm):
                return intervene(model, delay, old, 1, "q", arm, 0)

            assert test("original") == test("sham") == test("restore")
            assert test("mask")["check"] == 0
            assert test("original")["check"] == int(delay and old)
            assert test("swapped")["check"] == int(delay and not old)
        assert sum(len(j["slots"]) for j in jobs[1:]) == 144
