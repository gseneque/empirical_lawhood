# SPDX-License-Identifier: MPL-2.0
"""Reproduce the retrospective E19 receipt and bounded-predictor checks."""

import argparse
from bisect import bisect_left, bisect_right
from collections import Counter, defaultdict
import csv
import gzip
import hashlib
import io
import json
from pathlib import Path
import subprocess

import numpy as np


ROOT = Path(__file__).resolve().parents[3]
AUDIT = ROOT / "docs/plans/quake-igus-20261127/encounter-19-analysis"
PRODUCTION = ROOT / ".empirical-lawhood/quake-e19/production"
SERIES = "49b300ab246d3a00d61125de7779afdc76fcb2f8ad1362bf5030e7359fe9eb79"
MANIFEST = "628512ba98d76bafad1f9894205b55994ea349772caea8c2a2b76b047c4ce6a6"


def checked(data, digest, name):
    if hashlib.sha256(data).hexdigest() != digest:
        raise ValueError(f"Checksum mismatch for {name}")
    return data


def tsv(data):
    return csv.DictReader(io.StringIO(data.decode("utf-8")), delimiter="\t")


def original(directory, seal, name):
    meta = seal["files"][name]
    path = directory / meta["stored"]
    stored = checked(path.read_bytes(), meta["stored_sha256"], path)
    raw = subprocess.check_output(["zstd", "-qdc"], input=stored)
    return checked(raw, meta["sha256"], name)


def compare_at_receipt(cells):
    config = (PRODUCTION / "config.json").read_bytes()
    archive = Path(json.loads(config)["archive"])
    done = json.loads((archive / "complete.json").read_bytes())
    assert done == json.loads((PRODUCTION / "complete.json").read_bytes())
    assert done["seal"] == SERIES
    seal = json.loads(
        checked((archive / "series-seal.json").read_bytes(), SERIES, "series")
    )
    checked(config, seal["config"], "production configuration")
    schedule = json.loads(
        checked((archive / "schedule.json").read_bytes(), seal["schedule"], "schedule")
    )
    rooms = defaultdict(list)
    for cell in cells:
        rooms[cell["world"]].append(cell)

    by_lineage = defaultdict(Counter)
    by_arm = defaultdict(Counter)
    guarded = Counter()
    total_switches = 0
    galleries = [item for item in schedule if item["mode"] == "gallery"]
    assert set(rooms) == {item["tag"] for item in galleries}
    for item in galleries:
        world = item["tag"]
        directory = archive / "worlds" / world
        world_seal = json.loads(
            checked(
                (directory / "seal.json").read_bytes(), seal["worlds"][world], world
            )
        )
        assert not world_seal["interrupted"]
        counts = json.loads(original(directory, world_seal, "recorded.json"))["counts"]
        native = list(tsv(original(directory, world_seal, "apparatus.tsv")))[
            : sum(counts.values())
        ]
        assert Counter(row["event"] for row in native) == counts
        times = [int(row["ns"]) for row in native]
        levels = [int(row["setting"]) for row in native]
        assert all(a < b for a, b in zip(times, times[1:]))
        start = next(i for i, row in enumerate(native) if row["event"] == "epoch")
        switches = [
            times[i] for i, row in enumerate(native) if row["event"] == "switch"
        ]
        assert all(
            native[i]["event"] == "switch"
            for i in range(start + 1, len(times))
            if levels[i] != levels[i - 1]
        )
        total_switches += len(switches)
        for cell in rooms[world]:
            if not cell["raw_cell"]:
                continue
            sender, receiver = map(int, cell["raw_cell"])
            received = int(cell["receipt_ns"])
            assert cell["raw_cell"] == cell["cell"]
            assert int(cell["source_scene_ns"]) <= int(cell["commit_ns"]) <= received
            assert int(cell["own_scene_ns"]) <= received
            before = bisect_right(times, received) - 1
            assert start <= before < len(times) - 1
            if sender != receiver:
                outcome = "readings differ"
            elif sender == levels[before]:
                outcome = "agree, both match setting"
            else:
                outcome = "agree, both differ from setting"
            by_lineage[item["group"]][outcome] += 1
            by_arm[cell["arm"]][outcome] += 1
            position = bisect_left(switches, received)
            nearby = switches[max(0, position - 1) : position + 1]
            distances = [
                received - times[start],
                times[-1] - received,
                *(abs(t - received) for t in nearby),
            ]
            if min(distances) > 20_000_000:
                guarded[outcome] += 1

    totals = sum(by_lineage.values(), Counter())
    stale = "agree, both differ from setting"
    fractions = [
        c[stale] / (c[stale] + c["agree, both match setting"])
        for c in by_lineage.values()
    ]
    return {
        "galleries": len(galleries),
        "lineages": len(by_lineage),
        "native_switches": total_switches,
        "paired": len(cells),
        "unverified_indicators": sum(not c["raw_cell"] for c in cells),
        "verified": dict(totals),
        "outside_20_ms": dict(guarded),
        "verified_by_delivery_arm": {
            arm: dict(counts) for arm, counts in by_arm.items()
        },
        "lineages_with_stale_agreement": sum(value > 0 for value in fractions),
        "mean_within_lineage_stale_fraction_among_agreements": float(
            np.mean(fractions)
        ),
    }


