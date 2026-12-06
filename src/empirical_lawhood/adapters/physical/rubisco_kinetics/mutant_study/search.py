# SPDX-License-Identifier: MPL-2.0
"""Durable issue-before-reveal search replay and evaluation against the deposited trajectories."""

import time
import numpy as np

from empirical_lawhood.adapters.physical.rubisco_kinetics.mutant_archives import young
from empirical_lawhood.domains.rubisco.mutant_comparisons import search as method
from .workspace import selected_workspace, digest, encode, meter, read, save, sign, verified

THRESHOLD = 1.292875685104589


def measured(callback, *args):
    cpu, wall = time.process_time(), time.monotonic()
    value = callback(*args)
    return value, {
        "cpu_s": time.process_time() - cpu,
        "elapsed_s": time.monotonic() - wall,
    }


def inputs():
    workspace = selected_workspace()
    pools, curves, config, cut, excluded = young(
        (workspace.root / "original/young.zip").read_bytes()
    )
    return pools, curves, config, cut, excluded


def controls():
    workspace = selected_workspace()
    pools, curves, config, cut, excluded = inputs()
    save(
        workspace.root / "reports/young-archived-curves.json",
        {
            "rounds": curves,
            "config": config,
            "threshold": cut,
            "deposited_stop": "last actual round only; no carry-forward",
            "exclusions": excluded,
        },
    )
    result = {}
    for pool, rows in pools.items():
        y = np.array([r["y"] for r in rows], dtype=np.float32)
        n2 = (
            np.array([r["n2"] for r in rows], dtype=np.float32)
            if pool == "HOFF"
            else None
        )
        truth = method.truth_sets(y, n2, THRESHOLD)
        checks = []
        for rep in range(10):
            ix = np.random.default_rng(100000 + rep).choice(
                len(rows), 200, replace=False
            )
            actual = [len(t.intersection(ix)) for t in truth]
            first = [
                r
                for r in curves
                if r["dataset"] == pool
                and int(r["rep"]) == rep
                and int(r["round"]) == 0
            ]
            if len(first) != 5 or any(
                round(float(r[f"recovery_top_{q}pct"]) * len(t)) != h
                for r in first
                for q, t, h in zip((1, 5), truth, actual)
            ):
                raise ValueError("unreproduced round-zero hit count")
            checks.append(
                {"rep": rep, "ids": [rows[i]["id"] for i in ix], "hits": actual}
            )
        result[pool] = {
            "size": len(rows),
            "top1": len(truth[0]),
            "top5": len(truth[1]),
            "starts": checks,
            "feasible": len(rows) if n2 is None else int((n2 >= THRESHOLD).sum()),
        }
    return result


def _issue(path, history, choices, ids, details, chargeds):
    doc = {
        "cutoff_count": len(history),
        "history_sha256": digest(encode(history)),
        "choices": list(map(int, choices)),
        "variant_ids": [ids[i] for i in choices],
        "details": details,
        "stage_cost": chargeds,
    }
    save(path, doc)
    sign(path)
    return doc


