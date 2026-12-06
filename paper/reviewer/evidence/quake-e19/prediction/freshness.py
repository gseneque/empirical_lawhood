# SPDX-License-Identifier: MPL-2.0
"""Score E19 receipt-time evidence on whole held-out founder lineages."""

import argparse
from collections import Counter, defaultdict
import hashlib
import json
from pathlib import Path

import numpy as np

from freshness_records import (
    BANK_PROTOCOL,
    HERE,
    HORIZONS,
    PROTOCOL,
    SERIES,
    read_receipts,
)

PRIMARY = HORIZONS.index(320)
WIDTH = 32


def features(rows):
    inputs, age_cells, banks = [], [], []
    for r in rows:
        own, wire, past, state = r["local"], r["wire"], r["history"], r["state"]
        current = [own, int(wire == "x")]
        history = []
        for bit in past["lag_levels"]:
            history.extend([bit == own, bit is not None and bit != own])
        for key in ("observed_change_age_s", "previous_interval_s"):
            value = past[key]
            history.extend(
                [value is not None, min(value, 4.0) / 4 if value is not None else 0]
            )
        age = past["observed_change_age_s"]
        age_cells.append(
            5
            if age is None
            else int(np.searchsorted(HORIZONS[1:], age * 1000, side="right"))
        )
        schema = []
        for byte in (wire, "q" if wire == "x" else "x"):
            counts = state["code"][byte]
            n = sum(counts)
            schema.extend([(counts[own] + 1) / (n + 2), np.log1p(n) / np.log(97)])
        p = state["prior_forecast"]
        schema.extend(
            [
                state["common"] == "match",
                state["common"] == "mismatch",
                p is not None,
                0.5 if p is None else p if own else 1 - p,
            ]
        )
        inputs.append(current + history + schema)
        bank = np.zeros((8, 3))
        for i, (_, age_s, bit) in enumerate(state["bank"]):
            if bit is not None:
                bank[i] = [bit == own, bit != own, min(age_s, 4.0) / 4]
        banks.append(bank.ravel())
    matrix = np.asarray(inputs)
    wire_cell = matrix[:, 0].astype(int) * 2 + matrix[:, 1].astype(int)
    tables = {"lookup": wire_cell, "lookup_age": wire_cell * 6 + np.asarray(age_cells)}
    rng = np.random.default_rng(53)
    weights = rng.standard_normal((matrix.shape[1], WIDTH)) / np.sqrt(matrix.shape[1])
    bias = rng.standard_normal(WIDTH)
    history_end = 2 + len(history)
    views = {
        "current": list(range(2)),
        "history": list(range(history_end)),
        "state": [0, 1, *range(history_end, matrix.shape[1])],
        "combined": list(range(matrix.shape[1])),
    }
    hidden = {}
    bank_weights = np.random.default_rng(56).standard_normal((24, WIDTH)) / np.sqrt(24)
    bank_inputs = np.stack(banks) @ bank_weights
    for name, columns in views.items():
        x = matrix[:, columns] @ weights[columns] + bias
        hidden[name] = np.where(x >= 0, x, np.expm1(np.minimum(0, x)))
        if name in ("current", "state"):
            conditioned = x + bank_inputs
            bank_view = "bank" if name == "current" else "bank_and_state"
            hidden[bank_view] = np.where(
                conditioned >= 0, conditioned, np.expm1(np.minimum(0, conditioned))
            )
    return hidden, tables, np.asarray(age_cells)


def folds_for(hidden, founders):
    folds = []
    for group in np.unique(founders):
        train = founders != group
        models = {}
        for key, values in hidden.items():
            mean, scale = values[train].mean(axis=0), values[train].std(axis=0)
            design = (values - mean) / (
                np.where(scale > 1e-10, scale, 1) * np.sqrt(WIDTH)
            )
            left, singular, right = np.linalg.svd(design[train], full_matrices=False)
            ridge = (right.T * (singular / (singular**2 + 1))) @ left.T
            models[key] = ridge, design[~train]
        folds.append((train, models))
    return folds


def probe_fit(target, train, matrices):
    ridge, held = matrices
    mean = target[train].mean(axis=0)
    w = ridge @ (target[train] - mean)
    probability = np.clip(mean + held @ w, 0, 1)
    singular = np.linalg.svd(w, compute_uv=False)
    return probability, 0.5 * np.log2(1 + singular**2).sum()


def evaluate(target, folds, tables):
    predictions = {
        k: np.empty_like(target)
        for k in ["persistence", "base_rate", *tables.keys(), *folds[0][1].keys()]
    }
    losses, bits = defaultdict(list), defaultdict(list)
    for train, models in folds:
        predictions["persistence"][~train] = 1
        predictions["base_rate"][~train] = target[train].mean(axis=0)
        for key, cells in tables.items():
            n = np.bincount(cells[train], minlength=24)
            hits = np.stack(
                [
                    np.bincount(cells[train], weights=y, minlength=24)
                    for y in target[train].T
                ],
                axis=1,
            )
            rates = (hits + 1) / (n[:, None] + 2)
            predictions[key][~train] = rates[cells[~train]]
        for name, model in models.items():
            predictions[name][~train], size = probe_fit(target, train, model)
            bits[name].append(size)
        for name, pred in predictions.items():
            losses[name].append(np.square(target[~train] - pred[~train]).mean(axis=0))
    return predictions, {k: np.asarray(v) for k, v in losses.items()}, bits


