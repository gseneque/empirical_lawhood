# SPDX-License-Identifier: MPL-2.0
"""Source-only endpoint and reading-policy comparisons on exposed published assays."""

from decimal import Decimal
import re

from .transfer_assessment import observations_from_bytes, table
from .wilson2017 import _reported, _TableParser, decode_wilson2017_html


def _ratio(pair):
    return Decimal(pair["mutant"]) / Decimal(pair["parent"])


def potato_service(rows):
    reports = []
    for name, row in rows.items():
        if row["study"] != "potato":
            continue
        t, s = row["turnover"], row["specificity"]

        def limits(pair):
            m, p, sd, sp = (
                Decimal(pair[k]) for k in ("mutant", "parent", "mutant_SD", "parent_SD")
            )
            if min(m - sd, p - sp) <= 0:
                raise ValueError("a one-SD rectangle crosses the log-ratio boundary")
            return (m - sd) / (p + sp), (m + sd) / (p - sp)

        tl, th = limits(t)
        sl, sh = limits(s)
        reports.append(
            {
                "unit": name,
                "joint_on_means": _ratio(t) > 1 and _ratio(s) >= 1,
                "specificity_first_reads": 1 + int(_ratio(s) >= 1),
                "rectangle_reads": 1 + int(sh >= 1),
                "rectangle_decision": "FAIL"
                if sh < 1 or th <= 1
                else "PASS"
                if sl >= 1 and tl > 1
                else "UNRESOLVED",
            }
        )
    return {
        "rows": reports,
        "assigned_external": len(rows),
        "eligible_pairs": len(reports),
        "all_endpoint_reads": 2 * len(reports),
        "quantitative_reads_both_policies": 2 * len(reports),
        "specificity_first_reads": sum(r["specificity_first_reads"] for r in reports),
        "rectangle_reads": sum(r["rectangle_reads"] for r in reports),
        "measurement_price": None,
        "rectangle_scope": "reported marginal SD sensitivity; paired uncertainty unavailable",
    }


def _wilson(raw, digest):
    native = decode_wilson2017_html(raw, expected_sha256=digest)
    rows = [
        r.texts
        for r in native.rows
        if len(r.texts) == 10 and r.texts[0].startswith("Te-") and r.texts[2] == "P415A"
    ]
    (parent,) = [r for r in rows if r[0] == "Te-P415A"]
    result = []
    for r in rows:
        if r == parent:
            continue
        effects = []
        for idx in (5, 8):
            mutant, _, _ = _reported(r[idx])
            wt, _, _ = _reported(parent[idx])
            effects.append(str((mutant / wt).ln()) if mutant and wt else None)
        result.append(
            {
                "construct": r[0],
                "SSU": r[3],
                "native_row": r,
                "shared_parent": parent,
                "log_turnover_specificity": effects,
            }
        )
    if len(result) != 5:
        raise ValueError(
            "Wilson P415A-background roster differs from its five contrasts"
        )
    return {
        "rows": result,
        "replication_by_column": native.rows[3].texts,
        "independent_backgrounds": 1,
    }


def _du(raw):
    a, b = (table(raw, t, "10.1073/pnas.260503997") for t in ("T3", "T4"))

    def contrast(rows, key, parent):
        values = [rows[key][1:3], rows[parent][1:3]]
        ratios = [
            Decimal(m.split()[0]) / Decimal(w.split()[0])
            for m, w in zip(*values, strict=True)
        ]
        return {
            "mutant": key,
            "parent": parent,
            "native_specificity_and_mass_Vc": values,
            "log_specificity": str(ratios[0].ln()),
            "log_mass_Vc": str(ratios[1].ln()),
            "site_turnover": None,
        }

    results = {}
    for edit in ("N54S", "A57V"):
        old, new = contrast(a, "L290F/" + edit, "L290F"), contrast(b, edit, "Wild type")
        results[edit] = {
            "L290F": old,
            "WT": new,
            "homogeneous": contrast(a, "Δ/" + edit, "Wild type"),
            "signed_log_specificity_background_difference": str(
                Decimal(new["log_specificity"]) - Decimal(old["log_specificity"])
            ),
        }
    return results


def _pearce(raw):
    def rows(section):
        parser = _TableParser(target_section_id=section)
        parser.feed(raw.decode())
        parser.close()
        if (
            parser.dois,
            parser.target_sections,
            parser.target_tables,
            parser.stack,
        ) != (["10.1042/BJ20060430"], 1, 1, []):
            raise ValueError("Pearce native table identity changed")
        return [r.texts for r in parser.rows]

    products, kinetics = rows("T1"), rows("T3")
    header, *observations = products[1:]
    species = kinetics[1][2:]
    (specificity,) = [r[2:] for r in kinetics if r[0] == "CO2/O2 specificity"]
    ref = {
        s: Decimal(re.fullmatch(r"(\d+)[a-z]", v)[1])
        for s, v in zip(species, specificity, strict=True)
    }
    odds = {
        s: Decimal(c.split("±")[0]) / Decimal(o.split("±")[0])
        for s, bic, oxygen, c, o, *_ in observations
        if (bic, oxygen) == ("0.01", "0.24")
    }
    if (
        len(observations) != 8
        or len(odds) != 4
        or set(odds) != set(ref)
        or header[3:5] != ("P-glycerate", "P-glycolate")
    ):
        raise ValueError("Pearce condition or product census changed")
    return {
        "native_header": header,
        "eight_native_rows": observations,
        "native_specificity": dict(zip(species, specificity)),
        "anchor": "Tobacco",
        "integration_s": 1800,
        "paired_uncertainty": None,
        "signed_log_proxy_error": {
            s: str((odds[s] / odds["Tobacco"] * ref["Tobacco"] / ref[s]).ln())
            for s in species
        },
    }


def assays(selection):
    def read(key):
        return selection.read_scientific(
            "assay." + key, use="source-assay", stage="evaluate"
        )

    _, rows = observations_from_bytes(read("potato"), read("alga"), read("hybrid"))
    if len(rows) != 16:
        raise ValueError("external assigned construct roster changed")
    scores = {}
    for name, r in rows.items():
        logs = {
            k: str(_ratio(r[k]).ln()) if k in r else None
            for k in ("turnover", "specificity", "mass_activity")
        }
        scores[name] = {
            "source": r,
            "observed_minus_zero_change_log": logs,
            "joint": None
            if None in (logs["turnover"], logs["specificity"])
            else Decimal(logs["turnover"]) > 0 and Decimal(logs["specificity"]) >= 0,
        }
    text = selection.read_scientific(
        "h287.transcription", use="secondary-interface", stage="evaluate"
    ).decode()
    endpoint_rows = [s for s in text.splitlines() if s.startswith("| ") and " | " in s]
    start = next(
        i
        for i, s in enumerate(endpoint_rows)
        if s.startswith("| Overall carboxylation")
    )
    h287 = endpoint_rows[start : start + 7]
    if len(h287) != 7 or "<0.001%" not in h287[0] or "120" not in h287[4]:
        raise ValueError("changed H287 censoring or CABP exchange transcription")
    return {
        "external": scores,
        "external_backgrounds": 2,
        "wilson": _wilson(read("wilson"), selection.entries["assay.wilson"]["sha256"]),
        "potato_policy": potato_service(rows),
        "du": _du(read("du")),
        "pearce": _pearce(read("pearce")),
        "h287": {
            "scope": "secondary transcription",
            "observations": h287,
            "primary_pdf_available": False,
        },
        "prospective_gp_units": 0,
        "joint_paired_assay_covariance": None,
    }
