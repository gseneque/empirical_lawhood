# SPDX-License-Identifier: CC-BY-4.0
"""Reconstruct two independent screening programmes and return losses to a fixed material budget."""
from collections import Counter, defaultdict
import csv
import io
import json
import math
import re
from xml.etree import ElementTree
from zipfile import ZipFile

import numpy as np

from .aiida import database, group, inputs, outputs, source_id, structure_formula
from .common import case, composition, formula_key, write_json, write_table
from .mesh import qe_results


def json_records(path):
    """Read a published single-member JSON array with bounded memory."""
    decoder=json.JSONDecoder()
    with ZipFile(path) as archive:
        member,=archive.namelist()
        with io.TextIOWrapper(archive.open(member),encoding="utf8") as stream:
            if stream.read(1)!="[":
                raise ValueError(member)
            data=""
            while True:
                data=data.lstrip(" \t\r\n,")
                if data.startswith("]"):
                    return
                try:
                    row,offset=decoder.raw_decode(data)
                except json.JSONDecodeError:
                    chunk=stream.read(2**17)
                    if not chunk:
                        raise ValueError("Unterminated source array")
                    data+=chunk
                    continue
                yield row
                data=data[offset:]


def elastic_debye(r):
    tensor=r["elastic_tensor"]
    if not isinstance(tensor,list) or np.shape(tensor)!=(6,6):
        return None
    c=np.array(tensor,dtype=float)
    try:
        s=np.linalg.inv(c)
        rho=float(r["density"])*1000
        volume=abs(np.linalg.det(r["atoms"]["lattice_mat"]))*1e-30
        ns=len(r["atoms"]["elements"])
        a=sum(c[j,j] for j in range(3))
        b=c[0,1]+c[1,2]+c[2,0]
        e=sum(c[j,j] for j in (3,4,5))
        vK=(a+2*b)/9
        vG=(a-b+3*e)/15
        a=sum(s[j,j] for j in range(3))
        b=s[0,1]+s[1,2]+s[2,0]
        e=sum(s[j,j] for j in (3,4,5))
        bulk_compliance=float(a+2*b)
        shear_compliance=float(4*a-4*b+3*e)
        if bulk_compliance==0 or shear_compliance==0:
            return None
        K=(vK+1/bulk_compliance)/2
        G=(vG+15/shear_compliance)/2
        if not all(math.isfinite(v) for v in (G,K,rho,volume)) or min(G,K+4*G/3,rho,volume)<=0:
            return None
        vt=math.sqrt(1e9*G/rho)
        vl=math.sqrt(1e9*(K+4*G/3)/rho)
        vm=(3/(1/vl**3+2/vt**3))**(1/3)
        val=1.05457e-34/1.38065e-23*vm*(6*math.pi**2*ns/volume)**(1/3)
        return val if math.isfinite(val) else None
    except (ValueError,ZeroDivisionError,np.linalg.LinAlgError):
        return None


def stratum(formula):
    el={e for e,_ in composition(formula)}
    for name,symbols in (("oxide",("O",)),("hydrogen-bearing",("H","D")),("nitride",("N",)),
        ("carbide",("C",)),("boride",("B",)),("halide",("F","Cl","Br","I")),("chalcogenide",("S","Se","Te")),
        ("pnictide",("P","As","Sb","Bi")),("silicide/germanide",("Si","Ge"))):
        if el.intersection(symbols):
            return name
    return "remaining"


def direct_dos(path):
    with ZipFile(path) as archive,archive.open("vasprun.xml") as data:
        xml=ElementTree.parse(data)
    nelect=float(xml.find(".//parameters//i[@name='NELECT']").text)
    dos=xml.findall(".//calculation/dos")[-1]
    fermi=float(dos.find("i[@name='efermi']").text)
    spins=dos.findall("total/array/set/set")
    part=[]
    for s in spins:
        a=np.array([[float(x) for x in row.text.split()] for row in s.findall("r")])
        part.append(float(np.interp(fermi,a[:,0],a[:,1])))
    return dict(raw_Fermi_eV=fermi,valence_electrons=nelect,raw_channels=len(spins),
                raw_DOS_both_per_eV=sum(part),raw_total_per_valence=sum(part)/nelect)


