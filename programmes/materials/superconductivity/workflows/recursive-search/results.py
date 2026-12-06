# SPDX-License-Identifier: MPL-2.0
"""Export paired world/budget results, support tables and a path-and-hash run index."""

from collections import Counter
import json
from pathlib import Path
import subprocess

import numpy as np

from sources import (
    AUDIT,
    FROZEN,
    PROJECT,
    revision,
    PROFILE,
    RUN,
    SCREEN,
    historical_source,
    digest,
    guard,
    read_table,
    record,
    save,
    table,
)
from study import contrast


def historical():
    from historical import POLICIES

    root = RUN / "historical"
    worlds = read_table(root / "worlds.csv")
    lookup = {r["world"]: r["family"] for r in worlds}
    out = []
    actual_cpu = 0.0
    for p in sorted((root / "plays").glob("*/*/evaluation.json")):
        world, arm = p.parts[-3:-1]
        e = json.loads(p.read_bytes())["value"]["result"]["value"]
        hit = e["discovered_candidate_id"] is not None
        queries = int(e["total_cost"]["decimal"])
        timing = json.loads((p.parent / "timing.json").read_bytes())
        actual_cpu += timing["cpu_s"]
        out.append(
            dict(
                family=lookup[world],
                world=world,
                arm=arm,
                hit=hit,
                queries=(queries if hit else 100),
                labels=queries,
                children=0,
                explicit_false_promotions=e["false_promotion_count"],
            )
        )
    for r in read_table(root / "paid-families.csv"):
        out.append(
            dict(
                family=lookup[r["world"]],
                world=r["world"],
                arm=r["arm"],
                hit=r["discovered"] == "True",
                queries=int(r["restricted_queries"]),
                labels=int(r["labels"]),
                children=int(r["children"]),
                explicit_false_promotions=None,
            )
        )
    for r in out:
        for b in range(10, 101, 10):
            r["found_by_" + str(b)] = int(r["hit"] and r["queries"] <= b)
    table(
        root / "families-by-budget.csv",
        sorted(out, key=lambda r: (r["family"], r["arm"])),
    )

    def data(arm):
        return [r for r in sorted(out, key=lambda r: r["family"]) if r["arm"] == arm]

    summary = {}
    for arm in (*POLICIES, "composition-only", "one-lookup", "recursive"):
        items = data(arm)
        summary[arm] = dict(
            hits=sum(r["hit"] for r in items),
            mean_queries=float(np.mean([r["queries"] for r in items])),
            labels=sum(r["labels"] for r in items),
            child_queries=sum(r["children"] for r in items),
            hit_by_budget=[
                sum(r["found_by_" + str(b)] for r in items) for b in range(10, 101, 10)
            ],
        )
    h = lambda a: np.asarray([r["queries"] for r in data(a)])
    costs = {
        k: contrast(h(k) - h("recursive"))
        for k in ("one-lookup", "composition-only", "maximin", "local_law_boundary")
    }
    support = read_table(RUN / "census/historical-world-support.csv")
    unique = read_table(RUN / "census/historical-structures.csv")
    assigned = read_table(RUN / "census/historical-assignments.csv")
    expect = {
        "botorch_discrete_ucb": (2, 94.5),
        "local_law_boundary": (6, 81.5),
        "greedy_scalar_ensemble": (0, 100),
        "maximin": (13, 62),
        "stratified_random": (8, 74),
    }
    if any(
        (summary[k]["hits"], summary[k]["mean_queries"]) != v for k, v in expect.items()
    ):
        raise ValueError("Historical aggregate failed original parity")
    if (
        digest(root / "phase-adjudication.json")
        != "81befbf365ccdb32e8120a13862fa6a8130c957e30ff53d9f10bc4c90d796e02"
    ):
        raise ValueError("Original v14 adjudication did not reproduce")
    record(
        root / "comparison.json",
        dict(
            arms=summary,
            contrasts=costs,
            original_workers_cpu_s=actual_cpu,
            distinct=len(unique),
            assigned=len(assigned),
            has_label=sum(r["numeric_label_available"] == "True" for r in assigned),
            byworld_totals={
                k: sum(int(r[k]) for r in support) for k in support[0] if k != "world"
            },
            distinct_support={
                k: sum(r[k] == "True" for r in unique)
                for k in ("supercon_derived_MP", "supercon_derived_ICSD")
            },
            distinct_structural=sum(int(r["record_count"]) > 0 for r in unique),
        ),
    )


