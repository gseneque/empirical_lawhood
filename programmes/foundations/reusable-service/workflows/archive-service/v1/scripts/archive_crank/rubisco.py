# SPDX-License-Identifier: CC-BY-4.0
"""Enzyme, recipient-line and archive-selection decision rules."""
from collections import Counter, defaultdict
from decimal import Decimal as D
from itertools import combinations, product
import json

import numpy as np
from empirical_lawhood.domains.rubisco.archive_investigations.specificity import Interval
from probe_archive_reach import CONTENT, DRY_WEIGHT
from .common import above, case, number
from .oxygen import assay_control


def joint(ctx, row, g, s, error, per_site=True):
    def scaled(prefix, threshold):
        lower, upper = (row[prefix+"_lower"],row[prefix+"_upper"]) if error else (row[prefix+"_ratio"],)*2
        if not lower or (prefix=="t" and per_site and row["site_normalized"]!="True"):
            return None
        denom = D(str(threshold))
        return Interval(D(lower)/denom, D(upper)/denom if upper else None)
    verdict = ctx.call("joint", scaled("t",g), scaled("s",s))
    return {"ADVANCE":True,"FAIL":False,"UNRESOLVED":None}[verdict]


def r1a(ctx):
    rows = [r for r in ctx.rows("specificity") if (r["parent"],r["candidate"]) in (
        ("spreitzer2.wt","spreitzer2.abso"),("spreitzer2.penta","spreitzer2.penta-abso"))]
    if len(rows)!=2:
        raise ValueError("The two immediate-parent loop comparisons are required")
    by_parent = {r["parent"]:r for r in rows}
    interaction = {x: str(D(by_parent["spreitzer2.penta"][x])/D(by_parent["spreitzer2.wt"][x]))
                   for x in ("t_ratio","s_ratio")}
    for r in rows:
        for g,s,e in product(ctx.p["turnover_ratios"],ctx.p["specificity_ratios"],ctx.p["reported_errors"]):
            yield case(f"{r['candidate']}/{g}/{s}/{e}",r["candidate"],r["source_locator"],
                       joint(ctx,r,1,1,e),joint(ctx,r,g,s,e),required_gain=g,required_specificity=s,
                       marginal_errors=e,turnover=r["t_ratio"],specificity=r["s_ratio"],
                       turnover_interval=[r["t_lower"],r["t_upper"]],specificity_interval=[r["s_lower"],r["s_upper"]],
                       interaction_ratio_of_ratios=interaction)


def r1b(ctx):
    from rubisco_archive.oxygen import controls as parse_controls
    model = assay_control(ctx)
    pga=Interval(D(12),D(12))
    controls=ctx.rows("product_controls")
    if [str(s["accepted"]) for s in parse_controls()]!=[r["accepted"] for r in controls]:
        raise ValueError("Replay of gas, source and preparation checks disagrees with the original")
    for control in controls:
        name=control["control"]
        pgly=Interval(D(0) if name=="upper-bound" else D(2),D(2))
        observed=ctx.call("mixed_products",pga,pgly,D(10),D(200),D(1),D(1),calibrated=name in ("changed","upper-bound"))
        bounds=([str(observed.low),str(observed.high) if observed.high is not None else ""] if observed else ["",""])
        if bounds!=[control["specificity_lower"],control["specificity_upper"]]:
            raise ValueError("Failed mixed-product calibration control")
    for r in ctx.rows("specificity"):
        g,s=ctx.p["turnover_ratio"],ctx.p["specificity_ratio"]
        final=joint(ctx,r,g,s,1)
        mass = r["site_normalized"]!="True" and bool(r["t_ratio"])
        bounds = [str(D(r[k])/D(str(g))) if r[k] else None for k in ("t_lower","t_upper")] if mass else None
        missing=[]
        if not r["t_ratio"]:
            missing.append("saturated turnover on a matched preparation")
        elif mass:
            missing.append("active sites per mass on both preparations")
        elif above(number(r["t_lower"]),number(r["t_upper"]),g) is None:
            missing.append("more precise matched per-site turnover")
        if above(number(r["s_lower"]),number(r["s_upper"]),s,inclusive=True) is None:
            missing.append("calibrated paired productive-gas specificity")
        yield case(r["parent"]+"/"+r["candidate"],r["candidate"],r["source_locator"],
                   joint(ctx,r,g,s,0),final,source_unit=r["turnover_unit"],break_even_site_ratio_interval=bounds,
                   sufficient_for_possible_admission=missing if final is None else [],
                   sufficient_for_exclusion="one supported endpoint below its gate" if final is None else "already decided",
                   product_design_controls=controls if r["candidate"]=="spreitzer2.abso" else None,
                   conditional_model_control=model if r["candidate"]=="spreitzer2.abso" else None)


