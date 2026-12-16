# SPDX-License-Identifier: MPL-2.0
from copy import deepcopy

import numpy as np
import pytest
from cryptography.hazmat.primitives.asymmetric.ed25519 import Ed25519PrivateKey

from empirical_lawhood.api.quake_series import retention
from empirical_lawhood.api.quake_series.continued import jobs_for
from empirical_lawhood.api.quake_series.fixed import design as d
from empirical_lawhood.api.quake_series.fixed import operate, worker
from empirical_lawhood.api.quake_series.fixed.replay import restore


def roster():
    key = "fixture"
    excluded = [d.draw(key, "exchange", 0)]
    return dict(
        master=key,
        stream_commitment=d.identity(key),
        excluded=excluded,
        base_port=26500,
        units=d.roster(key, excluded, 26500),
        label=d.LABEL.copy(),
        version=d.VERSION,
        budget=d.BUDGET.copy(),
        analysis=d.summary_stream(key),
    )


def test_scoped_roster():
    b = roster()
    d.verify_roster(b)
    assert b["units"][0]["skipped"][0][1] == b["excluded"][0]
    for unit in b["units"]:
        q, jobs = d.schedule(unit, "exchange")
        assert jobs == jobs_for("exchange", "rehearsal", unit["exchange"], q)
        assert {x["side"] for x in jobs} == {unit["side"]}
        assert sum(len(x["slots"]) for x in jobs) == 176
    idx = d.indices(b["analysis"]["seed"])
    assert idx.shape == (20000, 16) and np.all(idx % 8 == np.repeat(np.arange(8), 2))
    for name in ("version", "label", "budget", "master", "excluded", "analysis"):
        altered = deepcopy(b)
        altered[name] = "wrong"
        with pytest.raises(ValueError):
            d.verify_roster(altered)
    for field in ("founder", "batch", "side", "relay", "block", "exchange", "ports"):
        altered = deepcopy(b)
        altered["units"][0][field] = None
        with pytest.raises(ValueError):
            d.verify_roster(altered)
    with pytest.raises(ValueError):
        d.verify_roster(dict(b, units=b["units"][:-1]))


def test_local_author_does_not_grant_production():
    keys = {k: Ed25519PrivateKey.generate() for k in ("operator", "authority")}
    profile = dict(
        independent_custody=False,
        production_grant=False,
        roles={k: v.public_key().public_bytes_raw().hex() for k, v in keys.items()},
    )
    msg = dict(start=1, until=2, scope=d.VERSION + ".issue", binding=roster())
    doc = dict(
        permit=msg,
        signatures={k: v.sign(d.canonical(msg)).hex() for k, v in keys.items()},
    )
    assert d.verify_document(doc, "issue", profile, historical=True) == msg["binding"]
    with pytest.raises(PermissionError):
        d.verify_document(doc, "issue", profile)
    for scope in ("launch", "close"):
        with pytest.raises(PermissionError):
            d.verify_document(doc, scope, profile, historical=True)
    with pytest.raises(ValueError):
        d.verify_document(
            doc, "issue", dict(profile, production_grant=True), historical=True
        )
    msg["binding"]["units"].reverse()
    with pytest.raises(PermissionError):
        d.verify_document(doc, "issue", profile, historical=True)


def test_recovery_is_not_a_second_contact(tmp_path, monkeypatch):
    u = roster()["units"][0]
    stage = d.stage_path(tmp_path, u, "exchange")
    stage.mkdir(parents=True)
    d.persist(stage / "start.json", {})
    monkeypatch.setattr(operate, "validate", lambda *args: {})
    with pytest.raises(ValueError, match="contact already"):
        operate.acquire(tmp_path, {}, u, "exchange", 0, 0, 4992)
    with pytest.raises(FileExistsError):
        d.persist(stage / "start.json", {})
    with pytest.raises(ValueError):
        worker.budget(57300, 0, 30)
    with pytest.raises(ValueError):
        worker.budget(0, 4 * d.GIB, 300)
    assert worker.budget(0, 0, 4992)["projected_s"] == pytest.approx(52549.44)


def test_corruption_and_parent(tmp_path, monkeypatch):
    root = tmp_path / "archive"
    root.mkdir()
    file = root / "allocation.json"
    d.persist(file, dict(a=1))
    m = {file.name: d.digest(file)}
    p = tmp_path / "restore"
    h = retention.copy_snapshot(root, p, m)
    receipt = dict(receipt=h, manifest=d.identity(m), closed=[])
    (p / file.name).write_bytes(b"wrong")
    with pytest.raises(ValueError, match="bytes differ"):
        restore(p, receipt)
    from empirical_lawhood.adapters.quake import exchange_controls, relay_design

    seals = {str(k): str(k) for k in range(6)}
    for module in [exchange_controls, relay_design]:
        monkeypatch.setattr(module, "inherited", lambda path: seals)
    b = roster()
    u = b["units"][0]
    b.update(root=str(tmp_path), excluded_seals=["1"])
    with pytest.raises(ValueError, match="reused parent"):
        d.allocation(b, u, "relay")
    q, j = d.schedule(u, "relay", root)
    assert j == jobs_for("relay", "rehearsal", u["relay"], q)
    assert len(j) == 6 and sum(len(v["slots"]) for v in j) == 136