def bercx():
    root = RUN / "bercx"
    rows = read_table(root / "decisions.csv")
    actual = read_table(AUDIT / "temperature-endpoints.csv")
    queries = read_table(root / "queries.csv")
    sources = read_table(SCREEN / "bercx-source-roster.csv")
    by = {x["workchain_uuid"]: x for x in actual}
    table5 = {}
    for name, subset in [
        ("all", rows),
        (
            "cheap_rejects",
            [r for r in rows if r["chosen_AD_K"] and float(r["chosen_AD_K"]) <= 5],
        ),
        ("isotropic_no", [r for r in rows if r["reference"] == "False"]),
        ("isotropic_yes", [r for r in rows if r["reference"] == "True"]),
        (
            "original_scalar_no",
            [
                r
                for r in rows
                if by[r["workchain"]]["native_scalar_K"]
                and float(by[r["workchain"]]["native_scalar_K"]) <= 5
            ],
        ),
    ]:
        table5[name] = dict(
            assigned=len(subset),
            yes=sum(r["reference"] == "True" for r in subset),
            no=sum(r["reference"] == "False" for r in subset),
            missing=sum(not r["reference"] for r in subset),
            downstream_assigned=sum(r["aniso_assigned"] == "True" for r in subset),
            downstream_completed=sum(r["aniso_completed"] == "True" for r in subset),
            numeric_anisotropic=sum(bool(r["verified_aniso_K"]) for r in subset),
            anisotropic_positive=sum(r["downstream_hit"] == "True" for r in subset),
        )
    stages = {}
    for k in (
        "QE_assigned",
        "QE_over_1K",
        "EPW_assigned",
        "nonmag_after_test",
        "stable_workchain",
        "chosen_wannier",
    ):
        selected = [r for r in sources if r[k] == "True"]
        stages[k] = dict(
            in_stage=len(selected),
            outside=len(sources) - len(selected),
            outside_with_iso_job=sum(
                int(r["recorded_isotropic_workchains"]) > 0
                for r in sources
                if r[k] != "True"
            ),
            outside_with_completed_aniso=sum(
                r["completed_aniso_calcjob"] == "True"
                for r in sources
                if r[k] != "True"
            ),
        )
    allarms = read_table(root / "dispatch-decisions.csv")
    budget = []
    groups = sorted({r["group"] for r in allarms})
    for arm in sorted({r["policy"] for r in allarms}):
        for group in groups:
            for obj in ("gate", "downstream"):
                items = [
                    r
                    for r in allarms
                    if r["policy"] == arm
                    and r["objective"] == obj
                    and r["group"] == group
                ]
                budget.append(
                    dict(
                        group=group,
                        arm=arm,
                        objective=obj,
                        assigned=len(items),
                        issued=sum(bool(r["decision"]) for r in items),
                        verified_yes=sum(
                            r["decision"] == r["isotropic_reference"] == "True"
                            for r in items
                        ),
                        verified_no=sum(
                            r["decision"] == r["isotropic_reference"] == "False"
                            for r in items
                        ),
                        wrong_yes=sum(
                            r["decision"] == "True"
                            and r["isotropic_reference"] == "False"
                            for r in items
                        ),
                        wrong_no=sum(
                            r["decision"] == "False"
                            and r["isotropic_reference"] == "True"
                            for r in items
                        ),
                        abstained=sum(not r["decision"] for r in items),
                        missing_gate=sum(not r["isotropic_reference"] for r in items),
                        nominations=sum(r["nominated"] == "True" for r in items),
                        verified_hits=sum(r["verified_hit"] == "True" for r in items),
                        unverified_nominations=sum(
                            r["unverified_nomination"] == "True" for r in items
                        ),
                        aux=sum(int(r["auxiliary"]) for r in items),
                        terminal=sum(int(r["terminal"]) for r in items),
                    )
                )
    table(root / "dispatch-campaigns.csv", budget)
    detail = []
    for a in ("gate-only", "recursive", "ordinary", "field-full", "masked"):
        for gate in ("5", "10"):
            subset = [r for r in queries if r["policy"] == a and r["gate"] == gate]
            detail.append(
                dict(
                    policy=a,
                    gate_K=gate,
                    yes=sum(r["after"] == "True" for r in subset),
                    no=sum(r["after"] == "False" for r in subset),
                    wrong=sum(
                        bool(r["after"]) and r["after"] != r["reference"]
                        for r in subset
                    ),
                    abstain=sum(not r["after"] for r in subset),
                    requests=sum(int(r["requests"]) for r in subset),
                    coordinates=sum(int(r["consulted_eigenvalues"]) for r in subset),
                    arrays=sum(int(r["arrays"]) for r in subset),
                )
            )
    table(root / "rehearsal.csv", detail)
    contrast_rows = {}
    for arm in ("one-level", "field-augmented", "published", "field-full"):
        for obj, key in (("downstream", "verified_hits"), ("gate", "issued")):

            def paired(a):
                return np.asarray(
                    [
                        r[key]
                        if obj == "downstream"
                        else r["verified_yes"] + r["verified_no"]
                        for r in budget
                        if r["arm"] == a and r["objective"] == obj
                    ]
                )

            contrast_rows[arm + "/" + obj] = contrast(paired("recursive") - paired(arm))
    record(
        root / "comparison.json",
        dict(
            rejects=table5,
            original_stages=stages,
            contrasts=contrast_rows,
            fallback_no=[
                r["workchain"]
                for r in queries
                if r["gate"] == "5"
                and r["policy"] == "recursive"
                and r["parent_changed_by_fallback"] == "True"
            ],
            missing=[r["workchain"] for r in rows if not r["reference"]],
        ),
    )


