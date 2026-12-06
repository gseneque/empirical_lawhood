# SPDX-License-Identifier: CC-BY-4.0
"""Audit the authors' matching weights, actual CIFs, full formula roster and specimen-level exceptions."""
from collections import Counter, defaultdict
import csv
import hashlib
import io
import json
import math
from pathlib import PurePosixPath
import re
from statistics import fmean
import tarfile
import sqlite3
from zipfile import ZipFile
from xml.etree import ElementTree

from .common import case, formula_key, pdf_text, write_json, write_table


def read_release(source):
    cifs = {}
    with tarfile.open(source/"3DSC_MP.tar.gz","r|gz") as tar:
        for entry in tar:
            path = PurePosixPath(entry.name)
            if not entry.isfile() or path.name.startswith("._"):
                continue
            if entry.name=="MP/3DSC_MP.csv":
                stream=io.StringIO(tar.extractfile(entry).read().decode("utf-8-sig"),newline="")
                next(stream)
                rows=list(csv.DictReader(stream))
            elif path.suffix==".cif" and path.parent.as_posix()=="MP/cifs":
                raw=tar.extractfile(entry).read()
                sym=re.search(rb"(?m)^_symmetry_space_group_name_H-M\s+([^\r\n]+)",raw)
                cifs[path.name]=(hashlib.sha256(raw).hexdigest(),sym[1].decode().strip().strip("'") if sym else "")
    with (source/"3DSC_ICSD_only_IDs.csv").open(newline="",encoding="utf-8-sig") as f:
        next(f)
        icsd=list(csv.DictReader(f))
    return rows,icsd,cifs


def by_formula(records):
    grouped=defaultdict(list)
    for r in records:
        grouped[r["formula_sc"]].append(r)
    return grouped


