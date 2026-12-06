# SPDX-License-Identifier: MPL-2.0
"""Adjudicator-only export of every historical candidate and its paid observations."""

from collections import Counter, defaultdict
from pathlib import Path
import sys

import pyarrow.ipc as ipc

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from sources import RUN, digest, guard, read_table, record, save, table


def export():
    hist = RUN / "historical"
    roster = {r["id"]: r for r in read_table(RUN / "census/historical-structures.csv")}
    worlds = {r["world"]: r["family"] for r in read_table(hist / "worlds.csv")}
    proposals = defaultdict(list)
    for folder, label in [
        ("paid-queries.csv", "farthest"),
        ("ambiguity/queries.csv", "uniform"),
    ]:
        for q in read_table(hist / folder):
            proposals[q["world"]].append(
                dict(
                    arm=label + "/" + q["arm"],
                    candidate=q["candidate"],
                    batch=int(q["round"]),
                    action=q["action"],
                    cost=int(q["cost"]),
                    returned=q["result"],
                )
            )
    decisions, queries = [], []
    for world, family in sorted(worlds.items()):
        scientific = {
            v["candidate_id"]: v
            for v in ipc.open_file(hist / "worlds" / world / "evaluator.arrow")
            .read_all()
            .to_pylist()
        }
        purchases = defaultdict(list)
        for path in sorted((hist / "plays" / world).glob("*/history.arrow")):
            for event in ipc.open_file(path).read_all().to_pylist():
                if event["decision_kind"] != "QUERY":
                    continue
                uid = event["candidate_id"]
                truth = scientific[uid]
                if (event["observation_state"], event["tc_kelvin_decimal"]) != (
                    truth["label_state"],
                    truth["tc_kelvin_decimal"],
                ):
                    raise ValueError(
                        "Serialized v14 purchase disagrees with the original acquisition"
                    )
                proposals[world].append(
                    dict(
                        arm="v14/" + path.parent.name,
                        candidate=uid,
                        batch=1 + event["round_index"],
                        action="label",
                        cost=int(event["query_cost_decimal"]),
                        returned=event["observation_state"],
                    )
                )
        for q in proposals[world]:
            uid = q["candidate"]
            truth = scientific[uid]
            label = q["action"] == "label"
            if label:
                q["returned"] = truth["label_state"]
            purchases[uid].append(q)
            queries.append(
                dict(
                    world=world,
                    held_family=family,
                    **q,
                    kelvin=truth["tc_kelvin_decimal"] if label else None,
                    discovering_label=truth["is_target_family"] if label else None,
                )
            )
        for uid, truth in sorted(scientific.items()):
            acts = purchases[uid]
            label_arms = sorted({q["arm"] for q in acts if q["action"] == "label"})
            priced = Counter()
            for q in acts:
                priced[q["arm"]] += q["cost"]
            decisions.append(
                dict(
                    world=world,
                    held_family=family,
                    id=uid,
                    formula=roster[uid]["formula"],
                    initial="family target unresolved",
                    reference_family=truth["family_label"],
                    label_state=truth["label_state"],
                    source_temperature_K=truth["tc_kelvin_decimal"],
                    target_in_frozen_world=truth["is_target_family"],
                    compatible_structure_count=roster[uid]["record_count"],
                    arms_buying_label="|".join(label_arms),
                    arms_discovering_target="|".join(label_arms)
                    if truth["is_target_family"]
                    else "",
                    purchases_by_arm="|".join(
                        f"{a}={v}" for a, v in sorted(priced.items())
                    ),
                )
            )
    if (
        len(decisions) != 80000
        or sum(r["target_in_frozen_world"] for r in decisions) != 400
    ):
        raise ValueError("Original world assignment changed")
    published = {r["arm"]: r for r in read_table(hist / "families-by-budget.csv")}
    for name in published:
        if name in ("one-lookup", "composition-only", "recursive"):
            continue
        acquired = sum(q["cost"] for q in queries if q["arm"] == "v14/" + name)
        original = sum(
            int(r["labels"])
            for r in read_table(hist / "families-by-budget.csv")
            if r["arm"] == name
        )
        if acquired != original:
            raise ValueError(f"Incomplete original query history for {name}")
    d = hist / "candidate-export"
    table(d / "material-decisions.csv", decisions)
    table(d / "paid-observations.csv", queries)
    save(d / "materials.py", Path(__file__).read_bytes())
    record(
        d / "index.json",
        dict(
            assigned=len(decisions),
            paid_observations=len(queries),
            primary_index=digest(RUN / "run-index.json"),
            status="post-scoring evaluator export",
            sha256={
                name: digest(d / name)
                for name in [
                    "material-decisions.csv",
                    "paid-observations.csv",
                    "materials.py",
                ]
            },
        ),
    )


if __name__ == "__main__":
    guard()
    export()
