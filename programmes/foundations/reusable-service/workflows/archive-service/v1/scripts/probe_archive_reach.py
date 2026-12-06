# SPDX-License-Identifier: CC-BY-4.0
"""Read-only feasibility checks for the two archive reach assessments."""

import argparse
import csv
import hashlib
import itertools
import json
import math
import re
import subprocess
from collections import Counter
from pathlib import Path
from statistics import mean


ROOT = Path("/media/chevre/EL/empirical-lawhood/artifacts")

# Mao et al., accepted proof, Table S2, physical PDF page 45. Rows 1, 2, 3
# for each foreign donor. Use hundredths of g/m² to preserve printed ties.
CONTENT = {
    "Sb": (11, 18, 14),
    "Nt": (10, 12, 8),
    "Os": (36, 51, 35),
    "Lg": (7, 52, 16),
    "Cr": (87, 48, 39),
}
# Table S3, physical PDF page 46, dry weight of each representative in mg.
# The controls are outside the five-foreign-donor comparison.
DRY_WEIGHT = {"Sb-2": 2.4, "Nt-2": 4.8, "Os-2": 11.1, "Lg-2": 33.6, "Cr-1": 52.3}


def checked_file(path, expected_sha256):
    with path.open("rb") as stream:
        actual = hashlib.file_digest(stream, "sha256").hexdigest()
    if actual != expected_sha256:
        raise ValueError(f"Input revision changed: {path} (SHA-256 {actual})")
    return path


def read_table(path):
    with path.open(encoding="utf-8-sig", newline="") as stream:
        return list(csv.DictReader(stream))


def rubisco(root):
    checked_file(
        root / "sources/2026-11-30/articles/mao-accepted.pdf",
        "15f5666f04e2883601eb4be8edb894122b3a5d074e0cbe49ece9bacde37e7f03",
    )
    donors = list(CONTENT)
    first = Counter()
    growth_observed_for_winner = Counter()
    complete_growth_choices = 0
    tied = 0
    events_by_donor = [
        [(donor, f"{donor}-{i}", value) for i, value in enumerate(CONTENT[donor], start=1)]
        for donor in donors
    ]
    for choice in itertools.product(*events_by_donor):
        maximum = max(value for _, _, value in choice)
        winners = [(donor, line) for donor, line, value in choice if value == maximum]
        complete_growth_choices += all(line in DRY_WEIGHT for _, line, _ in choice)
        if len(winners) == 1:
            donor, line = winners[0]
            first[donor] += 1
            if line in DRY_WEIGHT:
                growth_observed_for_winner[line] += 1
        else:
            tied += 1
    host_rows = read_table(checked_file(
        root / "host-transfer/20261201-archive-01/mao-native-kinetics-leaf.csv",
        "d91868952d7d43d653978938c70082d5f4cafd457bb99e57b332da0bc30141a5",
    ))
    if len(host_rows) != len(DRY_WEIGHT) or {r["line"] for r in host_rows} != set(DRY_WEIGHT):
        raise ValueError("The five Table S3 lines do not match the retained kinetics panel")
    return {
        "printed_content_means_g_m2": {d: [x / 100 for x in CONTENT[d]] for d in donors},
        "event_assignments": sum(first.values()) + tied,
        "sole_highest_printed_mean": {d: first[d] for d in donors},
        "tied_highest_printed_mean": tied,
        "choices_with_dry_mass_for_sole_winner": sum(growth_observed_for_winner.values()),
        "choices_by_sole_winner_with_dry_mass": dict(growth_observed_for_winner),
        "choices_with_dry_mass_for_all_five_events": complete_growth_choices,
        "selected_lines": {
            r["line"]: {
                "turnover_per_site_s": float(r["turnover_s_inv"]),
                "vcmax_umol_m2_s": float(r["vcmax_umol_m2_s"]),
                "dry_weight_mg": DRY_WEIGHT[r["line"]],
            }
            for r in host_rows
        },
    }


def gap_comparison(root):
    table = read_table(checked_file(
        root / "resolved-gap/20261201-archive-01/held-temperature-comparison.csv",
        "38f17f16e886da69505f9d8ea1a9424b450b07e4bc9164e51f2cabdd8f9cad01",
    ))
    (calibration,) = [r for r in table if r["calibration_exposure"] == "low-T calibration"]
    held = [r for r in table if r["calibration_exposure"] == "held temperature"]
    branches = [
        ("low_branch_meV", "experimental_pi_meV"),
        ("high_branch_meV", "experimental_sigma_meV"),
    ]
    x = [float(calibration[branch]) for branch, _ in branches]
    y = [float(calibration[observation]) for _, observation in branches]
    common = max(0.0, sum(a * b for a, b in zip(x, y)) / sum(a * a for a in x))
    errors = [abs(common * float(row[branch]) - float(row[observation]))
              for row in held for branch, observation in branches]
    return {
        "calibration_K": float(calibration["T_K"]),
        "held_temperatures": len(held),
        "common_factor": common,
        "common_held_MAE_meV": mean(errors),
        "two_factor_held_MAE_meV": mean(float(r["low_temperature_calibrated_error_meV"]) for r in held),
    }


