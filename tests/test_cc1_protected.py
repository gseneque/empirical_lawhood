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


def test_fixture_permissions_cannot_authorize_another_plan(tmp_path):
    from cryptography.hazmat.primitives.asymmetric.ed25519 import Ed25519PrivateKey
    from empirical_lawhood.api.cc1_protected import ROLES, SCOPE, canonical
    import time
    from copy import deepcopy

    q = Path("programmes/foundations/emergent-structure/workflows/matrix-cc1-response")
    definition = json.loads((q / "a-smoke.json").read_text())
    secrets = {k: Ed25519PrivateKey.generate() for k in ROLES}
    public = {k: v.public_key().public_bytes_raw().hex() for k, v in secrets.items()}
    grants = {}
    w = Provider(
        tmp_path,
        definition,
        "test",
        [],
        public,
        grants.get,
        secrets["custodian"].sign,
        qualification=True,
    )
    now = int(time.time())

    def allow(action, roles, parent=None):
        message = dict(
            binding=dict(w.binding(), parent=parent),
            scope=SCOPE + action,
            start=now - 1,
            until=now + 120,
        )
        grants[action] = dict(
            permit=message,
            signatures={k: secrets[k].sign(canonical(message)).hex() for k in roles},
        )

    with pytest.raises(PermissionError):
        w.freeze()
    allow("issue", ROLES[:2])
    w.freeze()
    issue = w.validate_issue()
    with pytest.raises(FileExistsError):
        w.freeze()
    allow("execute", ROLES[:2], issue)
    with pytest.raises(PermissionError):
        w.adjudicate()
    with pytest.raises(PermissionError):
        w.check("execute", parent=issue, at=now + 120)
    allow("reveal", ROLES[:2], issue)
    with pytest.raises(PermissionError):
        w.adjudicate()
    allow("reveal", ROLES, "other")
    with pytest.raises(PermissionError):
        w.adjudicate()
    allow("reveal", ROLES, issue)
    with pytest.raises(FileNotFoundError):
        w.adjudicate()
    saved = deepcopy(grants["issue"])
    grants["issue"]["permit"]["binding"]["root"] = "other"
    with pytest.raises(PermissionError):
        w.validate_issue()
    grants["issue"] = saved
    altered = tmp_path / "issue.json"
    altered.write_bytes(altered.read_bytes() + b" ")
    with pytest.raises(ValueError):
        w.validate_issue()
