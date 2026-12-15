# SPDX-License-Identifier: MPL-2.0
from pathlib import Path
import json
import pytest
from empirical_lawhood.api.cc1_protected import Provider, candidate


def test_eligibility_and_refusal(tmp_path):
    q = Path("programmes/foundations/emergent-structure/workflows/matrix-cc1-response")
    for file in ["a-smoke", "bc-smoke", "a", "bc"]:
        d = json.loads((q / (file + ".json")).read_bytes())
        x, spec, p, ops = candidate(d, "unit", [])
        with pytest.raises(ValueError):
            candidate(d, "unit", [(x["first"], x["end"])])
        with pytest.raises(PermissionError):
            Provider(tmp_path, d, "unit", [], {}, lambda k: None, None)
        with pytest.raises(ValueError):
            candidate(dict(d, batch_size=2), "unit", [])
        if file.startswith("bc"):
            from empirical_lawhood.methods.path_likelihood.records import (
                required_parents,
            )

            for name, expected in (
                ("predict", {"freeze", "observe"}),
                ("shoot", {"prefix", "predict"}),
                ("evaluate", {"prefix", "predict", "shoot"}),
            ):
                op = next(k for k in ops if k.phase == name)
                assert {v.phase for v in required_parents(op, ops)} == expected