def field_tables():
    from study import bound
    from scipy.stats import beta

    census = read_table(RUN / "census/cerqueira-qa.csv")
    conditions = {
        r["id"]: r for r in read_table(RUN / "census/receiver-availability.csv")
    }
    original = read_table(RUN / "field/evaluation-decisions.csv")
    repair = read_table(RUN / "phase-repair/decisions.csv")

    def collect(items, arm_key):
        return {(r["id"], r[arm_key]): r for r in items}

    old, new = collect(original, "policy"), collect(repair, "arm")
    rows = []
    prices = []
    groups = []
    for r in census:
        if r["split"] != "evaluation":
            continue
        u = r["id"]
        evidence = conditions[u]
        result = new[u, "recursive"]
        base = old[u, "recursive"]
        item = dict(
            id=u,
            phase=r["phase"],
            formula=r["formula"],
            group=r["group"],
            batch=r["batch"],
            initial="unresolved",
            phase_check=evidence["matched_phase"],
            stability=evidence["stability"],
            numeric_available=evidence["numeric_field_present"],
            original_reference=base["reference"],
            original_recursive=base["after"],
            original_reason=base["reason"],
            original_geometry_or_phonon_mask=old[u, "masked"]["after"],
            original_one_level=old[u, "one-level"]["after"],
            original_field=old[u, "field"]["after"],
            original_MF_ENS=old[u, "mf-ens"]["after"],
            original_aux=base["auxiliary_reads"],
            original_terminal=base["terminal_reads"],
            repair_requested=result["requested"],
            witness=result["witness"],
            extended_reference=result["reference"],
            extended_recursive=result["after"],
            extended_one_level=new[u, "one-level"]["after"],
            extended_field=new[u, "field-repair"]["after"],
            extended_lookahead=new[u, "lookahead"]["after"],
            masked_repair=new[u, "repair-masked"]["after"],
            identical_script=new[u, "script"]["after"],
            temperature_bought_K=result["fine_K"],
            extended_aux=result["aux"],
            extended_terminal=result["terminal"],
            downstream_reference="",
            downstream_verified_hits=0,
        )
        rows.append(item)
    table(RUN / "field/paired-phases.csv", rows)
    for phase, directory, filename, policy in (
        ("base", "field", "evaluation-campaigns.csv", "policy"),
        ("extended", "phase-repair", "campaigns.csv", "arm"),
    ):
        campaigns = read_table(RUN / directory / filename)
        for arm in sorted({v[policy] for v in campaigns}):
            units = [v for v in campaigns if v[policy] == arm]

            def amount(key):
                return sum(int(v[key]) for v in units)

            n = sum(int(v["issued"]) > 0 for v in units)
            e = sum(int(v["false_admit"]) + int(v["wrong_no"]) > 0 for v in units)
            a, t = amount("aux"), amount("terminal")
            missing = amount("issued_unknown" if phase == "base" else "unverified")
            risk = bound(
                amount("issued"), missing, amount("false_admit") + amount("wrong_no")
            )
            prices.append(
                dict(
                    panel=phase,
                    arm=arm,
                    assigned=amount("assigned"),
                    correct=amount("correct"),
                    aux=a,
                    terminal=t,
                    terminal_price_1=a + t,
                    terminal_price_5=a + 5 * t,
                    terminal_price_10=a + 10 * t,
                    answer_bearing_groups=n,
                    exact_campaign_error_upper=float(beta.ppf(0.95, 1 + e, n - e))
                    if n > e
                    else 1.0,
                    issued=amount("issued"),
                    verification=risk["verification"],
                    error_if_unknown_correct=risk["extreme_error"][0],
                    error_if_unknown_wrong=risk["extreme_error"][1],
                )
            )
        best = "mf-ens" if phase == "base" else "lookahead"
        for g in sorted({r["group"] for r in campaigns}):
            units = {r[policy]: r for r in campaigns if r["group"] == g}
            count = lambda n: int(units[n]["correct"])
            groups.append(
                dict(
                    panel=phase,
                    group=g,
                    assigned=units["recursive"]["assigned"],
                    recursive=count("recursive"),
                    one_level=count("one-level"),
                    challenger=best,
                    full_access=count(best),
                    recursive_minus_one_level=count("recursive") - count("one-level"),
                    recursive_minus_challenger=count("recursive") - count(best),
                )
            )
    table(RUN / "field/cost-sensitivity.csv", prices)
    table(RUN / "field/paired-groups.csv", groups)
    split_rows = []
    for split in ("development", "calibration", "evaluation"):
        base_name = split + "-decisions.csv"
        repair_name = "decisions.csv" if split == "evaluation" else base_name
        base = [
            r
            for r in read_table(RUN / "field" / base_name)
            if r["policy"] == "recursive"
        ]
        extended = [
            r
            for r in read_table(RUN / "phase-repair" / repair_name)
            if r["arm"] == "recursive"
        ]
        for name, panel in [("base", base), ("extended", extended)]:
            totals = Counter(r["reference"] for r in panel)
            split_rows.append(
                dict(
                    split=split,
                    panel=name,
                    assigned=len(panel),
                    groups=len({r["group"] for r in panel}),
                    reference_yes=totals["True"],
                    reference_no=totals["False"],
                    unqualified_or_missing=totals[""],
                )
            )
    table(RUN / "census/assignments-by-split.csv", split_rows)