def rank(cohort,rows,*,thresholds=(5,10),family_budgets=None):
    """The denominator is all budgeted, independently labelled rows with the common cheap feature."""
    usable=[r for r in rows if r["cheap"] is not None and (r["tc"] is not None or
            (r.get("below_K") is not None and min(thresholds)>=r["below_K"]))]
    symbols=sorted({s for r in usable for s,n in composition(r["formula"])})
    design=np.zeros((len(usable),len(symbols)))
    for i,r in enumerate(usable):
        atoms=dict(composition(r["formula"]))
        for el,n in atoms.items():
            design[i,symbols.index(el)]=n/sum(atoms.values())
    families=np.array([stratum(r["formula"]) for r in usable])
    decisions=[]
    metrics=[]
    for threshold in thresholds:
        hits=np.array([r["stable"] and r["tc"] is not None and r["tc"]>threshold for r in usable],dtype=float)
        for family in sorted(set(families)):
            training=families!=family
            test=np.where(~training)[0]
            x=design[training]
            y=hits[training]
            xmean=x.mean(axis=0)
            xc=x-xmean
            weight=np.linalg.solve(xc.T@xc+np.eye(x.shape[1]),xc.T@(y-y.mean()))
            pred=(design[test]-xmean)@weight+y.mean()
            budget=math.ceil(len(test)/10) if family_budgets is None else family_budgets[family]
            if not 0 <= budget <= len(test):
                raise ValueError("The fixed family allocation exceeds the receiving roster")
            for method,scores in (("other-families composition",pred),("cheap physical score",[usable[i]["cheap"] for i in test])):
                ordering=sorted(zip(test,scores,strict=True),key=lambda pair:(-pair[1],usable[pair[0]]["id"]))
                seen=ordering[:budget]
                metrics.append(dict(cohort=cohort,family=family,threshold_K=threshold,method=method,
                    eligible=len(test),training_other_families=int(training.sum()),jobs=budget,hits=int(sum(hits[i] for i,_ in seen)),
                    hits_in_family=int(hits[test].sum()),uniform_expected=budget*hits[test].mean()))
                for pos,(i,score) in enumerate(ordering):
                    r=usable[i]
                    decisions.append(dict(cohort=cohort,native_id=r["id"],formula=r["formula"],family=family,
                        threshold_K=threshold,method=method,rank=pos+1,jobs=budget,chosen=pos<budget,
                        selection_score=score,Tc_K=r["tc"],source_stable=r["stable"],observed_hit=bool(hits[i])))
    return metrics,decisions