# Table S2 and S4, Mao accepted proof (locked with the study). Measurements are means and marginal SE.
CONTENT_SE={"Sb":(1,1,1),"Nt":(1,2,1),"Os":(1,2,1),"Lg":(1,2,1),"Cr":(1,7,6)}
DRY_SE={"Sb-2":.3,"Nt-2":.9,"Os-2":.8,"Lg-2":4.3,"Cr-1":2.6}
S4={
    "Sb-2":((3.5,.2,4.1,.2,.86,.01),(4.8,.2,6.2,.2,.77,.01)),
    "Nt-2":((5.9,.3,6.5,.3,.94,.02),(8.1,.6,9,.8,.89,.02)),
    "Os-2":((13.7,.8,14,.7,.98,.03),(20.4,.2,21.7,.3,.94,.01)),
    "Lg-2":((11.5,.9,12.7,1.1,.91,.01),(14.2,.6,17.4,.9,.82,.02)),
    "Cr-1":((26.2,.8,30.5,.9,.86,.03),(27.2,.6,32.9,1,.83,.01)),
}


def interval(value, err, width):
    return [value-width*err,value+width*err]


def order(x,y):
    if x[0] > y[1]:
        return True
    if x[1] < y[0]:
        return False
    return None


def r2a(ctx):
    rows=ctx.rows("lines")
    for stage in ctx.p["stages"]:
        i=("32-day","pre-bolting").index(stage)
        for e in ctx.p["reported_errors"]:
            by_line={}
            for r in rows:
                line=r["line"]
                donor,j=line.split("-")
                content=interval(CONTENT[donor][int(j)-1]/100,CONTENT_SE[donor][int(j)-1]/100,e)
                k=interval(float(r["turnover_s_inv"]),float(r["turnover_se"]),e)
                vi,sei,vt,set_,act,sea=S4[line][i]
                assembled=np.multiply(k,content)
                by_line[line]=[k,assembled,np.multiply(assembled,interval(act,sea,e)),interval(vi,sei,e),
                               interval(vt,set_,e),interval(float(r["vcmax_umol_m2_s"]),float(r["vcmax_se"]),e)]
            for a,b in combinations(by_line,2):
                values=[order(x,y) for x,y in zip(by_line[a],by_line[b],strict=True)]
                obs=values[-1]
                def agrees(x):
                    return x==obs if x is not None and obs is not None else None
                yield case(f"{a}/{b}/{stage}/{e}",a+"/"+b,"Mao Tables 1,2,S2,S4",agrees(values[0]),agrees(values[2]),
                           lines=[a,b],stage=stage,reported_errors=e,capacity_comparison=values,
                           comparison_order=["turnover","times_content","times_activation","initial_activity","total_activity","leaf_Vcmax"],
                           stage_limit="content measured at 32 days; pre-bolting calculation uses that content as a sensitivity")
    p=ctx.p
    ratio=p["potato_parent_turnover"]/p["potato_candidate_turnover"]
    yield case("potato-pS3","pS3/pS1","Martin-Avila host control",True,None,break_even=ratio,
               approximate_reported_abundance=p["potato_abundance_ratio"],reason="rounded abundance near break-even")
    for r in ctx.rows("host"):
        if r["study"]=="Mao2026" and r["line_or_construct"] in ("Gm","Pl","Pt","Syn"):
            yield case("failed-"+r["line_or_construct"],r["line_or_construct"],"Mao complementation",None,None,
                       reason="no complemented line for a ranking")


