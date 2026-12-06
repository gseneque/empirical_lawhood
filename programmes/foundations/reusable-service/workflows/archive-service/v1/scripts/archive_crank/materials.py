# SPDX-License-Identifier: CC-BY-4.0
"""Family-held screens, structure projections and phase-matched pressure comparisons."""
from collections import defaultdict
from itertools import combinations, product
import math
import numpy as np
from superconductivity_archive.pressure import mcmillan
from superconductivity_archive.screening import rank
from .common import above, case, number


def s1a(ctx):
    groups=defaultdict(list)
    roster={r["jid"]:r for r in ctx.rows("jarvis")}
    for r in ctx.rows("ranks"):
        if r["cohort"]=="JARVIS Debye score" and float(r["threshold_K"]) in ctx.p["thresholds_K"]:
            groups[r["threshold_K"],r["method"]].append(r)
    for (h,method),rows in groups.items():
        chosen=[r for r in rows if r["chosen"]=="True"]
        if len(chosen)!=ctx.p["total_slots"] or len({r["native_id"] for r in rows})!=len(rows):
            raise ValueError("Selection budget or roster changed")
        for r in rows:
            stable=r["source_stable"]=="True"; tc=number(r["Tc_K"])
            if r["native_id"] not in roster or tc is None:
                raise ValueError("Released JARVIS label missing")
            hit=tc>float(h)
            yield case("/".join((h,method,r["native_id"])),r["native_id"],"JARVIS EPC/"+r["native_id"],
                       hit,stable and hit,chosen=r["chosen"]=="True",rank=int(r["rank"]),threshold_K=float(h),
                       method=method,family=r["family"],allocated=int(r["jobs"]),stable=stable,tc_K=tc,
                       selected_stable=sum(v["source_stable"]=="True" for v in chosen),
                       selected_stable_hits=sum(v["observed_hit"]=="True" for v in chosen))


def s1b(ctx):
    endpoints={r["material"]:r for r in ctx.rows("endpoints")}
    families={r["family"]:int(r["jobs"]) for r in ctx.rows("family_budget")}
    if sum(families.values())!=ctx.p["total_slots"] or min(ctx.p["thresholds_K"])<ctx.p["upper_bound_K"]:
        raise ValueError("Uninterpretable censored outcome or changed absolute budget")
    scores=[]
    for r in ctx.rows("bercx"):
        if r["chosen_wannier"]!="True":continue
        key=r["source_db"]+":"+r["source_id"]; e=endpoints[key]
        bound=ctx.p["upper_bound_K"] if e["curve_status"]=="all sampled eigenvalues below 1" else None
        if bound is not None and number(e["minimum_T_K"])!=bound:
            raise ValueError("Unexpected temperature sampling floor")
        scores.append(dict(id=key,formula=r["formula"],stable=True,cheap=number(r["lowest_smearing_coarse_Tc_K"]),
                           tc=number(e["crossing_Tc_K"]),below_K=bound))
    kwargs=dict(thresholds=ctx.p["thresholds_K"],family_budgets=families)
    _,previous=rank("bracketed",[r for r in scores if r["tc"] is not None],**kwargs)
    _,returned=rank("including qualified sub-floor controls",scores,**kwargs)
    def key(r):return r["native_id"],r["method"],r["threshold_K"]
    before={key(r):r for r in previous}
    by={key(r):r for r in returned}
    for score in scores:
        uid=score["id"]
        for method,h in product(("cheap physical score","other-families composition"),ctx.p["thresholds_K"]):
            k=uid,method,h; a=before.get(k,{});b=by.get(k,{})
            yield case(f"{uid}/{method}/{h}",uid,"Bercx accession "+uid,a.get("chosen"),b.get("chosen"),
                       final_hit=b.get("observed_hit"),old_rank=a.get("rank"),new_rank=b.get("rank"),
                       family=b.get("family"),method=method,threshold_K=h,binary_censored_upper=score["below_K"],
                       status=endpoints[uid]["curve_status"],crossing_K=score["tc"],cheap_K=score["cheap"])


def s2a(ctx):
    linked=defaultdict(list)
    for r in ctx.rows("structure"):
        if r["dataset"]=="MP":linked[r["formula_sc"]].append(r)
    effects={r["formula_sc"]:r for r in ctx.rows("effects")}
    for g in ctx.rows("groups"):
        code=g["formula_sc"];system=g["dataset"];links=linked.get(code,[]) if system=="MP" else []
        lo,hi=map(number,(g["source_Tc_min_K"],g["source_Tc_max_K"]))
        constraint=None; loss=None; weight=None
        e=effects.get(code) if links else None
        if e:
            forecasts=[number(r["other_systems_mean_Tc_K"]) for r in links]
            weights=np.array([float(r["weight"]) for r in links])
            if abs(weights.sum()-1)>ctx.p["weight_tolerance"]: raise ValueError("Formula weights changed")
            if all(v is not None for v in forecasts):
                w=weights/weights.sum(); weight=float(w@forecasts)
                result=ctx.call("projection",np.array(forecasts)[:,None],w,["formula"]*len(w),{"formula":[weight]})
                loss=float(result["projection_loss"][0,0]);constraint=[min(forecasts),max(forecasts)]
        for h in ctx.p["thresholds_K"]:
            yield case(f"{system}/{code}/{h}",code,"3DSC "+system+" formula group",lo<=h<hi if lo is not None and hi is not None else None,
                       constraint[0]<=h<constraint[1] if constraint else None,dataset=system,gate_K=h,
                       source_interval_K=[lo,hi],forecast_interval_K=constraint,weighted_forecast_K=weight,
                       lost_forecast_variance_K2=loss,links=int(g["links"]),source_rows=g["source_2018_rows"],
                       strict_unique=g["strict_unique"],known_spacegroups=g["distinct_known_spacegroups"])