def paired_losses(losses, founders):
    draws = np.random.default_rng(55).integers(0, len(founders), (10000, len(founders)))
    pairs = (
        ("current", "history"),
        ("current", "state"),
        ("history", "combined"),
        ("current", "bank"),
        ("current", "bank_and_state"),
        ("state", "bank_and_state"),
        ("bank", "history"),
        ("lookup", "lookup_age"),
        ("lookup", "combined"),
        ("lookup_age", "combined"),
    )
    result = {}
    for a, b in pairs:
        diff = losses[a] - losses[b]
        lo, hi = np.quantile(diff[draws].mean(axis=1), [0.025, 0.975], axis=0)
        result[f"{a}_to_{b}"] = dict(
            mean=diff.mean(axis=0).tolist(),
            lower=lo.tolist(),
            upper=hi.tolist(),
            positive=(diff > 0).sum(axis=0).tolist(),
        )
    return result


def shifted_control(rows, target, folds):
    groups = defaultdict(list)
    for i, r in enumerate(rows):
        groups[r["world"], r["role"], r["receipt_epoch"], r["transit"]].append(i)
    directions = [
        np.array(sorted(g, key=lambda i: rows[i]["receipt_ns"]))
        for g in groups.values()
        if len(g) > 1
    ]
    rng = np.random.default_rng(54)
    gains, costs = [], []
    for _ in range(199):
        rotated = target.copy()
        for g in directions:
            rotated[g] = target[np.roll(g, rng.integers(1, len(g)))]
        diff, bits = [], []
        for train, models in folds:
            cur, _ = probe_fit(rotated, train, models["current"])
            past, weight = probe_fit(rotated, train, models["history"])
            truth = rotated[~train, PRIMARY]
            diff.append(
                np.mean(
                    (cur[:, PRIMARY] - truth) ** 2 - (past[:, PRIMARY] - truth) ** 2
                )
            )
            bits.append(weight)
        gains.append(float(np.mean(diff)))
        costs.append(float(np.median(bits)))
    return dict(
        rotations=len(gains),
        movable=sum(map(len, directions)),
        movable_in_mixed_target_sequences=sum(
            len(g) for g in directions if np.any(target[g] != target[g[0]])
        ),
        primary_gain_quantiles=np.quantile(gains, [0.025, 0.5, 0.975]).tolist(),
        history_bits_quantiles=np.quantile(costs, [0.025, 0.5, 0.975]).tolist(),
    )


def score_cohort(rows):
    complete = [r for r in rows if r["target"][-1] is not None]
    founders = np.array([r["lineage"] for r in complete])
    names = np.unique(founders)
    target = np.array([r["target"] for r in complete], dtype=float)
    assert np.all(np.diff(target, axis=1) <= 0)
    hidden, tables, age_cells = features(complete)
    folds = folds_for(hidden, founders)
    preds, losses, sizes = evaluate(target, folds, tables)
    result = dict(
        receipts=len(rows),
        complete=len(complete),
        founders=names.tolist(),
        observed=[
            sum(r["target"][i] is not None for r in rows) for i in range(len(HORIZONS))
        ],
        positive=[sum(r["target"][i] == 1 for r in rows) for i in range(len(HORIZONS))],
        brier={k: x.mean(axis=0).tolist() for k, x in losses.items()},
        median_joint_bits={k: float(np.median(x)) for k, x in sizes.items()},
        paired=paired_losses(losses, names),
        shifts=shifted_control(complete, target, folds),
    )
    by_founder = {}
    for j, founder in enumerate(names):
        original = [r for r in rows if r["lineage"] == founder]
        by_founder[founder] = dict(
            receipts=len(original),
            complete=int(np.sum(founders == founder)),
            missing=[
                sum(r["target"][i] is None for r in original)
                for i in range(len(HORIZONS))
            ],
            history_gain_320_ms=float(
                losses["current"][j, PRIMARY] - losses["history"][j, PRIMARY]
            ),
        )
    result["by_founder"] = by_founder
    age_summary = {}
    for cell, key in enumerate(
        ("<160", "160-319", "320-639", "640-1279", ">=1280", "unobserved")
    ):
        mask = age_cells == cell
        age_summary[key] = dict(
            n=int(mask.sum()), positive=target[mask].sum(axis=0).astype(int).tolist()
        )
    result["observed_change_age_ms"] = age_summary
    # These are evaluations of already held-out predictions. They never supply inputs to a fit.
    strata = {}
    for label, mask in {
        "slow": [not r["receipt_quick"] for r in complete],
        "quick": [bool(r["receipt_quick"]) for r in complete],
        "receiver_apparent_match": [r["state"]["common"] == "match" for r in complete],
    }.items():
        mask = np.asarray(mask)
        gs = np.unique(founders[mask])
        ds = (preds["current"][:, PRIMARY] - target[:, PRIMARY]) ** 2 - (
            preds["history"][:, PRIMARY] - target[:, PRIMARY]
        ) ** 2
        strata[label] = dict(
            n=int(mask.sum()),
            lineages=len(gs),
            positive=int(target[mask, PRIMARY].sum()),
            history_gain_320_ms=float(
                np.mean([ds[mask & (founders == f)].mean() for f in gs])
            )
            if len(gs)
            else None,
        )
    result["held_out_subsets"] = strata
    return result


