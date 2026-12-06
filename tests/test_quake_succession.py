# SPDX-License-Identifier: MPL-2.0
"""E16 boundaries that E15's ordinary actor and bridge tests do not exercise."""

import random

import pytest

from empirical_lawhood.adapters.quake.succession_assessment import score_interval, trial
from empirical_lawhood.adapters.quake.succession_design import (
    LIMITS,
    Registry,
    display,
    request_key,
)
from empirical_lawhood.adapters.quake.succession_live import shadow_view
from empirical_lawhood.adapters.quake.succession_port import (
    calibration,
    translate_memory,
)
from empirical_lawhood.adapters.quake.succession_readout import primary_chain
from empirical_lawhood.adapters.quake.succession_records import carriage
from empirical_lawhood.methods.practice_igus import PracticeIGUS


def test_allocated_once_and_matching(tmp_path):
    db = Registry(tmp_path / "registry.db", dict(seed="fixed", limits=LIMITS))
    c = dict(intended="x", source=["u2", 1, -1], changed=True, invariant=False)
    assert (
        db.enroll(
            "A001", "arbitrary", {**c, "changed": False, "invariant": True}, 33, 0
        )
        is None
    )
    arms = [db.enroll(k, "primary", c, 33, 0) for k in ("P001", "P002")]
    assert set(arms) == {"intact", "substituted"}
    assert db.enroll("P001", "primary", c, 33, 0) == arms[0]
    inv = {**c, "changed": False, "invariant": True}
    assert db.enroll("A001", "arbitrary", inv, 65, 0) is None
    assert db.enroll("A001", "arbitrary", inv, 33, 0) in arms
    result = trial(db, "primary", {"P001": {"science": {"endpoint": 1}}})
    assert (
        result["unknown"] == 1
        and result["worst"]["difference"] <= result["best"]["difference"]
    )
    assert result["blocked_randomization_p"] is None
    with pytest.raises(RuntimeError), db.transaction():
        db.claim("split", "P001")
        raise RuntimeError
    assert db.claim("split", "P001")


def test_shadow_and_reembodiment():
    o = dict(print_seq=517, letter="x", id="body.19")
    assert shadow_view(o, 517) == {**o, "letter": "q"}
    assert shadow_view(o, 518) == o
    assert calibration(
        {"a": [0, 1, 2], "b": [1, 1, 1], "c": [1, 1, 1]},
        {"z": [0, 1, 2], "q": [1, 1, 1]},
    ) == {"a": "z"}
    p = PracticeIGUS(20)
    p.recent_mark = {"value": "x"}
    p.waiting = {"q": 12}
    assert PracticeIGUS(20, translate_memory(p.memory(), {})).recent_mark is None
    assert request_key(
        {"mode": "release", "act": "u0", "question": {"dose": 130}}
    ) != request_key({"mode": "prepare", "act": "u0"})


def test_shift_preserves_each_trace():
    rows = [[0, 1], [1, 2], [-1, -2], [2, 0]]
    ch = lambda t: [list(map(int, s.split())) for s in t.splitlines()]
    a = ch(display(rows, random.Random(11), False))
    b = ch(display(rows, random.Random(11), True))
    assert a[0] == b[0]
    assert [r[0] for r in a[1:]] == [r[0] for r in b[1:]]
    x = [r[1] for r in a[1:]]
    y = [r[1] for r in b[1:]]
    assert y != x and any(y == x[i:] + x[:i] for i in range(len(x)))


def test_carriage_stops_at_next_contact():
    base = dict(
        frame=1,
        time=1.0,
        choice=0,
        aground=1,
        powered=1,
        trigger=1,
        mode=1,
        pulse=11,
        stroke=12,
        az=24,
        plate=0,
    )
    rise = {**base, "time": 1.25, "frame": 2, "choice": -1, "az": 38, "plate": 14}
    assert carriage([base, rise], {"stroke": 11}, [1.0])["verified"]
    assert not carriage([base, rise], {"stroke": 12}, [1.0])["verified"]
    assert not carriage([base, {**rise, "choice": 1}], {"stroke": 11}, [1.0])[
        "verified"
    ]
    assert not carriage([{**base, "powered": 0}, rise], {"stroke": 11}, [1.0])[
        "verified"
    ]


@pytest.mark.parametrize("dose", [130, 143, 144, 160])
def test_exact_dose_and_negative_receiver(dose):
    a = PracticeIGUS(1)
    q = dict(
        gate=1,
        act="u0",
        expr={"source": "s14", "kind": "numeric", "test": "recurs", "value": 6.0},
        dose=dose,
    )
    choice = dict(
        id="i.3",
        act="u0",
        entry=0,
        mark=None,
        objects={},
        probe=None,
        mode="release",
        question=q,
        supplier="i.2",
        values={"s14": 6},
    )
    obs = dict(
        motion=None, letter=None, covered=True, gate=0, end=9, values={"s14": 16}
    )
    for actual in (dose, dose - 1):
        a.last = choice
        row = a.finish(obs, dict(ok=True, ms=actual))
        assert row["receiver"] is not None and row["dose_match"] == (dose == actual)


