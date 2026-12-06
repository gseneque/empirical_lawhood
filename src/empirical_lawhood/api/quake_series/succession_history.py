# SPDX-License-Identifier: MPL-2.0
"""Replay the original E15 inputs for the E16 historical controls."""

from copy import copy

from empirical_lawhood.adapters.quake.practice_custody import atomic, digest, read
from empirical_lawhood.adapters.quake.practice_readout import (
    events,
    native_rows,
    seal_ok,
)
from empirical_lawhood.adapters.quake.practice_readout import replay as replay_all
from empirical_lawhood.adapters.quake.succession_design import replay, request_key
from empirical_lawhood.adapters.quake.succession_live import shadow_view
from empirical_lawhood.adapters.quake.succession_port import (
    ScopedWindow,
    translate_memory,
)
from empirical_lawhood.methods.practice_igus import PracticeIGUS


def portable(directory):
    actors = {}
    windows = {}
    prior = {}
    checked = 0
    for r in events(directory):
        who = r.get("person")
        if r["kind"] == "entry":
            for a in actors.values():
                a.waiting = a.recent_mark = None
            w = windows[who] = ScopedWindow(r["role"], directory.name + "/" + who)
            m = r["initial"]
            keys = {k.split(".")[0] for row in m["rows"] for k in row["objects"]}
            converted = translate_memory(m, {k: w.handle(k) for k in keys})
            actors[who] = PracticeIGUS(m["seed"], converted)
        if (
            r["kind"] not in ("choice", "comparison-withheld", "outcome")
            or who not in actors
        ):
            continue
        a, w = actors[who], windows[who]
        original = r["obs"]
        obs = {
            **original,
            "objects": {
                w.handle(k.split(".")[0]) + "." + k.split(".")[1]: v
                for k, v in original["objects"].items()
            },
        }
        if original["motion"]:
            k, *tail = original["motion"]
            obs["motion"] = [w.handle(k), *tail]
        a.tie_coordinates = w.ties

        def unmap(value):
            if isinstance(value, dict):
                return {unmap(k): unmap(v) for k, v in value.items()}
            if isinstance(value, list):
                return [unmap(v) for v in value]
            if isinstance(value, str) and value.startswith("t"):
                head, dot, axis = value.partition(".")
                inv = {h: k for k, h in w.keys.items()}
                if head in inv:
                    return inv[head] + dot + axis
            return value

        if r["kind"] == "outcome":
            if r.get("result") is None:
                continue
            rc = r["receipt"]
            op = prior[r["choice"]]
            ms = rc.get("server_applied_ms", 0)
            outcome = a.finish(
                obs,
                dict(
                    ms=ms,
                    ok=rc.get("ordinary_command_dispatched", False)
                    if op in ("x", "q")
                    else ms > 0,
                ),
            )
            expected = {
                k: v
                for k, v in r["result"].items()
                if k not in ("applied", "end_server")
            }
            if unmap(outcome) != expected:
                raise ValueError(
                    f"typed outcome changed {directory.name}/{r['choice']}"
                )
        else:
            proposal = a.choose(obs)
            if unmap(proposal) != r["decision"]:
                raise ValueError(
                    f"typed decision changed {directory.name}/{proposal['id']}"
                )
            prior[proposal["id"]] = proposal["act"]
            checked += 1
    return checked


