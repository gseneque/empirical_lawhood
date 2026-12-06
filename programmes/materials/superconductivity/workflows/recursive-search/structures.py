# SPDX-License-Identifier: MPL-2.0
"""Paid composition-to-crystal queries against the independent 2021 JARVIS inventory."""

import argparse
from collections import Counter, defaultdict
import csv
import hashlib
import re

import numpy as np
from census import formula_key
from sources import RUN, SOURCE, guard, read_table, table


def roster():
    import pyarrow.ipc as ipc

    worlds = {}
    for r in read_table(RUN / "historical/worlds.csv"):
        folder = RUN / "historical/worlds" / r["world"]
        data = ipc.open_file(folder / "selector.arrow").read_all()
        worlds[r["world"]] = (
            data.filter(data["eligible_for_query"]).column("candidate_id").to_pylist()
        )
    return worlds


def material_names():
    source = RUN / "sources/nims/220808_MDR_OAndM.txt"
    result = defaultdict(set)
    with source.open(encoding="cp932", newline="") as stream:
        reader = csv.reader(stream, delimiter="\t")
        next(reader)
        next(reader)
        column = next(reader).index("element")
        for r in reader:
            name = r[column]
            norm = re.sub(r"[^A-Za-z0-9.+-]", "", name).casefold()
            candidate = (
                "material." + hashlib.sha256(norm.encode("ascii")).hexdigest()[:24]
            )
            result[candidate].add(name.strip())
    return result


def exact_key(names):
    try:
        forms = {formula_key(n.replace(" ", "")) for n in names}
    except ValueError:
        return None
    return next(iter(forms)) if len(forms) == 1 else None


def inventory():
    import gemmi
    import spglib
    from superconductivity_archive.screening import json_records
    from superconductivity_archive.identity import read_release

    names = material_names()
    worlds = roster()
    keys = {i: exact_key(names[i]) for ids in worlds.values() for i in ids}
    # Only native specimens with a specified stoichiometric ratio can join.
    wanted = set(keys.values()) - {None}
    raw = SOURCE / "jarvis-2021.zip"
    crystals = defaultdict(dict)
    for r in json_records(raw):
        k = formula_key(r["formula"])
        if k not in wanted:
            continue
        a = r["atoms"]
        elements = a["elements"]
        c = Counter(elements)
        if formula_key("".join(e + str(n) for e, n in c.items())) != k:
            continue
        lattice = np.array(a["lattice_mat"])
        coords = np.array(a["coords"])
        if a["cartesian"]:
            coords = coords @ np.linalg.inv(lattice)
        dataset = spglib.get_symmetry_dataset(
            (lattice, coords, [gemmi.Element(e).atomic_number for e in elements]),
            symprec=0.01,
        )
        group = int(dataset.number) if dataset is not None else 0
        crystals[k].setdefault(r["jid"], set()).add(group)
    mp, icsd, _ = read_release(SOURCE)
    overlap = [
        {k for r in source if (k := exact_key([r["formula_sc"]]))}
        for source in (mp, icsd)
    ]
    entries = {}
    for i, k in sorted(keys.items()):
        candidates = crystals.get(k, {})
        groups = sorted({g for v in candidates.values() for g in v})
        entries[i] = dict(
            id=i,
            formula="|".join(sorted(names[i])),
            stoichiometry=k or "",
            record_count=len(candidates),
            structures="|".join(sorted(candidates)),
            groups="|".join(map(str, groups)),
            supercon_derived_MP=k in overlap[0],
            supercon_derived_ICSD=k in overlap[1],
        )
    table(RUN / "census/historical-structures.csv", entries.values())
    byworld = []
    for w, ids in worlds.items():
        rows = [entries[i] for i in ids]
        byworld.append(
            dict(
                world=w,
                assigned=len(ids),
                exact_compositions=sum(bool(r["stoichiometry"]) for r in rows),
                with_structure=sum(r["record_count"] > 0 for r in rows),
                multiple_structures=sum(r["record_count"] > 1 for r in rows),
                overlap_MP=sum(r["supercon_derived_MP"] for r in rows),
                overlap_ICSD=sum(r["supercon_derived_ICSD"] for r in rows),
            )
        )
    table(RUN / "census/historical-world-support.csv", byworld)
    print(
        "unique candidates",
        len(entries),
        "with independent structures",
        sum(r["record_count"] > 0 for r in entries.values()),
    )


def receiver(stock, targets):
    def batch_response(batch):
        values = []
        for uid, action in batch:
            if action == "label":
                value = "label"
            elif action == "records":
                value = int(stock[uid]["record_count"])
            elif action == "symmetry":
                groups = stock[uid]["groups"].split("|")
                value = len(groups) == 1 and groups[0] not in ("", "0")
            else:
                raise ValueError("Unknown structural request")
            values.append(value)
        return values, any(uid in targets for uid, action in batch if action == "label")

    return batch_response