def test_primary_identical_in_both_arms_and_requires_different_question():
    q = dict(id="q1", act="u0", gate=1, expr={"source": "s14"}, dose=143)
    new = {**q, "id": "q2", "act": "u2"}

    def d(i, phase, mode, question, **more):
        return dict(
            person="C",
            phase=phase,
            commit_ns=i + 10,
            without_specific_test=["u1", 160],
            decision=dict(
                id=str(i), mode=mode, question=question, entry=0, act="u0", **more
            ),
        )

    choices = {
        "1": d(1, "overlap", "prepare", q, expected=True),
        "2": d(
            2,
            "overlap",
            "contrast",
            q,
            failed="1",
            rivals=[True, False],
            rival_paths={"bin": 1},
        ),
        "3": d(3, "successors", "prepare", new, repair="2"),
        "4": d(4, "successors", "release", new, supplier="3"),
    }
    closes = {
        k: {"result": v}
        for k, v in {
            "1": dict(ok=True, gate=0),
            "2": dict(ok=True, forecast_pass=[False, True]),
            "3": dict(ok=True, gate=1),
            "4": dict(ok=True, dose_match=True, receiver=False, dose=143),
        }.items()
    }
    assert primary_chain(choices, closes, 10)["endpoint"] == 1
    assert primary_chain(choices, closes, 11)["endpoint"] == 0
    closes["4"]["result"]["dose_match"] = False
    assert primary_chain(choices, closes, 10)["endpoint"] == 0
    closes["4"]["result"]["dose_match"] = True
    choices["3"]["decision"]["question"] = {**q, "id": "q-new-id"}
    assert not primary_chain(choices, closes, 10)["endpoint"]


def test_score_interval_needs_both_arms():
    assert score_interval({"x": [(0, 0), (2, 4)]}) is None
    result = score_interval({"q": [(5, 10), (10, 20)], "x": [(1, 2), (1, 2)]})
    assert (
        result["difference"] == 0 and result["interval"][0] < 0 < result["interval"][1]
    )


def test_restart_idle_role_cannot_block_interrupted_prefix(tmp_path):
    import fcntl

    from empirical_lawhood.adapters.quake.practice_custody import atomic
    from empirical_lawhood.api.quake_succession_series import wait_roles

    run = tmp_path / "interrupted"
    run.mkdir()
    atomic(run / "abort.json", {"reason": "stopped"})
    with (tmp_path / "server.lock").open("a") as f:
        fcntl.flock(f, fcntl.LOCK_EX)
        atomic(tmp_path / "server-instance.json", {"instance": "new"})
        atomic(run / "server-admitted.json", {"instance": "old"})
        wait_roles(tmp_path, run)
    assert not (run / "server-finished.json").exists()

def test_fresh_practice_parent_binds_relocated_source_and_native_inputs(tmp_path, monkeypatch):
    import hashlib
    import json

    from empirical_lawhood.api.quake_series_inputs import practice_parent

    parent, native = tmp_path / "e15-release", tmp_path / "e15-native"
    apparatus = parent / "configs/quake/native/el_practice.c"
    apparatus.parent.mkdir(parents=True)
    native.mkdir()
    apparatus.write_bytes(b"qualified apparatus")
    manifest = native / "manifest.json"
    manifest.write_bytes(b"{}")
    def checksum(path):
        return hashlib.sha256(path.read_bytes()).hexdigest()

    binding = parent / "binding.json"
    binding.write_text(json.dumps({"schema": "el.quake.practice-release.v1", "files": {
        "/original/series/configs/quake/native/el_practice.c": checksum(apparatus),
        "/original/native-release/manifest.json": checksum(manifest)}}))
    monkeypatch.setenv("EL_QUAKE_E15_RELEASE", str(parent))
    monkeypatch.setenv("EL_QUAKE_E15_NATIVE", str(native))
    monkeypatch.delenv("EL_QUAKE_E15_BINDING_SHA256", raising=False)
    with pytest.raises(ValueError, match="declared SHA-256"):
        practice_parent(tmp_path)
    monkeypatch.setenv("EL_QUAKE_E15_BINDING_SHA256", checksum(binding))
    assert practice_parent(tmp_path) == (parent, native)
    apparatus.write_bytes(b"changed apparatus")
    with pytest.raises(ValueError, match="does not authenticate"):
        practice_parent(tmp_path)
