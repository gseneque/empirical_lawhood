# SPDX-License-Identifier: CC-BY-4.0
"""Chronological stopping, held-family escalation and phase-qualified specimen returns."""
from collections import Counter, defaultdict
from itertools import product
import json
import math
import re
import sqlite3
import subprocess
from superconductivity_archive.screening import stratum
from .common import case, number


def sheets(ctx):
    pages=subprocess.check_output(["/usr/bin/pdftotext","-q","-layout",str(ctx.file("supplement")),"-"]).decode().split("\f")
    result={}
    for i,pg in enumerate(pages,1):
        source=re.search(r"(?m)^ *Source database +(\w+)-(\w+)",pg)
        if not source:continue
        uid=source[1].upper()+":"+source[2]
        def field(pattern):
            match=re.search(pattern+r"[ \t]+([^\r\n]+)",pg)
            return match[1].strip() if match else None
        raw=field(r"Experimental Tc \[K\]");aniso=field(r"Anisotropic Tc \[K\]")
        match=re.fullmatch(r"([\d.]+)(?:-([\d.]+))?\s+\[([\d, ]+)\]",raw or "")
        limits=[float(match[1]),float(match[2] or match[1])] if match else None
        group=re.search(r"(?m)^ *Space group +(.+?) +\((\d+)\)",pg)
        if uid in result:
            # ICSD 31084 labels two different printed compounds. Never transfer either
            # sheet's physical outcome by accession alone.
            previous=result[uid]
            result[uid]=dict(page=None,ambiguous_pages=previous.get("ambiguous_pages",[previous["page"]])+[i])
            continue
        result[uid]=dict(page=i,experimental_cell=raw,experimental_interval=limits,reference=match[3] if match else None,
                         aniso_K=float(aniso) if aniso and re.fullmatch(r"[\d.]+",aniso) else None,
                         category=field("Category"),space_group=int(group[2]) if group else None)
    return result


def final_temperature(r,pages):
    sheet=pages.get(r["material"],{})
    return sheet.get("aniso_K") if r["completed_anisotropic_job"]=="True" else None


def finer(a,b):
    av=tuple(int(v) for k in ("kmesh","qmesh") for v in a[k].split("x"))
    bv=tuple(int(v) for k in ("kmesh","qmesh") for v in b[k].split("x"))
    return av!=bv and all(y>=x for x,y in zip(av,bv,strict=True))


def s5b(ctx):
    jobs=ctx.rows("jobs");pol=ctx.p
    by=defaultdict(list)
    # AiiDA creation times share one database clock. Creation of the parsed output
    # is a conservative availability cutoff. A new CalcJob's creation precedes submission.
    sql="""SELECT a.ctime,b.ctime,a.attributes FROM db_dbnode a LEFT JOIN db_dblink l ON
           l.input_id=a.id AND l.label='output_parameters' AND l.type='create'
           LEFT JOIN db_dbnode b ON b.id=l.output_id WHERE a.uuid=?"""
    with sqlite3.connect(ctx.file("database").as_uri()+"?mode=ro&immutable=1",uri=True) as db:
        for r in jobs:
            records=db.execute(sql,(r["job_uuid"],)).fetchall()
            if len(records)!=1:raise ValueError("Ambiguous CalcJob/parsed-output join: "+r["job_uuid"])
            creation,available,attrs=records[0];attrs=json.loads(attrs)
            if str(attrs.get("exit_status",""))!=r["exit_status"]:raise ValueError("Changed job state")
            by[r["material"]].append(dict(r,creation=creation,available=available,tc=number(r["native_AD_K"])))
    old={r["material"]:r for r in ctx.rows("early_stops") if r["source"]=="EPW-native" and r["rule"]=="Tc"}
    for uid,series in by.items():
        series.sort(key=lambda j:(j["creation"],j["job_uuid"]))
        for distance in pol["gate_distances_K"]:
            h=pol["threshold_K"];selected=None;covered=[];trace=[]
            for j in series:
                prior=sorted((v for v in series if v["available"] and v["available"]<j["creation"] and
                              v["exit_status"]=="0" and v["tc"] is not None and finer(v,j)),
                             key=lambda v:(int(v["kmesh_points"]),int(v["qmesh_points"]),v["available"]))
                distinct={(v["kmesh"],v["qmesh"]):v for v in prior}
                history=list(distinct.values())
                if len(history)<pol["minimum_meshes"]:continue
                prev,last=history[-2:]
                if not finer(prev,last):continue
                delta=last["tc"]-prev["tc"]
                eq=ctx.call("equivalence",{"mesh":[delta,delta]},{"mesh":pol["discrepancy_K"]})["mesh"]
                stop=eq=="SATISFIED" and abs(last["tc"]-h)>distance
                trace.append(dict(before_job=j["job_uuid"],previous=[v["job_uuid"] for v in history],
                                  latest=last["job_uuid"],decision_clock=j["creation"],available=last["available"],
                                  delta_K=delta,stop=stop))
                if stop and selected is None:
                    selected=last
                    covered=[v for v in series if v["creation"]>=j["creation"] and finer(last,v)]
            completed=[v for v in covered if v["available"] and v["tc"] is not None and v["exit_status"]=="0"]
            reversal=any((v["tc"]>h)!=(selected["tc"]>h) for v in completed) if completed else None
            err=max((abs(v["tc"]-selected["tc"]) for v in completed),default=None)
            qualified=False if reversal is True or (err is not None and err>pol["discrepancy_K"]) else (
                True if completed and len(completed)==len(covered) else None)
            yield case(f"{uid}/{distance}",uid,"AiiDA EPW "+series[0]["workchain_uuid"],None,qualified,
                       disposition="stop with pre-dispatch evidence" if selected else "continue or no future dispatch",
                       stop_score=selected["tc"] if selected else None,distance=distance,native_retrospective=old.get(uid,{}).get("disposition"),
                       reversal=reversal,maximum_following_error_K=err,history=trace,eligible_finer_jobs=len(completed),
                       covered_job_wall_s={v["job_uuid"]:number(v["reported_wall_s"]) for v in covered},
                       failed_or_absent_jobs=[v["job_uuid"] for v in covered if v not in completed],
                       missing_output_clocks=[v["job_uuid"] for v in series if not v["available"]])
    # Distinct QE source control has released q spacing and smearing but no AiiDA dispatch clocks.
    w=[r for r in ctx.rows("mesh_controls") if r["formula"] in ("CW2","W2C") and number(r["broadening_Ry"])==.1]
    for v in sorted(w,key=lambda r:(r["material"],r["q_spacing_invAngstrom"])):
        yield case("QE/"+v["source_uuid"]+"/"+v["q_spacing_invAngstrom"],v["material"],"QE "+v["source_uuid"],None,None,
                   disposition="q-spacing control; no dispatch comparison",control_Tc_K=number(v["Tc_mu013_K"]),
                   distance=None,stop_score=None,eligible_finer_jobs=0,covered_job_wall_s={})


