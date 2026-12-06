# SPDX-License-Identifier: CC-BY-4.0
"""Freeze masked and returned numeric evidence, execute EL, then authenticate the original plane in a fresh process."""
import csv
import json
from collections import Counter
from decimal import Decimal
from pathlib import Path

import sys
import subprocess
from empirical_lawhood.api.application_context import application_storage
from empirical_lawhood.api.application_contracts import ApplicationContext
from empirical_lawhood.api.recursive_authoring import author_recursive_wave, explain_recursive_draft
from empirical_lawhood.api.recursive_execution import read_recursive_wave, run_recursive_wave
from empirical_lawhood.design.recursive_input_origins import RecursiveInputOrigin, RecursiveInputOriginKind, RecursiveInputOrigins
from empirical_lawhood.domains.rubisco.archive_investigations import design
from empirical_lawhood.domains.rubisco.archive_investigations.records import Assessment, Case, Criterion, Measurement, Panel
from empirical_lawhood.storage.contracts.artifacts import ArtifactProfile, ArtifactWriteRequest

from .files import digest, write_json

D=Decimal


def rows(path):
    with path.open(encoding="utf-8-sig",newline="") as stream:
        return list(csv.DictReader(stream))


def number(x):
    return None if x in ("",None) else D(str(x))


def panels(out,problem,isotope_return=False):
    def condition(metric,unit,threshold,strict=True):
        return Criterion(metric,unit,D(str(threshold)),strict)
    a,b=[],[]

    def pair(key,unit,loc,prior,revealed):
        for target,values in ((a,prior),(b,revealed)):
            evidence=[]
            for crit,bounds in zip(criteria,values,strict=True):
                lo,hi=bounds if isinstance(bounds,tuple) else (bounds,bounds)
                evidence.append(Measurement(crit.metric,number(lo),number(hi)))
            target.append(Case(key,unit,loc,tuple(evidence)))

    if problem=="specificity":
        criteria=(condition("turnover-ratio","per-site ratio",1),condition("specificity-ratio","dimensionless",1,False))
        filename="specificity-decisions.csv"
        for idx,r in enumerate(rows(out/filename)):
            t=(r["t_lower"],r["t_upper"]) if r["site_normalized"]=="True" else None
            s=(r["s_lower"],r["s_upper"])
            pair(f'{idx+1}.{r["candidate"]}.{r["parent"]}',r["shared_control"],r["source_locator"],(t,None),(t,s))
    elif problem=="historical-substitution":
        criteria=(condition("ii-minus-iac","carbon per active site per second",0),
                  condition("ii-rate","carbon per active site per second",0))
        filename="form-ordering.csv"
        data=rows(out/filename)
        def key(r):
            return (r["temperature_c"],r["co2_uM"],r["oxygen_uM"],r["model"])
        orig={key(r):r for r in data if r["substitution"]=="published"}
        for i,r in enumerate(data):
            if r["substitution"]=="published":
                continue
            c=orig[key(r)]
            def quantities(v):
                return v["difference_C_per_site_s"],v["form_II"]
            pair(str(i),r["donor"],"/".join((*key(r),r["donor"],r["substitution"])),quantities(c),quantities(r))
    elif problem=="lineage-search":
        criteria=(condition("carboxylation-turnover","per active site per second at 30 C",30),)
        filename="assay-stage-roster.csv"
        for r in rows(out/filename):
            x=r["turnover_s_inv"] or (("0","0.5") if r["low_flag"] else None)
            pair(r["internal_id"],r["identifier"],r["source_cell"],(None,),(x,))
    elif problem=="host-transfer":
        criteria=(condition("recipient-endpoint","coded improvement vs named control",0),)
        filename="host-line-decisions.csv"
        for r in rows(out/filename):
            pair(r["assignment_id"],r["shared_group"],r["locator"],(r["enzyme_only_direction"],),
                 (r["observed_endpoint_direction"],))
    else:
        criteria=(condition("reference-minus-arm-mae","micromoles CO2 per square metre per second",0),)
        filename="cotton-plant-decisions.csv"
        changes={}
        if isotope_return:
            returnfile="cotton-resolution-and-return.csv"
            k=lambda v:tuple(v[key] for key in ("cohort","plant","regime","arm"))
            changes={k(r):r["archived_reference_minus_mae"] for r in rows(out/returnfile)
                     if r["scenario"]=="other-plants-isotope"}
            prior=json.loads((out/"cold-read.json").read_bytes())
            if prior["terminal"]!="AUTHENTICATED":
                raise ValueError("The parent wave has not been authenticated")
        for r in rows(out/filename):
            if r["arm"]=="tobacco-gm.tobacco-kinetics":
                continue
            key=".".join(r[k] for k in ("cohort","plant","regime","arm"))
            before=r["reference_minus_arm_mae"] if isotope_return else None
            after=changes.get(k(r),before) if isotope_return else r["reference_minus_arm_mae"]
            pair(key,r["cohort"]+"."+r["plant"],r["locator"],(before,),(after,))
    src=((filename,digest(out/filename)),)
    if isotope_return:
        src+=((returnfile,digest(out/returnfile)),(prior["run_id"],prior["result_sha256"]))
    return tuple(Panel("panel."+problem+"."+direction,problem,direction,src,criteria,tuple(cases))
                 for direction,cases in (("forward",a),("observe",b)))