def campaign(
    pool,
    rows,
    features,
    route,
    rep,
    archive,
    *,
    interrupt=None,
    issue_root=None,
    final_round=25,
):
    workspace = selected_workspace()
    directory = (issue_root or workspace.root / "issues") / pool / route / f"seed-{rep}"
    ids = [r["id"] for r in rows]
    threshold = THRESHOLD if pool == "HOFF" else None
    y = np.array([r["y"] for r in rows], dtype=np.float32)
    n2 = (
        np.array([r["n2"] for r in rows], dtype=np.float32)
        if threshold is not None
        else None
    )
    values = y[:, None] if n2 is None else np.column_stack((y, n2))
    sites = np.array([r["site"] for r in rows]) if pool == "DMS" else None
    truth = method.truth_sets(y, n2, THRESHOLD)
    history, observations, series = [], [], []
    both = ("residue", "substitution") if route == "residue" else (route,)
    penalties = {}
    round0 = np.random.default_rng(100000 + rep).choice(len(rows), 200, replace=False)
    for turn in range(final_round + 1):
        state = np.asarray(history, dtype=int)
        candidates = np.setdiff1d(np.arange(len(rows)), state, assume_unique=True)
        choices = {}
        for model in both if turn else (route,):
            prefix = f"{turn:02d}" + ("-shadow" if model != route else "")
            path = directory / (prefix + "-issue.json")
            if path.exists():
                issue = verified(path)
                if turn:
                    penalties[model] = (
                        issue["details"]["alpha"],
                        issue["details"]["development_loss"],
                    )
                if issue["history_sha256"] != digest(encode(history)) or issue[
                    "cutoff_count"
                ] != len(history):
                    raise PermissionError("interrupted issue has different ancestry")
            elif turn == 0:
                issue = _issue(
                    path, history, round0, ids, {"initial_seed": 100000 + rep}, {}
                )
            else:
                x = features[model]
                labels = np.asarray(observations)
                if model not in penalties:
                    penalties[model], tune_cost = measured(
                        method.choose_penalty, x, state[:200], labels[:200], rep
                    )
                else:
                    tune_cost = {"cpu_s": 0.0, "elapsed_s": 0.0}
                (mu, sd), fit_cost = measured(
                    method.describe,
                    x,
                    state,
                    labels,
                    candidates,
                    penalties[model][0],
                    rep,
                    turn,
                )
                chosen, use_cost = measured(
                    method.select, candidates, mu, sd, threshold
                )
                issue = _issue(
                    path,
                    history,
                    chosen,
                    ids,
                    {
                        "description": model,
                        "alpha": penalties[model][0],
                        "development_loss": penalties[model][1],
                        "round": turn,
                    },
                    {"tune": tune_cost, "fit": fit_cost, "use": use_cost},
                )
            choices[model] = (prefix, path, issue)
        # All fixed-history alternatives are immutable before either receives its outcomes.
        if (
            interrupt
            and interrupt == (pool, route, rep, turn)
            and not (directory / "interruption.json").exists()
        ):
            save(
                directory / "interruption.json",
                {
                    "after_issue": turn,
                    "reveals_at_interruption": len(history),
                    "issue_sha256": {
                        m: digest(p.read_bytes()) for m, (_, p, _) in choices.items()
                    },
                    "unrevealed": all(
                        not (directory / (prefix + "-reveal.json")).exists()
                        for prefix, _, _ in choices.values()
                    ),
                },
            )
            raise InterruptedError("controlled interruption after durable batch issue")
        diagnostics = {}
        for model, (prefix, path, issue) in choices.items():
            selected = issue["choices"]
            if (
                len(set(selected)) != len(selected)
                or set(selected) & set(history)
                or any(
                    ids[i] != v
                    for i, v in zip(selected, issue["variant_ids"], strict=True)
                )
            ):
                raise ValueError("invalid issued candidate batch")
            reveal = {
                "issue_sha256": digest(path.read_bytes()),
                "indices": selected,
                "labels": values[selected].astype(float).tolist(),
                "quality": [rows[i]["quality"] for i in selected],
            }
            dest = directory / (prefix + "-reveal.json")
            save(dest, reveal)
            diagnostics[model] = {
                "batch_hits_5": len(truth[1].intersection(selected)),
                "batch_indices": selected,
                "feasible": len(selected)
                if n2 is None
                else int((n2[selected] >= THRESHOLD).sum()),
                "cost": issue["stage_cost"],
            }
        selected = choices[route][2]["choices"]
        history.extend(selected)
        observations.extend(
            read(directory / (choices[route][0] + "-reveal.json"))["labels"]
        )
        result = method.recovery(history, values, truth, sites, threshold)
        result.update(round=turn, descriptions=diagnostics, stop_reason=None)
        series.append(result)
        if not len(candidates) or (
            turn and sites is not None and result["dms_pos_coverage"] >= 0.95
        ):
            result["stop_reason"] = (
                "position_coverage" if sites is not None else "exhausted"
            )
            break
    if not series[-1]["stop_reason"]:
        series[-1]["stop_reason"] = "budget"
    return {"dataset": pool, "strategy": route, "rep": rep, "rounds": series}


