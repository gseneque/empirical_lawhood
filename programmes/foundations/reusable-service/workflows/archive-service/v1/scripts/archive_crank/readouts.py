# SPDX-License-Identifier: CC-BY-4.0
"""Receiver-level summaries and positive controls. Keep the full assigned rows alongside them."""
from collections import Counter, defaultdict
from itertools import product
from statistics import mean


def group(rows,keys):
    groups=defaultdict(list)
    for r in rows:groups[tuple(r[k] for k in keys)].append(r)
    return groups


def summary(step,rows,params):
    result=dict(assignments=len(rows),distinct_unit_labels=len({r["unit"] for r in rows}),
                verdicts=dict(Counter("unresolved" if r["after"] is None else "yes" if r["after"] else "no" for r in rows)))
    if step=="R1b":
        if params["turnover_ratio"]==params["specificity_ratio"]==1 and result["verdicts"]!={"yes":1,"no":14,"unresolved":15}:
            raise ValueError("Paired per-site positive control failed")
        result["conditional_model"]=next(r["conditional_model_control"] for r in rows if r["conditional_model_control"])
    elif step=="R2c":
        exact=[r for r in rows if r["reported_errors"]==0 and r["required_fraction"]==1]
        if exact and (len(exact),sum(r["fraction_of_WT"] is not None for r in exact),sum(r["all_competitors_measured"] for r in exact))!=(243,171,1):
            raise ValueError("Chosen line to biomass positive control failed")
    elif step=="R3a":
        strata=group([r for r in rows if not r["control"] and r["se_multiplier"]==1],("cohort","regime","arm","scenario","mode"))
        result["plant_weighted"]=[]
        for key,rs in strata.items():
            vals={r["plant"]:r["absolute_error_contraction"] for r in rs if r["absolute_error_contraction"] is not None}
            omit={plant:mean(v for p,v in vals.items() if p!=plant) for plant in vals if len(vals)>1}
            result["plant_weighted"].append(dict(stratum=key,assigned=len(rs),scored=len(vals),mean_contraction=mean(vals.values()) if vals else None,
                                                  leave_one_plant_out=omit))
    elif step=="R4a":
        for h,expected in (("15",[-1,0]),("30",[0,1])):
            for r in rows:
                if float(r["threshold"])==float(h) and r["net_hit_bounds"]!=expected:raise ValueError("One-slot bound failed")
    elif step=="R4b":
        def counts(rs):
            return dict(assigned=len(rs),raw=sum(r["raw_count"]>0 for r in rs),flag=sum(r["threshold_flag"] for r in rs),
                        numeric=sum(r["after"] is True for r in rs),unreported=sum(r["missing_disposition"] for r in rs))
        edges=params["identity_edges"];cells=[]
        for stage,form,i in product(sorted({r["batch"] for r in rows}),sorted({r["form"] for r in rows}),range(len(edges)-1)):
            bounds=edges[i:i+2];rs=[r for r in rows if r["batch"]==stage and r["form"]==form and r["identity_bin"]==bounds]
            clusters=sorted({r["cluster"] for r in rs if r["cluster"]})
            cells.append(dict(batch=stage,form=form,identity=bounds,**counts(rs),unlabelled_cluster=sum(not r["cluster"] for r in rs),
                              leave_out_named_cluster={k:counts([r for r in rs if r["cluster"]!=k]) for k in clusters}))
        result["coverage"]=cells
    elif step=="R5b":
        result["native_calls"]=dict(Counter((r.get("call","source-path control")+"/"+r.get("old_status","")) for r in rows))
        if not any(r.get("old_status")==r.get("new_status")=="numeric" for r in rows):
            raise ValueError("Unaffected package control did not return numeric uptake")
    elif step=="S1a":
        result["budget_decomposition"]=[]
        for (h,m),rs in group(rows,("threshold_K","method")).items():
            chosen=[r for r in rs if r["chosen"]]; stable=[r for r in chosen if r["stable"]]
            hits=sum(r["after"] for r in chosen)
            result["budget_decomposition"].append(dict(threshold_K=h,method=m,roster=len(rs),selected=len(chosen),stable=len(stable),
                stable_and_hit=hits,p_stable=len(stable)/len(chosen),hit_given_stable=hits/len(stable) if stable else None))
    elif step=="S2b":
        result["cif_dispositions"]=dict(Counter(r["status"] for r in rows))
        result["flag_components"]=dict(metric=sum(any(r.get("metric_flags",[])[-1:]) for r in rows),
            multiplicity=sum(bool(r.get("multiplicity_disagreements")) for r in rows),
            group=sum(r.get("group_number_disagrees") is True for r in rows),
            occupancy=sum(r.get("excessive_site_occupancy") is True for r in rows),
            composition=sum((r.get("composition_absolute_error") or 0)>params["occupancy_tolerance"] for r in rows))
    elif step=="S4a":
        result["held_temperature_MAE"]=[]
        for (w,),rs in group([r for r in rows if r["held"]],("window_eV",)).items():
            intervals=[r["gain_interval_meV"] for r in rs if r["gain_interval_meV"] is not None]
            result["held_temperature_MAE"].append(dict(window=w,temperatures=len(rs),one=mean(r["one_MAE_meV"] for r in rs),
                two=mean(r["two_MAE_meV"] for r in rs),with_bars=len(intervals),
                mean_gain_range_on_bar_support=[mean(pair[i] for pair in intervals) for i in (0,1)] if intervals else None))
    elif step=="S5a":
        result["budget_frontier"]=[]
        for key,rs in group(rows,("stage","threshold","margin")).items():
            selected=[r for r in rs if r["after"] is True]
            extra=[r for r in selected if r["before"] is False]
            result["budget_frontier"].append(dict(stage=key[0],threshold=key[1],margin=key[2],total=len(rs),calls=len(selected),
                extra_calls=len(extra),extra_verified=sum(r["hit"] is True for r in extra),unpriced=sum(r["after"] is None for r in rs),
                missing_terminal=sum(r["hit"] is None for r in rs),missed_hit_bounds=[sum(r["missed_hit_bounds"][i] for r in rs) for i in (0,1)]))
            if key[2]=="held-family" and len(extra)>params["extra_call_budget"]:raise ValueError("Leaked held-family budget")
    elif step=="S5b":
        result["stopping_frontier"]=[]
        for (dist,),rs in group([r for r in rows if r["distance"] is not None],("distance",)).items():
            times={job:sec for r in rs for job,sec in r["covered_job_wall_s"].items()}
            result["stopping_frontier"].append(dict(distance_K=dist,materials=len(rs),with_later_jobs=sum(bool(r["covered_job_wall_s"]) for r in rs),
                confirmed_reversals=sum(r["reversal"] is True for r in rs),unique_jobs=len(times),jobs_missing_wall=sum(v is None for v in times.values()),
                known_wall_seconds=sum(v for v in times.values() if v is not None)))
    elif step=="S5c":
        result["terminal_positive"]=sum(r["terminal_K"] is not None and r["terminal_K"]>params["threshold_K"] for r in rows)
        result["specimen_status"]=dict(Counter(r["specimen_disposition"] for r in rows))
        if params["threshold_K"]==5 and (len(rows),result["terminal_positive"])!=(37,34):raise ValueError("Changed common accession subgroup")
    return result
