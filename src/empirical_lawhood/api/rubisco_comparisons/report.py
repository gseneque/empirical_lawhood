# SPDX-License-Identifier: MPL-2.0
"""Summarize the authenticated finite libraries and held-site kinetic issues."""

from collections import defaultdict
from statistics import mean, median

import numpy as np
from empirical_lawhood.adapters.physical.rubisco_kinetics.mutant_study.workspace import (
    read,
    space,
)


def by_operating_point(curve, top):
    at_budget = next((row for row in curve if int(row["n_assayed"]) == 680), None)
    target = next(
        (row for row in curve if float(row["recovery_top_5pct"]) + 1e-14 >= 0.1), None
    )
    return {
        "hits": None
        if at_budget is None
        else round(top * float(at_budget["recovery_top_5pct"])),
        "first": None if target is None else int(target["n_assayed"]),
        "final": int(curve[-1]["n_assayed"]),
        "stop": curve[-1]["stop_reason"] or "end of archived observations",
    }


def totals(pairs):
    flat = list(pairs)
    return {"cpu_s": sum(a for a, b in flat), "elapsed_s": sum(b for a, b in flat)}


def search_analysis(search, archive, controls):
    curves = defaultdict(dict)
    for r in archive["rounds"]:
        curves[r["dataset"], r["strategy"]].setdefault(int(r["rep"]), []).append(r)
    for c in search["campaigns"]:
        curves[c["dataset"], c["strategy"]][c["rep"]] = c["rounds"]
    result, shadow = {}, {}
    for (pool, policy), replicates in curves.items():
        if set(replicates) != set(range(10)):
            raise ValueError("search seed census changed")
        top = controls["search"][pool]["top5"]
        cases = [by_operating_point(replicates[rep], top) for rep in range(10)]
        hits = [r["hits"] for r in cases if r["hits"] is not None]
        times = [r["first"] for r in cases if r["first"] is not None]
        result.setdefault(pool, {})[policy] = {
            "top": top,
            "seeds": cases,
            "hits": mean(hits),
            "percent": 100 * mean(hits) / top,
            "at_budget": len(hits),
            "reached": len(times),
            "median_first": median(times) if times else None,
            "all_final_reveals": sum(r["final"] for r in cases),
        }
    for pool in controls["search"]:
        matched = []
        for c in search["campaigns"]:
            if c["dataset"] != pool or c["strategy"] != "residue":
                continue
            for r in c["rounds"][1:]:
                ordinary = r["descriptions"]["residue"]
                alt = r["descriptions"]["substitution"]
                matched.append(
                    {
                        "rep": c["rep"],
                        "history": r["n_assayed"] - len(ordinary["batch_indices"]),
                        "shared": len(
                            set(ordinary["batch_indices"]) & set(alt["batch_indices"])
                        ),
                        "ordinary_hits": ordinary["batch_hits_5"],
                        "alternative_hits": alt["batch_hits_5"],
                        "ordinary_feasible": ordinary["feasible"],
                        "alternative_feasible": alt["feasible"],
                        "batch_size": len(alt["batch_indices"]),
                    }
                )
        shadow[pool] = {
            "histories": len(matched),
            "mean_shared": mean(v["shared"] for v in matched),
            "changed_batches": sum(v["shared"] != v["batch_size"] for v in matched),
            **{
                name: sum(v[name] for v in matched)
                for name in (
                    "ordinary_hits",
                    "alternative_hits",
                    "ordinary_feasible",
                    "alternative_feasible",
                    "batch_size",
                )
            },
            "histories_and_outcomes": matched,
        }
    for pair in search["paired"]:
        p, rep, m = pair["pool"], pair["rep"], pair["route"]
        target = result[p][m]["seeds"][rep]
        if target["hits"] != pair["hits"] or target["first"] != pair["first_10pct"]:
            raise ValueError("independent operating point disagrees")
        baseline = result[p]["ucb"]["seeds"][rep]
        target["paired_difference_hits"] = target["hits"] - baseline["hits"]
        target["paired_difference_recovery"] = (
            target["paired_difference_hits"] / result[p][m]["top"]
        )
    return result, shadow


def search_costs(root, search):
    costs = {}
    for c in search["campaigns"]:
        pool, base = c["dataset"], c["strategy"]
        for row in c["rounds"][1:]:
            for desc, delivery in row["descriptions"].items():
                role = (
                    "fixed-history substitution"
                    if desc != base
                    else base + " independent campaign"
                )
                for operating in ["680", "all"] if row["n_assayed"] <= 680 else ["all"]:
                    levels = (
                        costs.setdefault(pool, {})
                        .setdefault(role, {})
                        .setdefault(operating, {})
                    )
                    for phase, data in delivery["cost"].items():
                        count = levels.setdefault(
                            phase, {"cpu_s": 0.0, "elapsed_s": 0.0}
                        )
                        for k in count:
                            count[k] += data[k]
    return costs