def receiving_choices(rows):
    at_print, at_choice = defaultdict(Counter), defaultdict(Counter)
    counters = Counter()
    witnesses = []
    for r in rows:
        local_agreement = r["sender"] == r["local"]
        origin = (
            "different"
            if not local_agreement
            else "current"
            if r["target"][0]
            else "already_stale"
        )
        at_print[r["state"]["common"] or "unmapped"][origin] += 1
        c = r["first_choice"]
        if not c:
            continue
        counters["print_consulted"] += 1
        if (
            c["body"] != r["body"]
            or c["entity"] != r["entity"]
            or c["local"] != r["local"]
        ):
            counters["different_or_unreadable_local_input_at_choice"] += 1
            continue
        if c["commit_ns"] > r["cutoff_ns"]:
            counters["choice_past_native_cutoff"] += 1
            continue
        switch = r["next_switch_ns"]
        if origin == "current" and switch is not None and switch <= c["commit_ns"]:
            origin = "expired_by_choice"
        at_choice[c["common"] or "unmapped"][origin] += 1
        if not local_agreement:
            continue
        counters[origin + "_choices"] += 1
        if c["action"] not in ("check", "brace"):
            continue
        counters[origin + "_" + c["action"]] += 1
        if c["diagnostic"]:
            counters[origin + "_discriminating_check"] += 1
        mark, aged = c["without_mark"] != c["action"], c["without_aged"] != c["action"]
        if mark:
            counters[origin + "_changed_without_mark"] += 1
        if aged:
            counters[origin + "_changed_without_aged"] += 1
        contact = c["contact"]
        if contact:
            counters[origin + "_native_contacts"] += 1
            if contact["effect_ns"] is not None:
                counters[origin + "_changed_display_or_deferred_switch"] += 1
        if origin == "current" and (mark or aged):
            witnesses.append(
                dict(
                    source=r["source"],
                    print=r["print"],
                    choice=c["id"],
                    purpose=c["purpose"],
                    action=c["action"],
                    without_mark=c["without_mark"],
                    without_aged=c["without_aged"],
                    actor_comparison=c["common"],
                    native_contact=contact,
                    received=r["receipt_ns"],
                    committed=c["commit_ns"],
                    next_switch=switch,
                )
            )
    return dict(
        at_receipt={k: dict(v) for k, v in at_print.items()},
        at_first_comparable_choice={k: dict(v) for k, v in at_choice.items()},
        choice_counts=dict(counters),
        still_current_sensitive_controls=witnesses,
    )


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("records", type=Path)
    parser.add_argument("output", type=Path)
    args = parser.parse_args()
    encoded = args.records.read_bytes()
    rows = read_receipts(encoded)
    assert len(rows) == 4347 and len({r["source"] for r in rows}) == len(rows)
    assert (
        hashlib.sha256((HERE / "freshness-protocol.md").read_bytes()).hexdigest()
        == PROTOCOL
    )
    assert (
        hashlib.sha256((HERE / "freshness-bank.md").read_bytes()).hexdigest()
        == BANK_PROTOCOL
    )
    result = dict(
        series_sha256=SERIES,
        specification_sha256=PROTOCOL,
        bank_specification_sha256=BANK_PROTOCOL,
        receipts_sha256=hashlib.sha256(encoded).hexdigest(),
        horizons_ms=HORIZONS,
        receiving_choices=receiving_choices(rows),
        cohorts={},
    )
    for label, subset in (
        ("all", rows),
        ("live", [r for r in rows if r["arm"] == "live"]),
    ):
        for prefix, cohort in (
            ("verified", subset),
            ("equal", [r for r in subset if r["sender"] == r["local"]]),
            ("initially_accurate", [r for r in subset if r["target"][0]]),
        ):
            result["cohorts"][label + "_" + prefix] = score_cohort(cohort)
            print(f"Scored {label} {prefix}: {len(cohort)} receipts", flush=True)
    args.output.write_text(
        json.dumps(result, indent=2, sort_keys=True, allow_nan=False) + "\n"
    )


if __name__ == "__main__":
    main()
