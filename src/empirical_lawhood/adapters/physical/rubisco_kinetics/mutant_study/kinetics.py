# SPDX-License-Identifier: MPL-2.0
"""Separate issue cutoffs for tobacco site folds and the shared Gallionella holdout."""

import time
import numpy as np
from empirical_lawhood.adapters.physical.rubisco_kinetics.mutant_archives import FOCAL
from empirical_lawhood.domains.rubisco.mutant_comparisons.kinetics import (
    issue_fold,
    losses,
)
from .workspace import selected_workspace, digest, encode, save, sign, verified


def _query(edit, screen):
    row = screen[edit]
    return {
        "edit": edit,
        "site": row["site"],
        "features": row["features"],
        "enrichment": row["enrichment"],
    }


def _publish(name, callback):
    workspace = selected_workspace()
    path = workspace.root / "issues/kinetics" / (name + ".json")
    if not path.exists():
        save(path, callback())
        sign(path)
    return verified(path), digest(path.read_bytes())


def run(tob, gall):
    screen = tob["screen"]

    def means(panel, case):
        return [float(q["value"]) for q in panel["contexts"][case]]

    parent = means(tob, "NtRbcL")
    base = means(gall, "base")
    parents, pin = _publish(
        "parents-all",
        lambda: {
            "tobacco": {e: parent for e in FOCAL},
            "Gallionella": {e: base for e in ("C6", "Ad1")},
            "tobacco_parent": "A369",
            "Gallionella_parent": "CbbM_base",
            "all_mutant_kinetic_outcomes_withheld": True,
        },
    )
    gall_issue, gpin = _publish(
        "gallionella-joint",
        lambda: {
            "assignments": ["C6", "Ad1"],
            "nonzero_issue": False,
            "reason": gall["transfer"],
            "material": gall["core"],
            "predictions": parents["Gallionella"],
            "interval": None,
            "conditional_assumption": "declared kinetic core and shared immediate parent",
        },
    )
    queries = [_query(e, screen) for e in FOCAL]
    screen_rows = [
        _query(e, screen)
        for e, r in screen.items()
        if r["enrichment"] is not None and r["features"]
    ]
    site_ids = sorted(set(q["site"] for q in queries))
    tobacco = []
    for site in site_ids:
        held = [q for q in queries if q["site"] == site]
        training = [
            {**q, "values": means(tob, q["edit"])} for q in queries if q["site"] != site
        ]
        available = [s for s in screen_rows if s["site"] != site]

        # Freeze the sequence-only cut before supplying the held-site screen.
        def before_screen():
            seq = issue_fold(
                training, available, [{**q, "enrichment": None} for q in held], parent
            )
            return seq

        seq, seq_pin = _publish(f"tobacco-{site}-sequence", before_screen)

        def after_screen():
            from empirical_lawhood.domains.rubisco.mutant_comparisons.kinetics import (
                predict,
            )
            import time

            rows = []
            for q in held:
                begin, cpu = time.monotonic(), time.process_time()
                missing = q["enrichment"] is None
                log = (
                    [0, 0]
                    if missing
                    else [
                        float(predict(f, [[q["enrichment"]]])[0])
                        for f in seq["downstream"]
                    ]
                )
                rows.append(
                    {
                        "edit": q["edit"],
                        "log": log,
                        "value": (np.asarray(parent) * np.exp(log)).tolist(),
                        "enrichment": q["enrichment"],
                        "fallback": "S5 missing" if missing else None,
                        "cpu_s": time.process_time() - cpu,
                        "elapsed_s": time.monotonic() - begin,
                    }
                )
            return {
                "sealed_sequence_issue": seq_pin,
                "observations": rows,
                "same_downstream": digest(encode(seq["downstream"])),
            }

        measured, mpin = _publish(f"tobacco-{site}-screen", after_screen)

        # Calibration errors exclude this outer site from every fit, scale and label.
        def calibration():
            start_cpu, start_wall = time.process_time(), time.monotonic()
            residuals = {m: [] for m in ("forecast", "measured", "direct", "parent")}
            for inner in sorted({q["site"] for q in training}):
                h = [q for q in training if q["site"] == inner]
                info = issue_fold(
                    [q for q in training if q["site"] != inner],
                    [q for q in available if q["site"] != inner],
                    [{k: v for k, v in q.items() if k != "values"} for q in h],
                    parent,
                )
                for m in residuals:
                    dev = [
                        losses(
                            parent if m == "parent" else row["routes"][m]["value"],
                            q["values"],
                            parent,
                        )["abs_log"]
                        for q, row in zip(h, info["issues"], strict=True)
                    ]
                    residuals[m].append(np.max(dev, axis=0).tolist())
            return {
                "cpu_s": time.process_time() - start_cpu,
                "elapsed_s": time.monotonic() - start_wall,
                "halfwidth": {
                    m: np.max(v, axis=0).tolist() for m, v in residuals.items()
                },
                "inner_site_residuals": residuals,
                "interpretation": "Maximum of inner held-site residuals; conditional sensitivity, no nominal coverage guarantee.",
            }

        uncertainty, upin = _publish(f"tobacco-{site}-uncertainty", calibration)
        for q, one, post in zip(
            held, seq["issues"], measured["observations"], strict=True
        ):
            edit = q["edit"]
            observed = means(tob, edit)
            for m in ("parent", "direct", "forecast", "measured"):
                value = (
                    parents["tobacco"][edit]
                    if m == "parent"
                    else post["value"]
                    if m == "measured"
                    else one["routes"][m]["value"]
                )
                row = losses(value, observed, parent)
                width = np.array(uncertainty["halfwidth"][m])
                log = np.array(row["forecast_log"])
                row.update(
                    edit=edit,
                    site=site,
                    route=m,
                    issue_sha256={"parent": pin, "measured": mpin}.get(m, seq_pin),
                    uncertainty_sha256=upin,
                    log_sensitivity=[(log - width).tolist(), (log + width).tolist()],
                    fallback=post["fallback"] if m == "measured" else None,
                    measured_enrichment=q["enrichment"],
                    forecast_enrichment=one["predicted_enrichment"],
                    assay=tob["contexts"][edit],
                )
                tobacco.append(row)
    gall_rows = []
    for e in gall_issue["assignments"]:
        row = losses(gall_issue["predictions"][e], means(gall, e), base)
        alternate = [x["omit_row_15"] for x in gall["contexts"]["base"]]
        row.update(
            edit=e,
            issue_sha256=gpin,
            route="parent fallback",
            fallback_reason=gall_issue["reason"],
            assay=gall["contexts"][e],
            parent_assay=gall["contexts"]["base"],
            sensitivity_omit_base_row15=losses(alternate, means(gall, e), alternate),
            prediction_interval=None,
        )
        gall_rows.append(row)
    summaries = {}
    for m in ("parent", "direct", "forecast", "measured"):
        rows = [r for r in tobacco if r["route"] == m]
        summaries[m] = {}
        for k in ("abs_log", "abs_native"):
            summaries[m][k + "_site"] = np.mean(
                [
                    np.mean([r[k] for r in rows if r["site"] == s], axis=0)
                    for s in site_ids
                ],
                axis=0,
            ).tolist()
            summaries[m][k + "_allele"] = np.mean([r[k] for r in rows], axis=0).tolist()
        summaries[m]["fallback"] = sum(bool(r["fallback"]) for r in rows)
        summaries[m]["directions"] = [
            {
                key: sum(r["direction"][i] == key for r in rows)
                for key in ("correct", "incorrect", "unresolved")
            }
            for i in range(2)
        ]
    return {
        "tobacco": tobacco,
        "tobacco_summary": summaries,
        "Gallionella": gall_rows,
        "base_vs_WT": losses(means(gall, "WT"), base, means(gall, "WT")),
        "Gallionella_panel_abs_log": np.mean(
            [r["abs_log"] for r in gall_rows], axis=0
        ).tolist(),
        "independent_units": "six tobacco sites with nine nested alleles and one shared-background Gallionella panel",
        "parent_assay": tob["contexts"]["NtRbcL"],
        "A369V_diagnostic": tob["contexts"]["A369V"],
        "biological_doob_calls": 0,
    }
