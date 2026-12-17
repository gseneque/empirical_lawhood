# SPDX-License-Identifier: MPL-2.0
import json
import itertools
from pathlib import Path
import pytest
from empirical_lawhood.adapters.quake.exchange_design import lineage, settings
from empirical_lawhood.adapters.quake.exchange_live import seal
from empirical_lawhood.adapters.quake.exchange_readout import (
    reconstruct,
    fit_external,
    verified_prints,
)
from empirical_lawhood.methods.exchange_igus import (
    personal,
    decode,
    encode,
    update_code,
    mapping,
)
from empirical_lawhood.api.experiment_names import name_for_selection


def test_historical_h004():
    p = (
        Path(__file__).resolve().parents[1]
        / "paper/v1.0.0/records/quake/exchange-audit.json"
    )
    examples = json.loads(p.read_text())["E19-b"]["witness"]["observations"]
    rows = [r for r in examples if r["stage"] == "held"]
    assert [int(x["row"]["source"].split("/d")[-1]) for x in rows] == [
        135,
        144,
        154,
        200,
        287,
    ]
    for x in rows:
        r, s = x["row"], x["responder"]
        assert r["reply_byte"] == s["action"] == "q"
        assert (
            r["participant_expected"]
            is r["participant_comparison"]
            is s["view"]["common"]
            is s["view"]["expected"]
            is None
        )
        assert (
            s["alternatives"]["other-letter"] == s["alternatives"]["other-level"] == "x"
        )
    assert [
        x["row"]["source"].split("/d")[-1]
        for x in rows
        if x["responder"]["alternatives"]["peer"] == "q"
    ] == ["144", "200", "287"]
    assert (
        rows[3]["row"]["cell"] == "10"
        and rows[3]["donor"]["id"].endswith("d27")
        and rows[3]["donor"]["byte"] == "q"
    )


def test_shortcut():
    # Legacy deterministic flip: b on agreement, a on disagreement.
    hits = [0] * 5
    for a, b, z in itertools.product(range(2), repeat=3):
        before, check, late = settings(a, b, z)
        assert (before, check, late) == ((z, z, z) if a != b else (b, b, z))
        assert settings(a, b, z, True) == ((b, b, z) if a != b else (z, z, z))
        assert settings(a, b, 1 - b) == (a, a, 1 - b)
        for i, correct in enumerate(
            (
                before == b if a == b else check == late,
                check == late,
                a == before,
                1 - b == late,
                b == before,
            )
        ):
            hits[i] += correct
    assert hits == [8, 6, 6, 4, 6]


def test_two_histories_and_schedule():
    jobs = lineage(2712)
    assert sum(len(j["slots"]) for j in jobs) == 304
    a, b = [j["slots"][8:] for j in jobs if j["tag"].endswith("learn")]
    assert len(a) == 16 and all(
        x["a"] != y["a"] and x["b"] != y["b"] for x, y in zip(a, b, strict=True)
    )
    held = [r for j in jobs for r in j["slots"] if r["phase"] == "held"]
    assert len(held) == 128
    for channel in ("intact", "donor", "sham"):
        selected = [
            (x["i"], x["j"], x["a"], x["b"], x["repeat"])
            for x in held
            if x["channel"] == channel
        ]
        assert sorted(selected) == list(itertools.product(range(2), repeat=5))
    assert (
        name_for_selection(
            "scripts/operate_quake.py series", "exchange"
        ).native_selector
        == "exchange"
    )


def test_explicit_and_implicit():
    person = personal(304, "B")
    for symbol, level in (("q", 0), ("x", 1)):
        for _ in range(4):
            update_code(person, level, symbol)
    assert decode(person, None, "q", 1)["common"] is None
    assert decode(person, 0, None, 1)["expected"] is None
    assert reconstruct(person["dictionary"], "q", 0) == (0, 0)
    before = seal(person)
    for a, b in itertools.product(range(2), repeat=2):
        x = decode(person, b, "qx"[a], 0)
        assert x["common"] == a ^ b
        assert decode(person, b, "qx"[a], 0, suppress=True)["consulted"] is None
    assert before == seal(person) == seal(json.loads(json.dumps(person)))
    assert not mapping({"q": [2, 2], "x": [0, 3]})
    empty = personal(100, "B")
    assert decode(empty, 0, "q", 0)["common"] is None
    assert fit_external([])["qualified"] is False


def test_addressed_print_missing_duplicate_and_epoch(tmp_path):
    events = [
        dict(event="initial", userid=n, role=k, body=["world", 1, n])
        for k, n in (("A", 1), ("B", 2))
    ]
    events.append(
        dict(
            event="issue",
            role="A",
            kind="report",
            seq=3,
            operation="q",
            commit=80,
            detail=dict(channel="donor", wire="x"),
        )
    )
    own = "world 1 1 3 1 1 q q 1 0 5.1 100\n"
    peer = "world 1 1 3 2 2 q x 0 1 5.1 105\n"

    def test(text):
        (tmp_path / "prints.tsv").write_text(text)
        return verified_prints(tmp_path, events)

    assert test(own + peer) == {("A", 3): "x"}
    assert test(own + peer + peer) == test(own) == {}
    for bad in (
        peer.replace("105", "72"),
        peer.replace("world", "other"),
        peer.replace("q x", "q q"),
    ):
        with pytest.raises(ValueError):
            test(own + bad)