def anchors(path, proof=None):
    found = {}
    for lineage in (3, 5, 6):
        d = path / "worlds" / f"L{lineage:02}-parent"
        actors = {}
        indexed = {}
        refs = set()
        shadow = None
        counts = {}
        for r in events(d):
            kind = r["kind"]
            if kind == "entry":
                for a in actors.values():
                    a.waiting = a.recent_mark = None
                if shadow:
                    shadow.waiting = shadow.recent_mark = None
                who = r["person"]
                actors[who] = PracticeIGUS(r["initial"]["seed"], r["initial"])
                counts[who] = 0
                if who == "D":
                    apprentice_ids = {row["id"] for row in actors["C"].rows}
                if who == "C":
                    refs = {v["id"] for v in actors["B"].rows}
                    if lineage == 5:
                        shadow = PracticeIGUS(r["initial"]["seed"], r["initial"])
            if kind == "choice":
                who = r["person"]
                a = actors[who]
                d0 = r["decision"]
                obs = r["obs"]
                n = r["n"]
                counts[who] = n
                if (lineage, who, n) == (5, "B", 147):
                    alt = replay(a, obs, remove=refs)
                    assert d0["act"] == "x" and alt["act"] == "q"
                    found["L05-founder"] = dict(n=n, letters=[d0["act"], alt["act"]])
                if (lineage, who, n) == (3, "C", 102):
                    trial = copy(a)
                    trial.rows = [
                        {**row, "mark": None} if row["id"] in apprentice_ids else row
                        for row in a.rows
                    ]
                    assert (
                        d0["mode"] == "contrast"
                        and trial._choose(obs)["mode"] == "contrast"
                    )
                    found["L03-test"] = d0["id"]
                if (lineage, who, n) == (3, "C", 117):
                    assert d0["act"] == "u1" and d0["without_repair"] == "u0"
                    found["L03-use"] = d0["id"]
                if (lineage, who, n) == (6, "C", 200):
                    assert (
                        d0["act"] == "u1"
                        and d0["direct"] == "u0"
                        and d0["without_mark"] == "u3"
                    )
                    found["L06-choice"] = d0["id"]
                if shadow and who == "C":
                    alt = shadow.choose(shadow_view(obs, 4120))
                    if n == 34:
                        assert (
                            d0["mode"] == "contrast"
                            and alt["mode"] == "prepare"
                            and request_key(alt) == request_key(d0)
                        )
                        found["L05-common-contact"] = d0["id"]
                    if request_key(alt) != request_key(d0):
                        assert n == 40
                        found["L05-first-different"] = n
                        shadow = None
                a.choose(obs)
                indexed[d0["id"]] = (n, who, d0)
            if kind == "outcome" and r["choice"] in indexed:
                n, who, d0 = indexed[r["choice"]]
                rc = r["receipt"]
                ms = rc.get("server_applied_ms", 0)
                exposure = dict(
                    ms=ms,
                    ok=rc.get("ordinary_command_dispatched", False)
                    if d0["act"] in ("x", "q")
                    else ms > 0,
                )
                actors[who].finish(r["obs"], exposure)
                if shadow and who == "C":
                    shadow.finish(shadow_view(r["obs"], 4120), exposure)
                    if n == 34 and proof:
                        import gzip
                        import json

                        book = {}
                        for gz in sorted(d.glob("raw-A2.*.gz")):
                            with gzip.open(gz) as stream:
                                for line in stream:
                                    m = json.loads(line.split(b" ", 1)[1])
                                    if m["sequence"] == r["obs"]["end"] and m.get(
                                        "ordinary_scene"
                                    ):
                                        book = {
                                            str(x[0]): x[1:4]
                                            for x in m["ordinary_scene"]["entities"]
                                        }
                                        break
                            if book:
                                break
                        native = next(
                            v
                            for v in reversed(native_rows(d))
                            if v["time"] <= r["result"]["end_server"]
                        )
                        spec = read(d / "spec.json")["entry"]
                        assert book and actors[who].repairs != shadow.repairs
                        atomic(
                            proof,
                            dict(
                                versions=[actors[who].memory(), shadow.memory()],
                                book=book,
                                initial={k: native[k] for k in spec["initial"]},
                                side=spec["side"],
                                seal=digest(d / "seal.json"),
                                choice=d0["id"],
                                frame=native["frame"],
                            ),
                        )
                if who == "C" and (lineage, n) in ((5, 226), (3, 118), (6, 201)):
                    found[f"L{lineage:02}-dose"] = [
                        d0["question"]["dose"],
                        ms,
                        r["result"]["receiver"],
                    ]
                if lineage == 6 and who == "C" and n == 200:
                    first = rc["first_integration_server_time"]
                    rows = native_rows(d)
                    strokes = [
                        v["stroke"]
                        for v in rows
                        if v["probe"] >= 0 and v["time"] <= first + 0.045
                    ]
                    found["L06-strokes"] = strokes[-2:]
    assert found["L05-dose"][:2] == [130, 130] and found["L03-dose"][:2] == [143, 143]
    assert sorted(found["L06-dose"][:2]) == [130, 144] and found["L06-strokes"] == [
        69,
        70,
    ]
    return found


def check(path, out):
    seal = path / "series-seal.json"
    assert (
        digest(seal)
        == "fe71629db627661cfba4fe5d2981076a34439faa13fbc76e525b4a57f6f233f8"
    )
    total = typed = 0
    for tag, h in read(seal)["seals"].items():
        d = path / "worlds" / tag
        assert digest(d / "seal.json") == h
        seal_ok(d)
        total += replay_all(d)["replayed_decisions"]
        typed += portable(d)
    assert total == typed == 9304
    evidence = anchors(path, out.parent / "historical-split.json")
    atomic(out, dict(seal=digest(seal), decisions=total, typed=typed, anchors=evidence))
    print(total, evidence)
