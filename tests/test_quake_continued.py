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
