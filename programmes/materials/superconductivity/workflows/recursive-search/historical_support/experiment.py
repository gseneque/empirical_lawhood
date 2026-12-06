# SPDX-License-Identifier: MPL-2.0
"""Exercise the paid ambiguity branch on an outcome-independent uniform proposal order."""

import argparse
from collections import Counter
import hashlib
import json
from pathlib import Path
import sys

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from historical import load_source
from sources import RUN, digest, guard, read_table, record, save, table
from structures import paid, receiver, roster

OUT = RUN / "historical/ambiguity"
SALT = "SC44-uniform-crystal-support-20261203"


def order(world, ids):
    return sorted(
        ids, key=lambda u: hashlib.sha256(f"{SALT}/{world}/{u}".encode()).digest()
    )


def bind():
    return dict(
        question="Does the paid symmetry branch get exercised and improve family retrieval on uniform proposals?",
        exposed_families=20,
        arms=["composition-only", "one-lookup", "recursive"],
        population="all 4000 original eligible IDs per world",
        salt=SALT,
        proposal="ascending SHA-256 of salt/world/opaque-id; no structure or label may enter",
        screening="same ten simultaneous requests, cap 100, frozen original paid policy",
        sources={
            f: digest(RUN / f)
            for f in ["census/historical-structures.csv", "historical/worlds.csv"]
        },
        code=digest(Path(__file__)),
        policy=digest(Path(__file__).resolve().parents[1] / "structures.py"),
    )


def execute():
    from icf_yolo.adapters.reference_worlds.material_family_discovery.codecs import (
        decode_world_truth,
    )
    from study import contrast
    import numpy as np

    freeze = json.loads((OUT / "freeze.json").read_bytes())
    if freeze != bind():
        raise ValueError("Frozen support comparison changed")
    crystals = {
        s["id"]: s for s in read_table(RUN / "census/historical-structures.csv")
    }
    policies = freeze["arms"]
    ledgers, totals = [], []
    for world, ids in sorted(roster().items()):
        proposals = order(world, ids)
        path = RUN / "historical/worlds" / world / "evaluator.arrow"
        truth = decode_world_truth(path.read_bytes())
        for arm in policies:
            actions, score = paid(
                world, arm, proposals, receiver(crystals, truth.target_candidate_ids)
            )
            ledgers.extend(actions)
            totals.append(score)
    table(OUT / "queries.csv", ledgers)
    table(OUT / "families.csv", totals)
    arms = {}
    for a in policies:
        subset = [r for r in totals if r["arm"] == a]
        arms[a] = dict(
            hits=sum(s["discovered"] for s in subset),
            mean_queries=np.mean([s["restricted_queries"] for s in subset]),
            actions=dict(Counter(s["action"] for s in ledgers if s["arm"] == a)),
            symmetry_returns=dict(
                Counter(
                    str(s["result"])
                    for s in ledgers
                    if s["arm"] == a and s["action"] == "symmetry"
                )
            ),
        )
    costs = {
        a: np.asarray([r["restricted_queries"] for r in totals if r["arm"] == a])
        for a in policies
    }
    record(
        OUT / "comparison.json",
        dict(
            arms=arms,
            contrasts={
                a: contrast(costs[a] - costs["recursive"]) for a in policies[:-1]
            },
        ),
    )


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("stage", choices=["freeze", "replay"])
    stage = parser.parse_args().stage
    guard()
    if stage == "freeze":
        save(OUT / "experiment.py", Path(__file__).read_bytes())
        record(OUT / "freeze.json", bind())
    else:
        load_source()
        execute()