def run(source,out):
    stages={}
    for name in "ABCD":
        with (source/f"bercx-Table_{name}.csv").open(newline="") as stream:
            stages[name]={(r["Source Database"],r["Source ID"]):r for r in csv.DictReader(stream)}
    stage_exceptions=[dict(earlier_table=a,later_table=b,source_db=key[0],source_id=key[1],
        formula=stages[b][key]["Formula"],MC3D=stages[b][key]["MC3D Link"])
        for a,b in zip("ABC","BCD") for key in sorted(set(stages[b])-set(stages[a]))]
    eps={}
    with database(source,"EPW") as db:
        for w in group(db,"paper/workchains/scon"):
            s=inputs(db,w["pk"])["structure"]
            key=source_id(w) if source_id(w)[0] else source_id(s)
            results=outputs(db,w["pk"])
            tc=results.get("Tc",{}).get("attrs",{}).get("value")
            row=dict(native_id=":".join(key),formula=structure_formula(s),job_uuid=w["uuid"],
                run_type=w["attrs"].get("process_label","manual"),exit_status=w["attrs"].get("exit_status"),isotropic_Tc_K=tc)
            eps.setdefault(key,[]).append(row)
        nonmag={source_id(n) for n in group(db,"paper/structures/nonmag")}
        stable={source_id(n) for n in group(db,"paper/workchains/epw/stable")}
        chosen={source_id(n) for n in group(db,"paper/workchains/epw/chosen")}
        ani=group(db,"paper/calcjobs/epw-aniso")
        aniso_assigned={source_id(n) for n in ani}
        aniso_completed={source_id(n) for n in ani if n["attrs"].get("exit_status")==0}
    ef={}
    ef_positions=defaultdict(list)
    for pos,r in enumerate(json_records(source/"jarvis-edos-2021.zip"),1):
        values=r["edos_up"]
        if len(values)!=300:
            raise ValueError("Unexpected released electronic DOS grid")
        key=r["jid"]
        ef_positions[key].append(pos)
        value=float(values[100])
        ef[key]=value if key not in ef or ef[key]==value else None
    jar={}
    catalogue_positions=defaultdict(list)
    for pos,r in enumerate(json_records(source/"jarvis-2021.zip"),1):
        jid=r["jid"]
        catalogue_positions[jid].append(pos)
        item=dict(jid=jid,in_2021_catalogue=True,formula=r["formula"],spacegroup=int(r["spg_number"]),
            ICSD=r["icsd"],reference=r["reference"],debye_K=elastic_debye(r),
            spin_up_DOS_EF_per_valence=ef.get(jid),calculated_EPC=False,Tc_K=None,stability=None)
        if jid in jar and item!=jar[jid]:
            raise ValueError(f"Duplicate JID changes a scientific source field: {jid}")
        jar[jid]=item
    js=[]
    for r in json_records(source/"jarvis-epc.zip"):
        jid=r["jid"]
        if jid not in jar:
            # Preserve the EPC assignment even when its chemistry was absent from that 2021 catalogue.
            counts=Counter(r["atoms"]["elements"])
            formula="".join(el+(str(n) if n!=1 else "") for el,n in sorted(counts.items()))
            jar[jid]=dict(jid=jid,in_2021_catalogue=False,formula=formula,spacegroup=None,ICSD="",reference="",debye_K=None,
                          spin_up_DOS_EF_per_valence=None,calculated_EPC=False,Tc_K=None,stability=None)
        j=jar[jid]
        if j["calculated_EPC"] or r["press"]!="0 GPa":
            raise ValueError("Repeated or other-pressure JARVIS data")
        j.update(calculated_EPC=True,Tc_K=float(r["Tc"]),stability=r["stability"])
        js.append(dict(id=jid,formula=j["formula"],cheap=j["debye_K"],tc=j["Tc_K"],stable=j["stability"]=="stable"))
    bycomp=defaultdict(list)
    for key,r in stages["A"].items():
        bycomp[formula_key(r["Formula"])].append(key)
    qe_values={}
    qe_status={}
    with database(source,"QE") as qe:
        for w in group(qe,"paper/workchains/elph/q0.7"):
            key=source_id(w)
            qe_status[key]=w["attrs"].get("exit_status")
            if key not in chosen:
                continue
            result=outputs(qe,w["pk"]).get("retrieved",{}).get("files",{}).get("lambda")
            if result:
                path=source/"aiida-QE"/"objects"/result["k"]
                for width,lam,dos,wlog,tc in qe_results(path):
                    if width==.02:
                        qe_values[key]=tc
    b_roster=[]
    bs=[]
    decisions=[]
    def single_Tc(key):
        vals={r["isotropic_Tc_K"] for r in eps.get(key,[]) if r["isotropic_Tc_K"] is not None}
        return next(iter(vals)) if len(vals)==1 else None
    for key,r in stages["A"].items():
        tc=single_Tc(key)
        b_roster.append(dict(source_db=key[0],source_id=key[1],formula=r["Formula"],spacegroup=r["Spacegroup"],
            MC3D=r["MC3D Link"],QE_assigned=key in stages["B"],QE_coarse_exit=qe_status.get(key),QE_over_1K=key in stages["C"],
            EPW_assigned=key in stages["D"],nonmag_after_test=key in nonmag,stable_workchain=key in stable,
            chosen_wannier=key in chosen,recorded_isotropic_workchains=len(eps.get(key,[])),isotropic_Tc_K=tc,
            lowest_smearing_coarse_Tc_K=qe_values.get(key),aniso_calcjob=key in aniso_assigned,
            completed_aniso_calcjob=key in aniso_completed))
        if key in chosen:
            bs.append(dict(id=":".join(key),formula=r["Formula"],cheap=qe_values.get(key),tc=tc,stable=True))
            decisions.append(case("MC3D."+":".join(key),":".join(key),r["MC3D Link"],"computed transition","K",5,qe_values.get(key),tc))
    cross=[]
    for j in jar.values():
        native=j["ICSD"] or ""
        refs={str(x).strip() for x in str(native).split(",") if str(x).strip().isdigit()}
        possible=bycomp.get(formula_key(j["formula"]),[])
        exact=[key for key in possible if key[0]=="ICSD" and key[1] in refs]
        # Public native reference + formula + symmetry is evidence of shared source, not identical relaxed coordinates.
        for key in possible:
            tc=single_Tc(key)
            if not j["calculated_EPC"] and tc is None:
                continue
            source_row=stages["A"][key]
            same_sg=j["spacegroup"]==int(source_row["Spacegroup"])
            cross.append(dict(jid=j["jid"],formula=j["formula"],jarvis_spacegroup=j["spacegroup"],bercx_spacegroup=source_row["Spacegroup"],
                source_db=key[0],source_id=key[1],shared_ICSD=key in exact,same_sg=same_sg,
                link="shared reference, composition and symmetry" if key in exact and same_sg else
                    "shared reference with different computed symmetry" if key in exact else "formula and symmetry" if same_sg else "formula only",
                JARVIS_EPC=j["calculated_EPC"],JARVIS_Tc_K=j["Tc_K"],JARVIS_stability=j["stability"],Bercx_QE=key in stages["B"],
                Bercx_QE_above_1K=key in stages["C"],Bercx_admitted_to_EPW=key in stages["D"],Bercx_iso_Tc_K=tc,MC3D=source_row["MC3D Link"]))
    for j in jar.values():
        theta,dos=j["debye_K"],j["spin_up_DOS_EF_per_valence"]
        j["catalogue_positions_1based"]="|".join(map(str,catalogue_positions[j["jid"]]))
        j["DOS_positions_1based"]="|".join(map(str,ef_positions[j["jid"]]))
        j["above_300_K"]=None if theta is None else bool(theta>300)
        j["single_spin_above_1"]=None if dos is None else dos>1
        j["two_equal_spins_above_1"]=None if dos is None else 2*dos>1
    raw_checks=[]
    for jid in ("JVASP-1151","JVASP-16897","JVASP-20082"):
        raw_checks.append(dict(jid=jid,released_spin_up_EF=jar[jid]["spin_up_DOS_EF_per_valence"],
             **direct_dos(source/("nist-scf-"+jid+".zip")),source=f"2021 native DFT-SCF {jid} vasprun.xml, final calculation"))
    for r in js:
        # The two-gate raw decision is exposed only for the three identically sourced VASP checks.
        raw=next((x for x in raw_checks if x["jid"]==r["id"]),None)
        baseline=int(r["cheap"]>300 and raw["raw_total_per_valence"]>1) if r["cheap"] is not None and raw else None
        decisions.append(case("NIST."+r["id"],r["id"],"JARVIS 3D EPC:"+r["id"],"stable computed Tc above 5 K",
             "indicator",0,baseline,int(r["stable"] and r["tc"]>5)))
    fm,selected=rank("JARVIS Debye score",js)
    bm,bsel=rank("Bercx QE q0.7 first broadening",bs)
    totals={}
    for label,items in (("JARVIS",fm),("Bercx",bm)):
        for method in ("other-families composition","cheap physical score"):
            for t in (5,10):
                rows=[r for r in items if r["method"]==method and r["threshold_K"]==t]
                totals[f"{label}.{method}.{t}"]=dict(eligible=sum(r["eligible"] for r in rows),jobs=sum(r["jobs"] for r in rows),
                    hits=sum(r["hits"] for r in rows),uniform_expected=sum(r["uniform_expected"] for r in rows))
    hard=[r for r in cross if r["shared_ICSD"] and r["same_sg"]]
    omitted=[r for r in hard if r["JARVIS_EPC"] and r["JARVIS_stability"]=="stable" and r["JARVIS_Tc_K"]>5 and not r["Bercx_admitted_to_EPW"]]
    untested=[r for r in hard if not r["JARVIS_EPC"] and r["Bercx_iso_Tc_K"] is not None and r["Bercx_iso_Tc_K"]>5]
    summary=dict(Bercx_tables={k:len(v) for k,v in stages.items()},eligible_full_EPW=len(chosen),
        later_table_ID_absent_from_previous=len(stage_exceptions),
        native_isotropic_source_records=sum(len(v) for v in eps.values()),numeric_isotropic_records=sum(
        r["isotropic_Tc_K"] is not None for rr in eps.values() for r in rr),
        ani_assigned=len(aniso_assigned),ani_completed=len(aniso_completed),
        NIST_EPC=len(js),NIST_source_2021_rows=sum(map(len,catalogue_positions.values())),
        NIST_source_2021_distinct_JIDs=sum(j["in_2021_catalogue"] for j in jar.values()),
        NIST_EPC_absent_from_2021=sum(not j["in_2021_catalogue"] for j in jar.values()),
        NIST_comparator_population=len(jar),NIST_numeric_Debye=sum(j["debye_K"] is not None for j in jar.values()),
        NIST_Debye_above_300=sum(j["above_300_K"] is True for j in jar.values()),released_EDOS_ids=len(ef),
        NIST_Debye_and_single_spin=sum(j["above_300_K"] is True and j["single_spin_above_1"] is True for j in jar.values()),
        NIST_Debye_and_doubled_spin=sum(j["above_300_K"] is True and j["two_equal_spins_above_1"] is True for j in jar.values()),
        NIST_EPC_above_5=sum(r["tc"]>5 for r in js),NIST_stable_above_5=sum(r["stable"] and r["tc"]>5 for r in js),
        historical_JARVIS_shortlist_missing_dispositions=1736-1058,shared_reference_pairs=len(hard),
        external_Bercx_EPW_omissions=len({(r["source_db"],r["source_id"]) for r in omitted}),
        external_JARVIS_EPC_omissions=len({r["jid"] for r in untested}),
        independent_external_source_ids_for_JARVIS_omissions=len({(r["source_db"],r["source_id"]) for r in untested}),
        held_family_totals=totals)
    write_table(out/"jarvis-source-roster.csv",list(jar.values()))
    write_table(out/"bercx-source-roster.csv",b_roster)
    if stage_exceptions:
        write_table(out/"published-stage-exceptions.csv",stage_exceptions)
    write_table(out/"isotropic-job-returns.csv",[r for rr in eps.values() for r in rr])
    write_table(out/"cross-archive-candidates.csv",cross)
    if omitted or untested:
        write_table(out/"independently-evaluated-omissions.csv",omitted+untested)
    write_table(out/"raw-dos-checks.csv",raw_checks)
    write_table(out/"fixed-budget-families.csv",fm+bm)
    write_table(out/"fixed-budget-materials.csv",selected+bsel)
    write_table(out/"decisions.csv",decisions)
    write_json(out/"screening-summary.json",summary)