def r2b(ctx):
    donors=tuple(CONTENT)
    linked=ctx.parents.get("R2a",[])
    representatives=sorted({line for r in linked for line in r.get("lines",[])})
    for indexes in product(range(3),repeat=len(donors)):
        lines=[f"{d}-{j+1}" for d,j in zip(donors,indexes,strict=True)]
        means=[CONTENT[d][j] for d,j in zip(donors,indexes,strict=True)]
        errs=[CONTENT_SE[d][j] for d,j in zip(donors,indexes,strict=True)]
        for e in ctx.p["reported_errors"]:
            ranges=[interval(v,se,e) for v,se in zip(means,errs,strict=True)]
            possible=[lines[i] for i,r in enumerate(ranges) if r[1]>=max(v[0] for j,v in enumerate(ranges) if i!=j)]
            top=[line for line,v in zip(lines,means,strict=True) if v==max(means)]
            yield case("/".join(lines)+f"/{e}","/".join(lines),"Mao Table S2",
                       len(top)==1,len(possible)==1,lines=lines,mean_winners=top,possible_winners=possible,
                       reported_errors=e,previous_representatives=representatives,
                       pair_orders={f"{lines[i]}/{lines[j]}":order(ranges[i],ranges[j]) for i,j in combinations(range(5),2)})


def r2c(ctx):
    for r in ctx.parents["R2b"]:
        e=r["reported_errors"]
        if e not in ctx.p["reported_errors"]:
            continue
        for ratio in ctx.p["wt_retention"]:
            winners=r["possible_winners"]
            bounds=None
            if all(line in DRY_WEIGHT for line in winners):
                wt=interval(88,2.1,e)
                bounds=[min(DRY_WEIGHT[k]-e*DRY_SE[k] for k in winners)/wt[1],
                        max(DRY_WEIGHT[k]+e*DRY_SE[k] for k in winners)/wt[0]]
            yield case(r["assignment"]+f"/{ratio}",r["unit"],"Mao Table S3",None,
                       above(*bounds,ratio,inclusive=True) if bounds else None,selected_lines=winners,
                       fraction_of_WT=bounds,required_fraction=ratio,reported_errors=e,
                       all_competitors_measured=all(line in DRY_WEIGHT for line in r["lines"]))


def r4a(ctx):
    summary=json.loads(ctx.file("lineage_summary").read_bytes())
    roster=ctx.rows("lineage")
    batch=[r for r in roster if r["stage"]=="fast clade expansion"]
    displaced,=[r for r in batch if r["identifier"]==summary["replaced_expansion_id"]]
    probe=summary["unresolved_return"]
    probing,=[r for r in roster if r["identifier"]==probe]
    if len(batch)!=ctx.p["slots"] or len({r["identifier"] for r in batch})!=len(batch) or probe in {r["identifier"] for r in batch} or probing["turnover_s_inv"]:
        raise ValueError("Changed fixed batch or explorer disposition")
    rate=D(displaced["turnover_s_inv"])
    thresholds=set(map(lambda x:D(str(x)),ctx.p["thresholds_s_inv"]))|{rate}
    if ctx.p["include_rate_breakpoints"]:
        thresholds.update(D(r["turnover_s_inv"]) for r in roster if r["turnover_s_inv"])
    for h in sorted(thresholds):
        lost=int(rate>h)
        yield case(str(h),"44-slot expansion","de Pins assigned follow-up",None,above(-lost,1-lost),
                   net_hit_bounds=[-lost,1-lost],threshold=str(h),displaced=displaced["identifier"],probe=probe,
                   displaced_rate=str(rate),shared_assignments=len(batch)-1,
                   shared_uncounted=sum(not r["turnover_s_inv"] and r!=displaced for r in batch),
                   observed_batch_hits=sum(D(r["turnover_s_inv"])>h for r in batch if r["turnover_s_inv"]))