def kinetic_analysis(root, kin):
    cases = kin["tobacco"]
    rows = [
        r
        for r in cases
        if r["route"] == "forecast" and r["measured_enrichment"] is not None
    ]
    sites = sorted(set(r["site"] for r in cases))
    enrichment = []
    for r in rows:
        path = root / "issues/kinetics" / f"tobacco-{r['site']}-sequence.json"
        fold = read(path)
        naive = fold["upstream"]["beta"][0]
        enrichment.append(
            {
                "edit": r["edit"],
                "site": r["site"],
                "measured": r["measured_enrichment"],
                "forecast": r["forecast_enrichment"],
                "training_site_mean": naive,
                "abs_error": abs(r["forecast_enrichment"] - r["measured_enrichment"]),
                "mean_abs_error": abs(naive - r["measured_enrichment"]),
            }
        )
    by_site = {}
    for site in sites:
        by_site[site] = {}
        for route in kin["tobacco_summary"]:
            local = [r for r in cases if r["site"] == site and r["route"] == route]
            by_site[site][route] = {
                k: np.mean([r[k] for r in local], axis=0).tolist()
                for k in ("abs_log", "abs_native", "signed_log_error")
            }

    def balanced(key):
        return mean(
            mean(r[key] for r in enrichment if r["site"] == s)
            for s in set(r["site"] for r in enrichment)
        )

    coverage = {}
    for route in kin["tobacco_summary"]:
        own = [r for r in cases if r["route"] == route]
        coverage[route] = [
            sum(
                r["log_sensitivity"][0][i]
                <= r["observed_log"][i]
                <= r["log_sensitivity"][1][i]
                for r in own
            )
            for i in (0, 1)
        ]
    return {
        "enrichment_cases": enrichment,
        "enrichment_site_mae": balanced("abs_error"),
        "enrichment_site_mean_baseline_mae": balanced("mean_abs_error"),
        "enrichment_allele_mae": mean(r["abs_error"] for r in enrichment),
        "by_site": by_site,
        "sensitivity_range_contains_observation": coverage,
    }


def kinetic_costs(root):
    parts = defaultdict(list)
    for file in sorted((root / "issues/kinetics").glob("tobacco-*-sequence.json")):
        returned = read(file)
        for name, pair in returned["timing_cpu_elapsed"].items():
            parts[name].append(pair)
        for r in returned["issues"]:
            for m in ("forecast", "direct"):
                v = r["routes"][m]
                parts[m + "_use"].append([v["use_cpu_s"], v["use_elapsed_s"]])
        post = read(file.with_name(file.name.replace("sequence", "screen")))
        for r in post["observations"]:
            parts["measured_use"].append([r["cpu_s"], r["elapsed_s"]])
        calib = read(file.with_name(file.name.replace("sequence", "uncertainty")))
        parts["all_route_uncertainty_fit"].append([calib["cpu_s"], calib["elapsed_s"]])
    return {name: totals(v) for name, v in parts.items()}