def material_sheets(root, accessions):
    pdf = checked_file(
        root / "sources/20261201/bercx-preprint-with-supplement.pdf",
        "b84cb9f54870bcbd786dfc1968f25cd001a300ddeb7734c2be4aa3fb078a972f",
    )
    pages = subprocess.check_output(["pdftotext", "-q", "-layout", str(pdf), "-"]).decode().split("\f")
    sheets = {}
    for number, page in enumerate(pages, start=1):
        source = re.search(r"(?m)^ *Source database +(\w+)-(\w+)\b", page)
        if source is None:
            continue
        accession = f"{source[1].upper()}:{source[2]}"
        if accession not in accessions:
            continue
        if accession in sheets:
            raise ValueError(f"Duplicate material sheet for {accession}")
        (anisotropic,) = re.findall(r"Anisotropic Tc \[K\] +([\d.]+)", page)
        (experimental,) = re.findall(r"Experimental Tc \[K\] +([^\r\n]+)", page)
        cell = experimental.strip()
        assessment = "blank"
        if cell != "-":
            interval = re.fullmatch(r"([\d.]+)(?:-([\d.]+))? +\[\d+\]", cell)
            if interval is None:
                raise ValueError(f"Unrecognised experimental interval for {accession}: {cell}")
            lower = float(interval[1])
            upper = float(interval[2] or interval[1])
            if upper < lower:
                raise ValueError(f"Reversed interval for {accession}: {cell}")
            if lower > 5:
                assessment = "above"
            elif upper <= 5:
                assessment = "at_or_below"
            else:
                assessment = "straddles"
        sheets[accession] = {
            "pdf_page": number,
            "anisotropic_K": float(anisotropic),
            "experimental_cell": cell,
            "reported_vs_5_K": assessment,
        }
    if set(sheets) != accessions:
        raise ValueError(f"Missing material sheets for {sorted(accessions - set(sheets))}")
    return sheets


def solver_to_specimen(root):
    table = read_table(checked_file(
        root / "eigenvalue-audit/20261201/temperature-endpoints.csv",
        "9bafc675035e837a0a8fe74417c0d8623beaf7a3b23e229473f2fc659aa80e46",
    ))
    stops = read_table(checked_file(
        root / "mesh-stopping/20261201-archive-01/early-stop-checks.csv",
        "c8defa36c91270b7cfb2aea3119788346d4cb94d7709e236f2c6baa3537840f2",
    ))
    native = [r for r in stops if r["source"] == "EPW-native" and r["rule"] == "Tc" and r["stop_Tc_K"]]
    finer = {r["material"]: r for r in native if int(r["heldout_completed"]) > 0}
    crossings = {r["material"]: r for r in table if r["early_AD_K"] and r["crossing_Tc_K"]
                 and float(r["early_AD_K"]) <= 5 < float(r["crossing_Tc_K"])}
    shared = finer.keys() & crossings.keys()
    sheets = material_sheets(root, shared)
    for accession in shared:
        row = crossings[accession]
        sheets[accession].update({
            "formula_as_archived": row["formula"],
            "held_finer_jobs": int(finer[accession]["heldout_completed"]),
            "early_AD_K": float(row["early_AD_K"]),
            "chosen_AD_K": float(row["chosen_AD_K"]),
            "isotropic_crossing_K": float(row["crossing_Tc_K"]),
            "completed_anisotropic": row["completed_anisotropic_job"] == "True",
        })
    return {
        "native_tolerance_pass": len(native),
        "with_finer_return": len(finer),
        "cheap_to_isotropic_upward_crossings": len(crossings),
        "accessions_in_both": len(shared),
        "anisotropic_above_5_K": sum(r["anisotropic_K"] > 5 for r in sheets.values()),
        "experimental_fields_vs_5_K": dict(Counter(r["reported_vs_5_K"] for r in sheets.values())),
        "source_sheets": sheets,
    }


def superconductivity(root):
    catalogue = read_table(checked_file(
        root / "sources/20261201/supercon-2018.csv",
        "b34a955cc59f7a1556bc92c4b9db559bfd634c03227b7e95337a2e5d69227dd6",
    ))
    temperatures = [float(row["Tc"]) for row in catalogue]
    if any(not math.isfinite(t) for t in temperatures):
        raise ValueError("Unexpected nonfinite catalogue temperature")
    links = read_table(checked_file(
        root / "specimen-identity/20261201-archive-01/structure-links.csv",
        "76581ca3217ac26e2419097deeb1edfae082dd19dd753b06643c04e13bb15aba",
    ))
    mp = [r for r in links if r["dataset"] == "MP"]
    return {
        "SuperCon_2018": {
            "columns": list(catalogue[0]),
            "entries": len(temperatures),
            "maximum_K": max(temperatures),
            "at_least_293_K": sum(t >= 293 for t in temperatures),
        },
        "MP_link_roster": {
            "rows": len(mp),
            "distinct_named_files": len({r["matched_cif"] for r in mp if r["matched_cif"]}),
            "distinct_source_hashes": len({r["cif_sha256"] for r in mp if r["cif_sha256"]}),
            "synthetically_doped": sum(r["synthetically_doped"] == "True" for r in mp),
        },
        "MgB2_one_junction": gap_comparison(root),
        "solver_to_specimen": solver_to_specimen(root),
    }


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--artifacts", type=Path, default=ROOT, help="Parent of the two portfolio directories")
    args = parser.parse_args()
    results = {
        "rubisco": rubisco(args.artifacts / "rubisco-portfolio"),
        "superconductivity": superconductivity(args.artifacts / "superconductivity-portfolio"),
    }
    print(json.dumps(results, indent=2, sort_keys=True, allow_nan=False))
