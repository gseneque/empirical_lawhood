# SPDX-License-Identifier: CC-BY-4.0
"""Replay interpolation attempts, earlier stopping decisions and matched physical broadenings."""
from collections import Counter, defaultdict
import math
import re

import numpy as np

from .aiida import database, group, inputs, linked, outputs, source_id, structure_formula
from .common import case, write_json, write_table
from .select_objects import manual_sources


def estimate(coupling,wlog_K,mu=.13):
    denom=coupling-mu*(1+.62*coupling)
    if not (denom>0 and wlog_K>0 and math.isfinite(wlog_K)):
        return None
    return wlog_K/1.2*math.exp(-1.04*(1+coupling)/denom)


def qe_results(path):
    # Author output is lambda.x with electronic broadening in Ry and logarithmic frequency in K.
    pattern=r"Broadening\s+(\S+)\s+lambda\s+(\S+)\s+dos\(Ef\)\s+(\S+)\s+omega_ln \[K\]\s+(\S+)"
    rows=[]
    for broad,lam,dos,wlog in re.findall(pattern,path.read_text()):
        try:
            broad,lam,dos,wlog=map(float,(broad,lam,dos,wlog))
            tc=estimate(lam,wlog)
            if not all(map(math.isfinite,(lam,dos,wlog))):
                lam=dos=wlog=tc=None
        except ValueError:
            broad=float(broad)
            lam=dos=wlog=tc=None
        rows.append((broad,lam,dos,wlog,tc))
    if not rows:
        raise ValueError(f"No QE line values in {path.name}")
    return rows


def a2f(path):
    text=path.read_text().splitlines()
    n=int(re.search(r"for\s+(\d+) smearing values",text[0])[1])
    data=np.array([list(map(float,line.split())) for line in text[1:] if len(line.split())==1+2*n])
    freq=data[:,0]
    if len(freq)<3 or not np.all(np.diff(freq)>0) or freq[0]<=0:
        raise ValueError("Unsupported frequency grid")
    lams=np.fromstring(text[text.index(" Integrated el-ph coupling")+1].split("#")[1],sep=" ")
    smears=np.fromstring(text[text.index(" Phonon smearing (meV)")+1].split("#")[1],sep=" ")
    integral=data[:,1+n:]
    if not np.allclose(integral[-1],lams,rtol=0,atol=2e-6):
        raise ValueError("Integrated lambda differs from printed footer")
    # Use increments of the reported integral. This retains the producer's low-frequency cutoff.
    measure=np.diff(integral,axis=0,prepend=np.zeros((1,n)))
    result=[]
    for j,(width,lam) in enumerate(zip(smears,lams,strict=True)):
        if lam>0:
            wlog=float(np.exp(np.dot(measure[:,j],np.log(freq))/lam))
            tc=estimate(float(lam),wlog/.08617333262145)
        else:
            wlog=tc=None
        result.append((float(width),float(lam),wlog,tc))
    return result


def workflows(db):
    return [n for n in group(db,"paper/workchains/scon") if n["attrs"].get("process_label")=="SuperConWorkChain"]


def interpolation(db,w):
    records=[]
    for label,n in linked(db,w["pk"],"out",("call_calc",)):
        if label!="epw_interp":
            continue
        i,o=inputs(db,n["pk"]),outputs(db,n["pk"])
        k,q=(tuple(i[key]["attrs"]["mesh"]) for key in ("kfpoints","qfpoints"))
        report=o.get("output_parameters",{}).get("attrs",{})
        par=i["parameters"]["attrs"]["INPUTEPW"]
        key=o.get("retrieved",{}).get("files",{}).get("aiida.a2f",{}).get("k")
        records.append(dict(job_uuid=n["uuid"],kmesh="x".join(map(str,k)),qmesh="x".join(map(str,q)),
            kmesh_points=math.prod(k),qmesh_points=math.prod(q),exit_status=n["attrs"].get("exit_status"),
            native_AD_K=report.get("allen_dynes"),reported_wall_s=report.get("wall_time_seconds"),
            electronic_smear_eV=par.get("degaussw"),phonon_smear_input_meV=par.get("degaussq"),
            mu_star=par.get("muc"),a2f_sha256=key))
    return sorted(records,key=lambda r:(r["kmesh_points"],r["qmesh_points"],r["job_uuid"]))