def reply_cases(ledger, cells, replies, worlds):
    by_source = {c["source"]: c for c in cells}
    assert len(by_source) == len(cells)
    assert len({r["reply"] for r in replies}) == len(replies)
    assert len(ledger) == 54_738
    cases = {}
    for reply in sorted(replies, key=lambda r: int(ledger[r["reply"]]["commit_ns"])):
        source = reply["source"]
        cell, decision = by_source[source], ledger[reply["reply"]]
        assert cell["raw_cell"] == reply["physical_cell"] and len(cell["raw_cell"]) == 2
        assert decision["mark"] == cell["peer"] and cell["wire"] == reply["wire"]
        assert int(cell["receipt_ns"]) <= int(decision["commit_ns"])
        assert decision["consulted_level"] == cell["raw_cell"][1]
        expectation = reply["expected"]
        assert decision["expected"] == ("" if expectation is None else str(expectation))
        if source in cases:
            continue
        world = cell["world"]
        cases[source] = dict(
            world=world,
            role=decision["role"],
            arm=cell["arm"],
            lineage=worlds[world]["lineage"],
            local=int(decision["consulted_level"]),
            wire=int(cell["wire"] == "x"),
            expected=expectation,
            agree=int(cell["raw_cell"][0] == cell["raw_cell"][1]),
        )
    return list(cases.values())


def fit_folds(features, lineages):
    width = 32
    rng = np.random.default_rng(53)
    weights = rng.standard_normal((4, width)) / 2
    bias = rng.standard_normal(width)
    current = features.copy()
    current[:, 2:] = 0
    hidden = {}
    for name, view in (("local_and_letter", current), ("with_expectation", features)):
        inputs = view @ weights + bias
        hidden[name] = np.where(inputs >= 0, inputs, np.expm1(np.minimum(inputs, 0)))

    folds = []
    for founder in np.unique(lineages):
        train = lineages != founder
        maps = {}
        for name, values in hidden.items():
            scale = values[train].std(axis=0)
            design = (values - values[train].mean(axis=0)) / (
                np.where(scale > 1e-10, scale, 1) * np.sqrt(width)
            )
            h = design[train]
            left, singular, right = np.linalg.svd(h, full_matrices=False)
            ridge = (right.T * (singular / (singular**2 + 1))) @ left.T
            maps[name] = ridge, design[~train]
        folds.append((train, maps))
    return folds