def operate(root,register,source,out,problem,phase,*,isotope_return=False):
    project=register.parents[2]
    # Serial verification uses the original storage profile without requiring any host POSIX semaphores.
    context=ApplicationContext(context_id="investigation.rubisco-archive",label="Rubisco archive",
        python_executable=Path(sys.executable).absolute(),project_root=project,
        operator_profile=root/"operator-profiles/el-four-core-default.json",artifact_root_contract=None,
        maximum_parallel_tasks=1)
    _,_,plane=application_storage(context)
    guarded=Path(plane.root.contract.canonical_path)
    commit=subprocess.check_output(["git","rev-parse","HEAD"],cwd=project,text=True).strip()
    products_out=out/"isotope-return" if isotope_return else out
    products_out.mkdir(exist_ok=True)
    if phase=="cold-read":
        # Read the recorded producer after the checkout advances. Execution metadata is written only on success.
        saved=sorted((products_out/"execution").glob("*.json"))
        if len(saved)!=1:
            raise ValueError("Select a retained run with one successful source revision")
        commit=saved[0].stem
    dest=products_out/("wave-"+commit[:12])
    if phase=="wave":
        if not dest.exists():
            pair=panels(out,problem,isotope_return)
            d=design.draft(*pair)
            explain_recursive_draft(d)
            bindings,origins=[],[]
            for ext,panel in zip(d.external_inputs,pair,strict=True):
                rel=(products_out/"inputs"/(panel.direction+".json")).relative_to(guarded).as_posix()
                plane.write(ArtifactWriteRequest(ext.logical_artifact_id,rel,panel.SCHEMA,ArtifactProfile.CANONICAL_JSON,
                  "application/json",d.draft_id,Path(rel).parent.as_posix(),panel.canonical_bytes(),
                  ext.visibility_ceiling,(),ext.outcome_access))
                bindings.append((ext.input_id,guarded/rel))
                origins.append(RecursiveInputOrigin(ext.input_id,RecursiveInputOriginKind.SOURCE,panel.fingerprint(),ext.scientific_role))
            author_recursive_wave(draft=d,project_root=project,artifact_writer=plane,output_dir=dest,
                                  input_bindings=tuple(bindings),origins=RecursiveInputOrigins(tuple(origins)))
        report=run_recursive_wave(directory=dest,project_root=project,artifact_writer=plane,terminal_product_format="compact")
        if report["status"]!="SUCCEEDED":
            raise RuntimeError(str(report)[:15000])
        execution=products_out/"execution"
        execution.mkdir(exist_ok=True)
        write_json(execution/(commit+".json"),{k:report[k] for k in ("run_id","status","task_census")})
    else:
        report,products,_,_=read_recursive_wave(directory=dest,artifact_writer=plane,include_products=True,terminal_product_format="references")
        records=[r for task in products["records"].values() for r in task.values() if isinstance(r,Assessment)]
        if report["operational_terminal"]!="AUTHENTICATED" or len(products["receipts"])!=3 or len(records)!=1:
            raise ValueError("Incomplete authenticated wave")
        record,=records
        pair=panels(out,problem,isotope_return)
        if (record.config.historical.object_fingerprint,record.config.observations.object_fingerprint)!=tuple(v.fingerprint() for v in pair):
            raise ValueError("Fresh source projection differs from the original selection")
        checks={task:receipt.fingerprint() for task,receipt in products["receipts"].items()}
        decisions=record.decisions
        write_json(products_out/"cold-read.json",dict(run_id=report["run_id"],terminal=report["operational_terminal"],receipts=checks,
            connections=report["connection_assessments"],assessed_assignments=len(decisions),
            baseline=dict(Counter(i.baseline for i in decisions)),returned=dict(Counter(i.returned for i in decisions)),
            changed=sum(i.baseline!=i.returned for i in decisions),result_sha256=record.fingerprint()))
    print(problem,phase,report["run_id"],flush=True)