def criteria(previous,current,rule):
    delta=abs(current["tc"]-previous["tc"])
    if rule=="Tc":
        return delta<=1
    if current["lambda"] is None or previous["lambda"] is None:
        return False
    stable=abs(current["lambda"]-previous["lambda"])<=.05
    return stable if rule=="lambda" else stable and delta<=1


def audit_series(key,series,rule,minimum_meshes):
    available=[r for r in series if r["tc"] is not None]
    selected=None
    for pos in range(minimum_meshes-1,len(available)):
        if criteria(available[pos-1],available[pos],rule):
            selected=pos
            break
    later=available[selected+1:] if selected is not None else []
    stop=available[selected] if selected is not None else {}
    finest=later[-1] if later else {}
    unobserved=sum(r["tc"] is None and r["order"]>stop.get("order",math.inf) for r in series)
    return dict(**key,rule=rule,minimum_meshes=minimum_meshes,attempted=len(series),numeric=len(available),stop_mesh=stop.get("mesh"),
        stop_Tc_K=stop.get("tc"),finest_independent_mesh=finest.get("mesh"),finest_Tc_K=finest.get("tc"),
        heldout_completed=len(later),finer_unevaluable=unobserved,
        threshold_reversal=(stop["tc"]>5)!=(finest["tc"]>5) if finest else None,
        maximum_following_error_K=max((abs(r["tc"]-stop["tc"]) for r in later),default=None),
        later_measured_wall_s=sum(r["seconds"] for r in later) if later and all(r["seconds"] is not None for r in later) else None,
        disposition="validated against released finer mesh" if later else "no independent finer numeric return" if stop else "tolerance not reached or insufficient meshes")