def evaluate(targets, folds, tables):
    losses, sizes = defaultdict(list), defaultdict(list)
    for train, maps in folds:
        mean = targets[train].mean()
        actual = targets[~train]
        losses["base_rate"].append(np.mean((actual - mean) ** 2))
        for name, (ridge, held_out) in maps.items():
            coefficients = ridge @ (targets[train] - mean)
            probabilities = np.clip(mean + held_out @ coefficients, 0, 1)
            losses[name].append(np.mean((actual - probabilities) ** 2))
            sizes[name].append(0.5 * np.log2(1 + coefficients @ coefficients))
        for name, cells in tables.items():
            count = np.bincount(cells[train], minlength=12)
            positives = np.bincount(cells[train], weights=targets[train], minlength=12)
            rates = (positives + 1) / (count + 2)
            losses[name].append(np.mean((actual - rates[cells[~train]]) ** 2))
    return (
        {k: float(np.mean(v)) for k, v in losses.items()},
        {k: float(np.median(v)) for k, v in sizes.items()},
    )


def probe(cases, shifts=False):
    features = np.array(
        [
            [c["local"], c["wire"], c["expected"] == 0, c["expected"] == 1]
            for c in cases
        ],
        dtype=int,
    )
    lineages = np.array([c["lineage"] for c in cases])
    targets = np.array([c["agree"] for c in cases], dtype=float)
    table = 2 * features[:, 0] + features[:, 1]
    tables = {
        "lookup": table,
        "lookup_with_expectation": 3 * table + features[:, 2] + 2 * features[:, 3],
    }
    folds = fit_folds(features, lineages)
    loss, sizes = evaluate(targets, folds, tables)
    result = dict(
        sends=len(cases),
        agreements=int(targets.sum()),
        rooms=len({c["world"] for c in cases}),
        lineages=len(folds),
        sends_with_expectation=sum(c["expected"] is not None for c in cases),
        lineages_with_expectation=len(
            {c["lineage"] for c in cases if c["expected"] is not None}
        ),
        arms=dict(Counter(c["arm"] for c in cases)),
        brier=loss,
        training_score_bits=sizes,
    )
    if shifts:
        directions = defaultdict(list)
        for i, case in enumerate(cases):
            directions[case["world"], case["role"]].append(i)
        # Fix the group order as well as the random seed. Each group is in reply order.
        groups = sorted(directions.values(), key=lambda g: (cases[g[0]]["world"], g[0]))
        rng = np.random.default_rng(54)
        scores, gains = [], []
        for _ in range(199):
            rotated = targets.copy()
            for group in groups:
                if len(group) > 1:
                    rotated[group] = np.roll(
                        targets[group], rng.integers(1, len(group))
                    )
            loss, size = evaluate(rotated, folds, tables={})
            gains.append(loss["local_and_letter"] - loss["with_expectation"])
            scores.append(size["with_expectation"])
        result["shifted_2.5_97.5_percentiles"] = {
            "augmented_training_bits": np.quantile(scores, [0.025, 0.975]).tolist(),
            "held_out_brier_gain": np.quantile(gains, [0.025, 0.975]).tolist(),
        }
    return result


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument(
        "--probe-only", action="store_true", help="Use just the E19 audit tables."
    )
    args = parser.parse_args()
    manifest = checked(
        (AUDIT / "sha256sums.txt").read_bytes(), MANIFEST, "audit manifest"
    )
    hashes = {
        name: sha
        for sha, name in (line.split() for line in manifest.decode().splitlines())
    }

    def read(name):
        return checked((AUDIT / name).read_bytes(), hashes[name], name)

    cells = list(tsv(gzip.decompress(read("receive-cells.tsv.gz"))))
    ledger = {r["id"]: r for r in tsv(gzip.decompress(read("decisions.tsv.gz")))}
    replies = json.loads(read("choice-sensitivity.json"))["rows"]
    worlds = {r["world"]: r for r in tsv(read("worlds.tsv"))}
    cases = reply_cases(ledger, cells, replies, worlds)
    result = {
        "linked_replies": len(replies),
        "first_replies": probe(cases, shifts=True),
        "live_channel_only": probe([c for c in cases if c["arm"] == "live"]),
    }
    if not args.probe_only:
        result["receipt_level"] = compare_at_receipt(cells)
    print(json.dumps(result, indent=2))


if __name__ == "__main__":
    main()
