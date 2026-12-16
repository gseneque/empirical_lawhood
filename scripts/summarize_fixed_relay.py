# SPDX-License-Identifier: MPL-2.0
"""Render fixed-study tables offline from a verified full analysis."""

import argparse
import csv
import gzip
import json
from collections import Counter
from pathlib import Path
from statistics import mean

from empirical_lawhood.adapters.quake.practice_custody import digest, read
from empirical_lawhood.api.quake_series.fixed.design import LABEL, identity, require
from empirical_lawhood.api.quake_series.fixed.spectral import SPECS


def table(folder, name, entries):
    rows = list(entries)
    keys = list(dict.fromkeys(k for row in rows for k in row))
    require(bool(keys), "empty table")
    with (folder / (name + ".csv")).open("x", newline="", encoding="utf-8") as f:
        w = csv.DictWriter(f, keys)
        w.writeheader()
        for row in rows:
            w.writerow(
                {
                    k: json.dumps(v, ensure_ascii=False, allow_nan=False)
                    if isinstance(v, (list, dict))
                    else v
                    for k, v in row.items()
                }
            )


def effects(stats):
    for name, r in stats.items():
        lower, upper = r["percentiles"]
        yield dict(
            effect=name,
            low=r["bounds"][0],
            high=r["bounds"][1],
            lower_percentile_low=lower[0],
            upper_percentile_low=upper[0],
            lower_percentile_high=lower[1],
            upper_percentile_high=upper[1],
            collapsed=r["collapsed"],
            fully_observed=r["supported"],
            observed_only=r["observed_only"],
            distance_to_020=r["distance_to_point20"],
            **r["strata"],
            leave_one_out_in_cell_order=r["loo"],
        )


def arms(units):
    for name in units[0]["arms"]:
        cases = [x["arms"][name] for x in units]
        fields = {
            k: sum(r[k] for r in cases) for k, v in cases[0].items() if type(v) is int
        }
        failure = Counter()
        for x in cases:
            failure.update(x["first_failure"])
        yield dict(
            arm=name,
            **fields,
            first_failure=dict(failure),
            **{
                f"gain{j}": [mean(r[f"gain{j}"][i] for r in cases) for i in (0, 1)]
                for j in (1, 2)
            },
        )


def discordance(units):
    for u in units:
        for group, pairs in u["paired"].items():

            def yes(k):
                return sum(bool(p.get(k)) for p in pairs)

            def worst(k):
                return max((p[k] for p in pairs if p.get(k) is not None), default=None)

            yield dict(
                unit=u["unit"] + 1,
                comparison=group,
                n=len(pairs),
                **{
                    k: sum(p["cell"] == k for p in pairs)
                    for k in ("11", "10", "01", "00", "1?", "0?", "?1", "?0", "??")
                },
                upstream=yes("upstream"),
                changed=yes("changed"),
                delivered=yes("both_delivered"),
                linked=yes("linked"),
                linked_correct=yes("identified"),
                worst_dose_delta_ms=worst("delta_dose_ms"),
                worst_report_delta_ns=worst("delta_report_ns"),
                retained=u["by_stratum"][group]["left"],
                masked=u["by_stratum"][group]["right"],
            )


def founders(units):
    for u in units:
        yield dict(
            unit=u["unit"] + 1,
            batch=u["batch"],
            side=u["side"],
            block=u["block"],
            demonstrated=u["demonstrated"],
            possible=u["possible"],
            linked=sum(p["linked"] for p in u["paired"]["stable"]),
            parent_verifications=[v["qualified"] for v in (u["parent_fits"] or [])],
            response_bands=u["model"],
            actions=u["consultation"],
            fixed_policy_table=u["fixed_maps"],
            **u["intervals"],
        )


def screening(screens):
    for name, screen in screens.items():
        for k in ("natural", "control"):
            x = screen[k]
            yield dict(
                screen=name,
                kind=k,
                train=x["train"],
                test=x["test"],
                train_counts=x["train_support"],
                test_counts=x["test_support"],
                cells=x.get("cells"),
                balanced=x.get("balanced"),
                constant=x.get("constant"),
                inconclusive=screen["inconclusive"],
                flag=screen["flag"] if k == "natural" else None,
                by_founder=x.get("by_founder"),
                missing_by_founder=dict(
                    Counter(c["founder"] for c in screen["cases"] if c["x"] is None)
                ),
            )


def diagnostics(load):
    for task in SPECS:
        s = load(task)
        if not s["draws"]:
            yield dict(task=task, reason=s["unavailable"], bounds=s["loss"]["bounds"])
            continue
        for draw in s["draws"]:
            for key in ("reduced", "full", "gain"):
                model = draw.get(key, {}).get("model", {})
                for group, vals in draw["groups"].items():
                    r = vals[key]
                    support = r["supported"]
                    yield dict(
                        task=task,
                        seed=draw["seed"],
                        view=key,
                        group=group,
                        targets=s["targets"],
                        training=len(s["train"]),
                        training_rate=s["training_rate"],
                        constant=s["constant"],
                        bits=model.get("bits"),
                        eta=model.get("eta"),
                        weights=model.get("weight_sha256"),
                        founders=r["founders"],
                        n=r["n"],
                        assigned=r["assigned"],
                        loss_or_gain=r["mean"],
                        bounds=r["bounds"],
                        prior=s["prior"][group]["mean"],
                        half=0.25,
                        exact_rows=support["n"],
                        exact_founders=support["founders"],
                        exact_loss_or_gain=support["mean"],
                        missing=r["missing_founders"],
                    )


def export(src, dest):
    summary = read(src / "verified.json")["summary"]
    require(
        summary["assigned"] == 4992
        and summary["label"] == LABEL
        and sum(summary["coverage"].values()) == 4992,
        "incomplete report",
    )

    def load(name):
        k = name + ".json.gz"
        require(digest(src / k) == summary["results"][k], "modified data")
        value = json.loads(gzip.decompress((src / k).read_bytes()))
        require(
            value["label"] == LABEL and value["protocol"] == summary["issue"],
            "mixed studies",
        )
        return value["data"]

    cohort = load("cohort")
    units = cohort["units"]
    require([u["unit"] for u in units] == list(range(16)), "wrong units")
    dest.mkdir(mode=0o700, exist_ok=False)
    table(dest, "founders", founders(units))
    table(dest, "effects", effects(cohort["cohort"]["statistics"]))
    table(dest, "arms", arms(units))
    table(dest, "pairs", discordance(units))
    table(dest, "screens", screening(load("screens")["screens"]))
    table(dest, "observers", diagnostics(load))
    (dest / "source.json").write_text(
        json.dumps(
            dict(label=LABEL, analysis=identity(summary), issue=summary["issue"]),
            indent=2,
        )
        + "\n"
    )


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("results", type=Path)
    parser.add_argument("destination", type=Path)
    a = parser.parse_args()
    export(a.results, a.destination)