def test_exploration():
    pairs = []
    for initial in (0, 1):
        p = personal(773, "A")
        for sign in [initial, 1 - initial] * 3:
            byte = encode(p, sign, 1)
            update_code(p, sign, byte)
        pairs.append(mapping(p["dictionary"]))
    assert all(pairs[0][k] != pairs[1][k] for k in "qx")


def test_validity_and_rival_limits():
    from empirical_lawhood.api.quake_series.rehearsal import valid_episode, qualify

    r = dict(
        source_level=0,
        local_level=0,
        b=0,
        z=1,
        print_ns=500_000_000,
        refresh_ns=1_800_000_000,
    )
    assert valid_episode(r, None) is None
    assert valid_episode(r, r["print_ns"] - 1) is None
    assert valid_episode(r, r["print_ns"] + 640_000_000)
    assert valid_episode(r, r["refresh_ns"] - 1)
    assert not valid_episode(r, r["refresh_ns"])
    assert valid_episode(dict(r, z=0), r["refresh_ns"])
    assert not valid_episode(dict(r, source_level=1), r["print_ns"])
    assert valid_episode(dict(r, local_level=None), r["print_ns"]) is None
    fits = [dict(sources=["q", "x"], qualified=True)]
    case = dict(i=0, eligible=True, channel="intact", report="q", delivered="q", a=0)
    assert qualify(case, fits)
    assert not qualify(dict(case, eligible=False), fits)
    assert not qualify(dict(case, a=1), fits)
    assert not qualify(dict(case, channel="donor", donor=None), fits)


def test_counterbalanced_participants_and_frozen_comparison():
    from empirical_lawhood.methods.exchange_igus import power, depth, update_depth

    code = personal(3461, "B")
    for _ in range(5):
        update_code(code, 0, "q")
        update_code(code, 1, "x")
    bank = [dict(letter="q", level=0)] * 2 + [dict(letter=None, level=1)]
    for _ in range(56):
        update_depth(code, bank)
    fixed = json.loads(json.dumps(code))
    assert depth(fixed) == depth(code)
    for tie in range(2):
        issued = decode(fixed, 1, "q", tie)
        suppressed = decode(fixed, 1, "q", tie, suppress=True)
        deleted = decode(fixed, 1, None, tie)
        assert suppressed["common"] == issued["common"] == 1
        assert suppressed["consulted"] is None and issued["consulted"] == 1
        assert deleted["common"] is None and deleted["expected"] is None
        assert issued == decode(code, 1, "q", tie)
        assert power(fixed, None, tie) == tie
    assert seal(fixed) == seal(code)
    # Four-input lookup has identical observable responses without a stored comparison.
    lookup = {
        (letter, b): decode(code, b, letter, 0)["reply"]
        for letter, b in itertools.product("qx", range(2))
    }
    assert len(lookup) == 4 and set(lookup.values()) == {"q", "x"}
    assert {lookup["q", 0], lookup["q", 1]} == {"q", "x"}
    assert len({"q" for _ in lookup}) == 1


def test_coordinated_missing_uses_no_letter(monkeypatch):
    from empirical_lawhood.adapters.quake import exchange_controls as controls
    from empirical_lawhood.methods.exchange_igus import personal, decode
    from copy import deepcopy

    monkeypatch.setattr(controls, "inherited", lambda p: {})
    jobs = controls.control_jobs(85, "", {}, 0, coordinated=True)
    assert all(len(job["slots"]) == 16 for job in jobs)
    frozen = [dict(A=personal(2, "A"), B=personal(2, "B")) for _ in range(2)]
    b = frozen[0]["B"]
    b.update(
        dictionary={"q": [8, 0], "x": [0, 8]},
        procedure=[[0, 0, 1], [1, 1, 1]],
        reply={"q": [8, 0], "x": [0, 8]},
    )
    before = deepcopy(frozen)
    outputs = {0: set(), 1: set()}
    for j in jobs:
        for row in j["slots"]:
            person = controls.restore(frozen, row)["B"]
            if not row["arm"].startswith("default"):
                continue
            for letter in (None, "q", "x"):
                result = decode(person, row["b"], letter, row["repeat"])
                assert result["consulted"] is None and result["common"] is None
                outputs[person["default_comparison"]].add(
                    (result["reply"], result["procedure"])
                )
    assert frozen == before and outputs == {0: {("q", 0)}, 1: {("x", 1)}}
