# SPDX-License-Identifier: CC-BY-4.0
"""Measured-Ci return and single-capacity exclusions on matched cotton leaves."""
from collections import defaultdict
from pathlib import Path
from statistics import mean
from empirical_lawhood.adapters.physical.rubisco_kinetics.cotton_archive import read_cotton_sheet
from rubisco_archive.native_r import run_r
from .common import case, csv_output, number, table
from .historical import runtime


def r3a(ctx):
    roster=ctx.rows("cotton_roster")
    copied={(r["cohort"],r["coordinate"]):r for r in ctx.rows("cells")}
    groups=defaultdict(list)
    for cohort,which,ci in (("temperature","temperature_book","K"),("stress","stress_book","L")):
        sheet,cols,records=read_cotton_sheet(ctx.file(which).read_bytes(),cohort)
        if (cols[ci],cols["I"])!=("Ci","Photo"):
            raise ValueError("Unexpected chamber column headings")
        selected={int(r["locator"].rsplit("!",1)[1]):r for r in roster if r["cohort"]==cohort and r["selected"]=="True"}
        for i,row in records:
            if i not in selected:
                continue
            r=selected[i]
            def val(col):
                raw=row[col].value if col in row else None
                if (raw or "")!=copied[cohort,f"{col}{i}"]["cached_value"]:
                    raise ValueError("Worksheet and locked cell projection disagree")
                return number(raw)
            groups[cohort,r["plant"],r["regime"]].append((val(ci),val("I"),val("E" if cohort=="temperature" else "Q"),i))
    inputs=[]; meta=[]
    margins={(r["cohort"],r["plant"],r["regime"]):number(r["other_plant_typical_technical_se"]) for r in ctx.rows("cotton_margin")}
    for r in ctx.rows("cotton"):
        key=r["cohort"],r["plant"],r["regime"]
        reads=groups.get(key,[])
        matched=[v for v in reads if None not in v[:2]]
        ci=mean(x[0] for x in matched) if matched else number(r["ci_ppm"])
        obs=mean(x[1] for x in matched) if matched else number(r["observed"]) if key[0]=="aci2024" else None
        modes=[("logged",number(r["light"]),number(r["gm"]))]
        if key[0]=="temperature" and key[1]=="Sicot-2" and key[2]=="35":
            modes.append(("protocol",ctx.p["protocol_light"],number(r["gm"])))
        if key[0]=="temperature" and r["scenario"]=="other-plants-isotope" and key[1]!="Sicot-2":
            donors=[mean(v[2] for v in vs if v[2] is not None) for (c,p,t),vs in groups.items()
                    if c==key[0] and t==key[2] and p not in (key[1],"Sicot-2") and any(v[2] is not None for v in vs)]
            modes.append(("without-Sicot-2-isotope-donor",number(r["light"]),mean(donors) if donors else None))
        for mode,light,gm in modes:
            params={k:number(r[k]) for k in ("leaf_temperature","pressure","vcmax","jmax","rd","tpu","km","gamma")}
            params.update(ci_ppm=ci,light=light,gm=gm)
            if key[0]!="aci2024" and float(r["oxygen_fraction"])!=ctx.p["oxygen_fraction"]:
                raise ValueError("External oxygen treatment changed")
            inputs.append(dict(row_id=len(inputs)+1,**params,ca_ppm=None,gsw=None))
            meta.append((r,key,obs,mode,params,[v[3] for v in matched]))
    data=ctx.scratch/"in.csv"; out=ctx.scratch/"out.csv"
    data.write_bytes(csv_output(inputs))
    script=Path(__file__).resolve().parents[1]/"rubisco_archive/predict_cotton.R"
    run_r(runtime(ctx,"r-env"),script,(data,out),ctx.scratch)
    for i,(p,(r,key,obs,mode,params,ids)) in enumerate(zip(table(out),meta,strict=True),1):
        if int(p["row_id"])!=i:
            raise ValueError("Native R reordered assignments")
        pred=number(p["predicted"]) if params["ci_ppm"] is not None else None
        old=number(r["predicted"]); residual=obs-pred if None not in (obs,pred) else None
        if key[0]=="aci2024":
            if (pred is None)!=(old is None) or (pred is not None and abs(pred-old)>ctx.p["control_tolerance"]):
                raise ValueError("Native measured-Ci positive control failed")
            yield case(r["row_id"],"2024 rep "+key[1],r["locator"],None,True if pred is not None else None,control=True)
            continue
        for e in ctx.p["technical_se_multipliers"]:
            margin=margins[key]*e if margins[key] is not None else None
            def classify(diff):
                if diff is None or margin is None:
                    return None
                return ctx.call("equivalence",{"uptake":[diff,diff]},{"uptake":margin})["uptake"]=="SATISFIED"
            prior=obs-old if None not in (obs,old) else None
            yield case(f"{r['row_id']}/{mode}/{e}",key[0]+"/"+key[1],r["locator"],classify(prior),classify(residual),
                       cohort=key[0],plant=key[1],regime=key[2],arm=r["arm"],scenario=r["scenario"],mode=mode,
                       control=False,params=params,observed=obs,residual=residual,previous_residual=prior,
                       solved_ci_ubar=number(r["ci_solution_ubar"]),measured_ci_ubar=number(p["ci_ubar"]),
                       absolute_error_contraction=abs(prior)-abs(residual) if None not in (prior,residual) else None,
                       margin=margin,se_multiplier=e,hot_regime=key[2]==str(ctx.p["decision_temperature_c"]),
                       matched_technical_rows=ids,status=p["status"])


def r3b(ctx):
    assigned=[r for r in ctx.parents["R3a"] if not r["control"] and r["se_multiplier"]==ctx.p["technical_se_multiplier"]]
    inputs=[dict(row_id=i,**r["params"],target=r["observed"]-r["margin"],observed=r["observed"]) for i,r in enumerate(assigned)
            if r["residual"] is not None and r["margin"] is not None and r["residual"]>r["margin"]]
    out={}
    if inputs:
        path=ctx.scratch/"in.csv"; dest=ctx.scratch/"out.csv";path.write_bytes(csv_output(inputs))
        run_r(runtime(ctx,"r-env"),Path(__file__).with_name("capacity.R"),
              (path,dest,",".join(map(str,ctx.p["capacity_factors"])),ctx.p["convergence_tolerance"]),ctx.scratch)
        out={(int(r["row_id"]),r["capacity"]):r for r in table(dest)}
    for i,r in enumerate(assigned):
        vals=[out.get((i,k),{}) for k in ("vcmax","jmax")]
        verdicts=[{"reachable":True,"excluded":False}.get(v.get("status")) for v in vals]
        reason=("missing paired measurement or margin" if None in (r["residual"],r["margin"]) else
                "overprediction" if r["residual"]< -r["margin"] else "within margin") if not vals[0] else "tested"
        yield case(r["assignment"],r["unit"],r["locator"],None,
                   True if True in verdicts else False if verdicts==[False,False] else None,
                   vcmax=vals[0],jmax=vals[1],vcmax_feasible=verdicts[0],jmax_feasible=verdicts[1],disposition=reason,
                   light=r["params"]["light"],protocol_light=ctx.p["protocol_light"],plant=r["plant"],regime=r["regime"],
                   mode=r["mode"],arm=r["arm"],scenario=r["scenario"],residual=r["residual"],technical_margin=r["margin"],
                   surrogate_TPU=r["params"]["tpu"] is not None and r["params"]["tpu"]>=500)