def allocation(families,budget):
    n=sum(families.values())
    base={f:budget*v//n for f,v in families.items()}
    order=sorted(base,key=lambda f:(-(budget*families[f]%n),f))
    for f in order[:budget-sum(base.values())]:base[f]+=1
    return base


def extra(rows,h,m):
    return sorted((r for r in rows if r["score"] is not None and h-m<r["score"]<=h),key=lambda r:(-r["score"],r["uid"]))


def s5a(ctx):
    pages=sheets(ctx);original=ctx.rows("endpoints")
    stopped={r["unit"]:r for r in ctx.parents.get("S5b",[]) if r["distance"]==0 and r["stop_score"] is not None}
    stages=["early_AD_K","chosen_AD_K"]+(["actual-stop"] if "S5b" in ctx.parents else [])
    for stage in stages:
        rows=[]
        for r in original:
            u=r["material"]
            score=stopped.get(u,{}).get("stop_score") if stage=="actual-stop" else number(r[stage])
            rows.append(dict(uid=u,family=stratum(r["formula"]),score=score,terminal=final_temperature(r,pages),curve=r["curve_status"]))
        families=Counter(r["family"] for r in rows if r["score"] is not None)
        if not families:continue
        shares=allocation(families,ctx.p["extra_call_budget"])
        for h in ctx.p["thresholds_K"]:
            chosen={}
            for fam in {r["family"] for r in rows}:
                train=[r for r in rows if r["family"]!=fam and r["score"] is not None]
                budget=ctx.p["extra_call_budget"]-shares.get(fam,0)
                def grade(m):
                    selected=extra(train,h,m)[:budget]
                    return (sum(r["terminal"] is not None and r["terminal"]>h for r in selected),-len(selected),-m)
                margin=max(ctx.p["margins_K"],key=grade)
                receive=[r for r in rows if r["family"]==fam]
                chosen[fam]=(margin,{r["uid"] for r in extra(receive,h,margin)[:shares.get(fam,0)]},len(train))
            for r in rows:
                f=r["family"];u=r["uid"];score=r["score"]
                baseline=score>h if score is not None else None
                for m in [*ctx.p["margins_K"],"held-family"]:
                    selected=bool(baseline or u in chosen[f][1]) if m=="held-family" else score>h-m if score is not None else None
                    if score is None:selected=None
                    hit=r["terminal"]>h if r["terminal"] is not None else None
                    yield case(f"{u}/{stage}/{h}/{m}",u,"Bercx EPW "+u,baseline,selected,stage=stage,threshold=h,margin=m,
                               family=f,score=score,terminal_K=r["terminal"],hit=hit,curve=r["curve"],family_extra_slots=shares.get(f,0),
                               training_other_materials=chosen[f][2],learned_margin=chosen[f][0] if m=="held-family" else None,
                               missed_hit_bounds=[int(hit is True),int(hit is not False)] if selected is False else
                               [0,0] if selected is True else [0,int(hit is not False)])


def s5c(ctx):
    pages=sheets(ctx);h=ctx.p["threshold_K"]
    join={r["unit"]:r for r in ctx.parents.get("S5a",[]) if r["stage"]=="chosen_AD_K" and r["threshold"]==h and r["margin"]=="held-family"}
    curated={}
    if ctx.p["include_external_curation"]:
        for entry in ctx.p["primary_reports"]:
            text=subprocess.check_output(["/usr/bin/pdftotext","-layout",str(ctx.file(entry["input"])),"-"]).decode()
            if any(not re.search(anchor,text,re.I) for anchor in entry["anchors"]):raise ValueError("Primary evidence locator changed")
            curated[entry["accession"]]=entry
    for r in ctx.rows("endpoints"):
        u=r["material"];a,b,c=[number(r[k]) for k in ("early_AD_K","chosen_AD_K","crossing_Tc_K")]
        if None in (a,b,c) or not b<=h<c:continue
        pg=pages.get(u,{});terminal=final_temperature(r,pages);ex=pg.get("experimental_interval")
        printed=True if ex and ex[0]>h else False if ex and ex[1]<=h else None
        report=curated.get(u)
        if report and (pg.get("space_group")!=report["space_group"] or report["pressure"]!=ctx.p["pressure_scope"]):
            raise ValueError("Incompatible primary specimen metadata")
        verdict=bool(report["temperature_K"]>h) if report and terminal is not None and terminal>h else None
        yield case(u,u,"Bercx §7 p."+str(pg.get("page","unavailable")),printed,verdict,early_K=a,chosen_K=b,crossing_K=c,
                   published_sheet=pg,terminal_K=terminal,primary_report=report,selected_by_escalation=join.get(u,{}).get("after"),
                   specimen_disposition="matched phase and observed bulk transition" if verdict is not None else
                   "outside terminal-positive subcohort" if terminal is not None and terminal<=h else
                   "terminal job unavailable" if terminal is None else "primary specimen evidence pending",
                   physical_sample_unit=report["sample"] if report else None)


def sh0(ctx):
    h=ctx.p["threshold_K"]
    stop={r["unit"]:r for r in ctx.parents["S5b"] if r["distance"]==0 and r["eligible_finer_jobs"]>0}
    esc={r["unit"]:r for r in ctx.parents["S5a"] if r["stage"]=="early_AD_K" and r["threshold"]==h and r["margin"]=="held-family"}
    post={r["unit"]:r for r in ctx.parents["S5a"] if r["stage"]=="actual-stop" and r["threshold"]==h and r["margin"]=="held-family"}
    specimen={r["unit"]:r for r in ctx.parents["S5c"]}
    assigned=tuple(sorted(esc))
    stages=("setup","acquisition","fit","validation","online","audit","storage","recovery","fallback")
    strategies={}
    for name in ("refine then escalate then read","escalate then read","read reported specimen"):
        strategies[name]=dict(assigned_ids=assigned,price_unit="AUD",costs=dict.fromkeys(stages,None),intervals={"phase hit":None},
            matched_service=False,independently_delivered_uses=0)
    ledger=ctx.call("cost",strategies,{"phase hit":0},assigned_ids=assigned,price_unit="AUD",uses=ctx.p["uses"])
    for u in assigned:
        g=stop.get(u,{});s=specimen.get(u,{});e=esc[u]
        eligible=bool(g) and bool(s)
        def recovery(action,solvers):
            if not eligible or action is None:return None
            if not action or ctx.p["solver_call_budget"]<solvers or ctx.p["curation_read_budget"]<1:return False
            return s.get("after")
        first=recovery(e["after"],1)
        second=recovery(post.get(u,{}).get("after"),2)
        yield case(u,u,"Bercx scheduler → solver → specimen "+u,first,second,
                   linked=eligible,early_policy_escalates=e["after"],stop_policy_escalates=post.get(u,{}).get("after"),
                   phase_outcome=s.get("after"),read_first_recovery=recovery(True,0),
                   refine_calls=1 if g else None,escalate_calls=1 if s.get("terminal_K") is not None else None,
                   primary_reads=1 if s.get("primary_report") else None,
                   within_two_solver_one_read=bool(ctx.p["solver_call_budget"]>=2 and ctx.p["curation_read_budget"]>=1)
                   if eligible and s.get("primary_report") else None,measured_finer_wall_s=g.get("covered_job_wall_s"),
                   prospective_cost_eligibility=ledger["disposition"],prospectively_delivered=0)