def build_ledger(root, search, kin, analysis):
    folder = root / "reports"
    meters = [read(p) for p in sorted((folder / "meters").glob("*.json"))]
    subtotals = {}
    for name in sorted(set(m["service"] for m in meters)):
        rows = [m for m in meters if m["service"] == name]
        subtotals[name] = {
            "attempts": len(rows),
            "observed_failures": sum("failure" in m for m in rows),
            "cpu_s": sum(m["cpu_seconds"] for m in rows),
            "elapsed_s": sum(m["elapsed_seconds"] for m in rows),
            "max_rss_kib": max(m["peak_process_rss_kib"] for m in rows),
        }
    sc = search_costs(root, search)
    kc = kinetic_costs(root)
    ratios = {}
    for pool in ("DMS", "HOFF"):
        routes = analysis["search"][pool]
        if not all(routes[m]["reached"] == 10 for m in ("residue", "substitution")):
            continue
        cpu, elapsed, assays, crossing = {}, {}, {}, {}
        for model in ("residue", "substitution"):
            design = next(
                m
                for m in meters
                if m["service"] == "search-design-" + pool + "-" + model
            )
            cpu[model], elapsed[model], assays[model] = (
                design["cpu_seconds"],
                design["elapsed_seconds"],
                0,
            )
            crossing[model] = []
            for campaign in search["campaigns"]:
                if (campaign["dataset"], campaign["strategy"]) != (pool, model):
                    continue
                for row in campaign["rounds"]:
                    for component in row["descriptions"][model]["cost"].values():
                        cpu[model] += component["cpu_s"]
                        elapsed[model] += component["elapsed_s"]
                    if row["recovery_top_5pct"] + 1e-14 >= 0.1:
                        assays[model] += row["n_assayed"]
                        crossing[model].append(row["hits_5"])
                        break
        ratios[pool] = {
            "service": "Reach at least 10% of the true top-5% set in each of ten matched campaigns, ending at the first qualifying batch. From the decoded archive, count one design build and every issued tune, fit, full-candidate prediction and selection through the observed crossing. Common evaluation and custody are separately metered",
            "quality": "ten of ten seeds met the same predeclared hit target for both descriptions",
            "reference": "ordinary residue",
            "alternative": "exact substitution",
            "cpu_s": cpu,
            "elapsed_s": elapsed,
            "simulated_assay_reveals": assays,
            "observed_top_hits_at_crossing": crossing,
            "reference_over_alternative": cpu["residue"] / cpu["substitution"],
        }
    direct = kin["tobacco_summary"]["direct"]["abs_log_site"]
    joined = kin["tobacco_summary"]["forecast"]["abs_log_site"]
    if all(a <= b for a, b in zip(joined, direct)):
        ref = sum(kc[k]["cpu_s"] for k in ("direct_fit", "direct_use"))
        alt = sum(
            kc[k]["cpu_s"]
            for k in ("upstream_fit", "upstream_use", "downstream_fit", "forecast_use")
        )
        ratios["tobacco pre-screen point predictions"] = {
            "service": "Nine kinetic point issues across six held sites starting with published S1/S5 and training assays; no per-query interval qualification",
            "cpu_s": {"direct": ref, "joined": alt},
            "reference_over_alternative": ref / alt,
            "quality": "both site-balanced absolute log errors no higher; nine numerical assignments each",
        }
    reveal = {
        p: {
            r: analysis["search"][p][r]["all_final_reveals"]
            for r in analysis["search"][p]
        }
        for p in analysis["search"]
    }
    time_fields = (folder / "acquisition-time.txt").read_text().split()
    peak = max(
        [
            space()["allocated_bytes"],
            *[
                m[when]["allocated_bytes"]
                for m in meters
                for when in ("before", "after")
            ],
        ]
    )
    supplemental = folder / "recovery-validation-time.txt"
    return {
        "scope": "One local CPU thread for each computation. Times are seconds. Raw meters overlap between a worker, controller and nested components; no sum across nesting.",
        "acquisition": {
            "original_downloads_cpu_s": float(time_fields[0]) + float(time_fields[1]),
            "elapsed_s": float(time_fields[2]),
            "max_rss_kib": int(time_fields[3]),
            "scope": "initial five-source acquisition; transfers of retained historical files and later reference FASTA not independently timed",
        },
        "stages": subtotals,
        "raw_attempts": meters,
        "search_description_cost": sc,
        "tobacco_components": kc,
        "interrupted_controller_gnu_time": supplemental.read_text().strip()
        if supplemental.exists()
        else None,
        "search_reveals": reveal,
        "kinetic_reveals": {
            "parent_only_focal_labels_at_issue": 0,
            "tobacco_unique_focal_kinetic_labels_at_evaluation": 9,
            "tobacco_measured_enrichments": 8,
            "tobacco_screen_fallback": 1,
            "Gallionella_joint_assays": 2,
            "shared_immediate_parents": 2,
            "new_physical_assays": 0,
        },
        "measured_reference_over_alternative": ratios,
        "historical_cost": {
            "ESM2_generation": None,
            "Young_PCA_and_XGBoost": None,
            "S1_ESM_IF1_and_conservation": None,
            "historical_tobacco_and_Gallionella_assays": None,
            "full_deposited_reference_to_EL_compute_ratio": None,
        },
        "paid_usd": {"GPU": 0, "physical_experiments": 0, "new_paid_compute": 0},
        "storage": {
            "initial_available_bytes": 37687222272,
            "initial_allocated_bytes": 32768,
            "observed_peak_allocated_bytes_before_publication": peak,
            "at_analysis": space(),
            "final_observation": "reports/cold-verifications/ records df and du after each complete manifest read",
        },
        "accounting": "Each campaign charges its unique revealed IDs once. Fixed-history diagnostic labels do not enter campaign histories. Repeated seeds reuse published physical data. Download, cold read, repair, and calibration are separate from biological point predictions.",
    }


