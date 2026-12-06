# SPDX-License-Identifier: MPL-2.0
"""Authenticate the parent links, sources and per-material tables underlying the 4.4 readout."""

from collections import defaultdict
import json
from pathlib import Path
import sys

WORKFLOW = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(WORKFLOW))
from sources import RUN, digest, guard, read_table


def verify():
    guard(for_write=False)
    read = lambda p: json.loads(p.read_bytes())
    index = read(RUN / "run-index.json")
    for name, obj in index["results"].items():
        path = RUN / name
        if not path.resolve().is_relative_to(RUN) or path.resolve() != path:
            raise ValueError(f"Run member escapes the selected root: {path}")
        if path.stat().st_size != obj["bytes"] or digest(path) != obj["sha256"]:
            raise ValueError(f"Invalid run member {name}")
    retained = []
    for lock in sorted((RUN / "sources").glob("*-lock.json")):
        directory = lock.name.removesuffix("-lock.json")
        for filename, obj in read(lock).items():
            if filename == "inventory_sha256":
                if digest(RUN / "sources/cerqueira/files.json") != obj:
                    raise ValueError("Changed publisher inventory")
                continue
            path = RUN / "sources" / directory / filename
            if path.stat().st_size != obj["bytes"] or digest(path) != obj["sha256"]:
                raise ValueError(f"Input changed at {path}")
            retained.append(str(path.relative_to(RUN)))
    across = defaultdict(set)
    for row in read_table(RUN / "census/cerqueira-qa.csv"):
        for key in ("chemistry", "prototype", "group"):
            if key == "prototype" and row[key] == "unknown":
                continue
            across[key, row[key]].add(row["split"])
    if any(len(v) > 1 for v in across.values()):
        raise ValueError(
            "A shared chemistry, phase prototype or campaign crossed split boundaries"
        )
    materials = read_table(RUN / "field/paired-phases.csv")
    affected = [
        r["phase"] for r in materials if r["extended_recursive"] != r["masked_repair"]
    ]
    if affected != ["agm001258976"] or len(materials) != 39:
        raise ValueError("Held repair dependency differs")
    actual = read_table(RUN / "bercx/decisions.csv")
    if len(actual) != 242 or any(
        (r["reference"] == "True") != (r["aniso_assigned"] == "True") for r in actual
    ):
        raise ValueError(
            "Reconstructed eligible Bercx dispatch differs from the archived job graph"
        )
    links = []
    for prefix, supplier, parent in [
        ("Bercx", "bercx-supplier", "bercx-parent"),
        ("Cerqueira", "cerqueira-suppliers", "cerqueira-parent"),
        ("Cerqueira repair", "repair-supplier", "repair-parent"),
    ]:
        root = RUN / "native" / index["source_revision"][:12]
        cold, received = [read(root / n / "cold-read.json") for n in (supplier, parent)]
        if any(
            r["terminal"] != "AUTHENTICATED" or len(r["receipts"]) != 3
            for r in (cold, received)
        ):
            raise ValueError("Incomplete native primary receipt chain")
        for panel in ("forward", "observe"):
            sources = read(root / parent / "inputs" / (panel + ".json"))["value"][
                "sources"
            ]
            if [cold["run_id"], cold["result_sha256"]] not in sources:
                raise ValueError(
                    "Consumer input did not bind the authenticated supplier"
                )
        links.append(
            dict(receiver=prefix, supplier=cold["run_id"], parent=received["run_id"])
        )
    historical = RUN / "historical/candidate-export"
    exported = read(historical / "index.json")
    if exported["primary_index"] != digest(RUN / "run-index.json") or any(
        digest(historical / k) != v for k, v in exported["sha256"].items()
    ):
        raise ValueError("Historical evaluator export has inconsistent custody")
    return dict(
        indexed_run_records=len(index["results"]),
        retained_source_objects=retained,
        native_links=links,
        historic_exported_positions=exported["assigned"],
        historic_exported_queries=exported["paid_observations"],
        base_and_repair_campaigns=18,
        held_phase_decisions=len(materials),
        phases_dependent_on_repair=affected,
        actual_Bercx_dispatch_concordance=242,
    )


if __name__ == "__main__":
    print(json.dumps(verify(), indent=2))
