# SPDX-License-Identifier: MPL-2.0
"""Verify archive inputs and reconstruct the November, E16 and E17 comparisons."""
from collections import Counter, defaultdict
import hashlib
import json
from pathlib import Path
import sqlite3

HERE = Path(__file__).resolve().parent


def source_bytes():
    manifest = json.loads((HERE / "source-manifest.json").read_text())
    for name, source in manifest.items():
        content = (HERE / name).read_bytes()
        assert len(content) == source["bytes"], name
        assert hashlib.sha256(content).hexdigest() == source["sha256"], name
    print(f"{len(manifest)} original source files match their byte counts and SHA-256 digests.")


def november_roots():
    synthesis = json.loads((HERE / "foundations/november-synthesis.json").read_bytes())
    accounting = synthesis["signed_error_accounting"]
    rows = accounting["root_rows"]
    assert len(rows) == len({r["seed"] for r in rows}) == 80
    assert all(r["reversal_nested_cells"] > 0 for r in rows)
    assert sum(r["evaluable_nested_cells"] for r in rows) == 266240
    assert sum(r["reversal_nested_cells"] for r in rows) == 24940
    nominal = {r["event"]: r for r in synthesis["capstone_preparation_gains"]
               if r["coordinate"] == "nominal"}
    assert nominal["gain"]["successes"] == 0
    assert nominal["harm"]["successes"] == 33 and nominal["harm"]["failures"] == 47
    print("November confirmation: reversals on all 80 roots, 24,940/266,240 nested comparisons. "
          "Nominal fixed-package preparation: zero gains, 33 losses, 47 ties.")


def e16():
    directory = HERE / "quake-e16"
    uri = (directory / "registry.sqlite3").as_uri() + "?mode=ro&immutable=1"
    with sqlite3.connect(uri, uri=True) as db:
        assignments = dict(db.execute("SELECT root, arm FROM draws WHERE panel='primary'"))
    reports = {root: json.loads((directory / f"{root}-parent.json").read_bytes())
               for root in assignments}
    totals = Counter(assignments.values())
    endpoints = Counter({arm: 0 for arm in totals})
    for root, arm in assignments.items():
        endpoints[arm] += reports[root]["endpoint"]
    assert (totals["intact"], totals["substituted"]) == (5, 6)
    assert (endpoints["intact"], endpoints["substituted"]) == (0, 1)
    assert sum(r["receipt"]["verified"] for r in reports.values()) == 10
    assert sum(len(r["eligible_tests"]) for r in reports.values()) == 20
    assert sum(r["compatible"] for r in reports.values()) == 599
    print("E16 primary assignments: intact 0/5, substituted 1/6. Ten verified receipts, 20 tests, 599 compatible choices.")


def e17():
    data = json.loads((HERE / "quake-e17/audit.json").read_bytes())
    pairs = defaultdict(dict)
    quartets = defaultdict(dict)
    for world in data["worlds"]:
        unit = world["tag"].split("-")[0]
        if world["history"] is not None:
            pairs[unit][world["history"]] = (world["test_delay"], world["caught"])
        else:
            quartets[unit][world["organization"]] = (world["rule"], world["caught"])
    delays = Counter()
    for conditions in pairs.values():
        (delay, early), (other, late) = conditions["early"], conditions["late"]
        assert delay == other and early != late and early == (delay == "early")
        delays[delay] += 1
    assert delays == {"early": 16, "late": 16}
    outcomes = Counter()
    for conditions in quartets.values():
        rule, split = conditions["SS"]
        other, reference = conditions["reference"]
        assert rule == other
        outcomes[rule, int(split) - int(reference)] += 1
    assert outcomes == {("joint", 1): 8, ("current", 0): 8}
    print("E17: 16/16 early and 16/16 late reversals. Split Screen minus Reference was +1 in eight joint-cue quartets and zero in eight current-cue quartets.")


if __name__ == "__main__":
    source_bytes()
    november_roots()
    e16()
    e17()
