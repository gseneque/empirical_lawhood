# SPDX-License-Identifier: MPL-2.0
"""The table exporter retains unknown cells and refuses incomplete or altered scores."""

import csv
import json

import pytest
from scripts.summarize_fixed_relay import export, screening, table

from empirical_lawhood.api.quake_series.fixed.design import LABEL


def test_incomplete_or_corrupt(tmp_path):
    output = tmp_path / "tables"
    for n, error in [(4900, "incomplete report"), (4992, "modified data")]:
        (tmp_path / "verified.json").write_text(
            json.dumps(
                dict(
                    summary=dict(
                        label=LABEL,
                        assigned=n,
                        coverage=dict(observed=n),
                        results={"cohort.json.gz": "0" * 64},
                    )
                )
            )
        )
        (tmp_path / "cohort.json.gz").write_bytes(b"changed")
        with pytest.raises(ValueError, match=error):
            export(tmp_path, output)
        assert not output.exists()


def test_failed_control_is_reported(tmp_path):
    unavailable = dict(train=0, test=0, train_support={}, test_support={})
    case = dict(
        natural=unavailable,
        control=unavailable,
        flag=False,
        inconclusive=True,
        cases=[dict(founder="u", x=None)],
    )
    table(tmp_path, "screens", screening({"M′/before/switch": case}))
    with (tmp_path / "screens.csv").open(encoding="utf-8") as file:
        cases = list(csv.DictReader(file))
    assert [r["kind"] for r in cases] == ["natural", "control"]
    assert all(
        r["balanced"] == ""
        and r["inconclusive"] == "True"
        and json.loads(r["missing_by_founder"]) == {"u": 1}
        for r in cases
    )
    with pytest.raises(FileExistsError):
        table(tmp_path, "screens", cases)