def run(source,out):
    mp,icsd,cifs=read_release(source)
    reference=defaultdict(list)
    with (source/"bercx-Table_A.csv").open(newline="") as stream:
        for r in csv.DictReader(stream):
            reference[(r["Source Database"],r["Source ID"])].append(r)
    raw=defaultdict(list)
    unreadable=[]
    with (source/"supercon-2018.csv").open(newline="",encoding="utf-8-sig") as stream:
        for n,r in enumerate(csv.DictReader(stream),2):
            try:
                raw[formula_key(r["name"].strip())].append((n,float(r["Tc"])))
            except (ValueError,KeyError):
                unreadable.append(dict(workbook_row=n,formula=r["name"],tc=r["Tc"]))
    roster,groups,decisions=[],[],[]
    # Leave the entire chemical system (element set) out of its baseline's training summary.
    totals=defaultdict(lambda:[0.,0.])
    sums=defaultdict(lambda:[0.,0.])
    datasets={"MP":by_formula(mp),"ICSD":by_formula(icsd)}
    for r in mp:
        system,chem=r["crystal_system_2"],r["chemical_composition_sc"]
        w,tc=float(r["weight"]),float(r["tc"])
        for d,k in ((totals,system),(sums,(chem,system))):
            d[k][0]+=w*tc
            d[k][1]+=w
    held=[]
    for dataset,formulas in datasets.items():
        for formula,links in sorted(formulas.items()):
            rates={r["tc"] for r in links}
            if len(rates)!=1 or len({r["database_id_2"] for r in links})!=len(links):
                raise ValueError(f"Ambiguous release grouping {dataset} {formula}")
            k=len(links)
            tc=float(links[0]["tc"])
            sc_key=formula_key(formula)
            raw_values=raw.get(sc_key,[])
            known_sg=set()
            exact=[]
            predictions=[]
            for r in links:
                key=r["database_id_2"]
                synthetic=r["synth_doped"]=="True"
                if dataset=="MP":
                    weight=float(r["weight"])
                    if not math.isclose(weight,1/k,rel_tol=1e-10):
                        raise ValueError("Released 1/k weights changed")
                    cif=PurePosixPath(r["cif"]).name
                    sha,cif_group=cifs[cif]
                    group=r["spacegroup_2"]
                    known_sg.add(group)
                    chemical=r["chemical_composition_sc"]
                    cs=r["crystal_system_2"]
                    val,wt=totals[cs]
                    sub,sw=sums[(chemical,cs)]
                    predicted=(val-sub)/(wt-sw) if wt>sw else None
                    if predicted is not None:
                        predictions.append(predicted)
                    rd=float(r["totreldiff"])
                    is_exact=not synthetic and rd==0 and formula_key(r["original_formula_2"])==sc_key
                    if is_exact:
                        exact.append(key)
                    ext=""
                else:
                    weight=1/k
                    matched=reference[("ICSD",key.removeprefix("ICSD-"))]
                    sgs=sorted({v["Spacegroup"] for v in matched})
                    known_sg.update(sgs)
                    group="|".join(sgs)
                    ext="|".join(sorted(v["MC3D Link"] for v in matched))
                    cif=sha=cif_group=chemical=cs=""
                    rd=predicted=is_exact=None
                roster.append(dict(dataset=dataset,formula_sc=formula,tc_K=tc,database_id=key,
                    synthetically_doped=synthetic,weight=weight,source_total_relative_difference=rd,
                    exact_unmodified=is_exact,spacegroup=group,crystal_system=cs,matched_cif=cif,
                    cif_spacegroup=cif_group,cif_sha256=sha,crossmatched_mc3d=ext,
                    withheld_chemical_system=chemical,other_systems_mean_Tc_K=predicted))
            strict=(k==1 and len(exact)==1) if dataset=="MP" else None
            available=len([r for r in links if reference.get(("ICSD", r["database_id_2"].removeprefix("ICSD-")))])
            groups.append(dict(dataset=dataset,formula_sc=formula,tc_K=tc,links=k,
                weight_total=math.fsum(1/k for _ in links),distinct_known_spacegroups=len(known_sg),
                exact_unmodified_links=len(exact) if dataset=="MP" else None,strict_unique=strict,
                reference_structure_links=available if dataset=="ICSD" else None,
                source_2018_rows=len(raw_values),source_Tc_min_K=min((v for _,v in raw_values),default=None),
                source_Tc_max_K=max((v for _,v in raw_values),default=None)))
            if dataset=="MP":
                decisions.append(case(formula,sc_key,"3DSC_MP.csv:formula_sc="+formula,
                    "passes unique exact unmodified link rule","indicator",0,int(k==1),int(strict)))
                if predictions:
                    held.append(dict(formula_sc=formula,chemical_system=links[0]["chemical_composition_sc"],tc_K=tc,
                        links=k,systems="|".join(sorted({r["crystal_system_2"] for r in links})),
                        published_weighted_forecast_K=fmean(predictions),min_admissible_forecast_K=min(predictions),
                        max_admissible_forecast_K=max(predictions),crosses_5K=min(predictions)<=5<max(predictions),
                        strict_unique=strict,strict_forecast_K=predictions[0] if strict else None))

    def example(formula):
        return next(r for r in roster if r["dataset"]=="MP" and r["formula_sc"]==formula)
    tin=example("Sn1")
    cod=(source/"cod-9012005.cif").read_text()
    sn_paper=" ".join(pdf_text(source/"tin-experiment.pdf").split())
    if "9012005" not in cod or "I 41/a m d" not in cod or "3.7" not in sn_paper:
        raise ValueError("Tin cross-archive phase evidence changed")
    hsu=" ".join(pdf_text(source/"hsu-fese.pdf").split())
    if "FeSe0.88" not in hsu or "8 K" not in hsu:
        raise ValueError("FeSe specimen evidence changed")
    nbn=" ".join("".join(ElementTree.parse(source/"zou-nbn.xml").getroot().itertext()).split())
    if not all(s in nbn for s in ("11.6","17.5","hexagonal","cubic")):
        raise ValueError("NbN specimen evidence changed")
    ref_tin,=reference[("COD","9012005")]
    if ref_tin["Formula"]!="Sn" or ref_tin["Spacegroup"]!="139" or tin["cif_spacegroup"]!="Fd-3m":
        raise ValueError("Tin structure identities changed")
    with sqlite3.connect(f"file:{source}/aiida-EPW/db.sqlite3?mode=ro&immutable=1",uri=True) as db:
        uuid,extras=db.execute("""select n.uuid,n.extras from db_dbgroup g
            join db_dbgroup_dbnodes m on m.dbgroup_id=g.id join db_dbnode n on n.id=m.dbnode_id
            where g.label='paper/structures/epw' and json_extract(n.extras,'$.source_id')='9012005'""").fetchone()
    extras=json.loads(extras)
    with ZipFile(source/"bercx-manual-anistropic.zip") as release:
        qe=release.read("manual-anistropic/Sn_cod_9012005/scf.in").decode()
    if extras["spacegroup_number"]!=139 or extras["number_of_sites"]!=1 or not re.search(r"\bnat\s*=\s*1\b",qe):
        raise ValueError("Tin solver input differs from the tabular structure")
    write_table(out/"tin-phase-provenance.csv",[
        dict(record="3DSC:"+tin["database_id"],spacegroup_IT=227,spacegroup_HM=tin["cif_spacegroup"],
             observation="CIF matched to pooled Sn1 transition",locator=tin["matched_cif"]),
        dict(record="COD:9012005",spacegroup_IT=141,spacegroup_HM="I41/amd",
             observation="Experimental crystallographic record",locator="cod-9012005.cif: _space_group_IT_number"),
        dict(record=ref_tin["MC3D Link"],spacegroup_IT=139,spacegroup_HM=extras["spacegroup_international"],
             observation="Computed MC3D structure under the same COD source ID; one-site primitive cell also in manual QE input",locator=uuid),
        dict(record="Sasaki et al. 2025",spacegroup_IT="",spacegroup_HM="beta-Sn",
             observation="Ambient bulk tin transition 3.72 K; distinct film and bulk pressure paths",locator="arXiv:2501.17451v2: abstract and Figs. 2–3")])
    checks=[
        dict(formula="Sn1",source_id=tin["database_id"],published_Tc_K=tin["tc_K"],
             alternative_or_specimen="COD-9012005; "+ref_tin["MC3D Link"],
             archive_structure=tin["spacegroup"],independent_observation="White beta-Sn, I41/amd (141), bulk onset about 3.7 K",
             decision="Reopen the unique MP match. The independent COD input and its MC3D derivative also differ in symmetry (141 to 139). Recover the phase and specimen report before altering pooled Tc.",
             source="3DSC_MP row Sn1; COD 9012005 CIF; Bercx Table A and manual Sn; tin experiment introduction and bulk comparison"),
        dict(formula="Fe1Se0.88",source_id=example("Fe1Se0.88")["database_id"],
             published_Tc_K=example("Fe1Se0.88")["tc_K"],alternative_or_specimen="Hsu nominal FeSe0.88 sample",
             archive_structure=example("Fe1Se0.88")["spacegroup"],
             independent_observation="Powder diffraction supports the layered tetragonal majority phase; measured transition about 8 K",
             decision="Preserve a plausible majority-phase link and the distinction between nominal Se fraction and measured occupancy.",
             source="Hsu 2008 Figs. 1–3; 3DSC MP and ICSD rows for Fe1Se0.88"),
        dict(formula="N0.92Nb1",source_id=example("N0.92Nb1")["database_id"],
             published_Tc_K=example("N0.92Nb1")["tc_K"],alternative_or_specimen="Zou high-pressure-prepared NbN sample",
             archive_structure=example("N0.92Nb1")["spacegroup"],
             independent_observation="Magnetic features near 11.6 K and 17.5 K attributed to hexagonal epsilon and cubic delta phases",
             decision="A mixed-phase specimen can have two onsets. The Zou sample does not directly identify this N-deficient SuperCon specimen.",
             source="Zou et al. Figs. 1–3; 3DSC MP row for N0.92Nb1")]
    for r in checks:
        r["raw_SuperCon_rows_one_based"]="|".join(str(n) for n,_ in raw.get(formula_key(r["formula"]),[]))
    write_table(out/"structure-links.csv",roster)
    write_table(out/"formula-groups.csv",groups)
    write_table(out/"family-held-structure-effects.csv",held)
    write_table(out/"specimen-audit.csv",checks)
    if unreadable:
        write_table(out/"unparsed-original-formulas.csv",unreadable)
    summary={}
    for dataset in datasets:
        subset=[g for g in groups if g["dataset"]==dataset]
        summary[dataset]=dict(formulas=len(subset),links=sum(g["links"] for g in subset),
            multiple=sum(g["links"]>1 for g in subset),largest_multiplicity=max(g["links"] for g in subset),
            known_spacegroup_conflict=sum(g["distinct_known_spacegroups"]>1 for g in subset),
            unique_exact=sum(g["strict_unique"] is True for g in subset) if dataset=="MP" else None)
    summary["held_chemistry"]=dict(scored=len(held),structures_change_mean=sum(
        r["min_admissible_forecast_K"]!=r["max_admissible_forecast_K"] for r in held),
        decision_crosses_5K=sum(r["crosses_5K"] for r in held))
    summary["unparsed_original_rows"]=len(unreadable)
    write_json(out/"identity-summary.json",summary)
    write_table(out/"decisions.csv",decisions)