def format_pair(values, n=4):
    return " / ".join(f"{v:.{n}f}" for v in values)


def table(cols, rows):
    return "\n".join(
        [
            "| " + " | ".join(cols) + " |",
            "| " + " | ".join("---" for _ in cols) + " |",
            *["| " + " | ".join(str(v) for v in row) + " |" for row in rows],
        ]
    )


def scientific_text(root, receipt, estimates, ledger, kin, tobacco, gall):
    search = estimates["search"]
    shadow = estimates["fixed_history"]
    ka = estimates["kinetics"]
    ks = kin["tobacco_summary"]
    labels = {
        "residue": "Local residue effects",
        "substitution": "Local site and substitution effects",
        "ucb": "Published UCB",
        "random": "Published random",
        "thompson": "Published Thompson",
        "greedy": "Published greedy",
        "uncertainty": "Published uncertainty",
    }
    rlabels = {
        "parent": "Immediate parent",
        "direct": "Direct from S1",
        "forecast": "Forecast enrichment → kinetics",
        "measured": "Measured enrichment → kinetics",
    }
    names = ("parent", "direct", "forecast", "measured")
    report = [
        "# What the published Rubisco comparisons supplied",
        "Young’s two searches use different objectives. The first rewards high enrichment in the R. rubrum library. The second rewards an oxygen advantage among Gallionella variants that also meet the published nitrogen-growth threshold. The archived UCB recovered "
        + f"{search['DMS']['ucb']['percent']:.2f}% and {search['HOFF']['ucb']['percent']:.2f}% of the two top sets at 680 reveals. The local substitution model recovered {search['DMS']['substitution']['percent']:.2f}% and {search['HOFF']['substitution']['percent']:.2f}%. These are paired ten-start means on the deposited measurements.",
        f"In tobacco, passing forecast enrichment into a fixed two-endpoint relation gave equal-site mean absolute log errors of {format_pair(ks['forecast']['abs_log_site'])}. Measured enrichment gave {format_pair(ks['measured']['abs_log_site'])}, direct S1 prediction gave {format_pair(ks['direct']['abs_log_site'])}, and carrying forward the parent gave {format_pair(ks['parent']['abs_log_site'])}. Values throughout are ordered as carboxylation turnover then CO₂/O₂ specificity.",
        "For Gallionella, C6 turned over carbon faster than its immediate parent and Ad1 more slowly. Both had higher measured specificity. Neither a matched growth pair nor a separately calibrated Form II conversion was available for the two held constructs. Both received a numerical parent fallback.",
        "## The next 48 variants",
        "Each seed began with the same 200 unique published assays for all policies. DMS had 8,628 variants at 455 sites and 432 top-5% hits. HOFF had 14,331 eligible variants, 1,597 meeting nitrogen fitness ≥1.292875685104589 and 80 feasible top-5% hits. Thirty-two stop-containing HOFF rows and 145 DAVIDI rows were excluded by the frozen roster. All 20 starts reproduced both published initial hit counts for all five policies. The original observations, eligibility order, binary32 targets, tie ordering and threshold are retained. [Young release](https://doi.org/10.5281/zenodo.19546367)",
        table(
            [
                "Pool",
                "Policy",
                "Top-5% hits at 680, mean",
                "Recovery",
                "Reached 10%",
                "Median reveals among reaches",
            ],
            [
                [
                    p,
                    labels[m],
                    f"{search[p][m]['hits']:.1f}",
                    f"{search[p][m]['percent']:.2f}%",
                    f"{search[p][m]['reached']}/10",
                    f"{search[p][m]['median_first']:g}"
                    if search[p][m]["median_first"] is not None
                    else "—",
                ]
                for p in ("DMS", "HOFF")
                for m in (
                    "random",
                    "greedy",
                    "uncertainty",
                    "ucb",
                    "thompson",
                    "residue",
                    "substitution",
                )
            ],
        ),
        "All 680-reveal comparisons use actual round 10. The equal-recovery threshold is 44 DMS hits or 8 HOFF hits. The time column uses the first completed batch at or above the threshold. A seed that stopped short stays censored. Each seed revisits the same finite library. The two pools and the ten starts do not represent independent biological experiments.",
        table(
            [
                "Pool and local description",
                "Differences in top-5% hits from published UCB, seeds 0–9",
            ],
            [
                [
                    p + " " + labels[m],
                    ", ".join(
                        f"{c['paired_difference_hits']:+d}"
                        for c in search[p][m]["seeds"]
                    ),
                ]
                for p in ("DMS", "HOFF")
                for m in ("residue", "substitution")
            ],
        ),
        "The local ordinary fit shares source-residue, destination-residue, residue-pair and mutation-count effects. The alternative adds site and exact-substitution terms. A five-member bootstrap supplies the mean and spread to the same deposited UCB rule. Both descriptions see only the measurements released along the assigned history. Development selects the ridge penalty on the initial 200. At HOFF selection, both routes predict nitrogen fitness and O₂−N₂. Barcode counts and error fields are available to the evaluator after issue. The two local fits use unit weights. The deposited fits used their own preprocessing and weight normalization.",
        table(
            [
                "Fixed ordinary histories",
                "Batches changed",
                "Mean shared IDs of 48",
                "Ordinary / alternative top-5% occurrences",
                "Ordinary / alternative feasible occurrences",
            ],
            [
                [
                    p,
                    f"{s['changed_batches']} / {s['histories']}",
                    f"{s['mean_shared']:.2f}",
                    f"{s['ordinary_hits']} / {s['alternative_hits']}",
                    f"{s['ordinary_feasible']} / {s['alternative_feasible']}",
                ]
                for p, s in shadow.items()
            ],
        ),
        "Fixed-history outcomes count each diagnostic selection at the history where it was issued. The alternatives can revisit the same ID across histories. Whole campaigns charge a variant once and train on their own releases. The deposit provides 2,578 aggregate rounds and omits the exact later IDs needed to replay the published selector on the same post-initial history. The fixed-history comparison therefore uses the two local suppliers. Archived top-1% recovery, best score, novelty and stop fields are retained for every original round. The local DMS stop uses 95% site coverage or budget. The published PCA novelty stop could only be read from the archive. [Archive curves](young-archived-curves.json) · [Campaigns and paired returns](search.json) · [Per-seed first crossing, censoring and recovery differences](paired-analysis.json)",
        "## Tobacco held out by whole site",
        "Both routes received the recombinant A369 parent in the original bacterial expression background with the cognate small subunit. The large and small subunits have 477 and 123 residues. The parent means were 3.495833 s⁻¹ and 79.708 mol/mol. At the parent-only cutoff all nine mutant kinetic labels were concealed. Each subsequent fold could use the five other kinetic sites and screens outside the held site. The S1 inputs were the authors’ 4RUB inverse-folding score and land-plant conservation. Separate ridge fits used training-site scaling and inner leave-site-out tuning. All alleles at a site shared its split. The assay comparison is retrospective. [McDonald paper and supplements](https://pmc.ncbi.nlm.nih.gov/articles/PMC13644767/) · [Authors’ figure data](https://doi.org/10.5281/zenodo.21269162)",
        f"The receiving relation used the plotted log₁₀ enrichment. We independently reconstructed log₁₀ of the mean of four selected frequencies divided by the initial frequency. Only records matching the authors’ figure within 0.000002 entered the fit. Some printed S5 ratios disagree with these raw frequencies. The S5 library marker for A438R is zero. For the eight observed focal alleles at five sites, the upstream forecast’s site-averaged enrichment error was {ka['enrichment_site_mae']:.4f} log₁₀ units, against {ka['enrichment_site_mean_baseline_mae']:.4f} for its training-site mean. Allele-averaged forecast error was {ka['enrichment_allele_mae']:.4f}.",
        table(
            [
                "Issued route",
                "Equal-site abs log error",
                "Nine-allele abs log error",
                "Equal-site abs native error",
                "Numeric / fallback",
                "Direction correct / incorrect / unresolved, turnover and specificity",
            ],
            [
                [
                    rlabels[m],
                    format_pair(ks[m]["abs_log_site"], 6),
                    format_pair(ks[m]["abs_log_allele"], 6),
                    format_pair(ks[m]["abs_native_site"]),
                    f"9 / {ks[m]['fallback']}",
                    " and ".join(
                        "/".join(
                            str(x[t]) for t in ("correct", "incorrect", "unresolved")
                        )
                        for x in ks[m]["directions"]
                    ),
                ]
                for m in names
            ],
        ),
        "The measured-input figure includes the predeclared parent fallback for A438R. The forecast-input route issued all nine before the held screen. The measured-input route acquired eight growth observations, then used precisely the same frozen kinetic coefficients. The earlier nearest-neighbour control returned both parent values for every allele. The earlier inverse-folding-plus-conservation comparison reported 0.105342 / 0.012438 against 0.089269 / 0.012166 for the training-site mean. The native and log losses, source SDs and endpoint counts for every allele are in the per-case record. [All kinetic returns](kinetics.json)",
        table(
            [
                "Held allele",
                "Observed turnover / specificity",
                "Measured / predicted log₁₀ enrichment",
                "Observed ln(mutant/parent)",
                "Absolute log error from forecast enrichment",
            ],
            [
                [
                    r["edit"],
                    format_pair(r["observed"], 3),
                    (
                        "missing"
                        if r["measured_enrichment"] is None
                        else f"{r['measured_enrichment']:.3f}"
                    )
                    + f" / {r['forecast_enrichment']:.3f}",
                    format_pair(r["observed_log"]),
                    format_pair(r["abs_log"]),
                ]
                for r in kin["tobacco"]
                if r["route"] == "forecast"
            ],
        ),
        "The finite-panel criterion required equal numerical coverage and no increase in either endpoint’s mean absolute log error. "
        + " ".join(
            rlabels[m]
            + (
                " passed"
                if all(
                    a <= b
                    for a, b in zip(ks[m]["abs_log_site"], ks["parent"]["abs_log_site"])
                )
                else " missed"
            )
            + " that criterion against parent carry-forward."
            for m in ("direct", "forecast", "measured")
        )
        + " Forecast versus measured enrichment "
        + (
            "met"
            if all(
                a <= b
                for a, b in zip(
                    ks["forecast"]["abs_log_site"], ks["measured"]["abs_log_site"]
                )
            )
            else "missed"
        )
        + " the two-endpoint criterion. Each site contributes equal weight, and its alleles share that weight.",
        "Separate uncertainty ranges use the largest absolute error across inner held sites, calculated afresh for each route without the outer site. The ranges contain the observed turnover / specificity values on "
        + ", ".join(
            rlabels[m]
            + f" {ka['sensitivity_range_contains_observation'][m][0]}/9 and {ka['sensitivity_range_contains_observation'][m][1]}/9"
            for m in names
        )
        + ". These are empirical sensitivity ranges on the finite panel. The source gives endpoint-specific measurement counts and SDs without matched biological preparation IDs. Cross-endpoint covariance, prospective coverage and population-level direction probabilities remain unknown.",
        "## Gallionella shared-parent holdout",
        "C6 and Ad1 were concealed together. Their immediate parent CbbM_base has S162P/G422R on the 470-residue core. The six additions on each branch share five edits. The tagged library target translated to 484 residues. The deposited library plasmid contains an additional F90A. The paper uses both G442R and G422R in its descriptions and specifies a C-terminal tag for the kinetics. The exact kinetic DNA was unavailable. Neither complete six-edit combination appears as a matching variant in the primary library table. [Hoffmann paper and supplements](https://pmc.ncbi.nlm.nih.gov/articles/PMC13544237/) · [Decoded constructs and cells](gallionella-decoded.json)",
        table(
            [
                "Assignment",
                "Observed turnover / specificity",
                "Signed native change from base",
                "ln(mutant/base)",
                "Fallback signed log error",
                "Fallback absolute native error",
                "Assay n, turnover / specificity",
            ],
            [
                [
                    r["edit"],
                    format_pair(r["observed"]),
                    format_pair(r["signed_native_contrast"]),
                    format_pair(r["observed_log"]),
                    format_pair(r["signed_log_error"]),
                    format_pair(r["abs_native"]),
                    f"{r['assay'][0]['n']} / {r['assay'][1]['n']}",
                ]
                for r in kin["Gallionella"]
            ],
        ),
        f"The base forecast for both assignments was {format_pair(kin['Gallionella'][0]['parent'])}. The shared-panel mean absolute log errors were {format_pair(kin['Gallionella_panel_abs_log'])}. Both routes issued the fallback on 2/2 assignments, with 0/2 supported nonzero transfers and four unresolved point directions. The separate base-versus-WT observed native contrast was {format_pair(kin['base_vs_WT']['signed_native_contrast'])}.",
        "Fig. 4 uses turnover column F and specificity column B. We reproduced the cached author means from their row ranges, retaining blank B8, B12 and B16. Row 15 carries a bad-replicate note yet enters the published base averages. Omitting it changes the base to "
        + format_pair([q["omit_row_15"] for q in gall["contexts"]["base"]])
        + ". The alternate observed log contrasts become "
        + ", ".join(
            r["edit"]
            + " "
            + format_pair(r["sensitivity_omit_base_row15"]["observed_log"])
            for r in kin["Gallionella"]
        )
        + ". The shared base is counted once. Measurement SDs and tokens are retained per endpoint. The workbook gives no biological pairing of rows across assays and no supported forecast interval for the fallback.",
        "The earlier GWS1B workbook supplies six complete mutant pairs and one mutant without specificity. Its 459-residue core matches the numbered substitutions against PDB 5C2G. The older structural reference has an N-terminal His₆ fusion, whereas the kinetic series used a C-terminal polyhistidine tag. The two oxygen-condition sheets measure carboxylation. No commensurate pair of continuous-light oxygen and nitrogen growth scores was identified. A calibration of both intrinsic endpoints would require those growth measurements and paired kinetic outcomes on verified constructs under the two preparations. [GWS1B study](https://pmc.ncbi.nlm.nih.gov/articles/PMC12260525/) · [5C2G structural reference](https://www.rcsb.org/structure/5C2G)",
        "## Preparation and the numerical control",
        "Growth integrates abundance, activation and several catalytic rates. A matched measurement of active Rubisco sites together with a maximum carboxylation rate would separate abundance from turnover. A conventional specificity measurement on that same construct would resolve competition between CO₂ and O₂. Both papers describe CABP normalization. Their focal tables supply already-normalized turnover. Independently identified raw maximum rates and matching active-site amounts were unavailable for these exact assignments, so a new normalization could not be reconstructed. The tobacco leaf, plant fusion and A369V diagnostic remain separate. The tobacco methods state 1.3 μM RuBP, leaving total substrate and active-site concentration basis unresolved. Neither archive supports a matched physical intervention shown to widen applicability.",
        "The Doob repair reproduced all 90 B1 panels, 540 positive exposures and 180 structural zeros, all eight physical controls and all 40 frozen description decisions. Fifteen stayed within the historical margin and 25 outside. Equation 25 was checked against an independent fixed-preparation physical tangent. Equation 26 was checked against independent mixed moments and segment composition with the initial covariance counted once. Numerical interval bounds, physical sampling uncertainty and each original/new decision are preserved. The biological archives give no marked trajectory law, preparation, rewards and clock for these assays. Both biological comparisons therefore used zero Doob calls. [Authenticated repair](../repair/report.json)",
        "## Cost and custody",
    ]
    sc = ledger["search_description_cost"]
    kc = ledger["tobacco_components"]
    report += [
        "These CPU and wall measurements start from decoded, deposited observations. A search fit includes the five bootstrap fits and their predictions for all pending candidates. Use is the selector’s cost for choosing 48 IDs. Design construction is recorded independently. The first ten rounds delivered 680 simulated reveals per complete campaign, including its starting 200.",
        table(
            [
                "Ten seeds to 680",
                "Tuning CPU s",
                "Fits and prediction CPU s",
                "Selection CPU s",
                "Tuning + fit + selection elapsed s",
            ],
            [
                [
                    p + " " + m,
                    f"{sc[p][m]['680']['tune']['cpu_s']:.3f}",
                    f"{sc[p][m]['680']['fit']['cpu_s']:.3f}",
                    f"{sc[p][m]['680']['use']['cpu_s']:.3f}",
                    f"{sum(v['elapsed_s'] for v in sc[p][m]['680'].values()):.3f}",
                ]
                for p in ("DMS", "HOFF")
                for m in sc[p]
            ],
        ),
        table(
            ["Tobacco component, six held sites", "CPU s", "Elapsed s"],
            [
                [name, f"{kc[key]['cpu_s']:.6f}", f"{kc[key]['elapsed_s']:.6f}"]
                for key, name in (
                    ("upstream_fit", "Fit score → enrichment"),
                    ("upstream_use", "Forecast held enrichment"),
                    (
                        "downstream_fit",
                        "Fit enrichment → two kinetics, shared by both input routes",
                    ),
                    ("forecast_use", "Use forecast inputs"),
                    ("measured_use", "Use observed inputs or fallback"),
                    ("direct_fit", "Fit S1 → two kinetics"),
                    ("direct_use", "Issue direct predictions"),
                    (
                        "all_route_uncertainty_fit",
                        "Nested qualification across all four routes",
                    ),
                )
            ],
        ),
        "Component times exclude decoding, sign/verify and endpoint scoring. The shared public-stage meters include those operations. Controls, search and kinetics took "
        + ", ".join(
            f"{ledger['stages']['stage-' + s]['cpu_s']:.2f} CPU s / {ledger['stages']['stage-' + s]['elapsed_s']:.2f} elapsed s"
            for s in ("controls", "search", "kinetics")
        )
        + ". The archived trajectories omit ESM2 generation, PCA and XGBoost timings. The original S1 computation and all historical physical assay costs were also unmeasured. The retained enzyme assays and eight usable held screens incurred zero new physical experiments. No GPU was used or rented. New paid spend was USD 0.",
        *[
            f"For {name}, reaching the same 10% recovery target in all ten seeds cost {v['cpu_s']['residue']:.3f} ordinary and {v['cpu_s']['substitution']:.3f} alternative CPU seconds, a reference-to-alternative ratio of {v['reference_over_alternative']:.3f}×. The campaigns consumed {v['simulated_assay_reveals']['residue']:,} and {v['simulated_assay_reveals']['substitution']:,} simulated reveals, respectively. {v['service']}."
            for name, v in ledger["measured_reference_over_alternative"].items()
        ],
        "No full published-embedding-reference to EL compute ratio can be estimated from these measurements. The full ESM2 matrix was absent from the deposition, and the optional CPU rebuild was not selected. No device-hour or H100-price conversion was used. Counts, storage snapshots, failed attempts, RSS, component timings and archived policy acquisition totals are in the ledger. [Cost ledger](cost-ledger.json)",
        "The investigation used the three publications retrospectively. The planning work had exposed the original starting counts, T391I, the two Gallionella variants and prior tobacco model performance. Numerical withholding applied at each software issue. Search models only received their own revealed rows. The six tobacco outer folds reused outcomes from the other sites. All eleven focal kinetic assignments have a score. There were zero new biological observations.",
        "The signed repair, source manifest and protocol preceded biological issue. Controls, search and kinetics used the local RC3 scientific producer at "
        + receipt["public_stages"]["search"]["producing_revision"]
        + ". A separate development wave exercised a real interruption after a 48-variant batch and its fixed-history alternative had been durably issued and before either was revealed. Recovery checked both issue digests, reproduced the original IDs and charged zero additional biological reveals. The first full campaign ignored an environment-only interruption request because the public worker isolates its environment. Its completed results remain intact. The later exercise used a signed controller request. The first recovery recorded an empty-scratch refusal. The one-task wave had no completed prerequisite receipt for an in-place scratch repair. A separately authored successor bound the original packet, refusal, signed choices and absence of both reveals as inputs. Public recovery completed it with the same scientific selection code. The retrieval meter records the separately timed reading of the five deposited policy curves. Each numeric result traces to the originally issued public wave. [Public receipts and recovery](cold-science.json) · [Protocol](../protocol.json) · [Original bytes and release identities](../source-manifest.json) · [Signed handover manifest](SHA256SUMS)",
        "The working checkout was on 1.0.0-RC3 at 62fca0167f7868c6f829b21ebd868c65e9627b23 with unrelated local edits. The public service enforces committed executable-source membership. A local scientific checkout of that branch on EL preserved the working tree, tied computation to its actual producer and retained all source bytes. Independent cold verification reopens the original signed sources, each scientific return and issue/reveal ancestry, the executing source snapshots and the signed manifest. Final allocated bytes and available disk are recorded after verification. [Cold verification receipts](cold-verifications/)",
    ]
    return "\n\n".join(report) + "\n"