def index():
    hist = RUN / "historical"
    required = [
        hist / "reconstruction.json",
        hist / "comparison.json",
        hist / "families-by-budget.csv",
        hist / "phase-adjudication.json",
        hist / "phase-closeout.json",
        hist / "paid-queries.csv",
        RUN / "bercx/decisions.csv",
        RUN / "bercx/jarvis-decisions.csv",
        RUN / "bercx/dispatch-commitments.csv",
        RUN / "bercx/dispatch-decisions.csv",
        RUN / "bercx/dispatch-campaigns.csv",
        RUN / "bercx/queries.csv",
        RUN / "bercx/rehearsal.csv",
        RUN / "bercx/comparison.json",
        RUN / "bercx/jarvis-summary.json",
    ]
    for directory in ("census", "field", "phase-repair"):
        required.extend(p for p in sorted((RUN / directory).iterdir()) if p.is_file())
    required.extend(sorted((hist / "worlds").glob("*/*")))
    required.extend(sorted((hist / "plays").glob("*/*/*")))
    required.extend(sorted((hist / "ambiguity").glob("*")))
    required.extend(
        [
            hist / "worlds.csv",
            hist / "paid-families.csv",
            RUN / "sources/frozen-icf-src.zip",
        ]
    )
    for folder in ("field", "phase-repair"):
        required.extend(sorted((RUN / folder / "implementation").glob("*")))
    for file in (
        "cold-read.json",
        "timing.json",
        "inputs/forward.json",
        "inputs/observe.json",
    ):
        required.extend(sorted((RUN / "native" / revision()[:12]).glob("*/" + file)))
    for name in ["reproduce.sh", "results.py"]:
        target = RUN / "reproduction" / name
        save(target, (Path(__file__).resolve().parent / name).read_bytes())
        required.append(target)
    required.extend(sorted((RUN / "sources").glob("*-lock.json")))
    required.extend([RUN / "field/report.json", RUN / "phase-repair/report.json"])
    record(
        RUN / "run-index.json",
        dict(
            operator_profile=dict(path=str(PROFILE), sha256=digest(PROFILE)),
            source_revision=subprocess.check_output(
                ["git", "-C", str(PROJECT), "rev-parse", "HEAD"], text=True
            ).strip(),
            sibling_revision=subprocess.check_output(
                ["git", "-C", str(historical_source()), "rev-parse", "HEAD"], text=True
            ).strip(),
            historical_revision=FROZEN,
            worker_import="isolated, exact RC3 checkout on EL",
            protocol_sha256=digest(RUN / "field/freeze.json"),
            results={
                str(p.relative_to(RUN)): {
                    "bytes": p.stat().st_size,
                    "sha256": digest(p),
                }
                for p in required
            },
            archive_replay=True,
            prospective_solver_jobs=0,
            prospective_physical_returns=0,
        ),
    )


if __name__ == "__main__":
    guard()
    historical()
    bercx()
    field_tables()
    index()
