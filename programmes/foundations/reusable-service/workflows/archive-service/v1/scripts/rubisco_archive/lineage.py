# SPDX-License-Identifier: CC-BY-4.0
"""Reconstruct the original lab census, batch chronology, equal-budget choices and lineage counterexample."""
from collections import Counter
import csv
from decimal import Decimal as D
from hashlib import sha256
import json
from math import isclose

from empirical_lawhood.adapters.physical.rubisco_kinetics.lineage_attempts import link_attempts,source_rows
from empirical_lawhood.domains.rubisco.archive_investigations.lineage import Attempt,budgeted_batches
from .files import digest,source_fact,write_csv,write_json


def read_csv(p):
    with p.open(encoding="utf-8-sig",newline="") as f:
        return list(csv.DictReader(f))


def run(source,register,output,*,baseline):
    cache=source/"public-cache/data/rubisco_library.csv"
    if digest(cache)!="5e3116dbf5aa4cdc77b01b326e291170692eac1032c9dc8e8db8e1e69690acdf":
        raise ValueError("Unexpected library revision")
    lib=read_csv(cache)
    key=lambda r:(r["identifier"],r["internal_id"])
    lab={key(r):r for r in lib if r["from_lab"]}
    stagefile=source/"articles/fast_formII_clusters_expansion.csv"
    expansion={key(r):r for r in read_csv(stagefile)}
    if sum(r["expanded"]=="1" for r in expansion.values())!=44:
        raise ValueError("Incomplete native expansion membership")
    files=[source/f"supplements/pnas.2501433122.sd0{i}.xlsx" for i in (2,3)]
    raw,corrected=[source_rows(p.read_bytes(),i) for i,p in zip((2,3),files,strict=True)]
    linked=link_attempts(raw,corrected)
    roster,raw_rows,III=[],[],[]
    for r,reads in linked:
        k=key(r)
        v=lab[k]
        if r["form"]!=v["form"] or bool(r["rate_lab_corrected"])!=bool(v["rate_lab_corrected"]):
            raise ValueError(f"Source mismatch at {k}")
        rate=v["rate_lab_corrected"]
        if rate and not isclose(float(rate),float(r["rate_lab_corrected"]),rel_tol=1e-10):
            raise ValueError("Workbook and code release rates differ")
        flag=bool(v["active<0.5s-1"])
        if flag!=bool(r["active<0.5s-1"]):
            raise ValueError("Discordant threshold flag")
        membership=expansion.get(k,{})
        batch=("ancestral reconstruction" if k[1].startswith("ANC_") else
               "fast clade expansion" if membership.get("expanded")=="1" else "broad survey")
        disposition="numeric" if rate else "below 0.5" if flag else "unreported"
        row=dict(identifier=k[0],internal_id=k[1],species=v["species"],form=v["form"],stage=batch,
              cluster=membership.get("cluster",""),seed=membership.get("cluster_seed",""),turnover_s_inv=rate,
              workbook_rate=r["rate_lab_corrected"],low_flag="1" if flag else "",reported_count=r["N"],
              distinct_assay_names=len({a["assay_name"] for a in reads}),raw_readings=len(reads),
              disposition=disposition,source_cell=f"Supplementary_Data_3!A{r['source_row']}:L{r['source_row']}",
              raw_source_rows="|".join(str(a["source_row"]) for a in reads),
              preparation_id="not supplied separately from assay name",information_cutoff="public retrospective batch")
        roster.append(row)
        if r["form"]=="Form 3":
            III.append(row)
        for a in reads:
            raw_rows.append(dict(identifier=k[0],internal_id=k[1],assay=a["assay_name"],raw_rate=a["raw_rate"],
                norm_to_R_rubrum=a["norm_rate (norm by R rubrum)"],corrected_rate=rate,form=r["form"],
                source_row=a["source_row"],rate_unit="s^-1 at 30 C"))
    if {key(r) for r in roster}!=set(lab) or len(raw_rows)!=809:
        raise ValueError("Raw/assigned census differs")
    write_csv(output/"assay-stage-roster.csv",roster)
    write_csv(output/"form-iii-attempts.csv",III)
    write_csv(output/"raw-assays.csv",sorted(raw_rows,key=lambda r:r["source_row"]))
    stages=("broad survey","fast clade expansion","ancestral reconstruction")
    def attempt(row,stage=None):
        return Attempt(row["identifier"],row["internal_id"],stage or row["stage"],
                       D(row["turnover_s_inv"]) if row["turnover_s_inv"] else None,bool(row["low_flag"]))
    batches=[[attempt(r) for r in roster if r["stage"]==stage] for stage in stages]
    plan=budgeted_batches(batches,D(30))
    if [v["assigned_slots"] for v in plan]!=[423,44,2] or plan[1]["numeric"]!=38:
        raise ValueError("Mismatch with published batch sizes and soluble/active expansion")
    choices=[dict(policy="authors: diversify, then expand, then ancestors",**r) for r in plan]
    # An equal-slot counterfactual fixed using identifiers, never selecting on the unrevealed expansion rates.
    order=lambda text:sha256(("de-pins.archive-choice.v1/"+text).encode()).hexdigest()
    expansion_batch=sorted(batches[1],key=lambda a:order(a.enzyme))
    missing=sorted((r for r in III if r["disposition"]=="unreported"),key=lambda r:order(r["identifier"]))
    probe=Attempt(missing[0]["identifier"],"disposition."+missing[0]["internal_id"],stages[1],None)
    counter=budgeted_batches([batches[0],expansion_batch[:-1]+[probe]],D(30))
    choices.extend(dict(policy="43 expansion + 1 Form III disposition return",**r) for r in counter)
    write_csv(output/"search-decisions.csv",choices)
    bykey={key(r):r for r in roster}
    idx,= [k for k,v in expansion.items() if v["oxygen_sensitivity"].strip('"').lower()=="strictly aerobic"]
    v,r=expansion[idx],bykey[idx]
    write_json(output/"environment-versus-ancestry.json",dict(identifier=idx[0],internal_id=idx[1],species=v["species"],
        prior_clade=v["cluster"],environment=v["oxygen_sensitivity"],source=v["reference"],
        working_predictions="Fast-clade rule >15/s; strict-aerobe-only exclusion rule <=15/s; retrospective test",
        assay_rate_s_inv=r["turnover_s_inv"],source_cell=r["source_cell"],
        interpretation="Host oxygen requirement fails as an exclusion rule for a fast isolated enzyme. Native expression of this form at environmental oxygen was not measured."))
    coverage=json.loads((baseline/"coverage.json").read_bytes())
    counts=Counter(r["disposition"] for r in III)
    raw_counts={d:sum(r["raw_readings"] for r in III if r["disposition"]==d) for d in counts}
    lit=[r["identifier"] for r in lib if r["form"]=="Form 3" and r["from_literature"] and not r["from_lab"] and r["rate_lit_30deg"]]
    if (counts!=Counter(numeric=5,unreported=85,**{"below 0.5":15}) or raw_counts!={"numeric":8,"unreported":0,"below 0.5":4}
            or len(lit)!=2 or (coverage["eligible_at_60_percent"],coverage["measured_enzymes"])!=(283,440)):
        raise ValueError("Independent Form III or coverage controls failed")
    summary=dict(form_III=dict(counts),raw_form_III=raw_counts,lab_assignments=len(roster),raw_rows=len(raw_rows),
        additional_literature_ids=lit,measured_with_eligible_neighbour=[283,440],historic_batches=plan,
        budget_comparison=counter[-1],replaced_expansion_id=expansion_batch[-1].enzyme,
        unresolved_return=probe.enzyme,threshold_s_inv=30,
        restriction="Survey and later public outcomes were previously exposed. A new disposition or matched preparation for the chosen candidate is unavailable. No within-batch order or prospective hit claim.",
        sources=[source_fact(p,loc) for p,loc in zip([*files,cache,stagefile,source/"articles/PMC12663927.1.xml"],
        ["809 assay rows","469 lab roster rows","frozen lab/literature library","native cluster_seed and expanded flags","Figs 2–4 and variant selection"],strict=True)])
    write_json(output/"lineage-summary.json",summary)
    return summary