def run(source,out):
    subset=manual_sources(source)|{("MPDS","S1637289")}
    jobs,spectra,qe_rows,audits,decisions,iso_returns=[],[],[],[],[],[]
    series=defaultdict(list)
    affected=[]
    with database(source,"EPW") as db:
        works=workflows(db)
        for w in works:
            material=":".join(source_id(w))
            formula=structure_formula(inputs(db,w["pk"])["structure"])
            final=outputs(db,w["pk"]).get("Tc",{}).get("attrs",{}).get("value")
            full=interpolation(db,w)
            native=[]
            for rec in full:
                name=rec["kmesh"]+"/"+rec["qmesh"]
                native_tc=rec["native_AD_K"] if rec["exit_status"]==0 else None
                jobs.append(dict(material=material,formula=formula,workchain_uuid=w["uuid"],final_isotropic_Tc_K=final,**rec))
                one=dict(mesh=name,order=rec["kmesh_points"],tc=native_tc,seconds=rec["reported_wall_s"],**{"lambda":None})
                native.append(one)
                if source_id(w) not in subset or rec["exit_status"]!=0 or not rec["a2f_sha256"]:
                    continue
                values=a2f(source/"aiida-EPW"/"objects"/rec["a2f_sha256"])
                if native_tc is not None and values[0][-1] is not None and abs(native_tc-values[0][-1])>.001:
                    raise ValueError("First broadening no longer reproduces the EPW Allen-Dynes output within 0.001 K")
                for width,lam,wlog,tc in values:
                    spectra.append(dict(material=material,formula=formula,job_uuid=rec["job_uuid"],mesh=name,
                        phonon_broadening_meV=width,electron_broadening_eV=rec["electronic_smear_eV"],
                        lambda_integrated=lam,w_log_meV=wlog,AD_reconstructed_K=tc,native_single_AD_K=native_tc,
                        source_sha256=rec["a2f_sha256"]))
                    fixed=("EPW",material,formula,rec["electronic_smear_eV"],width)
                    series[fixed].append({**one,"tc":tc,"lambda":lam})
                computed=[x[-1] for x in values if x[-1] is not None]
                if computed:
                    affected.append(dict(material=material,formula=formula,job_uuid=rec["job_uuid"],fixed_mesh=name,
                        min_phonon_smear_meV=values[0][0],max_phonon_smear_meV=values[-1][0],
                        low_Tc_K=min(computed),high_Tc_K=max(computed),crosses_5K=min(computed)<=5<max(computed)))
            key=dict(source="EPW-native",material=material,formula=formula,electron_broadening="from native job",
                     phonon_broadening="from native job")
            # Do not compare repeated meshes as an independent refinement.
            unique={}
            for row in native:
                if row["mesh"] not in unique or row["tc"] is not None:
                    unique[row["mesh"]]=row
            record=audit_series(key,list(unique.values()),"Tc",3)
            audits.append(record)
            stop=record["stop_Tc_K"]
            iso_returns.append(dict(material=material,formula=formula,workchain_uuid=w["uuid"],early_AD_K=stop,
                final_isotropic_K=final,changed_5K=(stop>5)!=(final>5) if stop is not None and final is not None else None,
                distinct_smearing_inputs=len({(r["electronic_smear_eV"],r["phonon_smear_input_meV"]) for r in full}),
                status="original workflow schedule with native settings; fixed-width comparisons appear separately"))
            decisions.append(case(w["uuid"],material,"EPW SuperConWorkChain "+w["uuid"],"Tc","K",5,
                record["stop_Tc_K"],record["finest_Tc_K"]))
    with database(source,"QE") as db:
        for level in ("0.7","0.5","0.3"):
            for w in group(db,"paper/workchains/elph/q"+level):
                ident=source_id(w)
                if ident not in subset:
                    continue
                key=outputs(db,w["pk"]).get("retrieved",{}).get("files",{}).get("lambda",{}).get("k")
                material=":".join(ident)
                formula=w["extras"].get("formula_hill") or structure_formula(inputs(db,w["pk"])["structure"])
                for width,lam,dos,wlog,tc in (qe_results(source/"aiida-QE"/"objects"/key) if key else [(None,)*5]):
                    qe_rows.append(dict(material=material,formula=formula,source_uuid=w["uuid"],q_spacing_invAngstrom=level,
                        broadening_Ry=width,lambda_value=lam,dos_EF_native=dos,w_log_K=wlog,Tc_mu013_K=tc,
                        exit_status=w["attrs"].get("exit_status"),source_sha256=key))
                    if width is not None:
                        series[("QE",material,formula,width,"native")].append(dict(mesh="q"+level,order=-float(level),
                            tc=tc,seconds=None,**{"lambda":lam}))
    for (method,material,formula,e,p),rows in sorted(series.items()):
        bymesh={}
        for r in rows:
            if r["mesh"] not in bymesh or r["tc"] is not None:
                bymesh[r["mesh"]]=r
        for rule in ("lambda","Tc","both"):
            key=dict(source=method,material=material,formula=formula,electron_broadening=e,phonon_broadening=p)
            audits.append(audit_series(key,sorted(bymesh.values(),key=lambda r:r["order"]),rule,2))
    summary={}
    for source_kind in ("EPW-native","QE","EPW"):
        for rule in ("Tc","lambda","both"):
            selected=[r for r in audits if r["source"]==source_kind and r["rule"]==rule]
            if not selected:
                continue
            score=[r for r in selected if r["finest_Tc_K"] is not None]
            summary[source_kind+"."+rule]=dict(series=len(selected),independent_materials=len({r["material"] for r in selected}),
                reached=sum(r["stop_Tc_K"] is not None for r in selected),heldout_series=len(score),
                heldout_materials=len({r["material"] for r in score}),threshold_reversals=sum(r["threshold_reversal"] for r in score),
                outside_1K=sum(r["maximum_following_error_K"]>1 for r in score),
                material_ids_reversing=sorted({r["material"] for r in score if r["threshold_reversal"]}))
    summary["native_attempts"]=dict(workchains=len(works),attempts=len(jobs),exit_status=dict(Counter(str(r["exit_status"]) for r in jobs)))
    summary["early_to_final_Eliashberg"]=dict(eligible=sum(r["changed_5K"] is not None for r in iso_returns),
        changed=sum(r["changed_5K"] is True for r in iso_returns),
        workchains_varying_smear=sum(r["distinct_smearing_inputs"]>1 for r in iso_returns))
    summary["fixed_mesh_phonon_smearing"]=dict(mesh_jobs=len(affected),crosses_5K=sum(r["crosses_5K"] for r in affected))
    summary["manual_reference_roster"]=[dict(material=":".join(k),EPW_with_spectra=any(r["material"]==":".join(k) for r in spectra),
         QE_with_lambda=any(r["material"]==":".join(k) and r["lambda_value"] is not None for r in qe_rows)) for k in sorted(subset)]
    for file,rows in (("interpolation-attempts",jobs),("EPW-smearing-spectra",spectra),("QE-q-and-smear",qe_rows),
                      ("early-stop-checks",audits),("at-fixed-mesh",affected),("early-to-isotropic",iso_returns),
                      ("decisions",decisions)):
        write_table(out/(file+".csv"),rows)
    write_json(out/"mesh-summary.json",summary)