def render_readout(root, receipt):
    from hashlib import sha256
    from empirical_lawhood.adapters.physical.rubisco_kinetics.mutant_archives import (
        young,
    )

    folder = root / "reports"
    search, kin, controls, archive, tob, gall = [
        read(folder / f)
        for f in (
            "search.json",
            "kinetics.json",
            "controls.json",
            "young-archived-curves.json",
            "tobacco-decoded.json",
            "gallionella-decoded.json",
        )
    ]
    results, shadow = search_analysis(search, archive, controls)
    analysis = {
        "search": results,
        "fixed_history": shadow,
        "kinetics": kinetic_analysis(root, kin),
    }
    pools, _, _, _, excluded = young((root / "original/young.zip").read_bytes())
    analysis["assigned_rosters"] = {
        "search": {
            p: [
                {
                    "id": r["id"],
                    "sequence_sha256": sha256(r["sequence"].encode()).hexdigest(),
                    "positions": r["positions"],
                    "site": r["site"],
                    "edit_count": r["edit_count"],
                }
                for r in rows
            ]
            for p, rows in pools.items()
        },
        "excluded_young": excluded,
        "tobacco": [
            {"edit": r["edit"], "site": r["site"]}
            for r in kin["tobacco"]
            if r["route"] == "parent"
        ],
        "Gallionella": ["C6", "Ad1"],
    }
    ledger = build_ledger(root, search, kin, analysis)
    return (
        ledger,
        analysis,
        scientific_text(root, receipt, analysis, ledger, kin, tob, gall),
    )
