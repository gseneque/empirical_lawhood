# SPDX-License-Identifier: MPL-2.0
import numpy as np
import pytest

from empirical_lawhood.api.quake_series.fixed import closeout as c
from empirical_lawhood.api.quake_series.fixed import design as d
from empirical_lawhood.api.quake_series.fixed import spectral as s


def test_frozen_views():
    x = np.array([[1, -1], [1, 1]] * 32)
    y = np.array([[0, 1], [1, 0]] * 32)
    for seed in s.SEEDS:
        a, p = s.fit(x, y, x, 1, seed)
        b, q = s.fit(x, y, x, 2, seed)
        assert a["bits"] < 1e-10 and b["bits"] > 0 and np.allclose(p, 0.5)
        assert a["matrix"] == b["matrix"] and a["bias"] == b["bias"]
        assert ((q - y) ** 2).mean() < 0.01 < ((q - (1 - y)) ** 2).mean()
        same, r = s.fit(x, y, x[::-1], 2, seed)
        assert same == b and np.allclose(r, q[::-1])
        assert s.fit(x, y, x[:1], 2, seed)[0] == b
        shuffled, pred = s.fit(x, y[:, ::-1], x, 2, seed)
        assert abs(shuffled["bits"] - b["bits"]) < 1e-10 and np.allclose(
            pred, q[:, ::-1]
        )
        const, p = s.fit(x, y * 0, x, 2, seed)
        assert const["bits"] == 0 and not p.any()


def test_assignment_denominators():
    a = np.array([[0.25], [np.nan], [0.5], [1.0]])
    held = [{"founder": i} for i in ("A", "A", "B", "B")]
    r = s.summary(held, a, list(range(4)), 0, 1)
    assert r["mean"] == [0.5] and r["bounds"] == [[0.4375], [0.6875]]
    with pytest.raises(ValueError):
        s.fit([[1]], [[np.nan]], [[1]], 1, 53)
    with pytest.raises(ValueError, match="late selection"):
        s.sample(
            "drive",
            dict(
                decision=dict(tie=1),
                opened=1,
                consult_ns=4,
                drive={"commit": 3},
                supplied=1,
                later=0,
                second=0,
            ),
        )
    with pytest.raises(ValueError):
        s.run("prefix", [])


def test_absent_founders():
    rows = []
    for u in d.roster("absent", [], 28000):
        result, x = c.reduce_unit(
            u, dict(rows=[]), dict(rows=[], model={}), None, ["interrupted", "blocked"]
        )
        assert len(x) == 312 and not result["demonstrated"]
        rows.extend(x)
    for task in s.SPECS:
        result = s.run(task, rows)
        assert (
            len(result["missing_training_founders"]) == 8
            and result["loss"]["mean"] is None
        )
        assert result["gain"]["bounds"][0][0] == -1