def run(*, interrupt=None):
    pools, archive, *_ = inputs()
    results = []
    for pool, rows in pools.items():
        candidates = [
            method.Candidate(
                r["id"], r["sequence"], r["positions"], r["site"], r["edit_count"]
            )
            for r in rows
        ]
        features = {}
        for desc in ("residue", "substitution"):
            with meter("search-design-" + pool + "-" + desc):
                features[desc] = method.design(candidates, desc)
        for rep in range(10):
            for route in features:
                result = campaign(
                    pool, rows, features, route, rep, archive, interrupt=interrupt
                )
                results.append(result)
    paired = []
    for r in results:
        pool, rep = r["dataset"], r["rep"]
        top = 432 if pool == "DMS" else 80
        comp = [
            x
            for x in archive
            if x["dataset"] == pool and int(x["rep"]) == rep and x["strategy"] == "ucb"
        ]
        own = r["rounds"]

        def operating(curve):
            match = next((x for x in curve if int(x["n_assayed"]) == 680), None)
            hit = next(
                (x for x in curve if float(x["recovery_top_5pct"]) + 1e-14 >= 0.1), None
            )
            return (
                None
                if match is None
                else round(float(match["recovery_top_5pct"]) * top),
                None if hit is None else int(hit["n_assayed"]),
            )

        loc, t = operating(own)
        ref, tr = operating(comp)
        paired.append(
            {
                "pool": pool,
                "rep": rep,
                "route": r["strategy"],
                "hits": loc,
                "archive_ucb_hits": ref,
                "difference_hits": None if loc is None else loc - ref,
                "first_10pct": t,
                "archive_first_10pct": tr,
            }
        )
    return {
        "campaigns": results,
        "paired": paired,
        "archive_exact_ids_after_initial": False,
        "independent_unit": "a matched campaign seed conditional on one finite library",
        "novelty": "archived stops retained; full PCA space and later choice IDs unavailable",
        "biological_doob_calls": 0,
    }


def recovery_exercise():
    """Replay one original issue at an isolated recovery boundary without charging the scientific campaign."""
    workspace = selected_workspace()
    pools, archive, *_ = inputs()
    rows = pools["DMS"]
    cohort = [
        method.Candidate(
            r["id"], r["sequence"], r["positions"], r["site"], r["edit_count"]
        )
        for r in rows
    ]
    designs = {m: method.design(cohort, m) for m in ("residue", "substitution")}
    rehearsal = workspace.root / "recovery-replay"
    result = campaign(
        "DMS",
        rows,
        designs,
        "residue",
        0,
        archive,
        interrupt=("DMS", "residue", 0, 1),
        issue_root=rehearsal,
        final_round=1,
    )
    for name in ("00", "01", "01-shadow"):
        original = verified(workspace.root / "issues/DMS/residue/seed-0" / (name + "-issue.json"))
        replay = verified(rehearsal / "DMS/residue/seed-0" / (name + "-issue.json"))
        for key in (
            "choices",
            "history_sha256",
            "variant_ids",
            "cutoff_count",
            "details",
        ):
            if original[key] != replay[key]:
                raise ValueError(
                    "recovered replay differs from original biological decision"
                )
    return {
        "campaign": result,
        "new_biological_charges": 0,
        "actual_batch_reveals": 48,
        "distinct_post_initial_issues": 1,
        "fixed_history_alternative": 1,
        "purpose": "Separate source-identical DMS seed-0 interruption exercise",
    }
