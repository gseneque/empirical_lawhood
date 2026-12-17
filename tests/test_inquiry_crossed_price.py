# SPDX-License-Identifier: MPL-2.0
from itertools import product
from pathlib import Path
import runpy
import pytest
from empirical_lawhood.api.quake_series import precision as p


def test_crossed_planning():
    api = runpy.run_path(
        str(Path(__file__).resolve().parents[1] / "scripts/price_inquiry.py")
    )
    bounds = {k: [0.0, 0.0] for k in p.FAMILIES["relay"]}
    rows = [
        dict(id=str(i), stratum=side, prefix_block=block, bounds=bounds)
        for i, (side, block, _) in enumerate(product(range(2), range(4), range(2)))
    ]
    hide = api["conceal"]
    estimate = api["estimate"]
    masked = hide("relay", rows, crossed=True)
    assert set(masked) == {"study", "n", "complete", "sd", "design"}
    assert masked["complete"] == [8, 8]
    assert all(v == 0 for v in masked["sd"].values())
    with pytest.raises(ValueError):
        hide("relay", rows[1:] + [dict(rows[0], prefix_block=1)], crossed=True)
    with pytest.raises(ValueError):
        hide("relay", rows[1:] + [dict(rows[0], id=rows[1]["id"])], crossed=True)
    with pytest.raises(ValueError):
        estimate("relay", masked, cap=72)
    with pytest.raises(ValueError):
        estimate("relay", masked, cap=94, crossed=True)
    for scale, n in ((0.20, 72), (0.35, 96), (0.5, 184)):
        sd = {k: scale * p.goal(k).difference / 0.2 for k in bounds}
        r = dict(masked, sd=sd)
        report = estimate("relay", r, cap=n, crossed=True)
        assert report["allocated"] == report["estimate"]["n"] == n
        assert report["estimate"]["assurance"] >= 0.90
        assert estimate("relay", r, cap=n - 8, crossed=True)["allocated"] == 0
        assert (
            estimate("relay", dict(r, complete=[6, 8]), cap=256, crossed=True)[
                "allocated"
            ]
            == 0
        )