def r4b(ctx):
    rows=ctx.rows("lineage")
    desired={r["identifier"] for r in rows}
    seq=defaultdict(list)
    key=None
    for line in ctx.file("alignment").read_text().splitlines():
        if line.startswith(">"):
            key=line[1:].split()[0]
        elif key in desired:
            seq[key].append(line.strip())
    arrays={k:np.frombuffer("".join(v).encode(),dtype=np.uint8) for k,v in seq.items()}
    multiplicity=Counter(arr.tobytes() for arr in arrays.values())
    ref=arrays[ctx.p["reference"]]
    early={r["identifier"] for r in rows if r["stage"]=="broad survey" and r["identifier"] in arrays}
    earlier=np.array([arrays[k] for k in sorted(early)])
    counts=Counter((r["identifier"],r["internal_id"]) for r in ctx.rows("raw_assays"))
    edges=ctx.p["identity_edges"]
    assigned=[]
    for r in rows:
        key=r["identifier"]
        arr=arrays.get(key)
        ix=None
        comparable=0
        nearest=None
        if arr is not None:
            common=(arr!=45)&(ref!=45)
            comparable=int(common.sum())
            if comparable>=ctx.p["minimum_comparable_residues"]:
                identity=float(np.mean(arr==ref))  # authors count all aligned columns, including shared gaps
                ix=min(len(edges)-2,int(np.searchsorted(edges,identity,side="right")-1))
                if r["stage"]!="broad survey" and key not in early:
                    nearest=float(np.mean(earlier==arr,axis=1).max())
        n=counts[key,r["internal_id"]]
        if n!=int(r["raw_readings"]):
            raise ValueError("Raw assay join changed")
        assigned.append((r,ix,comparable,nearest,n))
    strata=Counter((r["stage"],r["form"],ix) for r,ix,*_ in assigned)
    for r,ix,shared,nearest,n in assigned:
        stratum=(r["stage"],r["form"],ix)
        yield case(r["internal_id"],r["identifier"],r["source_cell"],None,
                   bool(r["turnover_s_inv"]) if ix is not None else None,
                   identity_bin=edges[ix:ix+2] if ix is not None else None,comparable_columns=shared,
                   best_earlier_survey_identity=nearest,form=r["form"],batch=r["stage"],raw_count=n,
                   threshold_flag=bool(r["low_flag"]),cluster=r["cluster"],stratum_n=strata[stratum],
                   assignments_with_same_sequence=multiplicity[arr.tobytes()] if arr is not None else None,
                   sparse=strata[stratum]<ctx.p["minimum_stratum"],missing_disposition=r["disposition"]=="unreported")


def rh0(ctx):
    data=json.loads(ctx.file("potato").read_bytes())
    if (ctx.p["turnover_ratio"],ctx.p["specificity_ratio"])!=(1,1):
        raise ValueError("The exposed potato service is available only at its original joint thresholds")
    ids=tuple(r["unit"] for r in data["rows"])
    stages=("setup","acquisition","fit","validation","online","audit","storage","recovery","fallback")
    for endpoint,field in (("point_gate","specificity_first_reads"),("marginal_rectangle","rectangle_reads"),
                           ("both_quantities","quantitative_reads_both_policies")):
        required=data[field]
        candidates={}
        for policy,count in (("staged",required),("full",data["all_endpoint_reads"])):
            costs=dict.fromkeys(stages,None)
            costs["acquisition"]=count
            candidates[policy]=dict(assigned_ids=ids,price_unit="endpoint reads",costs=costs,intervals={"decision":None},
                independently_delivered_uses=0,matched_service=False)
        ledger=ctx.call("cost",candidates,{"decision":0},assigned_ids=ids,price_unit="endpoint reads",uses=ctx.p["uses"])
        yield case(endpoint,"three paired potato contrasts","archived potato service",None,required<=ctx.p["endpoint_budget"],
                   original_assigned=data["assigned_external"],paired=len(ids),read_budget=ctx.p["endpoint_budget"],
                   retrospective_reads={"staged":required,"full":data["all_endpoint_reads"]},
                   exposed_panel=data["rows"],prospective_comparison=ledger,physical_price=data["measurement_price"],
                   enzyme_pairs_unresolved=sum(r["after"] is None for r in ctx.parents["R1b"]),
                   search_slots=sorted({r["unit"] for r in ctx.parents["R4a"]}),
                   lineage_assignments=len(ctx.parents["R4b"]),unknown_lineage_yield=True)