def inverse(coupling,w,target,err):
    cap=mcmillan(coupling,w,0); lo,hi=target-err,target+err
    if lo>cap or hi<=0: return None
    def inv(t):
        if t<=0:return coupling/(1+.62*coupling)
        return (coupling-1.04*(1+coupling)/math.log(w/(1.2*.08617333262145*t)))/(1+.62*coupling)
    return [max(0,inv(min(cap,hi))),inv(lo)]


def s3a(ctx):
    rows={(r["material"],int(r["pressure_GPa"])):r for r in ctx.rows("sulfur")}
    for lattice in ("harmonic","sscha"):
        def vals(k):return tuple(float(rows[k][lattice+"_"+s]) for s in ("lambda","wlog_meV"))
        h=vals(("H3S",200));d=vals(("D3S",200));future=vals(("H3S",250))
        for err in ctx.p["context_halfwidths_K"]:
            a,b=[inverse(*par,float(rows[key]["paper_experimental_context_K"]),err) for par,key in ((h,("H3S",200)),(d,("D3S",200)))]
            overlap=[max(a[0],b[0]),min(a[1],b[1])] if a and b else None
            common=overlap if overlap and overlap[0]<=overlap[1] else None
            def transfer(par):
                return [mcmillan(*par,mu) for mu in reversed(a)] if a and a[1]<par[0]/(1+.62*par[0]) else None
            field="mcmillan_"+lattice+"_K";ref=ctx.p["reference_mu"]
            yield case(f"{lattice}/{err}","Errea Im-3m isotope and pressure series","Errea supplementary Table IV",
                       a is not None,common is not None,H_mu=a,D_mu=b,common_mu=common,halfwidth_K=err,
                       H_200_maximum_K=mcmillan(*h,0),H_200_target_distance_K=max(0,float(rows["H3S",200]["paper_experimental_context_K"])-err-mcmillan(*h,0)),
                       D_200_from_H=transfer(d),H_250_from_H=transfer(future),gate_K=ctx.p["comparison_gate_K"],
                       H_250_gate=above(*transfer(future),ctx.p["comparison_gate_K"]) if transfer(future) else None,
                       source_reference_K=[dict(material=k[0],pressure=k[1],replay=mcmillan(*vals(k),ref),printed=float(r[field]),
                            full_ME=float(r["me_"+lattice+"_K"])) for k,r in rows.items()])


def s3b(ctx):
    methods=("sscha_McMillan_K","sscha_Allen_Dynes_K","sscha_anisotropic_ME_K","sscha_SCDFT_K")
    groups=defaultdict(list)
    for r in ctx.rows("lanthanum"):groups[r["material"],r["phase"]].append(r)
    for (mat,phase),rows in groups.items():
        rows.sort(key=lambda r:float(r["pressure_GPa"]));pressure=np.array([float(r["pressure_GPa"]) for r in rows])
        for p in sorted(set(pressure)|({ctx.p["experiment_pressure_GPa"]} if mat=="LaH10" else set())):
            for (left,right),dP,dT in product(combinations(methods,2),ctx.p["pressure_halfwidths_GPa"],ctx.p["temperature_halfwidths_K"]):
                ranges=[]
                for name in (left,right):
                    a,b=p-dP,p+dP
                    if a<pressure[0] or b>pressure[-1]:break
                    x=sorted({a,b}|{float(i) for i in pressure if a<=i<=b})
                    y=np.interp(x,pressure,[float(r[name]) for r in rows])
                    ranges.append([float(min(y))-dT,float(max(y))+dT])
                centre=[float(np.interp(p,pressure,[float(r[n]) for r in rows])) for n in (left,right)]
                def disjoint(v,w):return v[1]<w[0] or w[1]<v[0]
                yield case(f"{mat}/{p}/{left}/{right}/{dP}/{dT}",mat+"/"+phase,"Errea Extended Data Table I",
                           abs(centre[0]-centre[1])>2*dT,disjoint(*ranges) if len(ranges)==2 else None,
                           pressure_GPa=float(p),models=[left,right],halfwidths=[dP,dT],prediction_intervals=ranges,
                           critical_halfwidth_K=abs(centre[0]-centre[1])/2,exact_pressure=p in pressure,
                           nearest_source_offset_GPa=float(min(abs(pressure-p))),phase=phase)