def paid(world, name, history, receive):
    # Proposal order is composition-only farthest-first. Outcomes never determine the proposal bank.
    labels = set()
    checked = {}
    symmetry = {}
    ledger = []
    done = set()
    for turn in range(10):
        if name == "composition-only":
            batch = [(i, "label") for i in history if i not in labels][:10]
        else:
            ready = [
                i
                for i in history
                if i in checked
                and i not in labels
                and (checked[i] == 1 or (i in symmetry and symmetry[i]))
            ]
            ambiguous = [
                i
                for i in history
                if checked.get(i, 0) > 1 and i not in symmetry and i not in labels
            ]
            # Use the returned narrowing only at the following batch boundary.
            batch = [(i, "label") for i in ready[:5]]
            if name == "recursive" and len(batch) < 5:
                batch.extend((i, "symmetry") for i in ambiguous[: 5 - len(batch)])
            fresh = [i for i in history if i not in done]
            for i in fresh:
                if len(batch) >= 5:
                    break
                batch.append((i, "label"))
            taken = {i for i, _ in batch}
            batch.extend((i, "records") for i in fresh if i not in taken)
            batch = batch[:10]
        if len(batch) != 10 or len(set(i for i, _ in batch)) != 10:
            raise ValueError("Incomplete simultaneous query batch")
        responses, hit = receive(tuple(batch))
        for (i, action), returned in zip(batch, responses, strict=True):
            done.add(i)
            if action == "label":
                labels.add(i)
            elif action == "records":
                checked[i] = returned
            else:
                symmetry[i] = returned
            ledger.append(
                dict(
                    world=world,
                    arm=name,
                    round=turn + 1,
                    candidate=i,
                    action=action,
                    result=returned,
                    cost=1,
                )
            )
        if hit:
            break
    return ledger, dict(
        world=world,
        arm=name,
        discovered=hit,
        restricted_queries=len(ledger),
        labels=len(labels),
        children=len(ledger) - len(labels),
    )


def replay():
    import pyarrow.ipc as ipc

    stock = {r["id"]: r for r in read_table(RUN / "census/historical-structures.csv")}
    rows = []
    totals = []
    assigned = []
    for w, ids in roster().items():
        folder = RUN / "historical/worlds" / w
        policy = ipc.open_file(folder / "selector.arrow").read_all()
        xs = (
            policy.filter(policy["eligible_for_query"])
            .column("features_le_f32")
            .to_pylist()
        )
        matrix = np.asarray(
            [np.frombuffer(x, dtype="<f4") for x in xs], dtype=np.float64
        )
        dist = np.square(matrix - matrix.mean(axis=0)).sum(axis=1)
        order = []
        # A feature-only order of 100 candidates suffices for ten batches.
        for _ in range(100):
            i = int(np.argmax(dist))
            order.append(ids[i])
            dist = np.minimum(dist, np.square(matrix - matrix[i]).sum(axis=1))
            dist[i] = -1
        truth = (
            ipc.open_file(folder / "evaluator.arrow")
            .read_all()
            .select(["candidate_id", "label_state"])
        )
        for row in truth.to_pylist():
            uid = row["candidate_id"]
            assigned.append(
                dict(
                    world=w,
                    id=uid,
                    formula=stock[uid]["formula"],
                    initial="236 composition features; other-family labels",
                    initial_target="unresolved",
                    legal="terminal label; structural records; symmetry if ambiguous",
                    cost_per_query=1,
                    structure_count=stock[uid]["record_count"],
                    numeric_label_available=row["label_state"] != "UNLABELLED",
                    shared_3DSC_MP=stock[uid]["supercon_derived_MP"],
                    shared_3DSC_ICSD=stock[uid]["supercon_derived_ICSD"],
                    terminal_clock="next ten-query batch boundary",
                )
            )
        from icf_yolo.adapters.reference_worlds.material_family_discovery.codecs import (
            decode_world_truth,
        )

        targets = decode_world_truth(
            (folder / "evaluator.arrow").read_bytes()
        ).target_candidate_ids
        for arm in ("composition-only", "one-lookup", "recursive"):
            ledger, total = paid(w, arm, order, receiver(stock, targets))
            rows.extend(ledger)
            totals.append(total)
    table(RUN / "census/historical-assignments.csv", assigned)
    table(RUN / "historical/paid-queries.csv", rows)
    table(RUN / "historical/paid-families.csv", totals)


if __name__ == "__main__":
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("stage", choices=["inventory", "replay"])
    guard()
    stage = p.parse_args().stage
    if stage == "inventory":
        inventory()
    else:
        from historical import load_source

        load_source()
        replay()
